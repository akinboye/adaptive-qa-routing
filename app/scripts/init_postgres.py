"""Creates the PostgreSQL schema and loads the synthetic university dataset
defined in app/scripts/seed_data.py. Safe to re-run: it drops and recreates
every table first.

Usage:
    python -m app.scripts.init_postgres
"""
from app.db.postgres import get_connection, init_schema
from app.scripts import seed_data


def _insert(cur, sql, params):
    cur.execute(sql, params)
    return cur.fetchone()[0]


def seed(conn):
    with conn.cursor() as cur:
        dept_ids = {
            name: _insert(cur, "INSERT INTO department (name) VALUES (%s) RETURNING department_id", (name,))
            for name in seed_data.DEPARTMENTS
        }

        program_ids = {
            name: _insert(
                cur,
                "INSERT INTO program (name, department_id) VALUES (%s, %s) RETURNING program_id",
                (name, dept_ids[dept]),
            )
            for name, dept in seed_data.PROGRAMS
        }

        professor_ids = {
            name: _insert(
                cur,
                "INSERT INTO professor (name, department_id) VALUES (%s, %s) RETURNING professor_id",
                (name, dept_ids[dept]),
            )
            for name, dept in seed_data.PROFESSORS
        }

        course_ids = {
            title: _insert(
                cur,
                """INSERT INTO course (title, description, department_id, professor_id)
                   VALUES (%s, %s, %s, %s) RETURNING course_id""",
                (title, description, dept_ids[dept], professor_ids[professor]),
            )
            for title, description, dept, professor in seed_data.COURSES
        }

        for name, program, courses in seed_data.STUDENTS:
            student_id = _insert(
                cur,
                "INSERT INTO student (name, program_id) VALUES (%s, %s) RETURNING student_id",
                (name, program_ids[program]),
            )
            for title in courses:
                cur.execute(
                    "INSERT INTO enrollment (student_id, course_id) VALUES (%s, %s)",
                    (student_id, course_ids[title]),
                )

        for title, description, area, professors in seed_data.RESEARCH_PROJECTS:
            project_id = _insert(
                cur,
                """INSERT INTO research_project (title, description, research_area)
                   VALUES (%s, %s, %s) RETURNING project_id""",
                (title, description, area),
            )
            for professor in professors:
                cur.execute(
                    "INSERT INTO professor_project (professor_id, project_id) VALUES (%s, %s)",
                    (professor_ids[professor], project_id),
                )

    conn.commit()


def main():
    conn = get_connection()
    try:
        init_schema(conn)
        seed(conn)
        print(
            f"PostgreSQL schema created and sample data loaded: "
            f"{len(seed_data.STUDENTS)} students, {len(seed_data.PROFESSORS)} professors, "
            f"{len(seed_data.COURSES)} courses, {len(seed_data.RESEARCH_PROJECTS)} research projects."
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
