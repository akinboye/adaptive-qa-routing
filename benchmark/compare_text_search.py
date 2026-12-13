"""Does the vector store add anything over PostgreSQL's own full-text search?

Runs both searches on the topic questions (template, reworded, and a set
written to share no word with the expected document), each given the full question text
(no classifier, no document-type filter, no similarity cut-off), and compares
how often each puts the expected document first (Hit@1) or in its top three
(Hit@3), with Wilson intervals and an exact McNemar test on Hit@1.

Usage:
    python benchmark/compare_text_search.py

Writes results/<timestamp>-text-search/ with per_question.json and summary.json.
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import baselines  # noqa: E402
import metrics  # noqa: E402
from evaluate import Stores  # noqa: E402

STOP = {"and", "for", "of", "the", "in", "to", "a", "with", "on"}


def names_title(question, title):
    """True when every word of the expected document's title is in the question."""
    words = lambda s: {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP}  # noqa: E731
    return words(title) <= words(question)


SETS = {"template": "questions.json", "reworded": "paraphrased_questions.json",
        # Written to share no word stem with the expected document (checked below).
        "no_shared_words": "no_shared_words_questions.json"}


def shared_stems(conn, question, title):
    """Word stems (PostgreSQL English configuration) the question shares with
    the document's indexed text, i.e. its title and description."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT ARRAY(SELECT unnest(tsvector_to_array(to_tsvector('english', %s)))
                         INTERSECT
                         SELECT unnest(tsvector_to_array(to_tsvector('english', d.text))))
            FROM (SELECT title, title || '. ' || description AS text FROM course
                  UNION ALL SELECT title, title || '. ' || description FROM research_project) d
            WHERE d.title = %s""", (question, title))
        return cur.fetchone()[0]
SEARCHES = {
    "postgres_full_text": lambda stores, q: baselines.sql_text_search(stores.pg, q)[1],
    "embeddings": lambda stores, q: baselines.vector_only(stores.chroma, q)[1],
}


def main():
    stores = Stores()
    per_question, summary = [], {}
    try:
        for set_name, fname in SETS.items():
            with open(os.path.join(HERE, fname), encoding="utf-8") as f:
                questions = [q for q in json.load(f) if q["category"] == "vector"]
            if set_name == "no_shared_words":
                for q in questions:
                    shared = shared_stems(stores.pg, q["question"], q["expected_items"][0])
                    if shared:
                        raise SystemExit(f"Question {q['id']} shares {shared} with its document")
            hits = {}
            for name, search in SEARCHES.items():
                hit1, hit3, rr = [], [], []
                for q in questions:
                    ranking = [r["title"] for r in search(stores, q["question"])]
                    gold = q["expected_items"][0]
                    hit1.append(ranking[:1] == [gold])
                    hit3.append(gold in ranking[:3])
                    rr.append(metrics.reciprocal_rank(ranking, gold))
                    per_question.append({"set": set_name, "search": name, "id": q["id"], "question": q["question"],
                                         "expected": gold, "names_title": names_title(q["question"], gold),
                                         "ranking": ranking[:3], "hit_at_1": hit1[-1]})
                n = len(questions)
                hits[name] = hit1
                summary.setdefault(set_name, {})[name] = {
                    "n": n, "hit_at_1": sum(hit1), "hit_at_1_ci95": metrics.wilson_ci(sum(hit1), n),
                    "hit_at_3": sum(hit3), "mrr_at_3": sum(rr) / n,
                }
            b, c, p = metrics.mcnemar_exact(hits["embeddings"], hits["postgres_full_text"])
            summary[set_name]["mcnemar_hit_at_1"] = {"only_embeddings": b, "only_full_text": c, "p_value": p}
            # Split by whether the question names the expected document's title.
            named = [names_title(q["question"], q["expected_items"][0]) for q in questions]
            for label, flag in (("names_title", True), ("describes_only", False)):
                idx = [i for i, f in enumerate(named) if f == flag]
                summary[set_name][label] = {"n": len(idx), **{k: sum(hits[k][i] for i in idx) for k in SEARCHES}}
    finally:
        stores.close()

    out = os.path.join(HERE, "results", datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-text-search")
    os.makedirs(out)
    for fname, data in (("per_question.json", per_question), ("summary.json", summary)):
        with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)

    for set_name, s in summary.items():
        print(f"\n{set_name} topic questions (n = {s['embeddings']['n']})")
        for name in SEARCHES:
            r = s[name]
            lo, hi = r["hit_at_1_ci95"]
            print(f"  {name:20s} Hit@1 {r['hit_at_1']:3d}  [{lo:.0%}-{hi:.0%}]  Hit@3 {r['hit_at_3']:3d}  MRR@3 {r['mrr_at_3']:.3f}")
        m = s["mcnemar_hit_at_1"]
        print(f"  only embeddings right: {m['only_embeddings']}, only full text right: {m['only_full_text']}, "
              f"McNemar p = {m['p_value']:.4f}")
    print("\nResults written to", out)


if __name__ == "__main__":
    main()
