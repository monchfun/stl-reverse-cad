"""Shared helpers for the stl-reverse-cad skill scripts.

Everything here is measurement/verification only; no CAD kernel is imported.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

# For a slice perpendicular to `axis`, these are the two world axes of the
# resulting 2-D profile, in order.
PLANE_AXES = {"z": (0, 1), "x": (1, 2), "y": (0, 2)}
NORMAL_INDEX = {"z": 2, "x": 0, "y": 1}


def load_mesh(path: str):
    """Load one mesh (STL/OBJ/PLY/...) as a trimesh.Trimesh, forcing triangles."""
    import trimesh

    mesh = trimesh.load(str(path), process=True, force="mesh")
    if not isinstance(mesh, trimesh.Trimesh):
        raise SystemExit(f"{path}: not a single triangle mesh ({type(mesh)})")
    if len(mesh.faces) == 0:
        raise SystemExit(f"{path}: no triangles")
    return mesh


def _volume(component) -> float:
    try:
        value = float(component.volume)
    except Exception:
        return 0.0
    return value if math.isfinite(value) else 0.0


def all_components(mesh):
    """Closed and open connected components, ordered by absolute volume."""
    return sorted(mesh.split(only_watertight=False), key=lambda c: -abs(_volume(c)))


def solid_components(mesh, min_volume: float = 1e-3):
    """Return (solid_components, sliver_components).

    Components with |volume| <= min_volume are usually tessellation slivers;
    they are kept separate so they can be reported instead of silently mixed
    into the part.
    """
    components = all_components(mesh)
    solid = [c for c in components if abs(_volume(c)) > min_volume]
    slivers = [c for c in components if abs(_volume(c)) <= min_volume]
    return solid, slivers


def horizontal_levels(
    mesh,
    z_tol: float = 1e-3,
    min_area_fraction: float = 0.005,
) -> list[dict[str, Any]]:
    """Group horizontal (normal = +/-Z) triangle faces into Z planes.

    Returns levels sorted by Z, each with the summed face area, face count and
    a `major` flag.  Major levels are used only as suggestions; the agent must
    still pick section heights that sit in flat regions of the part.
    """
    normals = mesh.face_normals
    areas = np.asarray(mesh.area_faces, dtype=float)
    triangles = mesh.triangles
    z_mean = triangles[:, :, 2].mean(axis=1)
    horizontal = (np.abs(normals[:, 2]) > 0.999) & (areas > 0)
    indices = np.where(horizontal)[0]
    if len(indices) == 0:
        return []

    clusters: list[dict[str, Any]] = []
    for index in indices[np.argsort(z_mean[indices])]:
        z = float(z_mean[index])
        area = float(areas[index])
        if clusters and abs(z - clusters[-1]["z"]) <= z_tol:
            c = clusters[-1]
            c["_zsum"] += z * area
            c["_asum"] += area
            c["area"] += area
            c["faces"] += 1
            c["z"] = c["_zsum"] / c["_asum"]
        else:
            clusters.append({"_zsum": z * area, "_asum": area, "z": z, "area": area, "faces": 1})

    max_area = max(c["area"] for c in clusters)
    levels = []
    for c in clusters:
        levels.append(
            {
                "z": round(c["z"], 6),
                "area": round(c["area"], 4),
                "faces": c["faces"],
                "major": bool(c["area"] >= max_area * min_area_fraction),
            }
        )
    levels.sort(key=lambda item: item["z"])
    return levels


def suggested_section_heights(levels: list[dict[str, Any]], min_gap: float = 0.05) -> list[float]:
    """Midpoints of gaps between major horizontal levels (with a simple fallback)."""
    major = sorted(item["z"] for item in levels if item.get("major"))
    if len(major) >= 2:
        heights = [
            round((a + b) / 2.0, 4)
            for a, b in zip(major, major[1:])
            if b - a >= min_gap
        ]
        if heights:
            return heights
    if len(major) == 1:
        return []
    return []


def parse_boxes(values: list[str] | None) -> list[tuple[float, float, float, float, float, float]]:
    """Parse --exclude-box x0,x1,y0,y1,z0,z1 arguments (boxes are in reference frame)."""
    boxes = []
    for text in values or []:
        parts = [p.strip() for p in text.split(",")]
        if len(parts) != 6:
            raise SystemExit(f"exclude box needs 6 comma-separated numbers (x0,x1,y0,y1,z0,z1): {text}")
        try:
            x0, x1, y0, y1, z0, z1 = (float(p) for p in parts)
        except ValueError as exc:
            raise SystemExit(f"bad exclude box: {text}") from exc
        if x0 > x1 or y0 > y1 or z0 > z1:
            raise SystemExit(f"exclude box min must be <= max: {text}")
        boxes.append((x0, x1, y0, y1, z0, z1))
    return boxes


def in_boxes(points: np.ndarray, boxes) -> np.ndarray:
    """Boolean mask of points inside any axis-aligned exclusion box (inclusive)."""
    if not boxes:
        return np.zeros(len(points), dtype=bool)
    mask = np.zeros(len(points), dtype=bool)
    P = np.asarray(points, dtype=float)
    for x0, x1, y0, y1, z0, z1 in boxes:
        mask |= (
            (P[:, 0] >= x0) & (P[:, 0] <= x1)
            & (P[:, 1] >= y0) & (P[:, 1] <= y1)
            & (P[:, 2] >= z0) & (P[:, 2] <= z1)
        )
    return mask


def section_polygons(mesh, axis: str, value: float) -> list[dict[str, Any]]:
    """Slice a mesh with an axis-aligned plane and return 2-D rings.

    Each returned polygon is {"outer": Nx2 array, "holes": [Nx2 array, ...]}
    in the plane's 2-D coordinates (z-slice: x,y; x-slice: y,z; y-slice: x,z).
    Outer rings are CCW and holes are CW in that 2-D frame.
    """
    if axis not in PLANE_AXES:
        raise ValueError(f"axis must be x, y or z, got {axis}")
    origin = [0.0, 0.0, 0.0]
    normal = [0.0, 0.0, 0.0]
    origin[NORMAL_INDEX[axis]] = float(value)
    normal[NORMAL_INDEX[axis]] = 1.0
    path = mesh.section(plane_origin=origin, plane_normal=normal)
    if path is None:
        return []
    p2, to_3d = path.to_2D()
    u_idx, v_idx = PLANE_AXES[axis]

    def ring_to_uv(coords) -> np.ndarray:
        arr = np.asarray(coords, dtype=float)
        h = np.column_stack([arr, np.zeros(len(arr)), np.ones(len(arr))])
        world = (h @ to_3d.T)[:, :3]
        uv = world[:, [u_idx, v_idx]].copy()
        if _signed_area(uv) < 0:
            uv = uv[::-1].copy()
        return uv

    polygons = []
    for p in p2.polygons_full:
        outer = ring_to_uv(np.asarray(p.exterior.coords)[:-1])
        holes = []
        for interior in p.interiors:
            hole = ring_to_uv(np.asarray(interior.coords)[:-1])
            if _signed_area(hole) > 0:
                hole = hole[::-1].copy()
            holes.append(hole)
        polygons.append({"outer": outer, "holes": holes})
    return polygons


def _signed_area(points: np.ndarray) -> float:
    x = points[:, 0]
    y = points[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)))


def simplify_profile(points: np.ndarray, tolerance: float = 0.008) -> np.ndarray:
    """Ramer-Douglas-Peucker simplification of a closed loop, split at its far point."""
    if len(points) < 8:
        return points
    split = int(np.argmax(np.sum((points - points[0]) ** 2, axis=1)))
    sections = [points[: split + 1], np.vstack((points[split:], points[:1]))]
    simplified = []
    for section in sections:
        keep = {0, len(section) - 1}
        pending = [(0, len(section) - 1)]
        while pending:
            start, end = pending.pop()
            line = section[end] - section[start]
            length = np.linalg.norm(line)
            if length == 0:
                distances = np.linalg.norm(section[start + 1 : end] - section[start], axis=1)
            else:
                relative = section[start + 1 : end] - section[start]
                amounts = np.clip(relative @ line / (length * length), 0, 1)
                distances = np.linalg.norm(relative - amounts[:, None] * line, axis=1)
            if len(distances) and distances.max() > tolerance:
                index = start + 1 + int(distances.argmax())
                keep.add(index)
                pending.extend(((start, index), (index, end)))
        simplified.append(section[sorted(keep)])
    return np.vstack((simplified[0][:-1], simplified[1][:-1]))


def fit_circle(points: np.ndarray) -> dict[str, Any] | None:
    """Algebraic least-squares circle fit: 2ax + 2by + c = x^2 + y^2."""
    if len(points) < 4:
        return None
    x, y = points.T
    matrix = np.column_stack((2 * x, 2 * y, np.ones(len(points))))
    target = x * x + y * y
    try:
        values = np.linalg.lstsq(matrix, target, rcond=None)[0]
    except np.linalg.LinAlgError:
        return None
    cx, cy, c = values
    radius_sq = c + cx * cx + cy * cy
    if not np.isfinite(radius_sq) or radius_sq <= 0:
        return None
    radius = math.sqrt(float(radius_sq))
    residuals = np.abs(np.hypot(x - cx, y - cy) - radius)
    return {
        "center": [float(cx), float(cy)],
        "radius": float(radius),
        "max_residual": float(residuals.max()),
    }


def arc_geometry(start, through, end) -> dict[str, Any] | None:
    """Center/radius/sweep for a three-point arc (2-D points)."""
    ax, ay = map(float, start)
    bx, by = map(float, through)
    cx, cy = map(float, end)
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    radius = math.hypot(ax - ux, ay - uy)
    if radius < 1e-12:
        return None
    a0 = math.atan2(ay - uy, ax - ux)
    am = math.atan2(by - uy, bx - ux)
    a1 = math.atan2(cy - uy, cx - ux)
    if math.hypot(ax - cx, ay - cy) < 1e-9:
        sweep = 2 * math.pi
        ccw = True
    else:
        ccw_span = (a1 - a0) % (2 * math.pi)
        mid_ccw = (am - a0) % (2 * math.pi)
        if mid_ccw <= ccw_span + 1e-9:
            sweep = ccw_span
            ccw = True
        else:
            sweep = 2 * math.pi - ccw_span
            ccw = False
    return {
        "center": [float(ux), float(uy)],
        "radius": float(radius),
        "sweep_deg": math.degrees(sweep),
        "ccw": bool(ccw),
        "length": float(radius * sweep),
    }


def fit_segments(
    points: np.ndarray,
    tolerance: float = 0.012,
    simplify_tolerance: float = 0.008,
) -> list[dict[str, Any]]:
    """Greedy line / circular-arc fit of a closed profile.

    Each segment is either {"kind":"line", start, end, length, angle_deg} or
    {"kind":"arc", start, through, end, center, radius, sweep_deg, ccw, length}.
    The fit tolerance and the RDP simplification tolerance are independent.
    """
    pts = simplify_profile(np.asarray(points, dtype=float), simplify_tolerance)
    n = len(pts)
    loop = np.vstack((pts, pts[0]))
    result: list[dict[str, Any]] = []
    current = 0
    while current < n:
        best_end = current + 1
        best = None
        for end in range(n, current + 1, -1):
            sample = loop[current : end + 1]
            chord = sample[-1] - sample[0]
            length = float(np.linalg.norm(chord))
            rel = sample[1:-1] - sample[0]
            if length > 0:
                t = np.clip(rel @ chord / (length * length), 0, 1)
                line_error = float(np.max(np.linalg.norm(rel - t[:, None] * chord, axis=1))) if len(rel) else 0.0
            else:
                line_error = float("inf")
            if line_error <= tolerance:
                best_end = end
                best = ("line", None, line_error)
                break
            if len(sample) >= 5:
                circle = fit_circle(sample)
                if circle is not None and circle["max_residual"] <= tolerance and circle["radius"] < 1e5:
                    center = np.asarray(circle["center"])
                    angles = np.unwrap(np.arctan2(sample[:, 1] - center[1], sample[:, 0] - center[0]))
                    sweep = abs(float(angles[-1] - angles[0]))
                    if sweep < math.radians(175):
                        best_end = end
                        best = ("arc", sample[(len(sample) - 1) // 2], circle["max_residual"])
                        break
        if best is None:
            best = ("line", None, 0.0)
        kind, through, error = best
        start = loop[current]
        end_pt = loop[best_end]
        if kind == "line":
            chord = end_pt - start
            length = float(np.linalg.norm(chord))
            result.append(
                {
                    "kind": "line",
                    "start": [float(start[0]), float(start[1])],
                    "end": [float(end_pt[0]), float(end_pt[1])],
                    "length": length,
                    "angle_deg": float(math.degrees(math.atan2(chord[1], chord[0]))),
                    "fit_error": float(error),
                }
            )
        else:
            arc = arc_geometry(start, through, end_pt)
            if arc is None:
                # Degenerate circle fit: fall back to the chord.
                result.append(
                    {
                        "kind": "line",
                        "start": [float(start[0]), float(start[1])],
                        "end": [float(end_pt[0]), float(end_pt[1])],
                        "length": float(np.linalg.norm(end_pt - start)),
                        "angle_deg": float(math.degrees(math.atan2(end_pt[1] - start[1], end_pt[0] - start[0]))),
                        "fit_error": float(error),
                    }
                )
            else:
                result.append(
                    {
                        "kind": "arc",
                        "start": [float(start[0]), float(start[1])],
                        "through": [float(through[0]), float(through[1])],
                        "end": [float(end_pt[0]), float(end_pt[1])],
                        "center": arc["center"],
                        "radius": arc["radius"],
                        "sweep_deg": arc["sweep_deg"],
                        "ccw": arc["ccw"],
                        "length": arc["length"],
                        "fit_error": float(error),
                    }
                )
        current = best_end
    return result


def loop_report(
    points: np.ndarray,
    fit_tolerance: float = 0.012,
    simplify_tolerance: float = 0.008,
    circle_tolerance: float = 0.02,
) -> dict[str, Any]:
    pts = np.asarray(points, dtype=float)
    area = _signed_area(pts)
    circle = fit_circle(pts)
    segments = fit_segments(pts, fit_tolerance, simplify_tolerance)
    return {
        "area": abs(float(area)),
        "orientation": "ccw" if area >= 0 else "cw",
        "bbox": [float(pts[:, 0].min()), float(pts[:, 0].max()), float(pts[:, 1].min()), float(pts[:, 1].max())],
        "npoints": int(len(pts)),
        "segment_count": len(segments),
        "circle_fit": circle,
        "is_circle": bool(circle is not None and circle["max_residual"] <= circle_tolerance),
        "segments": segments,
    }


def mesh_summary(mesh) -> dict[str, Any]:
    return {
        "bounds": [[float(v) for v in row] for row in mesh.bounds],
        "extents": [float(v) for v in mesh.extents],
        "center": [float(v) for v in mesh.bounds.mean(axis=0)],
        "volume": float(mesh.volume),
        "area": float(mesh.area),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
    }


def element_summary(mesh) -> dict[str, Any]:
    """Small counts that help identify tessellation problems."""
    areas = np.asarray(mesh.area_faces, dtype=float)
    edges = mesh.edges_unique_length
    return {
        "faces_area_lt_1e-6": int((areas < 1e-6).sum()),
        "faces_area_lt_1e-4": int((areas < 1e-4).sum()),
        "edges_length_lt_1e-4": int((edges < 1e-4).sum()),
        "edges_length_lt_1e-3": int((edges < 1e-3).sum()),
    }


def write_json(path, data) -> None:
    import json
    from pathlib import Path

    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
