"""Reference-guided Blender remesh for organic / scan-like meshes.

This is an optional modelling helper, not the skill's measurement step.  For an
organic part where the source STL is available and a clean watertight Blender
mesh is wanted, it:

  1. voxel-remeshes a duplicate of the source,
  2. shrinkwraps the remesh to the source surface,
  3. triangulates and applies a collapse decimation,
  4. cleans degenerate / loose geometry and reports topology,
  5. saves a .blend and exports STL.

The result is a dense triangulated retopology whose shape is constrained by the
source mesh.  It is NOT a feature-by-feature parametric model; say so in the
report.  For a production asset, validate the export independently with
mesh_inspect.py and compare_mesh.py at feature-safe section heights.

Run from a shell:

  Blender --factory-startup --background --python blender_reference_remesh.py -- \
      source.stl --voxel-size 0.15 --decimate-ratio 0.2 \
      --out-blend final.blend --out-stl final.stl

This module deliberately starts from an empty scene.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--voxel-size", type=float, required=True,
                        help="voxel remesh size in source units (mm for typical STL); "
                             "smaller = more detail and more faces")
    parser.add_argument("--decimate-ratio", type=float, default=1.0,
                        help="collapse decimation ratio after remesh/triangulation (1 = no decimation)")
    parser.add_argument("--out-blend", required=True)
    parser.add_argument("--out-stl", required=True)
    parser.add_argument("--smooth-angle", type=float, default=30.0,
                        help="auto-smooth angle in degrees (0 = plain smooth shading)")
    parser.add_argument("--use-empty-scene", action="store_true", default=True,
                        help="start from an empty factory scene (default)")
    parser.add_argument("--no-empty-scene", dest="use_empty_scene", action="store_false",
                        help="keep the current scene and add the result to it")
    return parser.parse_args(argv)


def active(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def import_source(path):
    bpy.ops.wm.stl_import(filepath=str(Path(path).resolve()))
    selected = bpy.context.selected_objects
    if not selected:
        raise RuntimeError("no mesh was imported")
    obj = selected[0]
    if obj.type != "MESH":
        raise RuntimeError(f"imported object is {obj.type}, not a mesh")
    return obj


def apply_modifier(obj, modifier):
    active(obj)
    result = bpy.ops.object.modifier_apply(modifier=modifier.name)
    if "FINISHED" not in result:
        raise RuntimeError(f"modifier {modifier.name} failed: {result}")


def cleanup(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = (len(bm.verts), len(bm.faces), sum(1 for e in bm.edges if not e.is_manifold),
              sum(1 for e in bm.edges if e.is_boundary))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-7, edges=bm.edges)
    loose_edges = [e for e in bm.edges if not e.link_faces]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if not v.link_faces]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    after = (len(bm.verts), len(bm.faces), sum(1 for e in bm.edges if not e.is_manifold),
             sum(1 for e in bm.edges if e.is_boundary))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return before, after


def main():
    args = parse_args()
    if args.voxel_size <= 0:
        raise SystemExit("--voxel-size must be positive")
    if not (0 < args.decimate_ratio <= 1):
        raise SystemExit("--decimate-ratio must be in (0, 1]")
    if args.use_empty_scene:
        bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = "MILLIMETERS"

    # source as both the shape reference and the object to remesh
    source = import_source(args.source)
    source.name = "Source reference"
    candidate = source.copy()
    candidate.data = source.data.copy()
    scene.collection.objects.link(candidate)
    candidate.name = "Remeshed candidate"

    # 1) voxel remesh
    active(candidate)
    remesh = candidate.modifiers.new("Voxel remesh", "REMESH")
    remesh.mode = "VOXEL"
    remesh.voxel_size = args.voxel_size
    remesh.use_smooth_shade = True
    apply_modifier(candidate, remesh)
    print("after voxel remesh:", len(candidate.data.vertices), "verts", len(candidate.data.polygons), "polys")

    # 2) fit to the reference surface
    active(candidate)
    shrink = candidate.modifiers.new("Shrinkwrap to source", "SHRINKWRAP")
    shrink.target = source
    shrink.wrap_method = "NEAREST_SURFACEPOINT"
    shrink.offset = 0.0
    apply_modifier(candidate, shrink)
    print("after shrinkwrap:", len(candidate.data.vertices), "verts", len(candidate.data.polygons), "polys")

    # the source is no longer needed; remove only after the shrinkwrap is applied
    bpy.data.objects.remove(source, do_unlink=True)

    # 3) triangulate before decimation, so the result is independent of the remesh face polygon layout
    active(candidate)
    tri = candidate.modifiers.new("Triangulate", "TRIANGULATE")
    apply_modifier(candidate, tri)
    print("after triangulate:", len(candidate.data.vertices), "verts", len(candidate.data.polygons), "polys")

    if args.decimate_ratio < 1:
        active(candidate)
        dec = candidate.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = args.decimate_ratio
        apply_modifier(candidate, dec)
        print("after decimate:", len(candidate.data.vertices), "verts", len(candidate.data.polygons), "polys")

    # 4) cleanup and topology report
    before, after = cleanup(candidate)
    print("cleanup before (verts, faces, nonmanifold_edges, boundary_edges):", before)
    print("cleanup after  (verts, faces, nonmanifold_edges, boundary_edges):", after)

    # 5) shading / material
    active(candidate)
    if args.smooth_angle > 0:
        try:
            bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=math.radians(args.smooth_angle))
        except Exception:
            bpy.ops.object.shade_smooth()
    else:
        bpy.ops.object.shade_smooth()
    mat = bpy.data.materials.new("Reference remesh material")
    mat.use_nodes = True
    candidate.data.materials.clear()
    candidate.data.materials.append(mat)
    candidate.name = "Reference remesh"
    candidate["method"] = (f"reference-guided voxel remesh {args.voxel_size} + shrinkwrap + "
                           f"triangulate + decimate {args.decimate_ratio}; source={Path(args.source).resolve()}")
    candidate["note"] = "dense reference-guided retopology, not a feature-by-feature parametric model"

    # save/export
    blend_out = Path(args.out_blend)
    blend_out.parent.mkdir(parents=True, exist_ok=True)
    stl_out = Path(args.out_stl)
    stl_out.parent.mkdir(parents=True, exist_ok=True)
    active(candidate)
    bpy.ops.wm.stl_export(filepath=str(stl_out), export_selected_objects=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
    print("wrote", stl_out)
    print("wrote", blend_out)


if __name__ == "__main__":
    main()
