"""Centralized, environment-based configuration.

All connection settings are read from environment variables (loaded from
a .env file via python-dotenv if present), so nothing sensitive is
hard-coded here.
"""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Flask
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    # PostgreSQL
    POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
    POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
    POSTGRES_DB = os.getenv("POSTGRES_DB", "adaptive_qa")
    POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")

    # Neo4j
    # 127.0.0.1 rather than localhost: on Windows "localhost" tries IPv6 (::1)
    # first, and Neo4j listens on IPv4 only, which adds ~2 s to every connection.
    NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "neo4j_password")

    # Vector store
    EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "sentence-transformers")
    CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_data")
    EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "all-MiniLM-L6-v2")

    # Topic search declines to answer when its best match scores below this
    # similarity (1 - L2 distance). -0.1043 is the cut-off chosen in the
    # evaluation for all-MiniLM-L6-v2 (benchmark/evaluate_out_of_scope.py);
    # scores from other models or TF-IDF are on a different scale, so for
    # them it is off unless set. Set VECTOR_MIN_SIMILARITY=none to turn it off.
    _min_sim = os.getenv("VECTOR_MIN_SIMILARITY")
    if _min_sim is None:
        VECTOR_MIN_SIMILARITY = (
            -0.1043 if EMBEDDING_BACKEND == "sentence-transformers" and EMBEDDING_MODEL_NAME == "all-MiniLM-L6-v2"
            else None
        )
    else:
        VECTOR_MIN_SIMILARITY = None if _min_sim.strip().lower() in ("", "none", "off") else float(_min_sim)
    del _min_sim


config = Config()
