"""Builds the vector index over course and research-project descriptions
pulled from PostgreSQL. Safe to re-run: it rebuilds the index each time.

Usage:
    python -m app.scripts.build_vector_index
"""
import os

from app.config import config
from app.db.postgres import fetch_all_for_sync, get_connection
from app.db.vector_store import build_index, get_client


def main():
    os.makedirs(config.CHROMA_PERSIST_DIR, exist_ok=True)

    pg_conn = get_connection()
    try:
        data = fetch_all_for_sync(pg_conn)
    finally:
        pg_conn.close()

    documents = []
    for c in data["courses"]:
        documents.append({
            "id": f"course-{c['course_id']}",
            "text": f"{c['title']}. {c['description']}",
            "metadata": {"type": "course", "title": c["title"]},
        })
    for rp in data["research_projects"]:
        documents.append({
            "id": f"project-{rp['project_id']}",
            "text": f"{rp['title']}. {rp['description']}",
            "metadata": {"type": "research_project", "title": rp["title"], "research_area": rp["research_area"]},
        })

    client = get_client()
    build_index(client, documents)
    print(f"Vector index built over {len(documents)} documents "
          f"(backend: {config.EMBEDDING_BACKEND}).")


if __name__ == "__main__":
    main()
