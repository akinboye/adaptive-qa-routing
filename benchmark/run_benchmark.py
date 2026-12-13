"""Runs every question in questions.json through the router, checks the
returned answer against the verified expected answer, and prints accuracy
overall and broken down by category.

Usage:
    python benchmark/run_benchmark.py
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.router.query_router import answer_question  # noqa: E402


def load_questions():
    path = os.path.join(os.path.dirname(__file__), "questions.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    questions = load_questions()

    total = 0
    correct = 0
    by_category = defaultdict(lambda: {"total": 0, "correct": 0})

    print(f"{'#':<4} {'Category':<8} {'Backend':<8} {'Result':<7}  Question")
    print("-" * 90)

    for q in questions:
        result = answer_question(q["question"])
        is_correct = q["expected_answer_contains"].lower() in result["answer"].lower()

        total += 1
        correct += int(is_correct)
        by_category[q["category"]]["total"] += 1
        by_category[q["category"]]["correct"] += int(is_correct)

        mark = "PASS" if is_correct else "FAIL"
        print(f"{q['id']:<4} {q['category']:<8} {result['backend']:<8} {mark:<7}  {q['question']}")
        if not is_correct:
            print(f"      -> expected to contain: {q['expected_answer_contains']!r}")
            print(f"      -> got: {result['answer']!r}")

    print("-" * 90)
    print(f"Overall accuracy: {correct}/{total} ({100 * correct / total:.1f}%)\n")
    print("By category:")
    for category, stats in sorted(by_category.items()):
        pct = 100 * stats["correct"] / stats["total"]
        print(f"  {category:<8} {stats['correct']}/{stats['total']} ({pct:.1f}%)")


if __name__ == "__main__":
    main()
