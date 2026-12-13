"""Unit tests for the topic-search similarity cut-off (no database needed).

Usage:
    python -m unittest discover tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.vector_store import apply_cutoff  # noqa: E402

ROWS = [{"title": "A", "similarity": 0.3}, {"title": "B", "similarity": -0.05}, {"title": "C", "similarity": -0.2}]


class TestVectorCutoff(unittest.TestCase):

    def test_off_keeps_everything(self):
        self.assertEqual(apply_cutoff(ROWS, None), (ROWS, None))

    def test_drops_matches_below_cutoff(self):
        kept, rejected = apply_cutoff(ROWS, -0.1043)
        self.assertEqual([r["title"] for r in kept], ["A", "B"])
        self.assertIsNone(rejected)

    def test_match_exactly_at_cutoff_is_kept(self):
        kept, _ = apply_cutoff([{"title": "A", "similarity": -0.1043}], -0.1043)
        self.assertEqual(len(kept), 1)

    def test_declines_when_nothing_reaches_cutoff(self):
        kept, rejected = apply_cutoff(ROWS, 0.5)
        self.assertEqual(kept, [])
        self.assertEqual(rejected["title"], "A")


if __name__ == "__main__":
    unittest.main()
