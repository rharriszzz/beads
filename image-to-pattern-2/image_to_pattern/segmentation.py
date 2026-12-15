"""Segmentation and geometry helpers for bead bracelet images."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import numpy as np
from scipy import ndimage
from scipy.interpolate import splprep, splev
from skimage import measure, morphology


@dataclass
class MaskResult:
    mask: np.ndarray
    score: np.ndarray
    threshold: float


@dataclass
class GeometryEstimate:
    thickness_px: float
    spacing_px: float
    radius_px: float


@dataclass
class SplineSet:
    outer: np.ndarray
    inner: np.ndarray
    centerline: np.ndarray


def normalize(img: np.ndarray) -> np.ndarray:
    img = img.astype(np.float32)
    minv = float(img.min())
    maxv = float(img.max())
    if maxv - minv < 1e-8:
        return np.zeros_like(img, dtype=np.float32)
    return (img - minv) / (maxv - minv)


def local_variance(img: np.ndarray, size: int) -> np.ndarray:
    mean = ndimage.uniform_filter(img, size=size)
    mean_sq = ndimage.uniform_filter(img**2, size=size)
    var = mean_sq - mean**2
    return np.maximum(var, 0.0)


def otsu_threshold(values: np.ndarray, bins: int = 256) -> float:
    values = values.ravel()
    hist, edges = np.histogram(values, bins=bins)
    total = values.size
    sum_total = np.dot(np.arange(bins), hist)
    sum_b = 0.0
    w_b = 0.0
    max_var = 0.0
    threshold = 0
    for t in range(bins):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_total - sum_b) / w_f
        var_between = w_b * w_f * (m_b - m_f) ** 2
        if var_between > max_var:
            max_var = var_between
            threshold = t
    return edges[min(threshold, bins - 1)]


def largest_component(mask: np.ndarray) -> np.ndarray:
    labeled = measure.label(mask, connectivity=2)
    if labeled.max() == 0:
        return np.zeros_like(mask, dtype=bool)
    largest_label = np.argmax(np.bincount(labeled.ravel())[1:]) + 1
    return labeled == largest_label


def mask_from_s_variation(
    s_channel: np.ndarray,
    variance_window: int = 11,
    grad_weight: float = 0.6,
    morph_radius: int = 3,
    min_size: int = 2000,
) -> MaskResult:
    s_norm = s_channel.astype(np.float32) / 255.0
    var = local_variance(s_norm, variance_window)
    grad_x = ndimage.sobel(s_norm, axis=1)
    grad_y = ndimage.sobel(s_norm, axis=0)
    grad = np.hypot(grad_x, grad_y)
    score = normalize(var) + grad_weight * normalize(grad)
    thr = otsu_threshold(score)
    mask = score > thr
    mask = morphology.binary_opening(mask, morphology.disk(morph_radius))
    mask = morphology.binary_closing(mask, morphology.disk(morph_radius))
    mask = morphology.remove_small_objects(mask, min_size=min_size)
    mask = morphology.remove_small_holes(mask, area_threshold=min_size)
    mask = largest_component(mask)
    return MaskResult(mask=mask, score=score, threshold=float(thr))


def mask_from_sv_variation(
    s_channel: np.ndarray,
    v_channel: np.ndarray,
    variance_window: int = 11,
    grad_weight: float = 0.6,
    v_weight: float = 0.6,
    v_grad_weight: float = 0.2,
    morph_radius: int = 3,
    min_size: int = 2000,
) -> MaskResult:
    s_norm = s_channel.astype(np.float32) / 255.0
    v_norm = v_channel.astype(np.float32) / 255.0
    var_s = local_variance(s_norm, variance_window)
    grad_s = np.hypot(ndimage.sobel(s_norm, axis=1), ndimage.sobel(s_norm, axis=0))
    var_v = local_variance(v_norm, variance_window)
    grad_v = np.hypot(ndimage.sobel(v_norm, axis=1), ndimage.sobel(v_norm, axis=0))
    score = (
        normalize(var_s)
        + grad_weight * normalize(grad_s)
        + v_weight * normalize(var_v)
        + v_grad_weight * normalize(grad_v)
    )
    thr = otsu_threshold(score)
    mask = score > thr
    mask = morphology.binary_opening(mask, morphology.disk(morph_radius))
    mask = morphology.binary_closing(mask, morphology.disk(morph_radius))
    mask = morphology.remove_small_objects(mask, min_size=min_size)
    mask = morphology.remove_small_holes(mask, area_threshold=min_size)
    mask = largest_component(mask)
    return MaskResult(mask=mask, score=score, threshold=float(thr))


def mask_from_s_threshold(
    s_channel: np.ndarray,
    morph_radius: int = 2,
    min_size: int = 2000,
) -> MaskResult:
    s_norm = s_channel.astype(np.float32) / 255.0
    thr = otsu_threshold(s_norm)
    mask = s_norm > thr
    mask = morphology.binary_opening(mask, morphology.disk(morph_radius))
    mask = morphology.binary_closing(mask, morphology.disk(morph_radius))
    mask = morphology.remove_small_objects(mask, min_size=min_size)
    mask = morphology.remove_small_holes(mask, area_threshold=min_size)
    mask = largest_component(mask)
    return MaskResult(mask=mask, score=s_norm, threshold=float(thr))


def mask_from_v_edges(
    v_channel: np.ndarray,
    grad_percentile: float = 85.0,
    morph_radius: int = 3,
    min_size: int = 2000,
) -> MaskResult:
    v_norm = v_channel.astype(np.float32) / 255.0
    grad = np.hypot(ndimage.sobel(v_norm, axis=1), ndimage.sobel(v_norm, axis=0))
    thr = float(np.percentile(grad, grad_percentile))
    edge = grad > thr
    edge = morphology.binary_dilation(edge, morphology.disk(morph_radius))
    filled = ndimage.binary_fill_holes(edge)
    filled = morphology.remove_small_objects(filled, min_size=min_size)
    filled = morphology.remove_small_holes(filled, area_threshold=min_size)
    filled = largest_component(filled)
    return MaskResult(mask=filled, score=grad, threshold=thr)


def mask_from_brightness(
    gray: np.ndarray,
    morph_radius: int = 2,
    min_size: int = 2000,
) -> MaskResult:
    gray_norm = gray.astype(np.float32) / 255.0
    thr = otsu_threshold(gray_norm)
    mask = gray_norm < thr
    mask = morphology.binary_opening(mask, morphology.disk(morph_radius))
    mask = morphology.binary_closing(mask, morphology.disk(morph_radius))
    mask = morphology.remove_small_objects(mask, min_size=min_size)
    mask = morphology.remove_small_holes(mask, area_threshold=min_size)
    mask = largest_component(mask)
    return MaskResult(mask=mask, score=gray_norm, threshold=float(thr))


def extract_contour(mask: np.ndarray) -> np.ndarray:
    contours = measure.find_contours(mask.astype(float), level=0.5)
    if not contours:
        return np.zeros((0, 2))
    longest = max(contours, key=lambda c: c.shape[0])
    return np.array([[p[1], p[0]] for p in longest])


def fit_spline(points: np.ndarray, smooth: float, num: int, closed: bool) -> np.ndarray:
    if points.shape[0] < 4:
        return points
    pts = points
    if closed and not np.allclose(points[0], points[-1]):
        pts = np.vstack([points, points[0]])
    try:
        tck, _ = splprep(pts.T, s=smooth, per=closed)
        u = np.linspace(0, 1, num)
        out = splev(u, tck)
        return np.stack(out, axis=1)
    except Exception:
        return points


def skeleton_longest_path(skel: np.ndarray) -> np.ndarray:
    coords = np.argwhere(skel)
    if coords.size == 0:
        return np.zeros((0, 2))
    id_for = {(int(r), int(c)): idx for idx, (r, c) in enumerate(coords)}
    neighbors = [
        (-1, 0),
        (1, 0),
        (0, -1),
        (0, 1),
        (-1, -1),
        (-1, 1),
        (1, -1),
        (1, 1),
    ]
    nodes = []
    edges = []
    for idx, (r, c) in enumerate(coords):
        nodes.append((idx, (c, r)))
    for (r, c), idx in id_for.items():
        for dr, dc in neighbors:
            nr, nc = r + dr, c + dc
            nid = id_for.get((nr, nc))
            if nid is not None:
                edges.append((idx, nid))

    # Build adjacency without extra deps.
    adj = {idx: [] for idx, _ in nodes}
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)

    def farthest(start: int) -> Tuple[int, dict]:
        dist = {start: 0}
        stack = [start]
        for node in stack:
            for nxt in adj[node]:
                if nxt not in dist:
                    dist[nxt] = dist[node] + 1
                    stack.append(nxt)
        far = max(dist.items(), key=lambda x: x[1])[0]
        return far, dist

    start = nodes[0][0]
    far1, _ = farthest(start)
    far2, _ = farthest(far1)

    # BFS to recover path
    prev = {far1: None}
    queue = [far1]
    for node in queue:
        if node == far2:
            break
        for nxt in adj[node]:
            if nxt not in prev:
                prev[nxt] = node
                queue.append(nxt)
    path = []
    node = far2
    while node is not None:
        path.append(node)
        node = prev.get(node)
    path.reverse()
    coords_ordered = np.array([dict(nodes)[n] for n in path])
    return coords_ordered


def centerline_from_mask(mask: np.ndarray) -> np.ndarray:
    skel = morphology.skeletonize(mask)
    return skeleton_longest_path(skel)


def splines_from_mask(
    mask: np.ndarray,
    erode_radius: int = 5,
    smooth_outer: float = 20.0,
    smooth_inner: float = 20.0,
    num_points: int = 600,
) -> SplineSet:
    outer_pts = extract_contour(mask)
    outer = fit_spline(outer_pts, smooth=smooth_outer, num=num_points, closed=True)

    inner_mask = mask.copy()
    for rad in [erode_radius, max(1, erode_radius // 2), 1]:
        inner_mask = morphology.binary_erosion(mask, morphology.disk(rad))
        inner_mask = largest_component(inner_mask)
        if inner_mask.any():
            break
    inner_pts = extract_contour(inner_mask)
    inner = fit_spline(inner_pts, smooth=smooth_inner, num=num_points, closed=True)

    if outer.size and inner.size and outer.shape == inner.shape:
        centerline = (outer + inner) / 2.0
    else:
        centerline = centerline_from_mask(mask)
    return SplineSet(outer=outer, inner=inner, centerline=centerline)


def centerline_length(centerline: np.ndarray) -> float:
    if centerline.shape[0] < 2:
        return 0.0
    diffs = centerline[1:] - centerline[:-1]
    length = float(np.sum(np.linalg.norm(diffs, axis=1)))
    if np.linalg.norm(centerline[0] - centerline[-1]) > 1e-3:
        length += float(np.linalg.norm(centerline[0] - centerline[-1]))
    return length


def project_points_to_centerline(
    points: np.ndarray,
    centerline: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Project points onto a polyline centerline.

    Returns:
        s: arc-length coordinate along the centerline.
        t: signed offset from the centerline (normal direction per segment).
    """
    if centerline.shape[0] < 2:
        return np.zeros(len(points)), np.zeros(len(points))
    if np.linalg.norm(centerline[0] - centerline[-1]) > 1e-3:
        centerline = np.vstack([centerline, centerline[0]])
    segs = centerline[1:] - centerline[:-1]
    seg_len = np.linalg.norm(segs, axis=1)
    seg_len[seg_len == 0] = 1e-6
    seg_dir = segs / seg_len[:, None]
    cum_len = np.concatenate([[0.0], np.cumsum(seg_len)])

    s_vals: List[float] = []
    t_vals: List[float] = []
    for p in points:
        diffs = p - centerline[:-1]
        proj = np.sum(diffs * seg_dir, axis=1)
        t = np.clip(proj, 0.0, seg_len)
        proj_pts = centerline[:-1] + seg_dir * t[:, None]
        d2 = np.sum((proj_pts - p) ** 2, axis=1)
        idx = int(np.argmin(d2))
        closest = proj_pts[idx]
        normal = np.array([-seg_dir[idx][1], seg_dir[idx][0]])
        sign = np.sign(np.dot(p - closest, normal))
        s_vals.append(float(cum_len[idx] + t[idx]))
        t_vals.append(float(sign * np.sqrt(d2[idx])))
    return np.array(s_vals), np.array(t_vals)


def estimate_geometry(
    mask: np.ndarray,
    spacing_scale: float = 1.05,
    radius_scale: float = 0.45,
) -> GeometryEstimate:
    if mask.ndim != 2:
        raise ValueError("Mask must be 2D")
    dist = ndimage.distance_transform_edt(mask)
    if not np.any(dist):
        raise ValueError("No mask coverage for geometry estimate")
    thickness = float(np.median(dist[dist > 0]) * 2.0)
    spacing = thickness * spacing_scale
    radius = thickness * radius_scale
    return GeometryEstimate(thickness_px=thickness, spacing_px=spacing, radius_px=radius)
