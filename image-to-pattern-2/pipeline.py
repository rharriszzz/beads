#!/usr/bin/env python3
"""S-channel variation segmentation, spline extraction, and spacing estimation."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable, List, Tuple

import networkx as nx
import numpy as np
from PIL import Image
from PIL import ImageDraw
from scipy import ndimage
from scipy.interpolate import splprep, splev
from skimage import measure, morphology


def normalize(img: np.ndarray) -> np.ndarray:
    img = img.astype(np.float32)
    minv = float(img.min())
    maxv = float(img.max())
    if maxv - minv < 1e-8:
        return np.zeros_like(img, dtype=np.float32)
    return (img - minv) / (maxv - minv)


def local_variance(img: np.ndarray, size: int) -> np.ndarray:
    mean = ndimage.uniform_filter(img, size=size)
    mean_sq = ndimage.uniform_filter(img ** 2, size=size)
    var = mean_sq - mean ** 2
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
    G = nx.Graph()
    for idx, (r, c) in enumerate(coords):
        G.add_node(idx, pos=(c, r))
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
    for (r, c), idx in id_for.items():
        for dr, dc in neighbors:
            nr, nc = r + dr, c + dc
            nid = id_for.get((nr, nc))
            if nid is not None:
                G.add_edge(idx, nid, weight=1.0)
    start = next(iter(G.nodes))
    far1 = max(nx.single_source_dijkstra_path_length(G, start).items(), key=lambda x: x[1])[0]
    far2 = max(nx.single_source_dijkstra_path_length(G, far1).items(), key=lambda x: x[1])[0]
    path_nodes = nx.shortest_path(G, far1, far2)
    coords_ordered = np.array([G.nodes[n]["pos"] for n in path_nodes])
    return coords_ordered


def compute_mask_from_s_variation(
    s_channel: np.ndarray,
    variance_window: int,
    grad_weight: float,
    morph_radius: int,
    min_size: int,
) -> Tuple[np.ndarray, np.ndarray, float]:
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
    return mask, score, float(thr)


def unwrap_strip(
    img: np.ndarray,
    mask: np.ndarray,
    centerline: np.ndarray,
    strip_height: int,
    strip_width: int,
) -> np.ndarray:
    h, w = img.shape
    if centerline.shape[0] < 2:
        return np.zeros((strip_height, strip_width), dtype=np.float32)
    tck, _ = splprep(centerline.T, s=5.0, per=False)
    us = np.linspace(0, 1, strip_width)
    coords = np.stack(splev(us, tck), axis=1)
    derivs = np.stack(splev(us, tck, der=1), axis=1)
    normals = []
    for dx, dy in derivs:
        norm = np.hypot(dx, dy)
        if norm == 0:
            normals.append((0.0, 0.0))
        else:
            normals.append((-dy / norm, dx / norm))
    normals = np.array(normals)
    dt = ndimage.distance_transform_edt(mask)
    widths = []
    for (x, y) in coords:
        xi = int(np.clip(round(x), 0, w - 1))
        yi = int(np.clip(round(y), 0, h - 1))
        widths.append(dt[yi, xi])
    widths = np.array(widths)
    max_width = np.percentile(widths, 90) if widths.size else 0.0
    strip = np.zeros((strip_height, strip_width), dtype=np.float32)
    for i in range(strip_width):
        cx, cy = coords[i]
        nx, ny = normals[i]
        halfw = min(max_width, widths[i])
        for j in range(strip_height):
            frac = (j / (strip_height - 1)) * 2 - 1
            offset = frac * halfw
            sx = cx + nx * offset
            sy = cy + ny * offset
            strip[j, i] = ndimage.map_coordinates(img, [[sy], [sx]], order=1, mode="nearest")[0]
    return strip


def fft_peaks(fft_mag: np.ndarray, topk: int, exclude_radius: int) -> List[Tuple[int, int, float]]:
    h, w = fft_mag.shape
    cy, cx = h // 2, w // 2
    mask = np.ones_like(fft_mag, dtype=bool)
    yy, xx = np.ogrid[:h, :w]
    mask[(yy - cy) ** 2 + (xx - cx) ** 2 <= exclude_radius ** 2] = False
    vals = fft_mag.copy()
    vals[~mask] = 0
    flat_idx = np.argpartition(vals.ravel(), -topk)[-topk:]
    peaks = []
    for idx in flat_idx:
        y, x = np.unravel_index(idx, vals.shape)
        peaks.append((int(y), int(x), float(vals[y, x])))
    peaks.sort(key=lambda p: p[2], reverse=True)
    return peaks


def describe_spacing(
    peaks: Iterable[Tuple[int, int, float]],
    shape: Tuple[int, int],
) -> List[str]:
    h, w = shape
    cy, cx = h // 2, w // 2
    desc = []
    for y, x, val in peaks:
        dy = y - cy
        dx = x - cx
        if dx == 0 and dy == 0:
            continue
        fx = dx / w
        fy = dy / h
        freq_mag = np.hypot(fx, fy)
        spacing = 1.0 / freq_mag if freq_mag > 1e-8 else 0.0
        desc.append(
            f"peak ({dy:+d},{dx:+d}) mag={val:.3f} spacing={spacing:.2f}px"
        )
    return desc


def process_image(
    img_path: Path,
    outdir: Path,
    variance_window: int,
    grad_weight: float,
    morph_radius: int,
    min_size: int,
    erode_radius: int,
    strip_height: int,
    strip_width: int,
    fft_topk: int,
):
    img_rgb = np.array(Image.open(img_path).convert("RGB"))
    img_hsv = np.array(Image.open(img_path).convert("HSV"))
    s = img_hsv[:, :, 1]

    mask, score, thr = compute_mask_from_s_variation(
        s,
        variance_window=variance_window,
        grad_weight=grad_weight,
        morph_radius=morph_radius,
        min_size=min_size,
    )

    outer_pts = extract_contour(mask)
    outer_spline = fit_spline(outer_pts, smooth=20.0, num=500, closed=True)

    inner_mask = mask.copy()
    for rad in [erode_radius, max(1, erode_radius // 2), 1]:
        inner_mask = morphology.binary_erosion(mask, morphology.disk(rad))
        inner_mask = largest_component(inner_mask)
        if inner_mask.any():
            break
    inner_pts = extract_contour(inner_mask)
    inner_spline = fit_spline(inner_pts, smooth=20.0, num=500, closed=True)

    skel = morphology.skeletonize(mask)
    center_pts = skeleton_longest_path(skel)
    center_spline = fit_spline(center_pts, smooth=5.0, num=400, closed=False)

    strip = unwrap_strip(
        s.astype(np.float32),
        mask,
        center_pts,
        strip_height=strip_height,
        strip_width=strip_width,
    )
    wy = np.hanning(strip.shape[0])
    wx = np.hanning(strip.shape[1])
    window = wy[:, None] * wx[None, :]
    fft = np.fft.fftshift(np.fft.fft2(strip * window))
    mag = np.log1p(np.abs(fft))
    mag_norm = normalize(mag)
    peaks = fft_peaks(mag_norm, topk=fft_topk, exclude_radius=5)

    outdir.mkdir(parents=True, exist_ok=True)
    stem = img_path.stem
    Image.fromarray((mask.astype(np.uint8) * 255)).save(outdir / f"{stem}-mask.png")
    Image.fromarray((normalize(score) * 255).astype(np.uint8)).save(
        outdir / f"{stem}-s-variation.png"
    )
    Image.fromarray(np.clip(strip, 0, 255).astype(np.uint8)).save(
        outdir / f"{stem}-strip.png"
    )
    Image.fromarray((mag_norm * 255).astype(np.uint8)).save(
        outdir / f"{stem}-fft.png"
    )
    skel_img = np.zeros_like(mask, dtype=np.uint8)
    skel_img[skel] = 255
    Image.fromarray(skel_img).save(outdir / f"{stem}-skeleton.png")

    overlay = Image.fromarray(img_rgb)
    draw = ImageDraw.Draw(overlay)
    if outer_spline.size:
        draw.line([tuple(p) for p in outer_spline], fill=(255, 0, 255), width=2)
    if inner_spline.size:
        draw.line([tuple(p) for p in inner_spline], fill=(0, 255, 255), width=2)
    if center_spline.size:
        draw.line([tuple(p) for p in center_spline], fill=(255, 255, 0), width=1)
    overlay.save(outdir / f"{stem}-splines.png")

    print(f"S-variation threshold: {thr:.4f}, mask ratio: {mask.mean():.4f}")
    for line in describe_spacing(peaks, mag_norm.shape):
        print(line)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Segment beads via S-channel spatial variation and estimate spacing."
    )
    parser.add_argument("--image", required=True, type=Path, help="Input image")
    parser.add_argument(
        "--outdir",
        type=Path,
        default=Path("image-to-pattern-2/debug-output"),
        help="Output directory",
    )
    parser.add_argument("--variance-window", type=int, default=11)
    parser.add_argument("--grad-weight", type=float, default=0.6)
    parser.add_argument("--morph-radius", type=int, default=3)
    parser.add_argument("--min-size", type=int, default=2000)
    parser.add_argument("--erode-radius", type=int, default=5)
    parser.add_argument("--strip-height", type=int, default=128)
    parser.add_argument("--strip-width", type=int, default=512)
    parser.add_argument("--fft-topk", type=int, default=8)
    args = parser.parse_args()
    process_image(
        args.image,
        args.outdir,
        variance_window=args.variance_window,
        grad_weight=args.grad_weight,
        morph_radius=args.morph_radius,
        min_size=args.min_size,
        erode_radius=args.erode_radius,
        strip_height=args.strip_height,
        strip_width=args.strip_width,
        fft_topk=args.fft_topk,
    )


if __name__ == "__main__":
    main()
