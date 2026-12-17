# Handing measurements to Blender or another mesh modeller

The `cad` skill owns parametric build123d models. When the next step is Blender, Rhino, or
another external modeller, this skill is the measurement front end: it supplies the envelope,
feature levels, exact profile loops and feature dimensions, then verifies whatever comes back.
For an organic part, a measured blockout usually needs a modelling pass; an optional
reference-guided remesh helper can produce a dense watertight Blender mesh when the source STL
is available (see below). Neither is a substitute for feature understanding.

## What to hand off

1. **Inspection facts** — `mesh_inspect.py --json-out ...`: envelope, extents, component volumes,
   major horizontal levels, tiny faces/slivers, suggested section heights. State units (STL has
   none) and whether the model's world frame is to be preserved.
2. **Raw section loops** — `export_reference.py`: envelope + all major horizontal levels + the
   actual ordered section rings (outer and holes) at chosen heights, not just fitted primitives.
   Use `--svg-dir` for one SVG profile sheet per slice. This is the important export for organic
   or dense shapes: a line/arc fit is a hypothesis, whereas the ring can be used as a Blender
   curve, a loft guide, or a 2D tracing reference.
3. **Feature dimensions** — centres, radii, diameters, slot widths, depths, pitch, wall
   thickness and any exact circle/line measurements from `mesh_sections.py` or a small check
   script. Record whether each is measured, fitted, nominal or assumed.
4. **The source STL** — for organic parts, keep it available in Blender as the visual/sculpt
   reference. The measured numbers alone are never a complete description of a sculpted part.

Example:

```bash
SKILL_DIR=...                                            # from the skill tool
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/export_reference.py" ref.stl \
    --axis z --at 5 --at 9 --at 15.5 --at 20.5 --at 38 --at 45 \
    --out ref_sections.json --svg-dir ref_sections_svg

# inside Blender (tested with Blender 5.3 headless):
blender --background --python "$SKILL_DIR/scripts/blender_import_reference.py" -- \
    ref_sections.json --blend-out ref_reference.blend
```

`blender_import_reference.py` creates cyclic POLY curves at the measured 3D positions, sets
the scene to millimetres, and colours outer loops black and holes red. It is a reference scene,
not a solid model. For Blender 4.x use the same script; the `bpy` API used is stable.

## Reference-guided remesh (optional production route for organic parts)

When a source STL is available and the goal is a **finished watertight Blender mesh** rather
than a feature tree, the practical route is to let the source surface constrain a dense
retopology. The measured sections still define units, feature levels and validation planes, but
the final surface is driven by the source mesh. Say this explicitly in the report.

Tested helper (Blender 5.3, headless):

```bash
blender --factory-startup --background --python "$SKILL_DIR/scripts/blender_reference_remesh.py" -- \
    ref.stl --voxel-size 0.15 --decimate-ratio 0.2 \
    --out-blend final.blend --out-stl final.stl
```

The helper starts an empty scene, imports the source twice, voxel-remeshes a duplicate,
shrinkwraps it to the source with nearest-surface-point, removes the source, triangulates,
applies collapse decimation, cleans doubles/degenerates/loose geometry, sets mm units, and
writes a .blend + STL. It reports vertex/face counts and non-manifold/boundary edge counts.

Benchy test (2026-12-17): voxel 0.15 mm → shrinkwrap → triangulate → decimate 0.2 produced a
**205,794-triangle, 102,889-vertex**, one-component watertight mesh with 0 non-manifold edges
and 0 boundary edges. Against the 225,154-triangle source (31.004 × 60.001 × 48.000 mm,
15,550.531 mm³): extents error 0/−0.0046/+0.0001 mm, volume +0.0247%, 14 feature-safe sections
IoU 0.99600–0.99990, and 100k surface samples per direction gave mean 0.0018 mm, p99 0.0484 mm
and max 0.3169 mm. The few >0.1 mm points are localized at thin step/edge features (for
example the two symmetric hull/deck edge points around (120.2, 122.1, 9.54) and
(135.8, 122.1, 9.49)); they are the cost of voxel resolution, not missing large components.
The finished asset retained the source frame; the visual features (hull, open deck, cabin
windows/arches, roof, chimney, wheel, portholes) were present.

Practical notes:

- Pick the voxel size from the smallest feature to preserve; halving it roughly quadruples the
  face count. 0.15 mm preserved the Benchy features; 0.25 mm was already clean but slightly
  softer. Check the output, do not copy the number blindly.
- Starting from a watertight voxel remesh was more robust than raw QuadriFlow here: QuadriFlow
  at 20k and 120k quads left 27 and 42 degenerate/sliver output components in the exported STL
  and, after shrinkwrap/cleanup, 18 and 30 non-manifold edges around thin features. A voxel
  remesh was manifold by construction.
- Decimate after the remesh+shrinkwrap; then check the final topology and volume again. If a
  post-decimation shrinkwrap is used, compare it — it can improve a little or slightly worsen
  thin edges.
- This produces a dense triangulated retopology, not editable quads and not a parametric
  feature history. For an editable low-poly/quad asset, budget a separate retopology pass.
- `compare_mesh.py` at an exact major feature plane can be misleading for a remesh: a near-
  horizontal step shifted by a fraction of a voxel changes polygon counts and IoU sharply.
  Benchy z=8.5 (a feature plane) gave IoU 0.642, while z=8.4 and z=8.6 gave 0.99993 and 0.99455;
  z=24.611 gave 0.987, while 24.5 and 24.7 were about 0.997. Use feature-safe heights for
  sign-off and report exact-plane values separately as diagnostic information.

## Choosing section heights

- Mechanical/prismatic parts: one slice in each flat layer, mid-feature, away from fillet
  tangents and vertex planes; use X/Y slices for wall thickness and holes.
- Organic parts: choose enough heights to follow the curvature (dense near broad smooth areas,
  denser near shoulders/overhangs/topology changes), and include every feature level that the
  inspection found. `--auto` gives midpoints between major levels as a starting point; review
  the loop counts and add heights where topology changes.
- Keep the original world coordinate frame. If the candidate later preserves that frame, verify
  with `compare_mesh.py --align none`; bbox alignment can hide or exaggerate a missing flare.

## Modelling guidance for Blender

1. Import the reference curves and set units to mm. Check the date/measurement frame against the
   source STL; do not rescale by eye.
2. Use the raw rings as blueprints for the component they actually describe. Do not loft the
   largest outer loop through heights where topology changes (a hull becomes open, windows
   appear, a superstructure joins, holes merge). Stop a loft at a stable zone, then model the
   next component separately and boolean-union.
3. Use measured feature dimensions for holes, radii, slots, wall thickness and overhangs.
4. Inspect the reference STL visually for sculpted features that the sections do not express
   (fillets, blended transitions, freeform surfaces, embossed text). Model those with Blender
   tools; the skill cannot infer them from a few numeric values.
5. Keep the model watertight and check boolean results (connected components, non-manifold
   edges). Export the STL and run the independent comparison in this skill.

## Verification and its limits

- `mesh_inspect.py` on the Blender STL: one expected solid, watertight, no zero-volume slivers.
- `compare_mesh.py` against the source STL: volume, section IoU at feature heights, and
  area-weighted surface distances. Log exclusions (text/logos, deliberately omitted details).
- A reference-curve scene is not a reconstruction. A blockout whose only matching feature is the
  envelope is not sign-off. Report which dimensions/sections were matched and which features
  were omitted.
- **Naive section lofting is not a general reverse-engineering method.** In the Benchy test
  (2026-12-17), a loft from the last full hull slice matched the lower hull at z=5 (IoU 0.996)
  but missed the upper flare, open deck, windows, roof shape and wheel. A plain solid blockout
  was 31% too heavy overall, even though the measured chimney (z=45 IoU 0.999) and roof
  footprint (z=38 IoU 0.922) were faithful. A later reference-guided remesh (above) reached a
  finished asset, but that route uses the source surface, not scalar measurements, for final
  shape. Measurement alone is not a model.
