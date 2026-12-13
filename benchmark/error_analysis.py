"""Error analysis for one evaluate.py run: where the adaptive system sends
each question type (a confusion matrix of gold vs predicted query
template), routing recall per question type, and every wrong answer.

Usage:
    python benchmark/error_analysis.py benchmark/results/<run folder>
"""
import json
import os
import sys
from collections import Counter, defaultdict

ORDER = [
    "count_students_in_program", "professor_teaching_course", "professors_by_research_area",
    "research_areas_for_professor", "professors_connected_to_area", "students_connected_to_research_area",
    "semantic_search", "graph_path_for_student",
]
SHORT = {
    "count_students_in_program": "count", "professor_teaching_course": "teacher",
    "professors_by_research_area": "prof_by_area", "research_areas_for_professor": "areas_of_prof",
    "professors_connected_to_area": "prof_conn", "students_connected_to_research_area": "stud_conn",
    "semantic_search": "topic", "graph_path_for_student": "paths", None: "unknown",
}


def analyse(run_dir, system="adaptive"):
    with open(os.path.join(run_dir, "per_question.json"), encoding="utf-8") as f:
        data = json.load(f)
    qfile = os.path.join(os.path.dirname(os.path.abspath(__file__)), data["meta"].get("question_set", "questions.json"))
    with open(qfile, encoding="utf-8") as f:
        gold = {q["id"]: q for q in json.load(f)}
    recs = [r for r in data["results"] if r["system"] == system]

    confusion = defaultdict(Counter)
    for r in recs:
        confusion[gold[r["id"]]["expected_intent"]][r["intent"]] += 1
    recall = {g: confusion[g][g] / sum(confusion[g].values()) for g in ORDER if confusion[g]}
    wrong = [{"id": r["id"], "question": gold[r["id"]]["question"],
              "gold_intent": gold[r["id"]]["expected_intent"], "predicted_intent": r["intent"],
              "error_type": r.get("error_type"), "answer": r["answer"]}
             for r in recs if not r["exact"]]
    predicted_cols = [c for c in ORDER + [None] if any(confusion[g][c] for g in ORDER)]
    return {"confusion": {g: dict(confusion[g]) for g in ORDER if confusion[g]},
            "predicted_columns": predicted_cols, "routing_recall": recall, "wrong": wrong}


def main():
    run_dir = sys.argv[1]
    a = analyse(run_dir)
    cols = a["predicted_columns"]
    print("Gold type (rows) vs where the classifier sent it (columns):\n")
    print(f"{'':<14}" + "".join(f"{SHORT[c]:>14}" for c in cols) + f"{'recall':>9}")
    for g, row in a["confusion"].items():
        print(f"{SHORT[g]:<14}" + "".join(f"{row.get(c, 0):>14}" for c in cols)
              + f"{100 * a['routing_recall'][g]:>8.0f}%")
    print(f"\n{len(a['wrong'])} wrong answers; by error type: {dict(Counter(w['error_type'] for w in a['wrong']))}")
    with open(os.path.join(run_dir, "error_analysis.json"), "w", encoding="utf-8") as f:
        json.dump(a, f, indent=1, ensure_ascii=False, default=str)
    print(f"Written to {os.path.join(run_dir, 'error_analysis.json')}")


if __name__ == "__main__":
    main()
