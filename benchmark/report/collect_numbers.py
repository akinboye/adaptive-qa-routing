"""Collects every number reported from the saved evaluation results into
report_data.json, then draws the charts into ./charts (make_charts.py).

By default it uses the newest result folder of each kind:
  template      newest run of evaluate.py on questions.json (with latency)
  paraphrased   newest folder ending in -paraphrased
  out-of-scope  newest folder ending in -out-of-scope
The "before fix" latency comparison uses --before-fix (default: the run
made before the Neo4j address was changed to 127.0.0.1, if present).

Usage:
    python benchmark/report/collect_numbers.py [--template DIR] [--paraphrased DIR]
                                               [--out-of-scope DIR] [--before-fix DIR]
"""
import argparse
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.dirname(HERE)
RESULTS = os.path.join(BENCH, "results")
sys.path.insert(0, BENCH)

import error_analysis  # noqa: E402

DEFAULT_BEFORE_FIX = "20261209-234158"


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _runs():
    return sorted(d for d in os.listdir(RESULTS) if os.path.isdir(os.path.join(RESULTS, d)))


def latest_template_run():
    for d in reversed(_runs()):
        path = os.path.join(RESULTS, d, "summary.json")
        if "-" in d[len("YYYYMMDD-HHMMSS"):] or not os.path.exists(path):
            continue
        s = _load(path)
        if s["meta"].get("question_set", "questions.json") == "questions.json" and "end_to_end_latency" in s:
            return d
    raise SystemExit("No evaluate.py run on questions.json with latency found in benchmark/results/.")


def latest_with_suffix(suffix):
    for d in reversed(_runs()):
        if d.endswith(suffix):
            return d
    raise SystemExit(f"No result folder ending in {suffix} found in benchmark/results/.")


def collect(template, paraphrased, out_of_scope, before_fix):
    R = lambda d, f: _load(os.path.join(RESULTS, d, f))  # noqa: E731
    spec = importlib.util.spec_from_file_location("pq", os.path.join(BENCH, "paraphrase_questions.py"))
    pq = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pq)

    paraq = _load(os.path.join(BENCH, "paraphrased_questions.json"))
    raw = _load(os.path.join(BENCH, "paraphrased_questions_raw.json"))
    para_results = R(paraphrased, "per_question.json")["results"]
    adaptive_para = {r["id"]: r for r in para_results if r["system"] == "adaptive"}
    examples = [{"source": q["source_question"], "reworded": q["question"], "intent": q["expected_intent"],
                 "predicted": adaptive_para[q["id"]]["intent"], "exact": adaptive_para[q["id"]]["exact"]}
                for q in paraq]
    rejected = [{"source": r["source_question"], "reworded": r["question"], "reason": pq.REJECTED[r["source_id"]]}
                for r in raw if r["source_id"] in pq.REJECTED]

    oos = R(out_of_scope, "summary.json")
    ho = oos["similarity_cutoff"]["held_out"]
    before = R(before_fix, "summary.json") if before_fix else None

    sc_run = latest_with_suffix("-scaling")
    scaling = R(sc_run, "summary.json") if sc_run else None
    if scaling:
        scaling["run"] = sc_run
    ts_run = latest_with_suffix("-text-search")
    text_search = R(ts_run, "summary.json") if ts_run else None
    if text_search:
        text_search["run"] = ts_run
    return {
        "runs": {"template": template, "paraphrased": paraphrased, "out_of_scope": out_of_scope,
                 "before_fix": before_fix},
        "tmpl": R(template, "summary.json"),
        "prefix_e2e": before["end_to_end_latency"] if before else None,
        "para": R(paraphrased, "summary.json"),
        "oos": oos,
        "oos_adaptive": [r for r in R(out_of_scope, "per_question.json") if r["system"] == "adaptive"],
        "ea": error_analysis.analyse(os.path.join(RESULTS, paraphrased)),
        "examples": examples,
        "rejected": rejected,
        "heldout_cutoff": {"correct": ho["correct"], "n": ho["reworded_topic_questions"], "kept": ho["correct_kept"],
                           "oos_declined": ho["out_of_scope_declined"], "oos_n": ho["out_of_scope_n"],
                           "threshold": ho["threshold"]},
        "text_search": text_search,
        "scaling": scaling,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--template")
    parser.add_argument("--paraphrased")
    parser.add_argument("--out-of-scope")
    parser.add_argument("--before-fix", help="run to show as 'before fix' in the latency table; 'none' to omit")
    args = parser.parse_args()

    before = args.before_fix
    if before is None:
        before = DEFAULT_BEFORE_FIX if os.path.isdir(os.path.join(RESULTS, DEFAULT_BEFORE_FIX)) else None
    elif before == "none":
        before = None

    data = collect(args.template or latest_template_run(),
                   args.paraphrased or latest_with_suffix("-paraphrased"),
                   args.out_of_scope or latest_with_suffix("-out-of-scope"),
                   before)
    data_path = os.path.join(HERE, "report_data.json")
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, default=str)
    print("Using result folders:", json.dumps(data["runs"], indent=1))

    import make_charts  # needs matplotlib
    charts = os.path.join(HERE, "charts")
    make_charts.main(data_path, charts)
    data["charts"] = "benchmark/report/charts"
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, default=str)

    print("Numbers written to", os.path.relpath(data_path, os.path.dirname(BENCH)), "and charts to", os.path.relpath(charts, os.path.dirname(BENCH)))


if __name__ == "__main__":
    main()
