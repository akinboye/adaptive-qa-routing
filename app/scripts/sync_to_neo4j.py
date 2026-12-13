"""Synchronizes the current PostgreSQL data into the Neo4j knowledge
graph. Safe to re-run: it clears and rebuilds the graph each time.

Usage:
    python -m app.scripts.sync_to_neo4j
"""
from app.db.neo4j_graph import get_driver, sync_from_postgres
from app.db.postgres import fetch_all_for_sync, get_connection


def main():
    pg_conn = get_connection()
    try:
        data = fetch_all_for_sync(pg_conn)
    finally:
        pg_conn.close()

    driver = get_driver()
    try:
        sync_from_postgres(driver, data)
        print(
            f"Synced {len(data['students'])} students, {len(data['professors'])} professors, "
            f"{len(data['courses'])} courses, and {len(data['research_projects'])} research "
            f"projects into Neo4j."
        )
    finally:
        driver.close()


if __name__ == "__main__":
    main()
