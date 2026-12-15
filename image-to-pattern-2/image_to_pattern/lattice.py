"""Principal-direction estimation for bead lattices."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np


@dataclass
class PrincipalDirections:
    spacing: float
    directions: List[np.ndarray]
    angles: List[float]


def choose_basis(
    directions: List[np.ndarray],
    target_angle_deg: float = 60.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Pick two directions whose angle is closest to the target."""
    if len(directions) < 2:
        raise ValueError("Need at least two directions")
    target = np.deg2rad(target_angle_deg)
    best = None
    best_score = 1e9
    for i in range(len(directions)):
        for j in range(i + 1, len(directions)):
            d0 = directions[i] / np.linalg.norm(directions[i])
            d1 = directions[j] / np.linalg.norm(directions[j])
            cosang = abs(float(np.dot(d0, d1)))
            ang = float(np.arccos(np.clip(cosang, -1.0, 1.0)))
            score = abs(ang - target)
            if score < best_score:
                best_score = score
                best = (d0, d1)
    if best is None:
        raise ValueError("Failed to choose basis")
    return best


def _nearest_neighbor_spacing(points: np.ndarray) -> float:
    if points.shape[0] < 2:
        return 0.0
    dists = []
    for i, p in enumerate(points):
        diff = points - p
        dist = np.linalg.norm(diff, axis=1)
        dist[i] = np.inf
        dists.append(np.min(dist))
    return float(np.median(dists))


def principal_directions(
    points: np.ndarray,
    spacing: float | None = None,
    bins: int = 180,
    topk: int = 3,
    angle_separation_deg: float = 20.0,
) -> PrincipalDirections:
    """Estimate principal lattice directions from neighbor vectors."""
    if points.shape[0] < 2:
        return PrincipalDirections(spacing=0.0, directions=[], angles=[])
    if spacing is None or spacing <= 0:
        spacing = _nearest_neighbor_spacing(points)
    if spacing <= 0:
        return PrincipalDirections(spacing=0.0, directions=[], angles=[])

    min_len = spacing * 0.5
    max_len = spacing * 1.5
    angles = []
    for i, p in enumerate(points):
        diff = points - p
        dist = np.linalg.norm(diff, axis=1)
        mask = (dist >= min_len) & (dist <= max_len)
        for d in diff[mask]:
            ang = float(np.arctan2(d[1], d[0]))
            # Directionless angle in [0, pi)
            if ang < 0:
                ang += np.pi
            angles.append(ang)

    if not angles:
        return PrincipalDirections(spacing=spacing, directions=[], angles=[])

    hist, edges = np.histogram(angles, bins=bins, range=(0, np.pi))
    # Smooth histogram lightly.
    kernel = np.array([1, 2, 3, 2, 1], dtype=float)
    kernel /= kernel.sum()
    hist = np.convolve(hist, kernel, mode="same")

    peak_angles: List[float] = []
    peak_counts: List[float] = []
    for idx in range(bins):
        left = hist[idx - 1] if idx > 0 else hist[-1]
        right = hist[idx + 1] if idx < bins - 1 else hist[0]
        if hist[idx] >= left and hist[idx] >= right:
            ang = float((edges[idx] + edges[idx + 1]) / 2.0)
            peak_angles.append(ang)
            peak_counts.append(hist[idx])

    # Sort peaks by strength and apply separation.
    order = np.argsort(peak_counts)[::-1]
    selected: List[float] = []
    min_sep = np.deg2rad(angle_separation_deg)
    for idx in order:
        ang = peak_angles[idx]
        if all(abs(((ang - a + np.pi / 2) % np.pi) - np.pi / 2) >= min_sep for a in selected):
            selected.append(ang)
        if len(selected) >= topk:
            break

    directions = [np.array([np.cos(a), np.sin(a)]) for a in selected]
    return PrincipalDirections(spacing=spacing, directions=directions, angles=selected)
