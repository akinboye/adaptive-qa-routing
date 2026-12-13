"""PostgreSQL connection management and parameterized SQL query templates.

PostgreSQL is the single authoritative source of truth for this project.
The knowledge graph (Neo4j) and vector index (Chroma) are both derived
from the data here.

Note: psycopg2 is imported lazily (inside functions) rather than at module
load time, so this module -- and anything that merely imports it, such as
the classifier during unit testing -- can be imported without psycopg2
installed. The import only actually runs when a DB call is made.
"""
from app.config import config

SCHEMA_SQL = """
DROP TABLE IF EXISTS professor_project CASCADE;
DROP TABLE IF EXISTS enrollment CASCADE;
DROP TABLE IF EXISTS research_project CASCADE;
DROP TABLE IF EXISTS course CASCADE;
DROP TABLE IF EXISTS student CASCADE;
DROP TABLE IF EXISTS professor CASCADE;
DROP TABLE IF EXISTS program CASCADE;
DROP TABLE IF EXISTS department CASCADE;

CREATE TABLE department (
    department_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE program (
    program_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES department(department_id)
);

CREATE TABLE professor (
    professor_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    department_id INTEGER NOT NULL REFERENCES department(department_id)
);

CREATE TABLE student (
    student_id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    program_id INTEGER NOT NULL REFERENCES program(program_id)
);

CREATE TABLE course (
    course_id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    department_id INTEGER NOT NULL REFERENCES department(department_id),
    professor_id INTEGER NOT NULL REFERENCES professor(professor_id)
);

CREATE TABLE enrollment (
    student_id INTEGER NOT NULL REFERENCES student(student_id),
    course_id INTEGER NOT NULL REFERENCES course(course_id),
    PRIMARY KEY (student_id, course_id)
);

CREATE TABLE research_project (
    project_id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    research_area TEXT NOT NULL
);

CREATE TABLE professor_project (
    professor_id INTEGER NOT NULL REFERENCES professor(professor_id),
    project_id INTEGER NOT NULL REFERENCES research_project(project_id),
    PRIMARY KEY (professor_id, project_id)
);
"""


def get_connection():
    """Returns a new psycopg2 connection using settings from Config."""
    import psycopg2
    return psycopg2.connect(
        host=config.POSTGRES_HOST,
        port=config.POSTGRES_PORT,
        dbname=config.POSTGRES_DB,
        user=config.POSTGRES_USER,
        password=config.POSTGRES_PASSWORD,
    )


def init_schema(conn):
    with conn.cursor() as cur:
        cur.execute(SCHEMA_SQL)
    conn.commit()


def _dict_cursor(conn):
    import psycopg2.extras
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


# ---------------------------------------------------------------------------
# SQL query templates -- each returns (answer, evidence_rows)
# ---------------------------------------------------------------------------

def count_students_in_program(conn, program_name_fragment: str):
    sql = """
        SELECT s.student_id, s.name, p.name AS program_name
        FROM student s
        JOIN program p ON s.program_id = p.program_id
        WHERE p.name ILIKE %s
    """
    with _dict_cursor(conn) as cur:
        cur.execute(sql, (f"%{program_name_fragment}%",))
        rows = cur.fetchall()
    answer = f"{len(rows)} student(s) are enrolled in a program matching '{program_name_fragment}'."
    return answer, rows


def professor_teaching_course(conn, course_title_fragment: str):
    sql = """
        SELECT c.title AS course_title, p.name AS professor_name
        FROM course c
        JOIN professor p ON c.professor_id = p.professor_id
        WHERE c.title ILIKE %s
    """
    with _dict_cursor(conn) as cur:
        cur.execute(sql, (f"%{course_title_fragment}%",))
        rows = cur.fetchall()
    if not rows:
        return f"No course matching '{course_title_fragment}' was found.", rows
    names = ", ".join(sorted({r["professor_name"] for r in rows}))
    answer = f"{names} teaches a course matching '{course_title_fragment}'."
    return answer, rows


def professors_by_research_area(conn, area_fragment: str):
    sql = """
        SELECT DISTINCT p.name AS professor_name, rp.title AS project_title, rp.research_area
        FROM professor p
        JOIN professor_project pp ON p.professor_id = pp.professor_id
        JOIN research_project rp ON pp.project_id = rp.project_id
        WHERE rp.research_area ILIKE %s
    """
    with _dict_cursor(conn) as cur:
        cur.execute(sql, (f"%{area_fragment}%",))
        rows = cur.fetchall()
    if not rows:
        return f"No professors found researching '{area_fragment}'.", rows
    names = ", ".join(sorted({r["professor_name"] for r in rows}))
    answer = f"{names} is/are researching {area_fragment}."
    return answer, rows


def research_areas_for_professor(conn, professor_name_fragment: str):
    sql = """
        SELECT p.name AS professor_name, rp.title AS project_title, rp.research_area
        FROM professor p
        JOIN professor_project pp ON p.professor_id = pp.professor_id
        JOIN research_project rp ON pp.project_id = rp.project_id
        WHERE p.name ILIKE %s
    """
    with _dict_cursor(conn) as cur:
        cur.execute(sql, (f"%{professor_name_fragment}%",))
        rows = cur.fetchall()
    if not rows:
        return f"No research areas found for a professor matching '{professor_name_fragment}'.", rows
    areas = ", ".join(sorted({r["research_area"] for r in rows}))
    answer = f"Research area(s) for {professor_name_fragment}: {areas}."
    return answer, rows


def fetch_all_for_sync(conn):
    """Pulls every table needed to build the knowledge graph and vector index."""
    with _dict_cursor(conn) as cur:
        cur.execute("SELECT * FROM department")
        departments = cur.fetchall()
        cur.execute("SELECT * FROM program")
        programs = cur.fetchall()
        cur.execute("SELECT * FROM professor")
        professors = cur.fetchall()
        cur.execute("SELECT * FROM student")
        students = cur.fetchall()
        cur.execute("SELECT * FROM course")
        courses = cur.fetchall()
        cur.execute("SELECT * FROM enrollment")
        enrollments = cur.fetchall()
        cur.execute("SELECT * FROM research_project")
        research_projects = cur.fetchall()
        cur.execute("SELECT * FROM professor_project")
        professor_projects = cur.fetchall()
    return {
        "departments": departments,
        "programs": programs,
        "professors": professors,
        "students": students,
        "courses": courses,
        "enrollments": enrollments,
        "research_projects": research_projects,
        "professor_projects": professor_projects,
    }
