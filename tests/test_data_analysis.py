"""Data quality checks used before fitting the action ranker."""
import unittest

from flowprobe.data_analysis import summarize, validate_decisions
from flowprobe.policies import FEATURES


class DemonstrationTests(unittest.TestCase):
    def setUp(self):
        self.decision = {"case": "draft-f0-v0-clean", "screen": "orders", "target_index": 0,
                         "candidate_labels": ["New order"], "vectors": [[0.0] * FEATURES]}

    def test_single_choice_preserved_without_spurious_correlation(self):
        result = summarize([self.decision])
        self.assertEqual(result["candidates_per_decision"], {1: 1})
        self.assertTrue(all(value is None for value in result["feature_correlations"].values()))
        self.assertTrue(all(value is None for value in result["other_mean"].values()))

    def test_unusable_decisions_are_rejected(self):
        for change in ({"target_index": 1}, {"candidate_labels": [" "]}, {"vectors": []},
                       {"vectors": [[0.0]]}, {"vectors": [[float("nan")] * FEATURES]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_decisions([self.decision | change])
