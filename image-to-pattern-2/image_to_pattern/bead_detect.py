"""Bead detection helpers using distance transform peaks on the bracelet mask."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
from scipy import ndimage
from skimage.feature import peak_local_max


@dataclass
class DetectedBead:
    center: Tuple[float, float]  # (x, y)
    distance: float  # distance transform value (proxy for radius/coverage)


def estimate_spacing_from_mask(mask: np.ndarray) -> float:
    if mask.ndim != 2 or not np.any(mask):
        return 0.0
    dist = ndimage.distance_transform_edt(mask)
    peaks = peak_local_max(
        dist,
        min_distance=2,
        threshold_abs=1,
        labels=mask,
        exclude_border=False,
    )
    if peaks.shape[0] < 2:
        return 0.0
    pts = np.array([(float(x), float(y)) for y, x in peaks])
    dists = []
    for i, p in enumerate(pts):
        diff = pts - p
        dist_vec = np.linalg.norm(diff, axis=1)
        dist_vec[i] = np.inf
        dists.append(np.min(dist_vec))
    return float(np.median(dists))


def detect_bead_centers(
    mask: np.ndarray,
    spacing_px: float,
    min_distance_scale: float = 0.6,
) -> List[DetectedBead]:
    """Detect bead centers from a binary mask using distance-transform peaks."""
    if mask.ndim != 2:
        raise ValueError("mask must be 2D")
    if spacing_px <= 0:
        spacing_px = estimate_spacing_from_mask(mask)
    if spacing_px <= 0:
        spacing_px = 4.0
    if not np.any(mask):
        return []

    dist = ndimage.distance_transform_edt(mask)
    min_dist = max(1, int(spacing_px * min_distance_scale))
    peaks = peak_local_max(
        dist,
        min_distance=min_dist,
        threshold_abs=1,
        labels=mask,
        exclude_border=False,
    )

    beads: List[DetectedBead] = []
    for (y, x) in peaks:
        beads.append(DetectedBead(center=(float(x), float(y)), distance=float(dist[y, x])))
    return beads
