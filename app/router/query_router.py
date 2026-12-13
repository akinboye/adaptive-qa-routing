"""Orchestrates the end-to-end flow: classify a question, dispatch it to
the right backend(s), and return a structured answer with evidence.

Connections are opened per-request and closed immediately after, which is
appropriate for a small proof-of-concept; a production version would use
connection pooling instead.
"""
from app.db import neo4j_graph, postgres, vector_store
from app.router.classifier import classify

_SQL_INTENTS = {
    "count_students_in_program": lambda conn, params: postgres.count_students_in_program(
        conn, params["program_name_fragment"]
    ),
    "professor_teaching_course": lambda conn, params: postgres.professor_teaching_course(
        conn, params["course_title_fragment"]
    ),
    "professors_by_research_area": lambda conn, params: postgres.professors_by_research_area(
        conn, params["area_fragment"]
    ),
    "research_areas_for_professor": lambda conn, params: postgres.research_areas_for_professor(
        conn, params["professor_name_fragment"]
    ),
}

_GRAPH_INTENTS = {
    "students_connected_to_research_area": lambda driver, params: neo4j_graph.students_connected_to_research_area(
        driver, params["area_fragment"]
    ),
    "professors_connected_to_area": lambda driver, params: neo4j_graph.professors_connected_to_area(
        driver, params["area_fragment"]
    ),
    "graph_path_for_student": lambda driver, params: neo4j_graph.graph_path_for_student(
        driver, params["student_name_fragment"]
    ),
}


def answer_question(question: str) -> dict:
    intent = classify(question)
    backend = intent["backend"]

    if backend == "sql":
        conn = postgres.get_connection()
        try:
            fn = _SQL_INTENTS[intent["intent"]]
            answer, evidence = fn(conn, intent["params"])
        finally:
            conn.close()

    elif backend == "graph":
        driver = neo4j_graph.get_driver()
        try:
            fn = _GRAPH_INTENTS[intent["intent"]]
            answer, evidence = fn(driver, intent["params"])
        finally:
            driver.close()

    elif backend == "hybrid":
        driver = neo4j_graph.get_driver()
        try:
            fn = _GRAPH_INTENTS[intent["intent"]]
            answer, evidence = fn(driver, intent["params"])
        finally:
            driver.close()

    elif backend == "vector":
        client = vector_store.get_client()
        answer, evidence = vector_store.semantic_search(
            client, intent["params"]["query"], doc_type=intent["params"].get("doc_type")
        )

    else:
        answer = (
            "This question doesn't confidently match a known pattern (aggregation, "
            "lookup, relationship, or similarity). Try rephrasing, e.g. 'How many "
            "students are enrolled in the X program?' or 'What research is related "
            "to Y?'."
        )
        evidence = []

    return {
        "question": question,
        "backend": backend,
        "intent": intent["intent"],
        "answer": answer,
        "evidence": evidence,
    }
