#!/usr/bin/env python3
"""Inspect a triangle mesh before reverse-engineering its dimensions.

Reports envelope, volume, mass properties, connected components, watertight
status, horizontal feature levels and suggested section heights.  Units are
whatever the mesh numbers are; STL itself is unitless.

# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "trimesh", "scipy", "networkx", "rtree"]
# ///
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from _common import (
    all_components,
    element_summary,
    horizontal_levels,
    load_mesh,
    mesh_summary,
    solid_components,
    suggested_section_heights,
    write_json,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", help="input triangle mesh (STL/OBJ/PLY/...)")
    parser.add_argument("--json-out", default=None, help="write the full inspection to JSON")
    parser.add_argument("--out", default=None, help="write a Markdown summary")
    parser.add_argument("--z-tol", type=float, default=1e-3, help="Z clustering tolerance for horizontal faces (mm)")
    parser.add_argument(
        "--level-area-fraction",
        type=float,
        default=0.005,
        help="a horizontal level is 'major' when its area is at least this fraction of the largest level",
    )
    parser.add_argument("--min-component-volume", type=float, default=1e-3,
                        help="components with |volume| below this are reported as slivers")
    parser.add_argument("--max-components", type=int, default=25,
                        help="report at most this many solid components in Markdown/stdout (0 = all; JSON always has all)")
    parser.add_argument("--levels", choices=("major", "all"), default="major",
                        help="which horizontal levels to show in Markdown/stdout (JSON always has all)")
    parser.add_argument("--max-levels", type=int, default=40,
                        help="cap on horizontal levels shown in Markdown/stdout (0 = all)")
    args = parser.parse_args()

    mesh = load_mesh(args.mesh)
    summary = mesh_summary(mesh)
    components_raw = all_components(mesh)
    solids, slivers = solid_components(mesh, args.min_component_volume)
    levels = horizontal_levels(mesh, args.z_tol, args.level_area_fraction)
    suggested = suggested_section_heights(levels)
    tiny = element_summary(mesh)

    data = {
        "mesh": str(Path(args.mesh).resolve()),
        "units": "unassumed; verify against the task (mm assumed by CAD workflow)",
        "summary": summary,
        "components": {
            "raw_count": len(components_raw),
            "solid_count": len(solids),
            "sliver_count": len(slivers),
            "min_solid_volume": args.min_component_volume,
            "solids": [
                {
                    "rank": i + 1,
                    "volume": float(c.volume),
                    "area": float(c.area),
                    "faces": int(len(c.faces)),
                    "watertight": bool(c.is_watertight),
                    "winding_consistent": bool(c.is_winding_consistent),
                    "bounds_min": [float(v) for v in c.bounds[0]],
                    "bounds_max": [float(v) for v in c.bounds[1]],
                    "extents": [float(v) for v in c.extents],
                }
                for i, c in enumerate(solids)
            ],
            "slivers": [
                {
                    "rank": i + 1,
                    "volume": float(c.volume),
                    "area": float(c.area),
                    "faces": int(len(c.faces)),
                    "bounds_min": [float(v) for v in c.bounds[0]],
                    "bounds_max": [float(v) for v in c.bounds[1]],
                }
                for i, c in enumerate(slivers)
            ],
        },
        "horizontal_levels": levels,
        "suggested_section_heights": suggested,
        "tessellation": tiny,
        "caveats": [
            "STL carries no units; confirm mm vs inch before scaling.",
            "A non-watertight or winding-inconsistent mesh may give a misleading volume/area.",
            "Horizontal-level and section suggestions are starting points, not a substitute for checking feature zones and fillet heights.",
            "Vertices, volumes and extents describe the tessellated mesh, not the original CAD.",
        ],
    }

    lines = []
    lines.append(f"# Mesh inspection: {Path(args.mesh).name}\n")
    lines.append(f"- File: `{data['mesh']}`")
    lines.append(f"- Vertices: {summary['vertices']}; triangles: {summary['faces']}")
    lines.append(f"- Bounds: {[[round(v, 4) for v in row] for row in summary['bounds']]}")
    lines.append(f"- Extents: {[round(v, 4) for v in summary['extents']]}")
    lines.append(f"- Mesh volume: {summary['volume']:.4f}; area: {summary['area']:.4f}")
    lines.append(f"- Watertight: {summary['watertight']}; winding consistent: {summary['winding_consistent']}")
    lines.append(f"- Components: {len(components_raw)} raw, {len(solids)} solid, {len(slivers)} sliver(s)")
    lines.append(f"- Faces <1e-6 area: {tiny['faces_area_lt_1e-6']}; <1e-4 area: {tiny['faces_area_lt_1e-4']}; "
                 f"edges <1e-4 length: {tiny['edges_length_lt_1e-4']}\n")
    solids_to_show = data["components"]["solids"]
    if args.max_components > 0:
        solids_to_show = solids_to_show[: args.max_components]
    lines.append("## Components (largest volume first)\n")
    if len(solids_to_show) < len(data["components"]["solids"]):
        lines.append(f"Showing the largest {len(solids_to_show)} of {len(data['components']['solids'])} solid components in this summary; "
                     "the JSON has all components.\n")
    lines.append("| # | volume | area | faces | watertight | bounds min | bounds max |")
    lines.append("|---:|---:|---:|---:|---|---|---|")
    for comp in solids_to_show:
        lines.append(
            f"| {comp['rank']} | {comp['volume']:.4f} | {comp['area']:.3f} | {comp['faces']} | "
            f"{comp['watertight']} | {[round(v, 3) for v in comp['bounds_min']]} | "
            f"{[round(v, 3) for v in comp['bounds_max']]} |"
        )
    if data["components"]["slivers"]:
        lines.append("\nSliver components (reported but not treated as part bodies):")
        for s in data["components"]["slivers"][:12]:
            lines.append(f"- faces={s['faces']} area={s['area']:.4f} volume={s['volume']:.6f} "
                         f"bounds={[round(v, 3) for v in s['bounds_min']]}..{[round(v, 3) for v in s['bounds_max']]}")
        if len(data["components"]["slivers"]) > 12:
            lines.append(f"- ... {len(data['components']['slivers']) - 12} more (see JSON)")
    shown_levels = [l for l in levels if args.levels == "all" or l["major"]]
    if args.max_levels > 0:
        shown_levels = shown_levels[: args.max_levels]
    lines.append("\n## Horizontal feature levels (normal +/-Z)\n")
    lines.append(f"Showing {len(shown_levels)} of {len(levels)} levels ({args.levels} mode; "
                 f"{sum(1 for l in levels if l['major'])} marked major). The JSON has every level.\n")
    if shown_levels:
        lines.append("| z | horizontal area | faces | major |")
        lines.append("|---:|---:|---:|---|")
        for level in shown_levels:
            lines.append(f"| {level['z']:.4f} | {level['area']:.3f} | {level['faces']} | {level['major']} |")
        if len(shown_levels) < len(levels):
            lines.append(f"| ... | {len(levels) - len(shown_levels)} more levels not shown |||")
    else:
        lines.append("No horizontal faces detected (curved/FDM surfaces). Pick section heights manually.")
    lines.append("\n## Suggested Z section heights (midpoints between major levels)\n")
    lines.append(str(suggested) if suggested else "none; choose heights manually from the geometry")
    lines.append("\nUse `mesh_sections.py` to fit profiles at these heights; use vertical sections for "
                 "thickness and fillet-radius measurements. Do not assume these levels include fillet tangents.")
    text = "\n".join(lines) + "\n"
    print(text)
    if args.json_out:
        write_json(args.json_out, data)
    if args.out:
        Path(args.out).write_text(text)


if __name__ == "__main__":
    main()
