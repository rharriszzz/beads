import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from image_to_pattern import sequence_infer


class SequenceInferTests(unittest.TestCase):
    def test_match_fraction(self):
        seq = [0, 1, 0, 1, 0, 1]
        self.assertEqual(sequence_infer.match_fraction(seq, 2, min_pairs=1), 1.0)
        self.assertEqual(sequence_infer.match_fraction(seq, 1, min_pairs=1), 0.0)

    def test_estimate_period_with_gaps(self):
        seq = [0, 1, None, 1, 0, None, 0, 1]
        period, score = sequence_infer.estimate_period_from_matches(seq, max_period=4, min_pairs=2)
        self.assertEqual(period, 2)
        self.assertGreater(score, 0.5)

    def test_infer_pattern(self):
        seq = [0, 1, None, 0, 1, None, 0, 1]
        pattern = sequence_infer.infer_pattern(seq, period=2)
        self.assertEqual(pattern, [0, 1])


if __name__ == "__main__":
    unittest.main()
