"""Single-store baselines for the evaluation in evaluate.py.

The adaptive system sends each question type to the store that suits it.
These baselines answer every question type from ONE store, so the
evaluation can show whether routing across stores is worth it:

- SQL only:    PostgreSQL answers everything. Relationship questions become
               multi-table joins; topic/similarity questions use
               PostgreSQL full-text search instead of embeddings.
- Graph only:  Neo4j answers everything it holds data for. The graph built
               by sync_to_neo4j has no programs and no text descriptions,
               so student counts are unsupported and topic questions can
               only match words in titles.
- Vector only: every question, whatever it asks, goes to semantic search
               over course and project descriptions (a plain retrieval
               baseline, as in a simple RAG system).

All three use the same question-type detection (the classifier) as the
adaptive system, so the comparison isolates the choice of store, not the
parsing of the question. Each function returns (answer, rows) like the
app's own query templates, with rows using the same keys, so the
evaluation extracts answers from them the same way.
"""
import re

from app.db import postgres, vector_store

UNSUPPORTED = "Unsupported: this store holds no data for this question type."


def _rows(conn, sql, params):
    with postgres._dict_cursor(conn) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


# ---------------------------------------------------------------------------
# SQL only (PostgreSQL)
# ---------------------------------------------------------------------------

def sql_students_connected(conn, area_fragment):
    rows = _rows(conn, """
        SELECT DISTINCT s.name AS student
        FROM student s
        JOIN enrollment e ON e.student_id = s.student_id
        JOIN course c ON c.course_id = e.course_id
        JOIN professor_project pp ON pp.professor_id = c.professor_id
        JOIN research_project rp ON rp.project_id = pp.project_id
        WHERE rp.research_area ILIKE %s
    """, (f"%{area_fragment}%",))
    names = ", ".join(sorted(r["student"] for r in rows))
    return (f"Students connected to {area_fragment} research: {names}." if rows
            else f"No students found connected to '{area_fragment}' research."), rows


def sql_paths_for_student(conn, student_name_fragment):
    rows = _rows(conn, """
        SELECT s.name AS student, c.title AS course, p.name AS professor,
               rp.title AS project, rp.research_area AS area
        FROM student s
        JOIN enrollment e ON e.student_id = s.student_id
        JOIN course c ON c.course_id = e.course_id
        JOIN professor p ON p.professor_id = c.professor_id
        JOIN professor_project pp ON pp.professor_id = p.professor_id
        JOIN research_project rp ON rp.project_id = pp.project_id
        WHERE s.name ILIKE %s
    """, (f"%{student_name_fragment}%",))
    if not rows:
        return f"No connections found for a student matching '{student_name_fragment}'.", rows
    return f"{rows[0]['student']} is connected to {len(rows)} project/area path(s).", rows


def sql_text_search(conn, query, doc_type=None, top_k=3):
    """Full-text search ranked with ts_rank; any query word may match."""
    words = re.findall(r"[A-Za-z0-9]+", query)
    if not words:
        return "No matching text found.", []
    tsquery = " | ".join(words)
    parts = []
    if doc_type in (None, "course"):
        parts.append("SELECT title, 'course' AS type, title || '. ' || description AS text FROM course")
    if doc_type in (None, "research_project"):
        parts.append("SELECT title, 'research_project' AS type, title || '. ' || description AS text "
                     "FROM research_project")
    rows = _rows(conn, f"""
        SELECT title, type, ts_rank(to_tsvector('english', text), to_tsquery('english', %s)) AS rank
        FROM ({' UNION ALL '.join(parts)}) docs
        WHERE to_tsvector('english', text) @@ to_tsquery('english', %s)
        ORDER BY rank DESC, title
        LIMIT %s
    """, (tsquery, tsquery, top_k))
    if not rows:
        return "No matching text found.", rows
    return f"The most related item is '{rows[0]['title']}'.", rows


def sql_only(conn, intent, params):
    if intent == "count_students_in_program":
        return postgres.count_students_in_program(conn, params["program_name_fragment"])
    if intent == "professor_teaching_course":
        return postgres.professor_teaching_course(conn, params["course_title_fragment"])
    if intent in ("professors_by_research_area", "professors_connected_to_area"):
        return postgres.professors_by_research_area(conn, params["area_fragment"])
    if intent == "research_areas_for_professor":
        return postgres.research_areas_for_professor(conn, params["professor_name_fragment"])
    if intent == "students_connected_to_research_area":
        return sql_students_connected(conn, params["area_fragment"])
    if intent == "graph_path_for_student":
        return sql_paths_for_student(conn, params["student_name_fragment"])
    if intent == "semantic_search":
        return sql_text_search(conn, params["query"], params.get("doc_type"))
    return UNSUPPORTED, []


# ---------------------------------------------------------------------------
# Graph only (Neo4j)
# ---------------------------------------------------------------------------

def _cypher(driver, cypher, **params):
    with driver.session() as session:
        return [r.data() for r in session.run(cypher, **params)]


def graph_teacher(driver, course_title_fragment):
    rows = _cypher(driver, """
        MATCH (c:Course)-[:TAUGHT_BY]->(p:Professor)
        WHERE toLower(c.title) CONTAINS toLower($f)
        RETURN c.title AS course_title, p.name AS professor_name
    """, f=course_title_fragment)
    if not rows:
        return f"No course matching '{course_title_fragment}' was found.", rows
    names = ", ".join(sorted({r["professor_name"] for r in rows}))
    return f"{names} teaches a course matching '{course_title_fragment}'.", rows


def graph_areas_of_professor(driver, professor_name_fragment):
    rows = _cypher(driver, """
        MATCH (p:Professor)-[:WORKS_ON]->(:ResearchProject)-[:HAS_AREA]->(ra:ResearchArea)
        WHERE toLower(p.name) CONTAINS toLower($f)
        RETURN DISTINCT p.name AS professor_name, ra.name AS research_area
    """, f=professor_name_fragment)
    if not rows:
        return f"No research areas found for a professor matching '{professor_name_fragment}'.", rows
    areas = ", ".join(sorted({r["research_area"] for r in rows}))
    return f"Research area(s) for {professor_name_fragment}: {areas}.", rows


def graph_title_search(driver, query, doc_type=None, top_k=3):
    """The graph stores titles but no descriptions, so the best it can do for
    a topic question is rank titles by how many query words they share."""
    labels = {"course": ["Course"], "research_project": ["ResearchProject"]}.get(doc_type,
                                                                                 ["Course", "ResearchProject"])
    titles = [r["title"] for label in labels
              for r in _cypher(driver, f"MATCH (n:{label}) RETURN n.title AS title")]
    words = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
    scored = sorted(((len(words & set(re.findall(r"[a-z0-9]+", t.lower()))), t) for t in titles),
                    key=lambda x: (-x[0], x[1]))
    rows = [{"title": t, "overlap": n} for n, t in scored if n > 0][:top_k]
    if not rows:
        return "No matching titles found.", rows
    return f"The most related item is '{rows[0]['title']}'.", rows


def graph_only(driver, intent, params):
    from app.db import neo4j_graph
    if intent == "professor_teaching_course":
        return graph_teacher(driver, params["course_title_fragment"])
    if intent in ("professors_by_research_area", "professors_connected_to_area"):
        return neo4j_graph.professors_connected_to_area(driver, params["area_fragment"])
    if intent == "research_areas_for_professor":
        return graph_areas_of_professor(driver, params["professor_name_fragment"])
    if intent == "students_connected_to_research_area":
        return neo4j_graph.students_connected_to_research_area(driver, params["area_fragment"])
    if intent == "graph_path_for_student":
        return neo4j_graph.graph_path_for_student(driver, params["student_name_fragment"])
    if intent == "semantic_search":
        return graph_title_search(driver, params["query"], params.get("doc_type"))
    # count_students_in_program: the graph has no Program nodes.
    return UNSUPPORTED, []


# ---------------------------------------------------------------------------
# Vector only
# ---------------------------------------------------------------------------

def vector_only(client, question):
    """Semantic search over the whole question, with no question-type
    detection, no document-type filter and no similarity cut-off."""
    return vector_store.semantic_search(client, question, min_similarity=None)
