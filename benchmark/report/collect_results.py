"""Runs all 500 benchmark questions through the live system, the same path
a web request takes (app.router.query_router.answer_question, new database
connections per question), and saves a per-question record.

Each question is scored two ways:
  exact     the answer's set of items equals the gold set (the primary
            metric, as in evaluate.py)
  contains  the answer text contains the expected text (the original
            benchmark/run_benchmark.py check)

Usage:
    python benchmark/report/collect_results.py [out.json]
Writes benchmark/results/<timestamp>-live/results_data.json by default.
"""
import datetime as dt
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(BENCH))
sys.path.insert(0, BENCH)

import evaluate  # noqa: E402
from app.db import postgres  # noqa: E402
from app.router.query_router import answer_question  # noqa: E402

INTENT_LABELS = [
    ("count_students_in_program", "Student count per program", "sql"),
    ("professor_teaching_course", "Who teaches a course", "sql"),
    ("professors_by_research_area", "Professors by research area", "sql"),
    ("research_areas_for_professor", "Research areas of a professor", "sql"),
    ("professors_connected_to_area", "Professors connected to an area", "graph"),
    ("students_connected_to_research_area", "Students connected to an area", "graph"),
    ("semantic_search", "Similarity / topic search", "vector"),
    ("graph_path_for_student", "Multi-hop paths for a student", "hybrid"),
]


def dataset_counts():
    conn = postgres.get_connection()
    try:
        with conn.cursor() as cur:
            def one(sql):
                cur.execute(sql)
                return cur.fetchone()[0]
            return {
                "departments": one("SELECT count(*) FROM department"),
                "programs": one("SELECT count(*) FROM program"),
                "students": one("SELECT count(*) FROM student"),
                "professors": one("SELECT count(*) FROM professor"),
                "courses": one("SELECT count(*) FROM course"),
                "projects": one("SELECT count(*) FROM research_project"),
                "areas": one("SELECT count(DISTINCT research_area) FROM research_project"),
                "enrollments": one("SELECT count(*) FROM enrollment"),
                "prof_project_links": one("SELECT count(*) FROM professor_project"),
            }
    finally:
        conn.close()


def main():
    with open(os.path.join(BENCH, "questions.json"), encoding="utf-8") as f:
        questions = json.load(f)
    stores = evaluate.Stores()
    try:
        env = evaluate.environment(stores, questions)
    finally:
        stores.close()

    rows = []
    t_start = time.perf_counter()
    for q in questions:
        t0 = time.perf_counter()
        res = answer_question(q["question"])
        ms = (time.perf_counter() - t0) * 1000
        items, _ = evaluate.answer_items(res["intent"], res["evidence"])
        exact = set(items) == set(q["expected_items"])
        rows.append({
            "id": q["id"], "category": q["category"], "question": q["question"],
            "backend": res["backend"], "intent": res["intent"], "expected_intent": q["expected_intent"],
            "route_ok": res["intent"] == q["expected_intent"],
            "exact": exact, "contains": q["expected_answer_contains"].lower() in res["answer"].lower(),
            "result": "PASS" if exact else "FAIL",
            "answer": res["answer"], "items": items, "expected_items": q["expected_items"],
            "latency_ms": round(ms, 1),
        })
        if not exact:
            print(f"  FAIL {q['id']}: {q['question']}  ->  {items}", flush=True)
    elapsed = time.perf_counter() - t_start

    by_intent = []
    for intent, label, backend in INTENT_LABELS:
        r = [x for x in rows if x["expected_intent"] == intent]
        by_intent.append({"label": label, "backend": backend, "total": len(r),
                          "passed": sum(x["exact"] for x in r)})
    data = {
        "meta": {**env, "run_seconds": round(elapsed, 1), "path": "answer_question (web request path)"},
        "dataset": dataset_counts(),
        "rows": rows,
        "by_intent": by_intent,
        "routing_ok": sum(x["route_ok"] for x in rows),
        "contains_passed": sum(x["contains"] for x in rows),
    }
    if len(sys.argv) > 1:
        out = sys.argv[1]
    else:
        folder = os.path.join(BENCH, "results", dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-live")
        os.makedirs(folder)
        out = os.path.join(folder, "results_data.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    passed = sum(x["exact"] for x in rows)
    print(f"exact {passed}/{len(rows)}, contains {data['contains_passed']}/{len(rows)}, "
          f"routing {data['routing_ok']}/{len(rows)}, {elapsed:.0f}s -> {out}")


if __name__ == "__main__":
    main()
