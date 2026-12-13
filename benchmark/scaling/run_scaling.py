"""Scaling experiment: PostgreSQL against Neo4j on multi-hop queries.

Generates the university schema at several sizes, loads the same data into
a separate PostgreSQL database (scaling_bench) and a separate Neo4j database
(scaling), and times five queries on both, from a 1-hop lookup to
variable-length traversals. The project's own databases are not touched.

Every query returns a count, and the two engines' counts are compared for
every run, so both are known to compute the same thing.

Usage:
    python benchmark/scaling/run_scaling.py [--scales 1,10,100,1000] [--reps 15]

Writes benchmark/results/<timestamp>-scaling/ with runs.json and summary.json.
Needs Neo4j Enterprise (for a second database); Neo4j Desktop includes it.
"""
import argparse
import datetime
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(BENCH))
sys.path.insert(0, BENCH)

import psycopg2  # noqa: E402
from psycopg2.extras import execute_values  # noqa: E402
from neo4j import GraphDatabase, Query  # noqa: E402

import metrics  # noqa: E402
from app.config import config  # noqa: E402

PG_DB, NEO_DB = "scaling_bench", "scaling"
AREAS = 12                      # fixed: research areas do not multiply with size
PER_SCALE = {"professor": 25, "course": 40, "project": 30, "student": 150}
PROFS_PER_PROJECT, COURSES_PER_STUDENT = 3, 3
TIMEOUT_S = 120
SEED = 42


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def generate(scale):
    rng = random.Random(SEED + scale)
    n = {k: v * scale for k, v in PER_SCALE.items()}
    course_prof = [(c, rng.randrange(n["professor"])) for c in range(n["course"])]
    project_area = [(r, rng.randrange(AREAS)) for r in range(n["project"])]
    works_on = [(p, r) for r in range(n["project"]) for p in rng.sample(range(n["professor"]), PROFS_PER_PROJECT)]
    enrollment = [(s, c) for s in range(n["student"]) for c in rng.sample(range(n["course"]), COURSES_PER_STUDENT)]
    return {"n": n, "course_prof": course_prof, "project_area": project_area,
            "works_on": works_on, "enrollment": enrollment}


def pg_connect(dbname):
    conn = psycopg2.connect(host="127.0.0.1", port=config.POSTGRES_PORT, dbname=dbname,
                            user=config.POSTGRES_USER, password=config.POSTGRES_PASSWORD)
    conn.autocommit = True
    return conn


def load_postgres(data):
    admin = pg_connect("postgres")
    with admin.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (PG_DB,))
        if not cur.fetchone():
            cur.execute(f"CREATE DATABASE {PG_DB}")
    admin.close()
    conn = pg_connect(PG_DB)
    n = data["n"]
    with conn.cursor() as cur:
        cur.execute("""
            DROP TABLE IF EXISTS enrollment, works_on, course, project, student, professor, area;
            CREATE TABLE area (id int PRIMARY KEY);
            CREATE TABLE professor (id int PRIMARY KEY);
            CREATE TABLE student (id int PRIMARY KEY);
            CREATE TABLE course (id int PRIMARY KEY, professor_id int NOT NULL REFERENCES professor);
            CREATE TABLE project (id int PRIMARY KEY, area_id int NOT NULL REFERENCES area);
            CREATE TABLE works_on (professor_id int REFERENCES professor, project_id int REFERENCES project,
                                   PRIMARY KEY (professor_id, project_id));
            CREATE TABLE enrollment (student_id int REFERENCES student, course_id int REFERENCES course,
                                     PRIMARY KEY (student_id, course_id));
        """)
        execute_values(cur, "INSERT INTO area VALUES %s", [(a,) for a in range(AREAS)], page_size=10000)
        execute_values(cur, "INSERT INTO professor VALUES %s", [(p,) for p in range(n["professor"])], page_size=10000)
        execute_values(cur, "INSERT INTO student VALUES %s", [(s,) for s in range(n["student"])], page_size=10000)
        execute_values(cur, "INSERT INTO course VALUES %s", data["course_prof"], page_size=10000)
        execute_values(cur, "INSERT INTO project VALUES %s", data["project_area"], page_size=10000)
        execute_values(cur, "INSERT INTO works_on VALUES %s", data["works_on"], page_size=10000)
        execute_values(cur, "INSERT INTO enrollment VALUES %s", data["enrollment"], page_size=10000)
        # Indexes for traversal in the reverse direction of each primary key.
        cur.execute("""
            CREATE INDEX ON course (professor_id);
            CREATE INDEX ON project (area_id);
            CREATE INDEX ON works_on (project_id, professor_id);
            CREATE INDEX ON enrollment (course_id, student_id);
        """)
        cur.execute("VACUUM ANALYZE")  # must run on its own, outside a transaction
        cur.execute(f"SET statement_timeout = '{TIMEOUT_S}s'")
    return conn


def load_neo4j(driver, data):
    with driver.session(database="system") as s:
        s.run(f"CREATE OR REPLACE DATABASE {NEO_DB} WAIT").consume()
    n = data["n"]

    def batches(rows, size=10000):
        for i in range(0, len(rows), size):
            yield rows[i:i + size]

    with driver.session(database=NEO_DB) as s:
        for label in ("Area", "Professor", "Course", "Project", "Student"):
            s.run(f"CREATE CONSTRAINT FOR (n:{label}) REQUIRE n.id IS UNIQUE").consume()
        s.run("CALL db.awaitIndexes(300)").consume()
        for label, count in (("Area", AREAS), ("Professor", n["professor"]), ("Course", n["course"]),
                             ("Project", n["project"]), ("Student", n["student"])):
            for b in batches(list(range(count))):
                s.run(f"UNWIND $ids AS i CREATE (:{label} {{id: i}})", ids=b).consume()
        rels = [("Course", "TAUGHT_BY", "Professor", data["course_prof"]),
                ("Project", "IN_AREA", "Area", data["project_area"]),
                ("Professor", "WORKS_ON", "Project", data["works_on"]),
                ("Student", "ENROLLED_IN", "Course", data["enrollment"])]
        for a, rel, b, rows in rels:
            for chunk in batches(rows):
                s.run(f"UNWIND $rows AS r MATCH (x:{a} {{id: r[0]}}), (y:{b} {{id: r[1]}}) "
                      f"CREATE (x)-[:{rel}]->(y)", rows=chunk).consume()


# ---------------------------------------------------------------------------
# Queries: (name, SQL, Cypher, parameter generator). Each returns one count.
# ---------------------------------------------------------------------------

def reach_sql(final):
    return f"""
        WITH RECURSIVE reach(prof, depth) AS (
            SELECT %(a)s::int, 0
            UNION
            SELECT w2.professor_id, r.depth + 1
            FROM reach r
            JOIN works_on w1 ON w1.professor_id = r.prof
            JOIN works_on w2 ON w2.project_id = w1.project_id
            WHERE r.depth < %(k)s)
        {final}"""


def queries():
    qs = [
        ("Q1 teacher of a course (1 hop)",
         "SELECT count(*) FROM course WHERE id = %(c)s",
         "MATCH (:Course {id: $c})-[:TAUGHT_BY]->(p:Professor) RETURN count(p)",
         lambda rng, n: {"c": rng.randrange(n["course"])}),
        ("Q2 students connected to an area (4 hops)",
         """SELECT count(DISTINCT e.student_id) FROM project r
            JOIN works_on w ON w.project_id = r.id
            JOIN course c ON c.professor_id = w.professor_id
            JOIN enrollment e ON e.course_id = c.id
            WHERE r.area_id = %(a)s""",
         """MATCH (:Area {id: $a})<-[:IN_AREA]-(:Project)<-[:WORKS_ON]-(:Professor)
                  <-[:TAUGHT_BY]-(:Course)<-[:ENROLLED_IN]-(s:Student)
            RETURN count(DISTINCT s)""",
         lambda rng, n: {"a": rng.randrange(AREAS)}),
        ("Q3 course-project paths of a student (3 hops)",
         """SELECT count(*) FROM enrollment e
            JOIN course c ON c.id = e.course_id
            JOIN works_on w ON w.professor_id = c.professor_id
            WHERE e.student_id = %(s)s""",
         """MATCH (:Student {id: $s})-[:ENROLLED_IN]->(:Course)-[:TAUGHT_BY]->(:Professor)-[:WORKS_ON]->(r:Project)
            RETURN count(r)""",
         lambda rng, n: {"s": rng.randrange(n["student"])}),
    ]
    for k in (2, 4, 6):
        qs.append((f"Q4 professors within {k} collaboration hops",
                   reach_sql("SELECT count(DISTINCT prof) FROM reach WHERE prof <> %(a)s"),
                   f"MATCH (a:Professor {{id: $a}})-[:WORKS_ON*..{2 * k}]-(q:Professor) WHERE q <> a "
                   "RETURN count(DISTINCT q)",
                   (lambda kk: lambda rng, n: {"a": rng.randrange(n["professor"]), "k": kk})(k)))
    qs.append(("Q5 shortest collaboration path (up to 6 hops)",
               reach_sql("SELECT coalesce(min(depth), -1) FROM reach WHERE prof = %(b)s"),
               "MATCH (a:Professor {id: $a}), (b:Professor {id: $b}) "
               "OPTIONAL MATCH p = shortestPath((a)-[:WORKS_ON*..12]-(b)) "
               "RETURN coalesce(length(p) / 2, -1)",
               lambda rng, n: dict(zip(("a", "b"), rng.sample(range(n["professor"]), 2)), k=6)))
    return qs


def run_pg(conn, sql, params):
    t0 = time.perf_counter()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        value = cur.fetchone()[0]
    return (time.perf_counter() - t0) * 1000, value


def run_neo(session, cypher, params):
    t0 = time.perf_counter()
    value = session.run(Query(cypher, timeout=TIMEOUT_S), params).single()[0]
    return (time.perf_counter() - t0) * 1000, value


def timed(fn, *args):
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001 - a timeout or error is recorded, not fatal
        return None, f"error: {type(e).__name__}: {str(e)[:120]}"


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scales", default="1,10,100,1000")
    parser.add_argument("--reps", type=int, default=15)
    parser.add_argument("--warmup", type=int, default=3)
    args = parser.parse_args()
    scales = [int(x) for x in args.scales.split(",")]

    driver = GraphDatabase.driver(config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD))
    runs, loads = [], []
    try:
        for scale in scales:
            data = generate(scale)
            t0 = time.perf_counter(); conn = load_postgres(data); pg_load = time.perf_counter() - t0
            t0 = time.perf_counter(); load_neo4j(driver, data); neo_load = time.perf_counter() - t0
            sizes = {**data["n"], "works_on": len(data["works_on"]), "enrollment": len(data["enrollment"])}
            loads.append({"scale": scale, "sizes": sizes, "postgres_load_s": pg_load, "neo4j_load_s": neo_load})
            print(f"\nscale {scale}x: {sizes}  (load: PostgreSQL {pg_load:.1f}s, Neo4j {neo_load:.1f}s)", flush=True)
            rng = random.Random(SEED * 1000 + scale)
            with driver.session(database=NEO_DB) as session:
                for name, sql, cypher, gen in queries():
                    for _ in range(args.warmup):
                        p = gen(rng, data["n"])
                        timed(run_pg, conn, sql, p); timed(run_neo, session, cypher, p)
                    for rep in range(args.reps):
                        p = gen(rng, data["n"])
                        # Alternate which engine goes first, so drift affects both alike.
                        order = [("postgres", run_pg, conn, sql), ("neo4j", run_neo, session, cypher)]
                        if rep % 2:
                            order.reverse()
                        res = {eng: timed(fn, handle, q, p) for eng, fn, handle, q in order}
                        runs.append({"scale": scale, "query": name, "params": p,
                                     **{f"{e}_ms": res[e][0] for e in res}, **{f"{e}_value": res[e][1] for e in res}})
                    rs = [r for r in runs if r["scale"] == scale and r["query"] == name]
                    med = lambda e: metrics.percentile([r[f"{e}_ms"] for r in rs if r[f"{e}_ms"] is not None], 50)  # noqa: E731
                    print(f"  {name:48s} PostgreSQL {med('postgres'):9.1f} ms   Neo4j {med('neo4j'):9.1f} ms", flush=True)
            conn.close()
    finally:
        driver.close()

    summary = []
    for scale in scales:
        for name, *_ in queries():
            rs = [r for r in runs if r["scale"] == scale and r["query"] == name]
            ok = [r for r in rs if r["postgres_ms"] is not None and r["neo4j_ms"] is not None]
            logs = [math.log(r["postgres_ms"] / r["neo4j_ms"]) for r in ok]
            lo, hi = metrics.bootstrap_ci(logs) if logs else (0.0, 0.0)
            entry = {"scale": scale, "query": name, "n": len(rs), "both_completed": len(ok),
                     "answers_differ": sum(1 for r in ok if r["postgres_value"] != r["neo4j_value"]),
                     "mean_result": sum(r["postgres_value"] for r in ok) / len(ok) if ok else None}
            for e in ("postgres", "neo4j"):
                t = [r[f"{e}_ms"] for r in rs if r[f"{e}_ms"] is not None]
                entry[e] = {"median_ms": metrics.percentile(t, 50), "p95_ms": metrics.percentile(t, 95),
                            "failed": len(rs) - len(t)}
            # Geometric mean of PostgreSQL time / Neo4j time over paired runs: >1 means Neo4j is faster.
            entry["pg_over_neo4j"] = {"geo_mean": math.exp(sum(logs) / len(logs)) if logs else None,
                                      "ci95": [math.exp(lo), math.exp(hi)] if logs else None}
            summary.append(entry)

    out = os.path.join(BENCH, "results", datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-scaling")
    os.makedirs(out)
    meta = {"timestamp": datetime.datetime.now().isoformat(timespec="seconds"), "reps": args.reps,
            "warmup": args.warmup, "seed": SEED, "timeout_s": TIMEOUT_S, "loads": loads,
            "profs_per_project": PROFS_PER_PROJECT, "courses_per_student": COURSES_PER_STUDENT, "areas": AREAS}
    for fname, obj in (("runs.json", runs), ("summary.json", {"meta": meta, "results": summary})):
        with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, default=str)
    bad = sum(e["answers_differ"] for e in summary)
    print(f"\nAnswers that differ between engines: {bad}")
    print("Results written to", out)


if __name__ == "__main__":
    main()
