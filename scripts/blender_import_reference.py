"""Import an export_reference.py JSON into Blender as reference curves.

Run inside Blender:

    blender --background --python blender_import_reference.py -- \
        sections.json --blend-out reference.blend

The curves are placed at their measured 3D positions (mm; the scene is set to
millimetres).  They are guides for modelling, not a reconstruction.  Outer
loops are black, holes red; each loop is a cyclic POLY curve.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json")
    parser.add_argument("--blend-out", default=None)
    parser.add_argument("--collection", default="STL reference sections")
    parser.add_argument("--bevel", type=float, default=0.0, help="curve bevel depth in mm; 0 for hairline curves")
    args = parser.parse_args(argv)
    return args


def make_curve(collection, name, points_xyz, color, bevel):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    if bevel:
        curve.bevel_depth = bevel
        curve.bevel_resolution = 0
    spline = curve.splines.new("POLY")
    spline.points.add(len(points_xyz) - 1)
    for point, xyz in zip(spline.points, points_xyz):
        point.co = (float(xyz[0]), float(xyz[1]), float(xyz[2]), 1.0)
    spline.use_cyclic_u = True
    obj = bpy.data.objects.new(name, curve)
    obj.color = color
    collection.objects.link(obj)
    return obj


def main():
    args = parse_args()
    data = json.loads(Path(args.json).read_text())
    axis = data["axis"]
    u_name, v_name = data["plane_coordinates"]

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = "MILLIMETERS"

    collection = bpy.data.collections.get(args.collection)
    if collection is None:
        collection = bpy.data.collections.new(args.collection)
        scene.collection.children.link(collection)

    outer_color = (0.02, 0.02, 0.02, 1.0)
    hole_color = (0.8, 0.02, 0.02, 1.0)
    created = 0
    for slice_data in data["slices"]:
        value = float(slice_data["at"])
        for pi, polygon in enumerate(slice_data["polygons"]):
            loops = [("outer", polygon["outer"]["points"], False)]
            loops += [(f"hole{h}", hole["points"], True) for h, hole in enumerate(polygon["holes"])]
            for role, points, is_hole in loops:
                if not points:
                    continue
                coords = []
                for u, v in points:
                    if axis == "z":
                        coords.append((u, v, value))
                    elif axis == "x":
                        coords.append((value, u, v))
                    else:  # y
                        coords.append((u, value, v))
                name = f"{axis}={value:.4f} poly{pi} {role}"
                make_curve(collection, name, coords, hole_color if is_hole else outer_color, args.bevel)
                created += 1

    print(f"imported {created} reference loop(s) from {args.json}")
    if args.blend_out:
        out = Path(args.blend_out).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(out))
        print(f"saved {out}")


if __name__ == "__main__":
    main()
