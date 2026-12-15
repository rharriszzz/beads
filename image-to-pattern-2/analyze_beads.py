#!/usr/bin/env python3
"""Analyze a bead image without any beads.pov knowledge."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from image_to_pattern import bead_detect
from image_to_pattern import color_clustering
from image_to_pattern import layout
from image_to_pattern import lattice
from image_to_pattern import matching
from image_to_pattern import segmentation
from image_to_pattern import sequence_infer


def choose_mask(
    s_channel: np.ndarray,
    v_channel: np.ndarray,
    gray: np.ndarray,
) -> Tuple[segmentation.MaskResult, str, dict]:
    mask_var = segmentation.mask_from_s_variation(s_channel)
    mask_sv = segmentation.mask_from_sv_variation(s_channel, v_channel)
    mask_sat = segmentation.mask_from_s_threshold(s_channel)
    mask_edge = segmentation.mask_from_v_edges(v_channel)
    mask_bright = segmentation.mask_from_brightness(gray)

    def score_mask(mask: np.ndarray) -> float:
        ratio = mask.mean()
        if ratio < 0.01 or ratio > 0.6:
            return 0.0
        try:
            geom_local = segmentation.estimate_geometry(mask)
            centers_local = bead_detect.detect_bead_centers(mask, spacing_px=geom_local.spacing_px)
            return float(len(centers_local))
        except Exception:
            return 0.0

    scores = [
        (score_mask(mask_var.mask), "variation", mask_var),
        (score_mask(mask_sv.mask), "sv-variation", mask_sv),
        (score_mask(mask_sat.mask), "s-threshold", mask_sat),
        (score_mask(mask_edge.mask), "v-edges", mask_edge),
        (score_mask(mask_bright.mask), "brightness", mask_bright),
    ]
    scores.sort(key=lambda x: x[0], reverse=True)
    best_score, best_name, best_mask = scores[0]
    return best_mask, best_name, {
        "variation": mask_var,
        "sv-variation": mask_sv,
        "s-threshold": mask_sat,
        "v-edges": mask_edge,
        "brightness": mask_bright,
    }


def normalize_to_uint8(values: np.ndarray) -> np.ndarray:
    arr = values.astype(np.float32)
    minv = float(arr.min())
    maxv = float(arr.max())
    if maxv - minv < 1e-8:
        return np.zeros_like(arr, dtype=np.uint8)
    scaled = (arr - minv) / (maxv - minv)
    return np.clip(scaled * 255.0, 0, 255).astype(np.uint8)


def draw_overlay(
    img_rgb: np.ndarray,
    centers: List[Tuple[float, float]],
    labels: List[Optional[int]],
    splines: segmentation.SplineSet,
    cluster_colors_rgb: Optional[np.ndarray],
    outpath: Path,
) -> None:
    img = Image.fromarray(img_rgb)
    draw = ImageDraw.Draw(img)

    def draw_path(points: np.ndarray, color: Tuple[int, int, int]) -> None:
        if points.size == 0:
            return
        path = [(float(x), float(y)) for x, y in points]
        draw.line(path, fill=color, width=2)

    draw_path(splines.outer, (255, 0, 255))
    draw_path(splines.inner, (0, 255, 255))
    draw_path(splines.centerline, (255, 255, 0))

    for (x, y), label in zip(centers, labels):
        r = 3
        if label is None or cluster_colors_rgb is None or label >= len(cluster_colors_rgb):
            color = (220, 220, 220)
        else:
            rgb = (cluster_colors_rgb[label] * 255).astype(int)
            color = tuple(int(v) for v in rgb)
        draw.ellipse((x - r, y - r, x + r, y + r), outline=color, width=1)

    img.save(outpath)


def draw_splines(
    size: Tuple[int, int],
    splines: segmentation.SplineSet,
    outpath: Path,
) -> None:
    img = Image.new("RGB", size, (0, 0, 0))
    draw = ImageDraw.Draw(img)

    def draw_path(points: np.ndarray, color: Tuple[int, int, int]) -> None:
        if points.size == 0:
            return
        path = [(float(x), float(y)) for x, y in points]
        draw.line(path, fill=color, width=2)

    draw_path(splines.outer, (255, 0, 255))
    draw_path(splines.inner, (0, 255, 255))
    draw_path(splines.centerline, (255, 255, 0))
    img.save(outpath)


def draw_centers(
    size: Tuple[int, int],
    centers: List[Tuple[float, float]],
    reliable_mask: np.ndarray,
    outpath: Path,
) -> None:
    img = Image.new("RGB", size, (0, 0, 0))
    draw = ImageDraw.Draw(img)
    for (x, y), ok in zip(centers, reliable_mask):
        r = 3
        color = (0, 255, 0) if ok else (255, 0, 0)
        draw.ellipse((x - r, y - r, x + r, y + r), outline=color, width=1)
    img.save(outpath)


def median_nearest_neighbor(points: List[Tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    pts = np.array(points, dtype=float)
    dists = []
    for i, p in enumerate(pts):
        diff = pts - p
        dist = np.linalg.norm(diff, axis=1)
        dist[i] = np.inf
        dists.append(np.min(dist))
    return float(np.median(dists))


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze bead images without pattern knowledge.")
    parser.add_argument("--image", required=True, type=Path, help="Input image")
    parser.add_argument(
        "--outdir",
        type=Path,
        default=Path("image-to-pattern-2/debug-output"),
        help="Output directory",
    )
    parser.add_argument("--beads-per-row", type=float, default=6.5)
    parser.add_argument("--edge-factor", type=float, default=0.7)
    parser.add_argument("--colors", type=int, default=0)
    parser.add_argument("--max-colors", type=int, default=6)
    parser.add_argument("--max-period", type=int, default=200)
    args = parser.parse_args()

    img = Image.open(args.image).convert("RGB")
    img_rgb = np.array(img)
    img_hsv = np.array(img.convert("HSV"))
    s_channel = img_hsv[:, :, 1]
    v_channel = img_hsv[:, :, 2]
    gray = np.array(img.convert("L"))

    mask_res, mask_name, all_masks = choose_mask(s_channel, v_channel, gray)
    splines = segmentation.splines_from_mask(mask_res.mask)
    geom = segmentation.estimate_geometry(mask_res.mask)
    dist = ndimage.distance_transform_edt(mask_res.mask)

    spacing_used = geom.spacing_px
    spacing_est = bead_detect.estimate_spacing_from_mask(mask_res.mask)
    detected = bead_detect.detect_bead_centers(mask_res.mask, spacing_px=spacing_used)
    centers = [b.center for b in detected]
    if spacing_est > 0 and len(centers) < 10:
        retry = bead_detect.detect_bead_centers(mask_res.mask, spacing_px=spacing_est)
        if len(retry) > len(centers):
            detected = retry
            centers = [b.center for b in detected]
            spacing_used = spacing_est

    print(
        f"mask={mask_name} ratio={mask_res.mask.mean():.4f} centers={len(centers)} "
        f"spacing≈{spacing_used:.2f}"
    )
    if not centers:
        raise SystemExit("No bead centers detected.")

    edge_dist = []
    for x, y in centers:
        xi = int(np.clip(round(x), 0, dist.shape[1] - 1))
        yi = int(np.clip(round(y), 0, dist.shape[0] - 1))
        edge_dist.append(dist[yi, xi])
    edge_dist = np.array(edge_dist)
    median_edge = float(np.median(edge_dist)) if edge_dist.size else 0.0
    reliable_mask = edge_dist >= args.edge_factor * median_edge
    if reliable_mask.sum() == 0:
        reliable_mask = np.ones_like(reliable_mask, dtype=bool)

    colors_rgb = color_clustering.sample_bead_colors(
        img_rgb, centers, radius=max(1.0, geom.radius_px * 0.6)
    )
    reliable_colors = colors_rgb[reliable_mask]
    if reliable_colors.size == 0:
        reliable_colors = colors_rgb

    if args.colors > 0:
        cluster = color_clustering.cluster_colors(reliable_colors, args.colors)
        num_colors = args.colors
    else:
        cluster, num_colors = color_clustering.cluster_colors_auto(
            reliable_colors, max_k=args.max_colors
        )

    colors_lab_all = color_clustering.colors_to_lab(colors_rgb)
    labels_all = color_clustering.assign_clusters(colors_lab_all, cluster.centers)
    labels: List[Optional[int]] = [
        int(lab) if ok else None for ok, lab in zip(reliable_mask, labels_all)
    ]

    centerline_len = segmentation.centerline_length(splines.centerline)
    nbeads = max(1, int(round(centerline_len / spacing_used)))
    row_lengths = layout.row_lengths_for_beads(nbeads, beads_per_row=args.beads_per_row)

    s_vals, _ = segmentation.project_points_to_centerline(
        np.array(centers, dtype=float), splines.centerline
    )
    seq_center = matching.assign_sequence_indices(
        s_vals,
        labels,
        nbeads,
        centerline_len,
    )
    period_center, score_center = sequence_infer.estimate_period_from_matches(
        seq_center, max_period=min(args.max_period, max(1, nbeads // 2))
    )
    best_seq = seq_center
    best_method = "centerline"
    best_period = period_center
    best_score = score_center
    best_observed = sum(1 for v in seq_center if v is not None)

    for flip_rows in (False, True):
        for flip_cols in (False, True):
            for row_offset in (0.0, 0.5, -0.5):
                seq_lattice = matching.assign_sequence_indices_lattice(
                    np.array(centers, dtype=float),
                    labels,
                    spacing_used,
                    row_lengths,
                    flip_rows=flip_rows,
                    flip_cols=flip_cols,
                    row_offset=row_offset,
                )
                period, score = sequence_infer.estimate_period_from_matches(
                    seq_lattice, max_period=min(args.max_period, max(1, nbeads // 2))
                )
                observed = sum(1 for v in seq_lattice if v is not None)
                if score > best_score or (score == best_score and observed > best_observed):
                    best_seq = seq_lattice
                    best_method = f"lattice r{int(flip_rows)} c{int(flip_cols)} o{row_offset:+.1f}"
                    best_period = period
                    best_score = score
                    best_observed = observed

    pattern = sequence_infer.infer_pattern(best_seq, best_period)
    filled = sequence_infer.fill_sequence_with_pattern(best_seq, pattern)
    dirs = lattice.principal_directions(np.array(centers, dtype=float), spacing=spacing_used)
    if dirs.angles:
        print("Principal directions (deg):", [round(np.degrees(a), 1) for a in dirs.angles])

    print(
        f"nbeads≈{nbeads} colors={num_colors} method={best_method} "
        f"period={best_period} score={best_score:.3f} observed={best_observed}"
    )

    args.outdir.mkdir(parents=True, exist_ok=True)
    for name, mask in all_masks.items():
        Image.fromarray((mask.mask.astype(np.uint8) * 255)).save(args.outdir / f"mask-{name}.png")
        Image.fromarray(normalize_to_uint8(mask.score)).save(args.outdir / f"mask-{name}-score.png")
    Image.fromarray((mask_res.mask.astype(np.uint8) * 255)).save(args.outdir / "mask.png")
    Image.fromarray(normalize_to_uint8(dist)).save(args.outdir / "distance.png")
    draw_splines(img.size, splines, args.outdir / "splines.png")
    draw_centers(img.size, centers, reliable_mask, args.outdir / "centers.png")
    draw_overlay(
        img_rgb,
        centers,
        labels,
        splines,
        color_clustering.lab_to_rgb(cluster.centers) if cluster.centers.size else None,
        args.outdir / "overlay.png",
    )

    nn_spacing = median_nearest_neighbor(centers)
    output = {
        "mask": mask_name,
        "mask_ratio": float(mask_res.mask.mean()),
        "spacing_px": float(spacing_used),
        "spacing_est_px": float(spacing_est),
        "nbeads": int(nbeads),
        "num_colors": int(num_colors),
        "mapping": best_method,
        "period": int(best_period),
        "period_score": float(best_score),
        "observed": int(best_observed),
        "centerline_length_px": float(centerline_len),
        "median_nn_spacing_px": float(nn_spacing),
        "edge_distance": {
            "min": float(edge_dist.min()) if edge_dist.size else 0.0,
            "median": float(median_edge),
            "max": float(edge_dist.max()) if edge_dist.size else 0.0,
            "reliable_count": int(reliable_mask.sum()),
            "total": int(len(reliable_mask)),
        },
        "pattern": pattern,
        "sequence": [(-1 if v is None else int(v)) for v in best_seq],
        "filled_sequence": [int(v) for v in filled],
        "cluster_centers_lab": cluster.centers.tolist() if cluster.centers.size else [],
    }
    (args.outdir / "results.json").write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
