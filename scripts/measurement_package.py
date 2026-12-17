#!/usr/bin/env python3
"""Build a machine-readable STL measurement package for parametric CAD work.

The package records the reference facts a CAD model must reproduce (envelope,
volume, components, feature levels, section summaries) and reserves a
`features` table for the measured/nominal dimensions that a build123d, SolidCraft
or other parametric modeller will consume.  It is a reference-measurement
contract, not a feature-tree generator: fill `features` from measured section
and hole data before modelling, then verify the built model with check_brep.py
and compare_mesh.py.

# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "trimesh", "shapely", "scipy", "networkx", "rtree"]
# ///
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
from pathlib import Path

import numpy as np

from _common import (
    PLANE_AXES,
    element_summary,
    all_components,
    horizontal_levels,
    load_mesh,
    mesh_summary,
    section_polygons,
    solid_components,
    suggested_section_heights,
    write_json,
)

SCHEMA_VERSION = "stl-reverse-cad.measurement.v1"

DEFAULT_ACCEPTANCE = {
    "units": "mm",
    "reference_frame_preserved": True,
    "bbox_abs_tol_mm": 0.1,
    "volume_rel_tol": 0.005,
    "section_iou_min": 0.995,
    "surface_samples_per_direction": 100000,
    "surface_mean_max_mm": 0.01,
    "surface_p99_max_mm": 0.05,
    "outlier_requires_localization_above_mm": 0.05,
    "notes": "默认值是通用目标；具体零件按任务给定容差覆盖。超过 0.05 mm 的 max 必须定位并解释。",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def area(points) -> float:
    p = np.asarray(points, dtype=float)
    return 0.5 * abs(float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1))))


def pack_loop(points, keep_points: bool) -> dict:
    p = np.asarray(points, dtype=float)
    details = {
        "area": round(area(p), 4),
        "bbox_uv": [round(float(v), 4) for v in (p[:, 0].min(), p[:, 0].max(), p[:, 1].min(), p[:, 1].max())],
        "points": len(p),
    }
    if keep_points:
        details["polyline"] = [[round(float(x), 5), round(float(y), 5)] for x, y in p]
    return details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh")
    parser.add_argument("--out", required=True, help="measurement package JSON")
    parser.add_argument("--md-out", default=None, help="optional human-readable Markdown sheet")
    parser.add_argument("--part-name", default=None)
    parser.add_argument("--axis", choices=("x", "y", "z"), default="z")
    parser.add_argument("--at", action="append", type=float, default=[], help="section coordinate (repeatable)")
    parser.add_argument("--raw-loops", action="store_true", help="include ordered section outlines in the JSON")
    parser.add_argument("--note", action="append", default=[], help="assumption/scope note (repeatable)")
    args = parser.parse_args()

    mesh_path = Path(args.mesh).resolve()
    mesh = load_mesh(str(mesh_path))
    summary = mesh_summary(mesh)
    levels = horizontal_levels(mesh)
    solids, slivers = solid_components(mesh)
    all_comps = all_components(mesh)
    u_name, v_name = ("xyz"[i] for i in PLANE_AXES[args.axis])

    heights = [round(float(v), 6) for v in args.at]
    if not heights:
        heights = suggested_section_heights(levels)
    if not heights:
        raise SystemExit("no section heights: pass --at VALUE (or use a mesh with identifiable major levels)")

    sections = []
    for value in heights:
        groups = section_polygons(mesh, args.axis, value)
        polygons = []
        for group in groups:
            hole_details = [pack_loop(hole, args.raw_loops) for hole in group["holes"]]
            polygons.append({
                "outer": pack_loop(group["outer"], args.raw_loops),
                "holes": hole_details,
            })
        net_area = sum(area(group["outer"]) for group in groups) - sum(
            area(hole) for group in groups for hole in group["holes"]
        )
        sections.append({
            "axis": args.axis,
            "at": value,
            "net_area": round(net_area, 4),
            "polygon_count": len(polygons),
            "hole_count": sum(len(p["holes"]) for p in polygons),
            "polygons": polygons,
        })

    payload = {
        "schema_version": SCHEMA_VERSION,
        "created_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "reference": {
            "path": str(mesh_path),
            "sha256": sha256_file(mesh_path),
            "bytes": mesh_path.stat().st_size,
            "units": "mm (assumed; STL carries no units)",
            "summary": summary,
            "element_checks": element_summary(mesh),
            "connected_components": len(all_comps),
            "solid_components": len(solids),
            "sliver_components": len(slivers),
            "component_volumes": [round(float(c.volume), 4) for c in all_comps],
            "component_warning": None if len(solids) == 1 and len(slivers) == 0 else
            "输入应为单一语义零件的网格；若有多余主体或薄片，请先用 extract_components.py 拆分/筛选并记录选择规则。",
        },
        "scope": {
            "part_name": args.part_name or mesh_path.stem,
            "include": ["全部主要几何特征（待填写）"],
            "exclude": [],
            "notes": args.note,
        },
        "feature_levels": {
            "major": [l for l in levels if l.get("major")],
            "all_count": len(levels),
            "suggested_section_heights": suggested_section_heights(levels),
        },
        "sections": sections,
        "features": [],
        "features_guide": (
            "由 agent/人根据截面和孔测量填充：每项至少含 id、name、value、unit、status"
            "（measured/derived/fitted/nominal/assumed）、method、source；有置信度/公差/备注时加入。"
        ),
        "acceptance": dict(DEFAULT_ACCEPTANCE),
        "plane_axes": [u_name, v_name],
        "notes": [
            "features 表是建模参数和验收的单一事实来源；不要把未经验证的拟合值写成 measured。",
            "此包记录参考数据，不生成特征树；建模和设计意图判断仍由 build123d/SolidCraft 侧的 agent 完成。",
        ],
    }

    write_json(args.out, payload)

    if args.md_out:
        lines = [
            f"# STL 测量包：{payload['scope']['part_name']}",
            "",
            f"- 参考文件：`{mesh_path}`",
            f"- SHA-256：`{payload['reference']['sha256']}`",
            f"- 单位：{payload['reference']['units']}",
            f"- 包络 extents：{summary['extents']}",
            f"- 体积：{summary['volume']} mm³；面积：{summary['area']} mm²",
            f"- 三角面：{summary['faces']}；顶点：{summary['vertices']}；水密：{summary['watertight']}",
            f"- 连通体：{len(all_comps)}（实体 {len(solids)}，薄片 {len(slivers)}）",
            "",
            "## 特征层（major）",
            "",
            "| z (mm) | 水平面积 (mm²) | 面数 |",
            "|---:|---:|---:|",
        ]
        lines.extend(f"| {l['z']} | {l['area']} | {l['faces']} |" for l in levels if l.get("major"))
        lines += ["", "## 截面摘要", "", "| 坐标 | 净面积 (mm²) | 多边形 | 孔 |", "|---:|---:|---:|---:|"]
        lines.extend(f"| {s['at']} | {s['net_area']} | {s['polygon_count']} | {s['hole_count']} |" for s in sections)
        lines += [
            "",
            "## 尺寸特征表（待填写）",
            "",
            "| id | name | value | unit | status | method | source | notes |",
            "|---|---|---:|---|---|---|---|---|",
            "",
            "> 填写后用同一份 features 驱动 build123d/SolidCraft 模型参数；建模完成后用 check_brep.py 和 compare_mesh.py 验收。",
            "",
            "## 验收默认值",
            "",
        ]
        for key, value in payload["acceptance"].items():
            if key != "notes":
                lines.append(f"- {key}: {value}")
        lines += ["", payload["acceptance"]["notes"], ""]
        Path(args.md_out).write_text("\n".join(lines) + "\n")

    if payload["reference"]["component_warning"]:
        print("warning:", payload["reference"]["component_warning"])
    print(f"wrote {args.out}: {len(heights)} sections, {len(solids)} solid component(s), {len(slivers)} sliver(s)")
    if args.md_out:
        print(f"wrote {args.md_out}")


if __name__ == "__main__":
    main()
