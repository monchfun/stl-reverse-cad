#!/usr/bin/env python3
"""Independent mesh-vs-mesh verification of a reconstructed model.

Compares a candidate STL (or other triangle mesh) against a reference mesh:
  * envelope, volume, area, component counts, watertightness;
  * per-solid-component volumes (zero-volume STL slivers are reported, not matched);
  * horizontal section areas and polygon IoU;
  * area-weighted surface distance in both directions from exact point-to-mesh
    distances (trimesh closest_point).

This is the verification script, not a dimension extractor.  For deliberate
omissions (for example an underside engraving the user asked to leave out),
pass --exclude-box so sampled points in that region are filtered out; choose
section heights outside the omitted region and state that in the report.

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
import trimesh
from shapely.geometry import Polygon
from shapely.ops import unary_union
from trimesh.proximity import closest_point

from _common import (
    all_components,
    horizontal_levels,
    in_boxes,
    load_mesh,
    parse_boxes,
    section_polygons,
    solid_components,
    suggested_section_heights,
)


def slice_polygons(mesh, z: float):
    out = []
    for group in section_polygons(mesh, "z", z):
        out.append(Polygon(group["outer"], group["holes"]))
    return out


def section_area(polys) -> float:
    return float(sum(p.area for p in polys))


def iou(a, b):
    if not a or not b:
        return 0.0, 0.0, 0.0
    ua, ub = unary_union(a), unary_union(b)
    inter = ua.intersection(ub).area
    uni = ua.union(ub).area
    return (inter / uni if uni else 0.0), float(inter), float(uni)


def distance_to_mesh(mesh, points: np.ndarray, batch_size: int = 20000) -> np.ndarray:
    """Closest distances to a mesh, in memory-bounded batches.

    trimesh's closest_point builds candidate face arrays for all query points
    at once and raises MemoryError when that exceeds its limit (observed with
    100k samples against dense ~30-80k-face candidate meshes).  Batch the
    queries, and split a batch further if even it is too large.
    """
    points = np.asarray(points, dtype=np.float64)
    if len(points) == 0:
        return np.zeros(0, dtype=float)

    def one(batch: np.ndarray) -> np.ndarray:
        try:
            _, dist, _ = closest_point(mesh, batch)
            return np.asarray(dist, dtype=float)
        except MemoryError:
            if len(batch) <= 1:
                raise
            mid = len(batch) // 2
            return np.concatenate([one(batch[:mid]), one(batch[mid:])])

    parts = []
    step = max(1, int(batch_size))
    for start in range(0, len(points), step):
        parts.append(one(points[start : start + step]))
    return np.concatenate(parts)


def distance_stats(dist: np.ndarray) -> dict:
    if len(dist) == 0:
        return {"count": 0}
    return {
        "count": int(len(dist)),
        "mean": float(np.mean(dist)),
        "p50": float(np.percentile(dist, 50)),
        "p95": float(np.percentile(dist, 95)),
        "p99": float(np.percentile(dist, 99)),
        "max": float(np.max(dist)),
        "gt_0.01": int((dist > 0.01).sum()),
        "gt_0.05": int((dist > 0.05).sum()),
        "gt_0.1": int((dist > 0.1).sum()),
        "gt_0.5": int((dist > 0.5).sum()),
    }


def surface_distance(candidate, reference, samples: int, seed: int, boxes, batch_size: int = 20000):
    if samples <= 0:
        return {"skipped": True}
    rng = np.random.default_rng(seed)
    pc, _ = trimesh.sample.sample_surface(candidate, samples, seed=rng)
    pr, _ = trimesh.sample.sample_surface(reference, samples, seed=rng)
    keep_c = ~in_boxes(pc, boxes)
    keep_r = ~in_boxes(pr, boxes)
    pc, pr = pc[keep_c], pr[keep_r]
    if len(pc) == 0 or len(pr) == 0:
        return {
            "skipped": False,
            "error": "all samples were excluded; check --exclude-box",
            "samples_kept": {"candidate": int(len(pc)), "reference": int(len(pr))},
        }
    d_cr = distance_to_mesh(reference, pc, batch_size)  # candidate surface -> reference surface
    d_rc = distance_to_mesh(candidate, pr, batch_size)  # reference surface -> candidate surface
    both = np.concatenate([d_cr, d_rc])
    return {
        "samples_requested_each": int(samples),
        "samples_kept": {"candidate": int(len(pc)), "reference": int(len(pr))},
        "samples_dropped_by_exclusions": {
            "candidate": int((~keep_c).sum()),
            "reference": int((~keep_r).sum()),
        },
        "candidate_to_reference": distance_stats(np.asarray(d_cr)),
        "reference_to_candidate": distance_stats(np.asarray(d_rc)),
        "symmetric": distance_stats(both),
    }


def fmt(value, digits=3):
    return "—" if value is None else f"{value:.{digits}f}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, help="candidate mesh (usually exported from the final STEP)")
    parser.add_argument("--reference", required=True, help="reference mesh (the source STL/scan)")
    parser.add_argument("--out", default=None, help="write a Markdown report")
    parser.add_argument("--json-out", default=None, help="write the full comparison JSON")
    parser.add_argument("--samples", type=int, default=None,
                        help="area-weighted surface samples per direction; default 100000 (20000 with --quick), 0 skips surface distance")
    parser.add_argument("--quick", action="store_true",
                        help="first-pass profile: 20000 samples unless --samples is given, and at most 4 auto sections")
    parser.add_argument("--seed", type=int, default=7, help="random seed for surface sampling")
    parser.add_argument("--distance-batch-size", type=int, default=20000,
                        help="query points per closest-point batch (memory guarding; auto-splits on MemoryError)")
    parser.add_argument("--sections", default="auto",
                        help="'auto', 'none', or a comma-separated list of Z heights (mm); auto uses midpoints between major horizontal levels")
    parser.add_argument("--align", choices=("bbox", "none"), default="bbox",
                        help="translate candidate so bbox centres match (bbox), or compare in the files' own frames (none)")
    parser.add_argument("--exclude-box", action="append", default=[],
                        help="x0,x1,y0,y1,z0,z1 in the reference frame; repeatable. Surface samples inside any box are excluded.")
    parser.add_argument("--min-component-volume", type=float, default=1e-3,
                        help="components with |volume| <= this are reported as slivers and not matched")
    args = parser.parse_args()

    samples = args.samples if args.samples is not None else (20000 if args.quick else 100000)
    auto_section_cap = 4 if args.quick else 12
    reference = load_mesh(args.reference)
    candidate = load_mesh(args.candidate)
    boxes = parse_boxes(args.exclude_box)

    shift = np.zeros(3)
    if args.align == "bbox":
        shift = reference.bounds.mean(axis=0) - candidate.bounds.mean(axis=0)
        candidate = candidate.copy()
        candidate.apply_translation(shift)

    ref_components_raw = all_components(reference)
    cand_components_raw = all_components(candidate)
    ref_components, ref_slivers = solid_components(reference, args.min_component_volume)
    cand_components, cand_slivers = solid_components(candidate, args.min_component_volume)

    report = {
        "candidate": str(Path(args.candidate).resolve()),
        "reference": str(Path(args.reference).resolve()),
        "units": "assumed mm (STL is unitless; verify the task's units)",
        "alignment": {
            "mode": args.align,
            "translation_applied_to_candidate": [float(v) for v in shift],
            "note": "exclusion boxes and section heights are in the reference frame after alignment",
        },
        "exclusion_boxes": [list(box) for box in boxes],
        "mesh_quality": {
            "candidate": {
                "raw_components": len(cand_components_raw),
                "solid_components": len(cand_components),
                "sliver_components": len(cand_slivers),
                "raw_watertight": bool(candidate.is_watertight),
                "winding_consistent": bool(candidate.is_winding_consistent),
                "solid_components_all_watertight": bool(all(c.is_watertight for c in cand_components)) if cand_components else False,
            },
            "reference": {
                "raw_components": len(ref_components_raw),
                "solid_components": len(ref_components),
                "sliver_components": len(ref_slivers),
                "raw_watertight": bool(reference.is_watertight),
                "winding_consistent": bool(reference.is_winding_consistent),
                "solid_components_all_watertight": bool(all(c.is_watertight for c in ref_components)) if ref_components else False,
            },
        },
    }

    def mesh_stats(mesh, components):
        return {
            "bounds": [[float(v) for v in row] for row in mesh.bounds],
            "extents": [float(v) for v in mesh.extents],
            "volume": float(mesh.volume),
            "area": float(mesh.area),
            "faces": int(len(mesh.faces)),
            "vertices": int(len(mesh.vertices)),
            "raw_components": len(all_components(mesh)),
            "solid_components": len(components),
            "watertight": bool(mesh.is_watertight),
        }

    report["candidate_mesh"] = mesh_stats(candidate, cand_components)
    report["reference_mesh"] = mesh_stats(reference, ref_components)
    report["delta"] = {
        "extents": [float(a - b) for a, b in zip(candidate.extents, reference.extents)],
        "volume": float(candidate.volume - reference.volume),
        "volume_pct": 100.0 * (candidate.volume - reference.volume) / reference.volume if reference.volume else None,
        "area": float(candidate.area - reference.area),
        "area_pct": 100.0 * (candidate.area - reference.area) / reference.area if reference.area else None,
    }

    # Match solid components by descending volume.  A component-count mismatch
    # is shown as missing rows rather than silently hiding extra/missing bodies.
    comp_rows = []
    for i in range(max(len(ref_components), len(cand_components))):
        r = ref_components[i] if i < len(ref_components) else None
        c = cand_components[i] if i < len(cand_components) else None
        rv = float(r.volume) if r is not None else None
        cv = float(c.volume) if c is not None else None
        comp_rows.append({
            "rank": i + 1,
            "reference_volume": rv,
            "candidate_volume": cv,
            "delta_volume": (cv - rv) if (rv is not None and cv is not None) else None,
            "reference_bbox": [[float(v) for v in row] for row in r.bounds] if r is not None else None,
            "candidate_bbox": [[float(v) for v in row] for row in c.bounds] if c is not None else None,
            "reference_watertight": bool(r.is_watertight) if r is not None else None,
            "candidate_watertight": bool(c.is_watertight) if c is not None else None,
        })
    report["components"] = comp_rows

    # Sections: auto or explicit.
    z_sections = []
    if args.sections != "none":
        if args.sections == "auto":
            z_sections = suggested_section_heights(horizontal_levels(reference))
            if not z_sections:
                zmin, zmax = float(reference.bounds[0][2]), float(reference.bounds[1][2])
                z_sections = [round(zmin + (zmax - zmin) * t, 4) for t in (0.25, 0.5, 0.75)]
            if len(z_sections) > auto_section_cap:
                # evenly subsample the sorted auto heights rather than taking only low Z
                pick = np.linspace(0, len(z_sections) - 1, auto_section_cap)
                z_sections = [z_sections[int(round(i))] for i in pick]
        else:
            try:
                z_sections = sorted(float(v.strip()) for v in args.sections.split(",") if v.strip())
            except ValueError as exc:
                raise SystemExit(f"bad --sections: {args.sections}") from exc
    section_rows = []
    # A section is risky when it sits on a horizontal face plane (triangles in
    # the section plane).  Vertices from rounded surfaces are dense in Z and do
    # not by themselves make a section degenerate.
    face_z = [item["z"] for item in horizontal_levels(reference)]
    face_z += [item["z"] for item in horizontal_levels(candidate)]
    for z in z_sections:
        near_plane = bool(any(abs(level_z - z) < 1e-4 for level_z in face_z))
        rp, cp = slice_polygons(reference, z), slice_polygons(candidate, z)
        i, inter, uni = iou(rp, cp)
        section_rows.append({
            "z": z,
            "reference_area": section_area(rp),
            "candidate_area": section_area(cp),
            "delta_area": section_area(cp) - section_area(rp),
            "iou": float(i),
            "intersection": inter,
            "union": uni,
            "near_vertex_plane": near_plane,
            "reference_polygons": len(rp),
            "candidate_polygons": len(cp),
        })
    report["sections"] = section_rows

    report["profile"] = {
        "quick": bool(args.quick),
        "samples_per_direction": int(samples),
        "auto_section_cap": int(auto_section_cap),
        "distance_batch_size": int(args.distance_batch_size),
    }
    report["distance_batch_size"] = int(args.distance_batch_size)
    report["surface_distance"] = surface_distance(
        candidate, reference, samples, args.seed, boxes, args.distance_batch_size
    )

    # ---------------------------- Markdown
    name = Path(args.candidate).name
    lines = []
    lines.append(f"# Mesh verification: {name} vs {Path(args.reference).name}\n")
    lines.append(f"- Candidate: `{report['candidate']}`")
    lines.append(f"- Reference: `{report['reference']}`")
    lines.append(f"- Units: assumed mm (STL carries no units).")
    lines.append(f"- Profile: {'quick' if args.quick else 'standard'}; surface samples per direction: {samples}.")
    lines.append(f"- Alignment: `{args.align}`; translation applied to candidate: "
                 f"{[round(float(v), 6) for v in shift]} (reference frame: exclusion boxes/sections).")
    if boxes:
        lines.append("- Exclusion boxes (reference frame, omitted features not part of the requested reconstruction): "
                     + "; ".join("x[%g..%g] y[%g..%g] z[%g..%g]" % b for b in boxes))
    mq = report["mesh_quality"]
    lines.append("\n## Mesh quality\n")
    lines.append("| | raw components | solid components | sliver components | raw watertight | solid parts watertight |")
    lines.append("|---|---:|---:|---:|---|---|")
    for label, side in (("reference", mq["reference"]), ("candidate", mq["candidate"])):
        lines.append(f"| {label} | {side['raw_components']} | {side['solid_components']} | "
                     f"{side['sliver_components']} | {side['raw_watertight']} | {side['solid_components_all_watertight']} |")
    if mq["candidate"]["sliver_components"] or not mq["candidate"]["solid_components_all_watertight"]:
        lines.append("\n**Candidate mesh warning:** the raw STL is not watertight or contains zero-volume sliver shells. "
                     "This can be a tessellation/T-junction artifact of a valid B-rep, or a real open shell. "
                     "Validate the source B-rep (e.g. check_brep.py) and re-export at another tolerance before blaming geometry. "
                     "Zero-volume slivers are excluded from component matching only.")
    if mq["reference"]["sliver_components"] or not mq["reference"]["solid_components_all_watertight"]:
        lines.append("\n**Reference mesh warning:** reference has slivers/open solid components; interpret volume and distance carefully.")
    lines.append("\n## Envelope and mass properties\n")
    lines.append("| metric | reference | candidate | delta |")
    lines.append("|---|---:|---:|---:|")
    for label, key, fmt_delta in [
        ("extents (mm)", "extents", None),
        ("volume (mm³)", "volume", "volume_pct"),
        ("area (mm²)", "area", "area_pct"),
    ]:
        rv = report["reference_mesh"][key]
        cv = report["candidate_mesh"][key]
        if key == "extents":
            delta = [round(a - b, 4) for a, b in zip(cv, rv)]
            lines.append(f"| {label} | {[round(v, 4) for v in rv]} | {[round(v, 4) for v in cv]} | {delta} |")
        else:
            pct = report["delta"][fmt_delta]
            lines.append(f"| {label} | {rv:.4f} | {cv:.4f} | {cv - rv:+.4f} ({pct:+.4f}%) |")
    lines.append(f"| faces | {report['reference_mesh']['faces']} | {report['candidate_mesh']['faces']} | — |")
    lines.append(f"| solid components | {report['reference_mesh']['solid_components']} | {report['candidate_mesh']['solid_components']} | — |")
    lines.append("\n## Components (matched by descending volume)\n")
    lines.append("| # | reference volume | candidate volume | Δ | reference watertight | candidate watertight |")
    lines.append("|---:|---:|---:|---:|---|---|")
    for row in comp_rows:
        delta_text = "—" if row["delta_volume"] is None else f"{row['delta_volume']:+.4f}"
        lines.append(f"| {row['rank']} | {fmt(row['reference_volume'])} | {fmt(row['candidate_volume'])} | "
                     f"{delta_text} | "
                     f"{row['reference_watertight']} | {row['candidate_watertight']} |")
    if section_rows:
        lines.append("\n## Horizontal sections\n")
        lines.append("| z (mm) | reference area | candidate area | Δ area | IoU | polygons (ref/cand) | note |")
        lines.append("|---:|---:|---:|---:|---:|---|---|")
        for row in section_rows:
            note = "near vertex plane" if row["near_vertex_plane"] else ""
            lines.append(f"| {row['z']:.4f} | {row['reference_area']:.3f} | {row['candidate_area']:.3f} | "
                         f"{row['delta_area']:+.3f} | {row['iou']:.5f} | "
                         f"{row['reference_polygons']}/{row['candidate_polygons']} | {note} |")
        near = [row["z"] for row in section_rows if row["near_vertex_plane"]]
        if near:
            lines.append(f"\nSection heights near mesh vertex planes: {near}. Such sections can be degenerate; "
                         "prefer heights inside flat/tall regions or away from feature planes.")
    else:
        lines.append("\n## Horizontal sections\n\nSkipped (none selected).")

    sd = report["surface_distance"]
    lines.append("\n## Surface distance (area-weighted samples)\n")
    if sd.get("skipped"):
        lines.append("Skipped (--samples 0).")
    elif "error" in sd:
        lines.append(f"**Error:** {sd['error']}")
    else:
        lines.append("| direction | count | mean | p95 | p99 | max | >0.05 | >0.1 | >0.5 |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for key, label in (
            ("candidate_to_reference", "candidate → reference"),
            ("reference_to_candidate", "reference → candidate"),
            ("symmetric", "symmetric (both)"),
        ):
            s = sd[key]
            lines.append(f"| {label} | {s['count']} | {s['mean']:.4f} | {s['p95']:.4f} | {s['p99']:.4f} | "
                         f"{s['max']:.4f} | {s['gt_0.05']} | {s['gt_0.1']} | {s['gt_0.5']} |")
        dropped = sd["samples_dropped_by_exclusions"]
        lines.append(f"\nSamples requested per direction: {sd['samples_requested_each']}; kept: "
                     f"candidate {sd['samples_kept']['candidate']}, reference {sd['samples_kept']['reference']}; "
                     f"dropped by exclusion boxes: candidate {dropped['candidate']}, reference {dropped['reference']}. "
                     "Distances are in the assumed mm; the reference is a faceted mesh, so there is a tessellation floor.")
    lines.append("\nInterpretation: mean/p99 describe the bulk; max and outlier counts locate local detail. "
                 "A max outlier must be inspected (where is it, is it real? A closed B-rep can still tessellate badly). "
                 "Excluded regions are intentional omissions, not passes.")
    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        Path(args.out).write_text(text)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
