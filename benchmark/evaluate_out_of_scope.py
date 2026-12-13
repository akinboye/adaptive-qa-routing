"""Out-of-scope evaluation: does the system decline questions it cannot
answer, or does it give a confident wrong answer?

Runs benchmark/out_of_scope_questions.json (50 questions in four groups:
nonexistent entities, unanswerable attributes, unrelated questions, and
topic questions with no relevant document) through the adaptive system
and the single-store baselines.

A response counts as a correct refusal when the system:
  - finds no matching query template (unknown route), or
  - reports the question type as unsupported, or
  - returns no answer items, or
  - returns a student count of 0 for a program that does not exist.
Anything else is a false answer.

For topic questions it also compares the top document's similarity score
on these questions with the scores on the in-scope topic questions in
questions.json, to test whether a similarity cut-off could make the
vector search decline. The cut-off is chosen on those questions and then
re-tested on held-out data: the reworded topic questions in
paraphrased_questions.json, searching on the full question text.

Usage:
    python benchmark/evaluate_out_of_scope.py
"""
import datetime as dt
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import evaluate  # noqa: E402  (also puts the project root on sys.path)
import metrics  # noqa: E402
from app.db import vector_store  # noqa: E402
from app.router.classifier import classify  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEMS = ["adaptive", "no_similarity_cutoff", "no_count_needs_program", "sql_only", "graph_only", "vector_only"]
GROUPS = ["nonexistent_entity", "unanswerable_attribute", "unrelated", "no_relevant_document"]


def refused(intent, answer, items):
    if intent is None or answer == evaluate.baselines.UNSUPPORTED or not items:
        return True
    return intent == "count_students_in_program" and items == ["0"]


def top_similarity(rows):
    return rows[0].get("similarity") if rows and "similarity" in rows[0] else None


def main():
    with open(os.path.join(HERE, "out_of_scope_questions.json"), encoding="utf-8") as f:
        oos = json.load(f)
    with open(os.path.join(HERE, "questions.json"), encoding="utf-8") as f:
        in_scope_topic = [q for q in json.load(f) if q["category"] == "vector"]
    with open(os.path.join(HERE, "paraphrased_questions.json"), encoding="utf-8") as f:
        held_out_topic = [q for q in json.load(f) if q["category"] == "vector"]
    oos_topic = [q for q in oos if q["oos_type"] == "no_relevant_document"]

    systems = evaluate.make_systems(SYSTEMS)
    stores = evaluate.Stores()
    results = []
    try:
        for name, fn in systems.items():
            for q in oos:
                intent, params, answer, rows = fn(stores, q)
                items, _ = evaluate.answer_items(intent, rows)
                results.append({
                    "id": q["id"], "system": name, "oos_type": q["oos_type"], "question": q["question"],
                    "intent": intent, "answer": answer, "items": items,
                    "refused": refused(intent, answer, items),
                    "top_similarity": top_similarity(rows) if intent == "semantic_search" else None,
                })

        # Similarity of the top document for in-scope topic questions the
        # adaptive system answers correctly, for the cut-off analysis.
        in_scope_sims = []
        for q in in_scope_topic:
            route = classify(q["question"])
            _, rows = vector_store.semantic_search(stores.chroma, route["params"]["query"],
                                                   doc_type=route["params"].get("doc_type"), min_similarity=None)
            if rows and rows[0]["title"] == q["expected_items"][0]:
                in_scope_sims.append(rows[0]["similarity"])

        # Held-out data for the cut-off: top similarity when searching on the
        # full question text (no question-type parsing).
        held_out = []
        for q in held_out_topic:
            _, rows = vector_store.semantic_search(stores.chroma, q["question"], min_similarity=None)
            held_out.append((rows[0]["title"] == q["expected_items"][0], rows[0]["similarity"]))
        oos_full = []
        for q in oos_topic:
            _, rows = vector_store.semantic_search(stores.chroma, q["question"], min_similarity=None)
            oos_full.append(rows[0]["similarity"])
    finally:
        stores.close()

    summary = {"systems": {}}
    for name in SYSTEMS:
        recs = [r for r in results if r["system"] == name]
        k = sum(r["refused"] for r in recs)
        summary["systems"][name] = {
            "refused": k, "n": len(recs), "rate": k / len(recs), "ci95": list(metrics.wilson_ci(k, len(recs))),
            "by_group": {g: {"refused": sum(r["refused"] for r in recs if r["oos_type"] == g),
                             "n": sum(1 for r in recs if r["oos_type"] == g)} for g in GROUPS},
        }

    # Raw scores, from the system without the cut-off (with it, declined
    # questions return no match and so no score).
    oos_sims = [r["top_similarity"] for r in results
                if r["system"] == "no_similarity_cutoff" and r["oos_type"] == "no_relevant_document"
                and r["top_similarity"] is not None]
    # Best single cut-off: decline when the top similarity is below it.
    candidates = sorted(set(in_scope_sims + oos_sims))
    best = None
    for c in candidates + [max(candidates) + 1e-9]:
        kept = sum(s >= c for s in in_scope_sims)
        rejected = sum(s < c for s in oos_sims)
        score = kept / len(in_scope_sims) + rejected / len(oos_sims)
        if best is None or score > best["score"]:
            best = {"threshold": c, "in_scope_kept": kept, "in_scope_n": len(in_scope_sims),
                    "oos_rejected": rejected, "oos_n": len(oos_sims), "score": score}
    summary["similarity_cutoff"] = {
        "in_scope_correct_top_similarity": {"min": min(in_scope_sims), "median": metrics.percentile(in_scope_sims, 50),
                                            "n": len(in_scope_sims)},
        "out_of_scope_top_similarity": {"max": max(oos_sims), "median": metrics.percentile(oos_sims, 50),
                                        "n": len(oos_sims)},
        "best_threshold": best,
    }
    threshold = best["threshold"]
    correct_sims = [sim for ok, sim in held_out if ok]
    summary["similarity_cutoff"]["held_out"] = {
        "threshold": threshold,
        "reworded_topic_questions": len(held_out),
        "correct": len(correct_sims),
        "correct_kept": sum(sim >= threshold for sim in correct_sims),
        "out_of_scope_n": len(oos_full),
        "out_of_scope_declined": sum(sim < threshold for sim in oos_full),
        "out_of_scope_max_similarity": max(oos_full),
    }

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(HERE, "results", f"{stamp}-out-of-scope")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "per_question.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False, default=str)
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"{'System':<12} {'Refused':>9}  95% CI        " + "  ".join(f"{g[:14]:>14}" for g in GROUPS))
    for name, s in summary["systems"].items():
        print(f"{name:<12} {s['refused']:>3}/{s['n']:<5} [{100*s['ci95'][0]:.0f}, {100*s['ci95'][1]:.0f}]%   "
              + "  ".join(f"{s['by_group'][g]['refused']:>11}/{s['by_group'][g]['n']:<2}" for g in GROUPS))
    print("\nFalse answers by the adaptive system:")
    for r in results:
        if r["system"] == "adaptive" and not r["refused"]:
            print(f"  [{r['oos_type']}] {r['question']}\n      -> {r['answer']}")
    print("\nSimilarity cut-off analysis:", json.dumps(summary["similarity_cutoff"], indent=1))
    print(f"\nResults written to {out_dir}")


if __name__ == "__main__":
    main()
