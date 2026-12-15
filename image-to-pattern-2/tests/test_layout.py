import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from image_to_pattern import layout


class LayoutTests(unittest.TestCase):
    def test_case1_row_counts(self):
        nbeads = 24 * 28
        lengths = layout.row_lengths_for_beads(nbeads)
        self.assertEqual(len(lengths), 103)
        self.assertEqual(sum(lengths), nbeads)
        self.assertEqual(lengths.count(7), 54)
        self.assertEqual(lengths.count(6), 49)

    def test_case2_row_counts(self):
        nbeads = 35 * 20
        lengths = layout.row_lengths_for_beads(nbeads)
        self.assertEqual(len(lengths), 108)
        self.assertEqual(sum(lengths), nbeads)
        self.assertEqual(lengths.count(7), 52)
        self.assertEqual(lengths.count(6), 56)

    def test_bead_index_mapping_length(self):
        nbeads = 35 * 20
        mapping = layout.bead_index_to_row_col(nbeads)
        self.assertEqual(len(mapping), nbeads)
        lengths = layout.row_lengths_for_beads(nbeads)
        offset = 0
        for row_idx, length in enumerate(lengths):
            row_slice = mapping[offset : offset + length]
            self.assertTrue(all(r == row_idx for r, _ in row_slice))
            self.assertEqual([c for _, c in row_slice], list(range(length)))
            offset += length


if __name__ == "__main__":
    unittest.main()
