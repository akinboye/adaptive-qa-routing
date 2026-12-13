"""Neo4j connection management, PostgreSQL-to-graph synchronization, and
Cypher query templates for relationship-oriented questions.

The graph is a derived representation: PostgreSQL remains authoritative.
Re-run `sync_from_postgres` any time the relational data changes.

Note: the neo4j driver is imported lazily (inside get_driver) so this
module can be imported without the `neo4j` package installed.
"""
from app.config import config


def get_driver():
    from neo4j import GraphDatabase
    return GraphDatabase.driver(
        config.NEO4J_URI, auth=(config.NEO4J_USER, config.NEO4J_PASSWORD)
    )


def sync_from_postgres(driver, data: dict):
    """Rebuilds the graph from a snapshot of the relational tables.

    `data` is the dict returned by app.db.postgres.fetch_all_for_sync().
    """
    with driver.session() as session:
        session.execute_write(_clear_graph)
        session.execute_write(_load_nodes, data)
        session.execute_write(_load_relationships, data)


def _clear_graph(tx):
    tx.run("MATCH (n) DETACH DELETE n")


def _load_nodes(tx, data):
    for d in data["departments"]:
        tx.run(
            "MERGE (:Department {department_id: $id, name: $name})",
            id=d["department_id"], name=d["name"],
        )
    for p in data["professors"]:
        tx.run(
            "MERGE (:Professor {professor_id: $id, name: $name})",
            id=p["professor_id"], name=p["name"],
        )
    for s in data["students"]:
        tx.run(
            "MERGE (:Student {student_id: $id, name: $name})",
            id=s["student_id"], name=s["name"],
        )
    for c in data["courses"]:
        tx.run(
            "MERGE (:Course {course_id: $id, title: $title})",
            id=c["course_id"], title=c["title"],
        )
    for rp in data["research_projects"]:
        tx.run(
            "MERGE (:ResearchProject {project_id: $id, title: $title})",
            id=rp["project_id"], title=rp["title"],
        )
        tx.run(
            "MERGE (:ResearchArea {name: $area})",
            area=rp["research_area"],
        )


def _load_relationships(tx, data):
    for e in data["enrollments"]:
        tx.run(
            """
            MATCH (s:Student {student_id: $sid}), (c:Course {course_id: $cid})
            MERGE (s)-[:ENROLLED_IN]->(c)
            """,
            sid=e["student_id"], cid=e["course_id"],
        )
    for c in data["courses"]:
        tx.run(
            """
            MATCH (c:Course {course_id: $cid}), (p:Professor {professor_id: $pid})
            MERGE (c)-[:TAUGHT_BY]->(p)
            """,
            cid=c["course_id"], pid=c["professor_id"],
        )
    for pp in data["professor_projects"]:
        tx.run(
            """
            MATCH (p:Professor {professor_id: $pid}), (rp:ResearchProject {project_id: $rid})
            MERGE (p)-[:WORKS_ON]->(rp)
            """,
            pid=pp["professor_id"], rid=pp["project_id"],
        )
    for rp in data["research_projects"]:
        tx.run(
            """
            MATCH (rp:ResearchProject {project_id: $rid}), (ra:ResearchArea {name: $area})
            MERGE (rp)-[:HAS_AREA]->(ra)
            """,
            rid=rp["project_id"], area=rp["research_area"],
        )


# ---------------------------------------------------------------------------
# Cypher query templates -- each returns (answer, evidence_rows)
# ---------------------------------------------------------------------------

def students_connected_to_research_area(driver, area_fragment: str):
    """Students taking courses taught by professors who work on projects in a given area."""
    cypher = """
        MATCH (s:Student)-[:ENROLLED_IN]->(c:Course)-[:TAUGHT_BY]->(p:Professor)
              -[:WORKS_ON]->(rp:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
        WHERE toLower(ra.name) CONTAINS toLower($area)
        RETURN DISTINCT s.name AS student, c.title AS course, p.name AS professor,
               rp.title AS project, ra.name AS area
    """
    with driver.session() as session:
        rows = [r.data() for r in session.run(cypher, area=area_fragment)]
    if not rows:
        return f"No students found connected to '{area_fragment}' research.", rows
    names = ", ".join(sorted({r["student"] for r in rows}))
    answer = f"Students connected to {area_fragment} research: {names}."
    return answer, rows


def professors_connected_to_area(driver, area_fragment: str):
    cypher = """
        MATCH (p:Professor)-[:WORKS_ON]->(rp:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
        WHERE toLower(ra.name) CONTAINS toLower($area)
        RETURN DISTINCT p.name AS professor, rp.title AS project, ra.name AS area
    """
    with driver.session() as session:
        rows = [r.data() for r in session.run(cypher, area=area_fragment)]
    if not rows:
        return f"No professors found connected to '{area_fragment}' projects.", rows
    names = ", ".join(sorted({r["professor"] for r in rows}))
    answer = f"Professors connected to {area_fragment} projects: {names}."
    return answer, rows


def graph_path_for_student(driver, student_name_fragment: str):
    """Full relationship path for a given student -- used for the 'multiple
    relationship sources' hybrid example question."""
    cypher = """
        MATCH path = (s:Student)-[:ENROLLED_IN]->(c:Course)-[:TAUGHT_BY]->(p:Professor)
                     -[:WORKS_ON]->(rp:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
        WHERE toLower(s.name) CONTAINS toLower($name)
        RETURN s.name AS student, c.title AS course, p.name AS professor,
               rp.title AS project, ra.name AS area
    """
    with driver.session() as session:
        rows = [r.data() for r in session.run(cypher, name=student_name_fragment)]
    if not rows:
        return f"No connections found for a student matching '{student_name_fragment}'.", rows
    answer = (
        f"{rows[0]['student']} is connected to {len(rows)} project/area path(s) "
        f"through enrolled courses and their instructors."
    )
    return answer, rows
