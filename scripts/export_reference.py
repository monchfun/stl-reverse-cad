#!/usr/bin/env python3
"""Export raw section loops as a measurement/handoff package for downstream modellers.

Unlike mesh_sections.py (which fits lines/arcs and prints analysis), this keeps the
actual ordered section rings.  That is the form a downstream parametric modeller can turn into sketch
splines/lofts or a 2D reference sheet without trusting an arc approximation.  The JSON also carries the envelope and (for Z slices) the major
horizontal levels, so it is a compact measurement dossier as well.

# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "trimesh", "shapely", "scipy", "networkx", "rtree"]
# ///
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from _common import (
    PLANE_AXES,
    horizontal_levels,
    load_mesh,
    section_polygons,
    suggested_section_heights,
    write_json,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh")
    parser.add_argument("--axis", choices=("x", "y", "z"), default="z")
    parser.add_argument("--at", action="append", type=float, default=[], help="slice coordinate (repeatable)")
    parser.add_argument("--auto", action="store_true",
                        help="for --axis z, add midpoints between major horizontal levels")
    parser.add_argument("--out", required=True, help="JSON handoff file")
    parser.add_argument("--svg-dir", default=None,
                        help="optional: also write one SVG per slice (useful as a 2D reference sheet)")
    args = parser.parse_args()

    mesh = load_mesh(args.mesh)
    heights = list(args.at)
    levels = horizontal_levels(mesh)
    if args.axis == "z" and (args.auto or not heights):
        heights.extend(suggested_section_heights(levels))
    heights = sorted(set(round(float(h), 6) for h in heights))
    if not heights:
        raise SystemExit("no slice heights: pass --at VALUE (or --auto for Z slices)")

    u_idx, v_idx = PLANE_AXES[args.axis]
    axis_names = "xyz"
    payload = {
        "mesh": str(Path(args.mesh).resolve()),
        "units": "assumed mm; STL carries no units",
        "axis": args.axis,
        "plane_coordinates": [axis_names[u_idx], axis_names[v_idx]],
        "bbox": [[round(float(v), 5) for v in row] for row in mesh.bounds],
        "extents": [round(float(v), 5) for v in mesh.extents],
        "volume": round(float(mesh.volume), 4),
        "area": round(float(mesh.area), 4),
        "horizontal_levels": levels if args.axis == "z" else [],
        "slices": [],
    }

    for value in heights:
        groups = section_polygons(mesh, args.axis, value)
        slice_data = {"at": value, "polygons": []}
        for group in groups:
            def pack(points):
                arr = np.asarray(points, dtype=float)
                return [[round(float(p[0]), 5), round(float(p[1]), 5)] for p in arr]

            outer = np.asarray(group["outer"], dtype=float)
            outer_area = 0.5 * abs(float(np.sum(outer[:, 0] * np.roll(outer[:, 1], -1) - outer[:, 1] * np.roll(outer[:, 0], -1))))
            hole_pack = []
            for hole in group["holes"]:
                h = np.asarray(hole, dtype=float)
                hole_pack.append({
                    "area": round(0.5 * abs(float(np.sum(h[:, 0] * np.roll(h[:, 1], -1) - h[:, 1] * np.roll(h[:, 0], -1)))), 4),
                    "points": pack(h),
                })
            slice_data["polygons"].append({
                "outer": {
                    "area": round(outer_area, 4),
                    "points": pack(outer),
                },
                "holes": hole_pack,
            })
        payload["slices"].append(slice_data)

    write_json(args.out, payload)
    total_loops = sum(1 + len(p["holes"]) for s in payload["slices"] for p in s["polygons"])
    print(f"wrote {args.out}: {len(heights)} slice(s), {total_loops} loop(s), "
          f"{sum(len(p['outer']['points']) + sum(len(h['points']) for h in p['holes']) for s in payload['slices'] for p in s['polygons'])} points")

    if args.svg_dir:
        svg_dir = Path(args.svg_dir)
        svg_dir.mkdir(parents=True, exist_ok=True)
        for slice_data in payload["slices"]:
            all_pts = [p for polygon in slice_data["polygons"] for p in polygon["outer"]["points"]]
            if not all_pts:
                continue
            xs = [p[0] for p in all_pts]
            ys = [p[1] for p in all_pts]
            xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
            pad = max(0.02, 0.02 * max(xmax - xmin, ymax - ymin))
            w = xmax - xmin + 2 * pad
            h = ymax - ymin + 2 * pad
            lines = [
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xmin-pad:.4f} {-(ymax+pad):.4f} {w:.4f} {h:.4f}">',
                f'<g transform="scale(1,-1)" fill="none" stroke-width="0.05" stroke="black">',
            ]
            for polygon in slice_data["polygons"]:
                for points, color in [(polygon["outer"]["points"], "black")] + [(h["points"], "red") for h in polygon["holes"]]:
                    d = " ".join(f'{"M" if i == 0 else "L"}{p[0]:.4f},{p[1]:.4f}' for i, p in enumerate(points)) + " Z"
                    lines.append(f'<path d="{d}" stroke="{color}"/>')
            lines.append("</g></svg>")
            (svg_dir / f"{args.axis}_{slice_data['at']:.4f}.svg").write_text("\n".join(lines) + "\n")
        print(f"wrote SVG sheets to {svg_dir}")


if __name__ == "__main__":
    main()
