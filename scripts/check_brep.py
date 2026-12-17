#!/usr/bin/env python3
"""Validate a STEP B-rep and (optionally) measure reference-STL vertices to it.

Run inside the text-to-cad kernel environment, which provides build123d/OCP:

    cad run <this script> /abs/path/model.step --stl /abs/path/reference.stl \
        --exclude-box 738,800,-349,-341,0,1.001 --out check.md

The optional STL vertex measurement is a screening test: it catches misplaced
features and scale/offset errors, but it cannot see a wrong surface between
vertices.  Always pair it with an area-sampled mesh comparison (compare_mesh.py).

This script deliberately has no uv dependency header: build123d/OCP come from
the CAD kernel environment.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import struct
from pathlib import Path

import build123d as bd
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.gp import gp_Pnt


def parse_boxes(values):
    boxes = []
    for text in values or []:
        parts = [p.strip() for p in text.split(",")]
        if len(parts) != 6:
            raise SystemExit(f"exclude box needs 6 comma-separated numbers: {text}")
        x0, x1, y0, y1, z0, z1 = (float(p) for p in parts)
        if x0 > x1 or y0 > y1 or z0 > z1:
            raise SystemExit(f"bad exclude box (min > max): {text}")
        boxes.append((x0, x1, y0, y1, z0, z1))
    return boxes


def in_boxes(point, boxes):
    x, y, z = point
    return any(x0 <= x <= x1 and y0 <= y <= y1 and z0 <= z <= z1 for x0, x1, y0, y1, z0, z1 in boxes)


def stl_vertices(path):
    data = Path(path).read_bytes()
    vertices = set()
    kind = "ascii"
    if len(data) >= 84:
        count = struct.unpack_from("<I", data, 80)[0]
        if 84 + count * 50 == len(data):
            kind = "binary"
            for i in range(count):
                values = struct.unpack_from("<9f", data, 84 + i * 50 + 12)
                for j in (0, 3, 6):
                    vertices.add(tuple(round(float(values[j + k]), 6) for k in range(3)))
    if not vertices:
        for line in data.decode("utf-8", errors="ignore").splitlines():
            parts = line.strip().split()
            if len(parts) == 4 and parts[0] == "vertex":
                try:
                    vertices.add(tuple(round(float(p), 6) for p in parts[1:4]))
                except ValueError:
                    pass
        kind = "ascii"
    if not vertices:
        raise SystemExit(f"{path}: could not read STL vertices")
    return sorted(vertices), kind


def vertex_residuals(shape, step_path, stl_path, boxes, max_vertices, seed):
    vertices, kind = stl_vertices(stl_path)
    total = len(vertices)
    if boxes:
        kept = [p for p in vertices if not in_boxes(p, boxes)]
        dropped = total - len(kept)
    else:
        kept = vertices
        dropped = 0
    if len(kept) > max_vertices:
        rng = random.Random(seed)
        sampled = sorted(rng.sample(kept, max_vertices))
        sampled_note = f"random sample of {max_vertices} from {len(kept)} kept vertices (seed {seed})"
    else:
        sampled = kept
        sampled_note = f"all {len(kept)} kept vertices"
    distances = []
    worst = []
    wrapped = shape.wrapped
    for p in sampled:
        d = BRepExtrema_DistShapeShape(
            BRepBuilderAPI_MakeVertex(gp_Pnt(*p)).Vertex(), wrapped
        ).Value()
        distances.append(float(d))
        worst.append((float(d), list(p)))
    distances.sort()
    worst.sort(reverse=True)
    n = len(distances)

    def percentile(fraction):
        if n == 0:
            return None
        index = min(n - 1, max(0, int(round(fraction * (n - 1)))))
        return distances[index]

    return {
        "stl": str(Path(stl_path).resolve()),
        "stl_format": kind,
        "unique_vertices": total,
        "excluded_by_boxes": dropped,
        "kept_vertices": len(kept),
        "sampled": len(sampled),
        "sampling": sampled_note,
        "min": distances[0] if n else None,
        "median": percentile(0.5),
        "p95": percentile(0.95),
        "p99": percentile(0.99),
        "max": distances[-1] if n else None,
        "mean": (sum(distances) / n) if n else None,
        "gt_0.01": sum(d > 0.01 for d in distances),
        "gt_0.05": sum(d > 0.05 for d in distances),
        "gt_0.1": sum(d > 0.1 for d in distances),
        "gt_0.5": sum(d > 0.5 for d in distances),
        "worst_5": [{"distance": d, "point": p} for d, p in worst[:5]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", help="STEP file to validate")
    parser.add_argument("--stl", default=None, help="optional reference mesh for vertex distances to the B-rep")
    parser.add_argument("--exclude-box", action="append", default=[],
                        help="x0,x1,y0,y1,z0,z1 in the reference frame (repeatable); excluded from vertex residuals")
    parser.add_argument("--max-vertices", type=int, default=20000,
                        help="cap on measured STL vertices; larger meshes use a deterministic random sample")
    parser.add_argument("--seed", type=int, default=0, help="random seed for vertex sampling")
    parser.add_argument("--json-out", default=None, help="write JSON report")
    parser.add_argument("--out", default=None, help="write Markdown report")
    parser.add_argument("--stl-out", default=None,
                        help="optional: export this B-rep to an STL for compare_mesh.py")
    parser.add_argument("--stl-tolerance", type=float, default=0.01,
                        help="linear tessellation tolerance for --stl-out (mm)")
    parser.add_argument("--tiny-face-area", type=float, default=1e-4, help="report faces below this area (mm²)")
    parser.add_argument("--tiny-edge-length", type=float, default=1e-3, help="report edges below this length (mm)")
    args = parser.parse_args()

    shape = bd.import_step(str(Path(args.step).resolve()))
    solids = list(shape.solids())
    faces = list(shape.faces())
    edges = list(shape.edges())
    bbox = shape.bounding_box()
    tiny_faces = [f for f in faces if f.area < args.tiny_face_area]
    tiny_edges = [e for e in edges if e.length < args.tiny_edge_length]
    data = {
        "step": str(Path(args.step).resolve()),
        "units": "mm (kernel units; STEP import uses file units)",
        "valid": bool(shape.is_valid),
        "solids": len(solids),
        "invalid_solids": sum(1 for s in solids if not s.is_valid),
        "shells": len(list(shape.shells())),
        "faces": len(faces),
        "edges": len(edges),
        "volume": float(shape.volume),
        "sum_solid_volumes": float(sum(s.volume for s in solids)),
        "bbox_min": [float(v) for v in bbox.min],
        "bbox_max": [float(v) for v in bbox.max],
        "bbox_size": [float(v) for v in bbox.size],
        "min_face_area": min((f.area for f in faces), default=None),
        "min_edge_length": min((e.length for e in edges), default=None),
        "faces_area_lt_threshold": len(tiny_faces),
        "edges_length_lt_threshold": len(tiny_edges),
        "tiny_face_area_threshold": args.tiny_face_area,
        "tiny_edge_length_threshold": args.tiny_edge_length,
        "solid_volumes": [float(s.volume) for s in solids],
        "vertices_per_solid": [len(list(s.vertices())) for s in solids],
        "faces_per_solid": [len(list(s.faces())) for s in solids],
    }

    boxes = parse_boxes(args.exclude_box)
    if boxes:
        data["exclusion_boxes_reference_frame"] = [list(b) for b in boxes]
    if args.stl:
        data["vertex_residuals"] = vertex_residuals(
            shape, args.step, args.stl, boxes, args.max_vertices, args.seed
        )

    if args.stl_out:
        out = Path(args.stl_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        bd.export_stl(shape, str(out), tolerance=args.stl_tolerance, angular_tolerance=0.2)
        data["stl_export"] = {"path": str(out.resolve()), "tolerance": args.stl_tolerance}

    lines = []
    lines.append(f"# B-rep check: {Path(args.step).name}\n")
    lines.append(f"- STEP: `{data['step']}`")
    lines.append(f"- Valid: **{data['valid']}**; solids: **{data['solids']}**; invalid solids: {data['invalid_solids']}; shells: {data['shells']}")
    lines.append(f"- Faces: {data['faces']}; edges: {data['edges']}; volume: {data['volume']:.4f} mm³ (sum of solid volumes {data['sum_solid_volumes']:.4f})")
    lines.append(f"- Bounding box min {[round(v, 4) for v in data['bbox_min']]}; max {[round(v, 4) for v in data['bbox_max']]}; size {[round(v, 4) for v in data['bbox_size']]}")
    lines.append(f"- Smallest face area: {data['min_face_area']}; smallest edge length: {data['min_edge_length']}")
    lines.append(f"- Tiny faces (<{args.tiny_face_area} mm²): {len(tiny_faces)}; short edges (<{args.tiny_edge_length} mm): {len(tiny_edges)}")
    if tiny_faces or tiny_edges:
        lines.append("\n**Tessellation risk:** tiny faces/short edges often produce sliver triangles or T-junctions in exported STL. "
                     "Test STL export watertightness and adjust fillet/edge sizes by a small amount if needed, documenting the change.")
    if args.stl:
        vr = data["vertex_residuals"]
        lines.append("\n## Vertex residuals against the reference STL\n")
        lines.append(f"- Reference: `{vr['stl']}` ({vr['stl_format']} STL); unique vertices {vr['unique_vertices']}; excluded by boxes {vr['excluded_by_boxes']}; measured {vr['sampled']} ({vr['sampling']}).")
        lines.append(f"- Distance (assumed mm): min {vr['min']:.5f}; median {vr['median']:.5f}; p95 {vr['p95']:.5f}; p99 {vr['p99']:.5f}; **max {vr['max']:.5f}**; mean {vr['mean']:.5f}")
        lines.append(f"- Vertices over 0.01/0.05/0.1/0.5 mm: {vr['gt_0.01']}/{vr['gt_0.05']}/{vr['gt_0.1']}/{vr['gt_0.5']}")
        if vr["worst_5"]:
            lines.append("- Worst points: " + "; ".join(
                f"{w['distance']:.5f} at {[round(v, 4) for v in w['point']]}" for w in vr["worst_5"]))
        lines.append("\nVertex residuals are a screening test only: a surface can be wrong between vertices. "
                     "Always run the area-sampled mesh comparison too.")
    if args.stl_out:
        lines.append(f"\n- Exported STL for comparison: `{data['stl_export']['path']}` (tolerance {args.stl_tolerance} mm)")

    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        Path(args.out).write_text(text)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
