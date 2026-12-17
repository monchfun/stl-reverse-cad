# Handing measurements to Blender or another mesh modeller

The `cad` skill owns parametric build123d models. When the next step is Blender, Rhino, or
another external modeller, this skill is the measurement front end: it supplies the envelope,
feature levels, exact profile loops and feature dimensions, then verifies whatever comes back.
It does not write Blender geometry automatically.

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
  footprint (z=38 IoU 0.922) were faithful. Measurement alone is not a model; Blender still
  needs feature decomposition and modelling. The working record is in the workspace
  `blender-validation/REPORT.md`.
