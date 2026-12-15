"""Layout utilities for mapping bead counts to row/column structure."""

import math
from typing import List, Tuple


def compute_nrows(nbeads: int, beads_per_row: float = 6.5) -> int:
    """Compute number of rows using the POV formula."""
    return math.floor(0.5 + (nbeads / beads_per_row))


def row_lengths_for_beads(nbeads: int, beads_per_row: float = 6.5) -> List[int]:
    """Return row lengths that sum to nbeads, distributed evenly."""
    nrows = compute_nrows(nbeads, beads_per_row)
    exact = nbeads / nrows
    floor_len = math.floor(exact)
    ceil_len = math.ceil(exact)

    num_ceil = nbeads - nrows * floor_len
    rows: List[int] = []
    error = 0
    for _ in range(nrows):
        error += num_ceil
        if error >= nrows:
            rows.append(ceil_len)
            error -= nrows
        else:
            rows.append(floor_len)

    if sum(rows) != nbeads or any(length not in (floor_len, ceil_len) for length in rows):
        raise ValueError("Row distribution failed to match bead count")
    return rows


def bead_index_to_row_col(nbeads: int, beads_per_row: float = 6.5) -> List[Tuple[int, int]]:
    """Map bead_index (0-based) to (row, col) based on computed row lengths."""
    rows = row_lengths_for_beads(nbeads, beads_per_row)
    mapping: List[Tuple[int, int]] = []
    bead_idx = 0
    for row_idx, row_len in enumerate(rows):
        for col_idx in range(row_len):
            mapping.append((row_idx, col_idx))
            bead_idx += 1
    if bead_idx != nbeads:
        raise ValueError("Mapping length mismatch")
    return mapping
