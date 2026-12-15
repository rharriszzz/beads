"""Sequence mapping and pattern matching utilities."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import lattice


@dataclass
class MatchResult:
    case_id: int
    shift: int
    permutation: Tuple[int, ...]
    matches: int
    mismatches: int
    observed: int
    filled_sequence: List[int]

    @property
    def match_ratio(self) -> float:
        if self.observed == 0:
            return 0.0
        return self.matches / self.observed


def assign_sequence_indices(
    s_vals: np.ndarray,
    labels: List[Optional[int]],
    nbeads: int,
    centerline_length: float,
) -> List[Optional[int]]:
    """Assign labels to bead_index positions based on centerline arc-length."""
    if nbeads <= 0 or centerline_length <= 0 or s_vals.size == 0:
        return [None for _ in range(max(nbeads, 0))]
    spacing = centerline_length / nbeads
    seq: List[Optional[int]] = [None] * nbeads
    best_dist = [float("inf")] * nbeads
    for s, label in zip(s_vals, labels):
        idx = int(round(s / spacing)) % nbeads
        dist = abs(s - idx * spacing)
        if dist < best_dist[idx]:
            seq[idx] = label
            best_dist[idx] = dist
    return seq


def assign_sequence_indices_lattice(
    points: np.ndarray,
    labels: List[Optional[int]],
    spacing: float,
    row_lengths: List[int],
    flip_rows: bool = False,
    flip_cols: bool = False,
    row_offset: float = 0.0,
) -> List[Optional[int]]:
    """Assign labels to bead_index positions using a lattice row/col grid."""
    nbeads = sum(row_lengths)
    if nbeads <= 0 or spacing <= 0 or points.size == 0:
        return [None for _ in range(max(nbeads, 0))]

    dirs = lattice.principal_directions(points, spacing=spacing)
    if len(dirs.directions) < 2:
        return [None for _ in range(nbeads)]
    b0, b1 = lattice.choose_basis(dirs.directions)
    origin = points.mean(axis=0)
    basis = np.stack([b0, b1], axis=1)
    inv = np.linalg.pinv(basis)
    coords = (points - origin) @ inv.T / spacing
    u = coords[:, 0]
    v = coords[:, 1]
    v_int = np.round(v).astype(int)
    u_adj = u - row_offset * v_int.astype(float)
    u_int = np.round(u_adj).astype(int)

    rows: Dict[int, List[Tuple[int, int, int]]] = {}
    for idx, (ui, vi, label) in enumerate(zip(u_int, v_int, labels)):
        if label is None:
            continue
        rows.setdefault(vi, []).append((ui, idx, int(label)))

    if not rows:
        return [None for _ in range(nbeads)]

    row_keys = sorted(rows.keys())
    row_map = {k: i for i, k in enumerate(row_keys)}
    nrows = len(row_lengths)
    seq: List[Optional[int]] = [None for _ in range(nbeads)]
    best_dist = [float("inf")] * nbeads
    prefix = np.concatenate([[0], np.cumsum(row_lengths)])
    for row_key, items in rows.items():
        row_idx = row_map[row_key]
        if nrows > 1 and len(row_keys) > 1:
            row_idx = int(round(row_idx * (nrows - 1) / (len(row_keys) - 1)))
        if flip_rows:
            row_idx = (nrows - 1) - row_idx
        row_idx = int(np.clip(row_idx, 0, nrows - 1))
        row_len = row_lengths[row_idx]
        items_sorted = sorted(items, key=lambda x: x[0])
        for col_rank, (_, idx, label) in enumerate(items_sorted):
            if col_rank >= row_len:
                continue
            col_idx = row_len - 1 - col_rank if flip_cols else col_rank
            bead_idx = int(prefix[row_idx] + col_idx)
            dist = abs(u[idx] - u_int[idx]) + abs(v[idx] - v_int[idx])
            if dist < best_dist[bead_idx]:
                seq[bead_idx] = label
                best_dist[bead_idx] = dist
    return seq


def best_match_for_pattern(
    seq: List[Optional[int]],
    pattern: List[int],
    case_id: int,
) -> MatchResult:
    """Find the best shift/permutation match between sequence and pattern."""
    if not pattern:
        return MatchResult(case_id, 0, tuple(), 0, 0, 0, [])
    num_colors = max(pattern) + 1
    observed = sum(1 for v in seq if v is not None)
    best = MatchResult(case_id, 0, tuple(range(num_colors)), 0, observed, observed, [])

    pattern_len = len(pattern)
    label_values = list(range(num_colors))
    for shift in range(pattern_len):
        counts = np.zeros((num_colors, num_colors), dtype=int)
        for idx, label in enumerate(seq):
            if label is None:
                continue
            pat_val = pattern[(idx + shift) % pattern_len]
            counts[label, pat_val] += 1
        for perm in permutations(label_values):
            matches = 0
            for label in label_values:
                matches += counts[label, perm[label]]
            mismatches = observed - matches
            if matches > best.matches or (matches == best.matches and mismatches < best.mismatches):
                best = MatchResult(case_id, shift, perm, matches, mismatches, observed, [])

    filled: List[int] = []
    for idx in range(len(seq)):
        pat_val = pattern[(idx + best.shift) % pattern_len]
        filled.append(pat_val)
    best.filled_sequence = filled
    return best
