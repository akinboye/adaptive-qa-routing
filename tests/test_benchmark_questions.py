"""Checks that benchmark/questions.json is exactly what
benchmark/generate_questions.py produces from the current dataset, so the
expected answers can't silently drift from the data.

Usage:
    python -m unittest discover tests
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "benchmark"))

import generate_questions  # noqa: E402


class TestBenchmarkQuestions(unittest.TestCase):

    def test_questions_file_matches_generator(self):
        with open(generate_questions.OUT_PATH, encoding="utf-8") as f:
            on_disk = json.load(f)
        self.assertEqual(
            on_disk, generate_questions.generate(),
            "questions.json is out of date: run python benchmark/generate_questions.py",
        )

    def test_has_500_unique_questions(self):
        questions = generate_questions.generate()
        self.assertEqual(len(questions), 500)
        self.assertEqual(len({q["question"] for q in questions}), 500)
        self.assertEqual([q["id"] for q in questions], list(range(1, 501)))


if __name__ == "__main__":
    unittest.main()
