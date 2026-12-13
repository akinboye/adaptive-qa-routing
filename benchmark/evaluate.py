"""Full evaluation: the adaptive system against baselines and ablations,
with set-based scoring, confidence intervals and significance tests.

Systems compared (each answers all questions in questions.json):

  adaptive        the system as built: classifier routes each question to
                  PostgreSQL, Neo4j or the vector store
  oracle          perfect routing: the correct query template with the
                  correct parameters, taken from the gold data. Its score is
                  the best the stores can do; the gap to `adaptive` is the
                  error the classifier causes
  sql_only        PostgreSQL answers every question type (baselines.py)
  graph_only      Neo4j answers every question type it can (baselines.py)
  vector_only     semantic search over the whole question, for every question
  no_<rule>       the adaptive system with one classifier rule switched off
                  (one system per rule in classifier.FEATURES)
  no_similarity_cutoff
                  the adaptive system without the topic-search similarity
                  cut-off (config.VECTOR_MIN_SIMILARITY)

Scores per question:
  exact      the answer's set of items equals the gold set (primary metric;
             for topic questions, the top-ranked document is the gold one)
  f1         set precision/recall/F1 of the answer items against the gold set
  substring  the legacy check used by run_benchmark.py
  route_ok   the question was sent to the correct query template
  rr         reciprocal rank of the gold document in the top 3 (topic
             questions only)
  latency_ms time to run the query with already-open connections

It also times the real end-to-end path (answer_question, which opens its
own connections per request) for the adaptive system.

Results are written to benchmark/results/<timestamp>/:
  per_question.json   every system's result for every question
  summary.json        all aggregate numbers
  summary.md          the same numbers as Markdown tables

Usage:
    python benchmark/evaluate.py [--questions FILE] [--label NAME] [--skip-e2e]
                                 [--systems adaptive,oracle,...]
"""
import argparse
import datetime as dt
import json
import os
import platform
import sys
import time
from collections import Counter, defaultdict
from importlib import metadata as importlib_metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.config import config  # noqa: E402
from app.db import neo4j_graph, postgres, vector_store  # noqa: E402
from app.router import query_router  # noqa: E402
from app.router.classifier import FEATURES, classify  # noqa: E402
import baselines  # noqa: E402
import metrics  # noqa: E402

CATEGORIES = ["sql", "graph", "vector", "hybrid"]
INTENT_BACKEND = {
    "count_students_in_program": "sql",
    "professor_teaching_course": "sql",
    "professors_by_research_area": "sql",
    "research_areas_for_professor": "sql",
    "professors_connected_to_area": "graph",
    "students_connected_to_research_area": "graph",
    "graph_path_for_student": "hybrid",
    "semantic_search": "vector",
}


# ---------------------------------------------------------------------------
# Running a query and reading its answer items
# ---------------------------------------------------------------------------

class Stores:
    """One connection to each store, shared across the whole run."""

    def __init__(self):
        self.pg = postgres.get_connection()
        self.pg.autocommit = True
        self.neo = neo4j_graph.get_driver()
        self.chroma = vector_store.get_client()

    def close(self):
        self.pg.close()
        self.neo.close()


def run_template(stores, intent, params, min_similarity=vector_store._USE_CONFIG):
    """Runs one of the app's own query templates, as the router would.
    `min_similarity` overrides the topic-search cut-off (None turns it off)."""
    if intent in query_router._SQL_INTENTS:
        return query_router._SQL_INTENTS[intent](stores.pg, params)
    if intent in query_router._GRAPH_INTENTS:
        return query_router._GRAPH_INTENTS[intent](stores.neo, params)
    if intent == "semantic_search":
        return vector_store.semantic_search(stores.chroma, params["query"], doc_type=params.get("doc_type"),
                                            min_similarity=min_similarity)
    return "No query template matched this question.", []


def _first(row, *keys):
    for k in keys:
        if k in row and row[k] is not None:
            return row[k]
    return None


def answer_items(intent, rows):
    """The answer as a set of items, read from the evidence rows (not from
    the answer sentence), plus the document ranking for topic questions."""
    if intent == "semantic_search":
        ranking = [r.get("title") for r in rows]
        return ranking[:1], ranking
    if intent == "count_students_in_program":
        return [str(len(rows))], None
    if intent in ("professor_teaching_course", "professors_by_research_area", "professors_connected_to_area"):
        return sorted({_first(r, "professor_name", "professor") for r in rows} - {None}), None
    if intent == "research_areas_for_professor":
        return sorted({_first(r, "research_area", "area") for r in rows} - {None}), None
    if intent == "students_connected_to_research_area":
        return sorted({r["student"] for r in rows}), None
    if intent == "graph_path_for_student":
        return sorted(f"{r['course']} -> {r['project']}" for r in rows), None
    return [], None


# ---------------------------------------------------------------------------
# Systems
# ---------------------------------------------------------------------------

def make_systems(names):
    def adaptive(stores, q, disable=frozenset(), min_similarity=vector_store._USE_CONFIG):
        route = classify(q["question"], disable=disable)
        answer, rows = run_template(stores, route["intent"], route["params"], min_similarity)
        return route["intent"], route["params"], answer, rows

    def oracle(stores, q):
        answer, rows = run_template(stores, q["expected_intent"], q["expected_params"])
        return q["expected_intent"], q["expected_params"], answer, rows

    def sql_only(stores, q):
        route = classify(q["question"])
        answer, rows = baselines.sql_only(stores.pg, route["intent"], route["params"])
        return route["intent"], route["params"], answer, rows

    def graph_only(stores, q):
        route = classify(q["question"])
        answer, rows = baselines.graph_only(stores.neo, route["intent"], route["params"])
        return route["intent"], route["params"], answer, rows

    def vector_only(stores, q):
        answer, rows = baselines.vector_only(stores.chroma, q["question"])
        return "semantic_search", {"query": q["question"]}, answer, rows

    systems = {"adaptive": adaptive, "oracle": oracle, "sql_only": sql_only,
               "graph_only": graph_only, "vector_only": vector_only}
    for feature in FEATURES:
        systems[f"no_{feature}"] = (lambda f: lambda stores, q: adaptive(stores, q, frozenset({f})))(feature)
    systems["no_similarity_cutoff"] = lambda stores, q: adaptive(stores, q, min_similarity=None)
    if names:
        unknown = set(names) - set(systems)
        if unknown:
            raise SystemExit(f"unknown system(s): {sorted(unknown)}; choose from {sorted(systems)}")
        systems = {k: v for k, v in systems.items() if k in names}
    return systems


ROUTING_SYSTEMS = lambda name: name == "adaptive" or name == "oracle" or name.startswith("no_")  # noqa: E731


def _same_params(a, b):
    norm = lambda d: {k: (v.strip().lower() if isinstance(v, str) else v) for k, v in (d or {}).items()}  # noqa: E731
    return norm(a) == norm(b)


def error_type(q, intent, params, exact):
    """Where a wrong answer went wrong, in pipeline order."""
    if exact:
        return None
    if intent != q["expected_intent"]:
        return "wrong_route"
    if not _same_params(params, q["expected_params"]):
        return "wrong_parameters"
    return "wrong_result"


def evaluate_system(name, fn, stores, questions):
    results = []
    for q in questions:
        t0 = time.perf_counter()
        intent, params, answer, rows = fn(stores, q)
        latency_ms = (time.perf_counter() - t0) * 1000
        items, ranking = answer_items(intent, rows)
        gold = q["expected_items"]
        precision, recall, f1 = metrics.set_prf(items, gold)
        exact = set(items) == set(gold)
        rec = {
            "id": q["id"], "system": name, "category": q["category"],
            "intent": intent, "params": params, "answer": answer, "items": items,
            "exact": exact, "precision": precision, "recall": recall, "f1": f1,
            "substring": q["expected_answer_contains"].lower() in answer.lower(),
            "unsupported": answer == baselines.UNSUPPORTED,
            "latency_ms": round(latency_ms, 3),
        }
        if ROUTING_SYSTEMS(name):
            rec["route_ok"] = intent == q["expected_intent"]
            rec["error_type"] = error_type(q, intent, params, exact)
        if q["category"] == "vector":
            rec["rr"] = metrics.reciprocal_rank(ranking or [], gold[0]) if intent == "semantic_search" else 0.0
            rec["hit3"] = rec["rr"] > 0
        results.append(rec)
    return results


def end_to_end_latency(questions):
    """Times the real request path (answer_question), which opens and closes
    its database connections on every call, as the web app does."""
    out = []
    for q in questions:
        t0 = time.perf_counter()
        r = query_router.answer_question(q["question"])
        out.append({"id": q["id"], "category": q["category"], "backend": r["backend"],
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 3)})
    return out


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------

def _acc(recs, key="exact"):
    n = len(recs)
    k = sum(1 for r in recs if r[key])
    lo, hi = metrics.wilson_ci(k, n)
    return {"correct": k, "n": n, "accuracy": k / n if n else 0.0, "ci95": [lo, hi]}


def _lat(values):
    return {"median_ms": metrics.percentile(values, 50), "p95_ms": metrics.percentile(values, 95)}


def summarize(all_results, questions, e2e):
    by_system = defaultdict(list)
    for r in all_results:
        by_system[r["system"]].append(r)
    adaptive_exact = [r["exact"] for r in sorted(by_system.get("adaptive", []), key=lambda r: r["id"])]

    summary = {}
    for name, recs in by_system.items():
        recs = sorted(recs, key=lambda r: r["id"])
        f1s = [r["f1"] for r in recs]
        s = {
            "exact": _acc(recs),
            "substring": _acc(recs, "substring"),
            "mean_f1": sum(f1s) / len(f1s),
            "mean_f1_ci95": list(metrics.bootstrap_ci(f1s)),
            "unsupported": sum(r["unsupported"] for r in recs),
            "by_category": {c: _acc([r for r in recs if r["category"] == c]) for c in CATEGORIES},
            "latency_by_category": {c: _lat([r["latency_ms"] for r in recs if r["category"] == c])
                                    for c in CATEGORIES},
        }
        if "route_ok" in recs[0]:
            s["routing"] = _acc(recs, "route_ok")
            s["error_types"] = dict(Counter(r["error_type"] for r in recs if r["error_type"]))
        vec = [r for r in recs if r["category"] == "vector"]
        if vec:
            s["retrieval"] = {
                "hit_at_1": sum(r["exact"] for r in vec) / len(vec),
                "hit_at_3": sum(r["hit3"] for r in vec) / len(vec),
                "mrr_at_3": sum(r["rr"] for r in vec) / len(vec),
            }
        if name != "adaptive" and adaptive_exact:
            b, c, p = metrics.mcnemar_exact(adaptive_exact, [r["exact"] for r in recs])
            s["mcnemar_vs_adaptive"] = {"only_adaptive_correct": b, "only_this_correct": c, "p_value": p}
        summary[name] = s

    out = {"systems": summary}
    if e2e:
        out["end_to_end_latency"] = {
            "all": _lat([r["latency_ms"] for r in e2e]),
            "by_backend": {b: _lat([r["latency_ms"] for r in e2e if r["backend"] == b])
                           for b in sorted({r["backend"] for r in e2e})},
        }
    return out


def _pct(x):
    return f"{100 * x:.1f}%"


def _ci(ci):
    return f"[{100 * ci[0]:.1f}, {100 * ci[1]:.1f}]"


def _p(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def to_markdown(summary, meta):
    S = summary["systems"]
    order = [n for n in ["adaptive", "oracle", "sql_only", "graph_only", "vector_only"] if n in S]
    order += sorted(n for n in S if n.startswith("no_"))
    lines = [f"# Evaluation results ({meta['timestamp']})", "",
             f"{meta['questions']} questions; embedding model `{meta['embedding_model']}` "
             f"({meta['embedding_backend']}).", "",
             "## Overall", "",
             "| System | Exact accuracy | 95% CI | Mean F1 | 95% CI | Routing | Unsupported | "
             "McNemar vs adaptive (b / c, p) |",
             "|---|---|---|---|---|---|---|---|"]
    for n in order:
        s = S[n]
        mc = s.get("mcnemar_vs_adaptive")
        mc_txt = f"{mc['only_adaptive_correct']} / {mc['only_this_correct']}, p={_p(mc['p_value'])}" if mc else "—"
        route = _pct(s["routing"]["accuracy"]) if "routing" in s else "—"
        lines.append(f"| {n} | {_pct(s['exact']['accuracy'])} | {_ci(s['exact']['ci95'])} | "
                     f"{s['mean_f1']:.3f} | [{s['mean_f1_ci95'][0]:.3f}, {s['mean_f1_ci95'][1]:.3f}] | "
                     f"{route} | {s['unsupported']} | {mc_txt} |")
    lines += ["", "b = questions only the adaptive system answered exactly; c = questions only "
              "this system answered exactly. p from the exact McNemar test.", "",
              "## Exact accuracy by category", "",
              "| System | " + " | ".join(CATEGORIES) + " |", "|---|" + "---|" * len(CATEGORIES)]
    for n in order:
        bc = S[n]["by_category"]
        lines.append(f"| {n} | " + " | ".join(f"{bc[c]['correct']}/{bc[c]['n']}" for c in CATEGORIES) + " |")
    lines += ["", "## Topic (vector) questions: retrieval quality", "",
              "| System | Hit@1 | Hit@3 | MRR@3 |", "|---|---|---|---|"]
    for n in order:
        r = S[n].get("retrieval")
        if r:
            lines.append(f"| {n} | {_pct(r['hit_at_1'])} | {_pct(r['hit_at_3'])} | {r['mrr_at_3']:.3f} |")
    lines += ["", "## Where the adaptive system and its ablations go wrong", "",
              "| System | Wrong route | Wrong parameters | Wrong result |", "|---|---|---|---|"]
    for n in order:
        et = S[n].get("error_types")
        if et is not None:
            lines.append(f"| {n} | {et.get('wrong_route', 0)} | {et.get('wrong_parameters', 0)} | "
                         f"{et.get('wrong_result', 0)} |")
    lines += ["", "## Query latency with open connections (median / p95, ms)", "",
              "| System | " + " | ".join(CATEGORIES) + " |", "|---|" + "---|" * len(CATEGORIES)]
    for n in order:
        lc = S[n]["latency_by_category"]
        lines.append(f"| {n} | " + " | ".join(f"{lc[c]['median_ms']:.1f} / {lc[c]['p95_ms']:.1f}"
                                              for c in CATEGORIES) + " |")
    if "end_to_end_latency" in summary:
        e = summary["end_to_end_latency"]
        lines += ["", "## End-to-end latency of the adaptive system (answer_question, new connections "
                  "per request)", "", "| Back end | Median ms | p95 ms |", "|---|---|---|"]
        for b, v in e["by_backend"].items():
            lines.append(f"| {b} | {v['median_ms']:.1f} | {v['p95_ms']:.1f} |")
        lines.append(f"| all | {e['all']['median_ms']:.1f} | {e['all']['p95_ms']:.1f} |")
    lines += ["", "## Environment", ""] + [f"- {k}: {v}" for k, v in meta.items()]
    return "\n".join(lines) + "\n"


def environment(stores, questions):
    def ver(pkg):
        try:
            return importlib_metadata.version(pkg)
        except importlib_metadata.PackageNotFoundError:
            return "not installed"
    with stores.pg.cursor() as cur:
        cur.execute("SHOW server_version")
        pg_version = cur.fetchone()[0]
    with stores.neo.session() as session:
        neo_version = session.run("CALL dbms.components() YIELD versions RETURN versions[0] AS v").single()["v"]
    return {
        "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
        "questions": len(questions),
        "python": platform.python_version(),
        "postgresql": pg_version,
        "neo4j": neo_version,
        "chromadb": ver("chromadb"),
        "neo4j_driver": ver("neo4j"),
        "sentence_transformers": ver("sentence-transformers"),
        "embedding_backend": config.EMBEDDING_BACKEND,
        "embedding_model": config.EMBEDDING_MODEL_NAME if config.EMBEDDING_BACKEND != "tfidf" else "tfidf",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--questions", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                            "questions.json"))
    parser.add_argument("--systems", default="", help="comma-separated subset of systems to run")
    parser.add_argument("--skip-e2e", action="store_true", help="skip the end-to-end latency pass")
    parser.add_argument("--label", default="", help="suffix for the results folder name, e.g. paraphrased")
    parser.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "results"))
    args = parser.parse_args()

    with open(args.questions, encoding="utf-8") as f:
        questions = json.load(f)
    systems = make_systems([s for s in args.systems.split(",") if s])

    stores = Stores()
    try:
        meta = environment(stores, questions)
        meta["question_set"] = os.path.basename(args.questions)
        # Warm-up so the first timed topic question doesn't include loading
        # the embedding model.
        vector_store.semantic_search(stores.chroma, "warm-up")

        all_results = []
        for name, fn in systems.items():
            t0 = time.perf_counter()
            recs = evaluate_system(name, fn, stores, questions)
            all_results += recs
            ok = sum(r["exact"] for r in recs)
            print(f"  {name:<28} {ok:>3}/{len(recs)} exact   ({time.perf_counter() - t0:.1f}s)", flush=True)
    finally:
        stores.close()

    e2e = None if args.skip_e2e else end_to_end_latency(questions)
    summary = summarize(all_results, questions, e2e)

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(args.out, f"{stamp}-{args.label}" if args.label else stamp)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "per_question.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "results": all_results, "end_to_end": e2e}, f, indent=1, ensure_ascii=False,
                  default=str)
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, **summary}, f, indent=2, ensure_ascii=False)
    md = to_markdown(summary, meta)
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print()
    print(md)
    print(f"Results written to {out_dir}")


if __name__ == "__main__":
    main()
