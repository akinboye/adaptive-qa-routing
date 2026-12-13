"""Vector/semantic retrieval over course and research-project descriptions.

Two embedding backends are supported, selected via Config.EMBEDDING_BACKEND:

- "sentence-transformers" (default): uses the `all-MiniLM-L6-v2` model for
  true semantic embeddings. Requires a one-time model download.
- "tfidf": a scikit-learn TF-IDF vectorizer. No downloads, no GPU, fully
  offline -- a reasonable stand-in when the sentence-transformer model
  isn't reachable, at the cost of missing synonyms/paraphrases.

Embeddings are stored in a persistent Chroma collection so the index only
needs to be rebuilt when the underlying text changes.

Note: chromadb is imported lazily (inside get_client) so this module can
be imported without the `chromadb` package installed.
"""
import functools

from app.config import config

_COLLECTION_NAME = "course_and_research_text"


class _SentenceTransformerEmbedder:
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)

    def embed(self, texts):
        return self.model.encode(list(texts)).tolist()


class _TfidfEmbedder:
    """A fitted TF-IDF vectorizer used as a drop-in embedding function.

    Chroma expects embeddings of a fixed dimensionality, so the vectorizer
    must be fit once on the full corpus before it is used to embed queries.
    """
    def __init__(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vectorizer = TfidfVectorizer()
        self._fitted = False

    def fit(self, corpus):
        self.vectorizer.fit(corpus)
        self._fitted = True

    def embed(self, texts):
        if not self._fitted:
            raise RuntimeError("TF-IDF embedder must be fit on a corpus before embedding.")
        return self.vectorizer.transform(list(texts)).toarray().tolist()


def _get_embedder(corpus_for_fit=None):
    if config.EMBEDDING_BACKEND == "tfidf":
        embedder = _TfidfEmbedder()
        if corpus_for_fit is not None:
            embedder.fit(corpus_for_fit)
        return embedder
    return _SentenceTransformerEmbedder(config.EMBEDDING_MODEL_NAME)


def get_client():
    import chromadb
    return chromadb.PersistentClient(path=config.CHROMA_PERSIST_DIR)


def build_index(client, documents: list[dict]):
    """Rebuilds the vector index.

    `documents` is a list of {"id": str, "text": str, "metadata": dict}.
    """
    try:
        client.delete_collection(_COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(_COLLECTION_NAME)

    texts = [d["text"] for d in documents]
    embedder = _get_embedder(corpus_for_fit=texts)
    vectors = embedder.embed(texts)

    collection.add(
        ids=[d["id"] for d in documents],
        embeddings=vectors,
        documents=texts,
        metadatas=[d["metadata"] for d in documents],
    )

    if config.EMBEDDING_BACKEND == "tfidf":
        # Persist the fitted vectorizer's vocabulary alongside the index so
        # query-time embedding uses the same fitted vectorizer.
        import pickle
        with open(f"{config.CHROMA_PERSIST_DIR}/tfidf_vectorizer.pkl", "wb") as f:
            pickle.dump(embedder.vectorizer, f)

    return collection


@functools.lru_cache(maxsize=1)
def _load_query_embedder():
    # Cached: loading the sentence-transformer model takes seconds, so it is
    # loaded once per process instead of on every query.
    if config.EMBEDDING_BACKEND == "tfidf":
        import pickle
        embedder = _TfidfEmbedder()
        with open(f"{config.CHROMA_PERSIST_DIR}/tfidf_vectorizer.pkl", "rb") as f:
            embedder.vectorizer = pickle.load(f)
        embedder._fitted = True
        return embedder
    return _get_embedder()


_USE_CONFIG = object()


def apply_cutoff(rows, min_similarity):
    """Keeps only matches scoring at least `min_similarity` (None keeps all).

    Returns (kept_rows, best_rejected_row): the second is the best match
    that was dropped, or None, so the answer can say what was closest."""
    if min_similarity is None:
        return rows, None
    kept = [r for r in rows if r.get("similarity") is not None and r["similarity"] >= min_similarity]
    best_rejected = rows[0] if rows and not kept else None
    return kept, best_rejected


def semantic_search(client, query: str, top_k: int = 3, doc_type: str | None = None,
                    min_similarity=_USE_CONFIG):
    """Returns (answer, evidence_rows) for a similarity/descriptive question.

    `doc_type` ("course" or "research_project") limits the search to that
    kind of document, so a question about research can't be answered with
    a course whose description happens to be closer. None searches both.

    `min_similarity` is the cut-off below which a match is not good enough
    to give as an answer; by default it is config.VECTOR_MIN_SIMILARITY,
    and None turns it off. If no match reaches it, the search declines.
    """
    if min_similarity is _USE_CONFIG:
        min_similarity = config.VECTOR_MIN_SIMILARITY
    collection = client.get_collection(_COLLECTION_NAME)
    embedder = _load_query_embedder()
    query_vector = embedder.embed([query])[0]

    where = {"type": doc_type} if doc_type else None
    results = collection.query(query_embeddings=[query_vector], n_results=top_k, where=where)

    rows = []
    ids = results.get("ids", [[]])[0]
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]
    for _id, doc, meta, dist in zip(ids, docs, metas, dists):
        rows.append({
            "id": _id,
            "text": doc,
            "similarity": round(1 - dist, 4) if dist is not None else None,
            **meta,
        })

    if not rows:
        return "No semantically related content was found.", rows

    rows, best_rejected = apply_cutoff(rows, min_similarity)
    if not rows:
        label = best_rejected.get("title") or best_rejected.get("id")
        return (f"No course or research project is closely related to this question (the closest, "
                f"'{label}', scored {best_rejected['similarity']}, below the cut-off of {min_similarity})."), []

    top = rows[0]
    label = top.get("title") or top.get("id")
    answer = f"The most semantically related item is '{label}'."
    return answer, rows
