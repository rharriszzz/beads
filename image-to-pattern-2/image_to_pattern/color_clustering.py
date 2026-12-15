"""Color sampling and non-k-means clustering utilities."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
from skimage import color


@dataclass
class ColorClusterResult:
    labels: List[int]
    centers: np.ndarray


def sample_bead_colors(
    img_rgb: np.ndarray,
    centers: List[Tuple[float, float]],
    radius: float,
) -> np.ndarray:
    """Sample median RGB values in a disk around each center."""
    h, w, _ = img_rgb.shape
    colors = []
    rad = max(1, int(round(radius)))
    for (x, y) in centers:
        cx, cy = int(round(x)), int(round(y))
        x0, x1 = max(0, cx - rad), min(w, cx + rad + 1)
        y0, y1 = max(0, cy - rad), min(h, cy + rad + 1)
        patch = img_rgb[y0:y1, x0:x1]
        if patch.size == 0:
            colors.append([0, 0, 0])
            continue
        yy, xx = np.ogrid[y0:y1, x0:x1]
        mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= rad * rad
        if not np.any(mask):
            colors.append([0, 0, 0])
            continue
        vals = patch[mask]
        colors.append(np.median(vals, axis=0))
    return np.array(colors, dtype=float)


def colors_to_lab(colors_rgb: np.ndarray) -> np.ndarray:
    return color.rgb2lab(np.clip(colors_rgb / 255.0, 0.0, 1.0))


def lab_to_rgb(colors_lab: np.ndarray) -> np.ndarray:
    return np.clip(color.lab2rgb(colors_lab), 0.0, 1.0)


def _cluster_inertia(colors_lab: np.ndarray, labels: List[int], centers: np.ndarray) -> float:
    if colors_lab.size == 0 or centers.size == 0:
        return 0.0
    dist = np.linalg.norm(colors_lab - centers[np.array(labels)], axis=1)
    return float(np.mean(dist))


def farthest_point_clusters(points: np.ndarray, k: int) -> np.ndarray:
    """Select k centers using farthest-point sampling."""
    if k <= 0 or points.size == 0:
        return np.zeros((0, points.shape[1] if points.ndim == 2 else 1))
    centers = [points.mean(axis=0)]
    for _ in range(1, k):
        dists = np.min([np.linalg.norm(points - c, axis=1) for c in centers], axis=0)
        idx = int(np.argmax(dists))
        centers.append(points[idx])
    return np.array(centers)


def assign_clusters(points: np.ndarray, centers: np.ndarray) -> List[int]:
    if centers.size == 0:
        return [0 for _ in range(len(points))]
    dists = np.linalg.norm(points[:, None, :] - centers[None, :, :], axis=2)
    return list(np.argmin(dists, axis=1))


def cluster_colors(colors_rgb: np.ndarray, k: int) -> ColorClusterResult:
    """Cluster colors using farthest-point sampling (no k-means)."""
    if colors_rgb.size == 0:
        return ColorClusterResult(labels=[], centers=np.zeros((0, 3)))
    colors_lab = color.rgb2lab(np.clip(colors_rgb / 255.0, 0.0, 1.0))
    centers = farthest_point_clusters(colors_lab, k)
    labels = assign_clusters(colors_lab, centers)
    # Single refinement: update centers to mean of assignments.
    for idx in range(k):
        assigned = colors_lab[np.array(labels) == idx]
        if assigned.size:
            centers[idx] = assigned.mean(axis=0)
    labels = assign_clusters(colors_lab, centers)
    return ColorClusterResult(labels=labels, centers=centers)


def cluster_colors_auto(
    colors_rgb: np.ndarray,
    max_k: int = 6,
    min_k: int = 2,
    improvement_threshold: float = 0.15,
) -> Tuple[ColorClusterResult, int]:
    """Pick k using a simple elbow on mean distance improvements."""
    if colors_rgb.size == 0:
        return ColorClusterResult(labels=[], centers=np.zeros((0, 3))), 0
    n = len(colors_rgb)
    max_k = max(1, min(max_k, n))
    min_k = max(1, min(min_k, max_k))

    best_res = cluster_colors(colors_rgb, min_k)
    best_k = min_k
    colors_lab = colors_to_lab(colors_rgb)
    prev_inertia = _cluster_inertia(colors_lab, best_res.labels, best_res.centers)

    for k in range(min_k + 1, max_k + 1):
        res = cluster_colors(colors_rgb, k)
        inertia = _cluster_inertia(colors_lab, res.labels, res.centers)
        improvement = 0.0 if prev_inertia == 0 else (prev_inertia - inertia) / prev_inertia
        best_res = res
        best_k = k
        if improvement < improvement_threshold:
            break
        prev_inertia = inertia

    return best_res, best_k
