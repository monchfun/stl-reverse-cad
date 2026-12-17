#!/usr/bin/env python3
"""Slice a mesh and fit lines / circular arcs to every section loop.

Use mid-feature heights for layer profiles and vertical planes (x or y) for
thickness and fillet-radius measurements.  Fitted primitives are a hypothesis:
inspect the loops, residuals, and the positions before using them as CAD
dimensions.  The output JSON keeps every segment (start/through/end, center,
radius, sweep, fit error) and a whole-loop circle fit.

# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "trimesh", "shapely", "scipy", "networkx", "rtree"]
# ///
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from _common import (
    PLANE_AXES,
    horizontal_levels,
    load_mesh,
    loop_report,
    section_polygons,
    suggested_section_heights,
    write_json,
)


def segment_text(seg: dict) -> str:
    if seg["kind"] == "line":
        return (f"line ({seg['start'][0]:.4f},{seg['start'][1]:.4f}) -> "
                f"({seg['end'][0]:.4f},{seg['end'][1]:.4f}) L={seg['length']:.4f} "
                f"a={seg['angle_deg']:.2f}deg err={seg['fit_error']:.4f}")
    return (f"arc ({seg['start'][0]:.4f},{seg['start'][1]:.4f}) -> "
            f"({seg['end'][0]:.4f},{seg['end'][1]:.4f}) R={seg['radius']:.4f} "
            f"C=({seg['center'][0]:.4f},{seg['center'][1]:.4f}) sweep={seg['sweep_deg']:.2f}deg "
            f"err={seg['fit_error']:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", help="input triangle mesh (STL/OBJ/PLY/...)")
    parser.add_argument("--axis", choices=("x", "y", "z"), default="z",
                        help="slice plane normal (default z: horizontal sections)")
    parser.add_argument("--at", action="append", type=float, default=[],
                        help="slice plane coordinate (repeatable); for --axis z, defaults to --auto")
    parser.add_argument("--auto", action="store_true",
                        help="for --axis z, add midpoints between major horizontal levels")
    parser.add_argument("--tolerance", type=float, default=0.012,
                        help="max fit error for an accepted line/arc (mm)")
    parser.add_argument("--simplify", type=float, default=0.008,
                        help="Ramer-Douglas-Peucker simplification tolerance before fitting (mm)")
    parser.add_argument("--circle-tolerance", type=float, default=0.02,
                        help="max radial residual for calling a whole loop a circle (mm)")
    parser.add_argument("--json-out", default=None, help="write full sections/segments to JSON")
    parser.add_argument("--out", default=None, help="write the summary to Markdown")
    parser.add_argument("--verbose", action="store_true", help="print every fitted segment")
    args = parser.parse_args()

    mesh = load_mesh(args.mesh)
    # Only horizontal face planes can make a Z section degenerate; rounded
    # surfaces contribute dense vertex Z values that are harmless.
    face_z = [item["z"] for item in horizontal_levels(mesh)] if args.axis == "z" else []

    heights = list(args.at)
    if args.axis == "z" and (args.auto or not heights):
        levels = horizontal_levels(mesh)
        auto = suggested_section_heights(levels)
        heights.extend(auto)
        if not heights:
            # generic fallback: three interior heights
            zmin, zmax = float(mesh.bounds[0][2]), float(mesh.bounds[1][2])
            heights = [round(zmin + (zmax - zmin) * t, 4) for t in (0.25, 0.5, 0.75)]
    heights = sorted(set(round(float(h), 6) for h in heights))
    if not heights:
        raise SystemExit("no slice heights: pass --at VALUE (for x/y) or use --auto/--at with z")

    result = {
        "mesh": str(Path(args.mesh).resolve()),
        "axis": args.axis,
        "plane_coordinates": ["xyz"[PLANE_AXES[args.axis][0]], "xyz"[PLANE_AXES[args.axis][1]]],
        "fit": {
            "tolerance": args.tolerance,
            "simplify_tolerance": args.simplify,
            "circle_tolerance": args.circle_tolerance,
        },
        "slices": [],
    }

    for value in heights:
        near_vertex = bool(any(abs(level_z - value) < 1e-4 for level_z in face_z))
        polygons = section_polygons(mesh, args.axis, value)
        slice_data = {
            "at": value,
            "near_vertex_plane": near_vertex,
            "polygons": [],
        }
        outer_area = 0.0
        total_segments = 0
        for polygon in polygons:
            outer = loop_report(polygon["outer"], args.tolerance, args.simplify, args.circle_tolerance)
            holes = [
                loop_report(hole, args.tolerance, args.simplify, args.circle_tolerance)
                for hole in polygon["holes"]
            ]
            outer_area += outer["area"] - sum(h["area"] for h in holes)
            total_segments += outer["segment_count"] + sum(h["segment_count"] for h in holes)
            slice_data["polygons"].append({"outer": outer, "holes": holes})
        slice_data["net_area"] = round(outer_area, 4)
        slice_data["segment_count"] = total_segments
        result["slices"].append(slice_data)

    lines = []
    lines.append(f"# Mesh sections ({args.axis}-normal): {Path(args.mesh).name}\n")
    lines.append(f"- Plane coordinates (u,v): {result['plane_coordinates']}")
    lines.append(f"- Fit: tolerance={args.tolerance}, simplify={args.simplify}, circle_tolerance={args.circle_tolerance}")
    lines.append("- Fitted primitives are hypotheses; confirm with nested sections/overall residuals.\n")
    for slice_data in result["slices"]:
        lines.append(f"## {args.axis} = {slice_data['at']:.4f}\n")
        if slice_data["near_vertex_plane"]:
            lines.append("**Warning:** this plane coincides with a mesh vertex coordinate; "
                         "the section can be degenerate. Prefer a height slightly away from feature planes.\n")
        if not slice_data["polygons"]:
            lines.append("No section loops at this height.\n")
            continue
        lines.append(f"- Net area: {slice_data['net_area']:.4f}; polygons: {len(slice_data['polygons'])}; "
                     f"fitted segments: {slice_data['segment_count']}")
        for p_index, polygon in enumerate(slice_data["polygons"]):
            outer = polygon["outer"]
            label = f"polygon {p_index + 1} outer"
            if outer["is_circle"]:
                c = outer["circle_fit"]
                label += f" [circle R={c['radius']:.4f} at ({c['center'][0]:.4f},{c['center'][1]:.4f})]"
            lines.append(f"  - {label}: area={outer['area']:.4f} bbox={[round(v, 4) for v in outer['bbox']]} "
                         f"segments={outer['segment_count']}")
            for h_index, hole in enumerate(polygon["holes"]):
                h_label = f"polygon {p_index + 1} hole {h_index + 1}"
                if hole["is_circle"]:
                    c = hole["circle_fit"]
                    h_label += f" [circle R={c['radius']:.4f} at ({c['center'][0]:.4f},{c['center'][1]:.4f})]"
                lines.append(f"    - {h_label}: area={hole['area']:.4f} bbox={[round(v, 4) for v in hole['bbox']]} "
                             f"segments={hole['segment_count']}")
            if args.verbose:
                for seg in outer["segments"]:
                    lines.append(f"      {segment_text(seg)}")
                for h_index, hole in enumerate(polygon["holes"]):
                    lines.append(f"    hole {h_index + 1}:")
                    for seg in hole["segments"]:
                        lines.append(f"      {segment_text(seg)}")
        lines.append("")

    text = "\n".join(lines) + "\n"
    print(text)
    if args.json_out:
        write_json(args.json_out, result)
    if args.out:
        Path(args.out).write_text(text)


if __name__ == "__main__":
    main()
