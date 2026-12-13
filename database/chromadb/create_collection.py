"""Creates the ChromaDB collection from documents.jsonl and runs one example search.

ChromaDB has no query language for creating collections, so this short script
plays the role the .sql and .cypher files play for the other two stores. It
builds the same collection as app/scripts/build_vector_index.py (which reads
the text from PostgreSQL), without needing PostgreSQL.

    python database/chromadb/create_collection.py [persist_dir]

persist_dir defaults to ./chroma_data, the folder the application reads
(CHROMA_PERSIST_DIR in .env). The collection is dropped and rebuilt.

Collection  course_and_research_text, 72 documents (41 courses, 31 research projects)
id          course-<course_id> or project-<project_id>
document    title + ". " + description
embedding   384 numbers from sentence-transformers all-MiniLM-L6-v2
metadata    type ("course" or "research_project"), title, research_area (projects only)
distance    Chroma's default, squared L2; the application reports similarity = 1 - distance
"""
import json
import os
import sys

import chromadb
from sentence_transformers import SentenceTransformer

HERE = os.path.dirname(os.path.abspath(__file__))
COLLECTION = "course_and_research_text"
MODEL = "all-MiniLM-L6-v2"


def main(persist_dir="./chroma_data"):
    with open(os.path.join(HERE, "documents.jsonl"), encoding="utf-8") as f:
        docs = [json.loads(line) for line in f if line.strip()]

    model = SentenceTransformer(MODEL)
    client = chromadb.PersistentClient(path=persist_dir)
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    collection = client.create_collection(COLLECTION)
    collection.add(
        ids=[d["id"] for d in docs],
        documents=[d["text"] for d in docs],
        metadatas=[d["metadata"] for d in docs],
        embeddings=model.encode([d["text"] for d in docs]).tolist(),
    )
    print(f"Collection '{COLLECTION}' in {persist_dir}: {collection.count()} documents.")

    # Example: the topic template for "What research is related to computer vision?".
    # The classifier passes only the topic phrase, limited to research projects, top 3.
    topic = "computer vision"
    res = collection.query(query_embeddings=model.encode([topic]).tolist(), n_results=3,
                           where={"type": "research_project"})
    print(f"Top 3 research projects for '{topic}' (similarity = 1 - distance; cut-off -0.1043):")
    for title, dist in zip((m["title"] for m in res["metadatas"][0]), res["distances"][0]):
        print(f"  {1 - dist:+.4f}  {title}")


if __name__ == "__main__":
    main(*sys.argv[1:2])
