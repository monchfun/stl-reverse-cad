---
name: stl-reverse-cad
description: Reverse-engineer an STL/mesh into measured dimensions, an accurate parametric CAD/STEP model and an independent verification report, and export raw measurement/section guides for downstream Blender or other modellers. Use for 从 STL 或网格反推精确尺寸、重建 STEP、Blender 测量交接、精度验证、截面/圆弧/圆角测量、组件体积与表面距离对比 (mesh-to-CAD reverse engineering, dimension recovery, reconstruction verification). Complements the cad skill; not for simple viewing, mesh repair, DFM or slicing.
license: MIT
metadata:
  version: "1.4"
---

# STL reverse engineering and verification

Use this skill when the input is a mesh (STL, and generally any triangle mesh) and the job is to
measure it, rebuild it as parametric CAD/STEP, or prove how closely a rebuild matches it.

For CAD operations — build123d modeling, text-to-cad's `cad run`/`cad export`/`cad snapshot`,
the CAD Viewer and exports — load the `cad` skill and follow its contract. This skill adds the
measurement, reconstruction strategy and independent verification discipline that the `cad` skill
does not prescribe.

## Relationship to the `cad` skill (no conflict)

They operate on different sides of the same pipeline and should be used together:

| Concern | `cad` skill | `stl-reverse-cad` skill |
|---|---|---|
| Model contract, build123d, text-to-cad runs | owns it | defers to it |
| Exact B-rep dimensions/checks (`cad inspect`, model checks) | owns it | uses its results; mesh measurements are bounded by tessellation |
| Exports (STEP/STL/...), viewer links, snapshots | owns it | requests exports; reviews snapshots |
| STL measurement, section fitting, feature hypotheses | not covered in depth | owns it |
| Independent mesh-vs-reference verification, section IoU, surface distance | not covered | owns it |
| Assembly component sampling, intentional exclusions | not covered | owns it |

- A triangle mesh is **data**, not a B-rep. `cad`'s `read_mesh` exposes vertices/triangles and
  mesh numbers; a mesh cannot simply be exported as STEP. Build a parametric model (preferred
  for prismatic/rounded parts) or construct a faceted B-rep solid from a cleaned mesh (valid
  B-rep, but every face is a planar polygon, not design history) and label it honestly.
- Do not use viewer/mesh approximate measurements where `cad inspect` or an in-model check gives
  exact B-rep dimensions. Conversely, do not treat a valid B-rep or a vertex-residual check as
  proof that the exported mesh/test matches the source STL — run the independent mesh comparison.
- This skill is modeller-neutral: it verifies STEP/STL output from text-to-cad/build123d or from
  another B-rep modeller (for example a dedicated mesh-to-CAD or parametric tool). Use
  text-to-cad/build123d when a clean parametric mechanical model is the goal; for organic or
  very dense meshes, dedicated mesh cleanup / solid conversion can be more practical, then verify
  here. Do not hide a faceted conversion inside a claim of "parametric reconstruction".

## Measurement handoff to Blender / other modellers

When the next step is Blender (or another mesh-oriented modeller), the deliverable is the
measurement dossier, not a completed model: envelope, feature levels, raw section rings,
feature dimensions and the source STL. Run `scripts/export_reference.py` for a JSON with the
actual ordered loops (plus optional per-slice SVG reference sheets), and use the optional
`scripts/blender_import_reference.py` to place those loops in a Blender scene as reference
curves (tested with Blender 5.3 headless). Do not rely on line/arc fits for organic contours, and
do not treat a loft across topology changes as the part. See
[references/blender.md](references/blender.md) for the workflow, limits and the Benchy test
record. The final Blender STL still comes back here for independent comparison.

For an organic part where the source STL is available, a dense **reference-guided retopology**
is often the practical production route: `scripts/blender_reference_remesh.py` (voxel remesh →
shrinkwrap → triangulate → decimate → cleanup) produced a watertight 205,794-triangle Benchy at
mean 0.0018 mm / p99 0.0484 mm. It is a reference-driven triangulated retopology, not a
feature tree; say that explicitly, and validate at **feature-safe** section heights (exact major
feature planes can be misleading for remeshed organic forms).

## Rules that prevent false confidence

- **Confirm scope before measuring.** Ask or infer: include underside text/logos? preserve the
  STL's world frame? target format/units/tolerance? full part or partial/one feature? If a feature
  (e.g. an engraving) is intentionally omitted, record it and exclude it by box from comparisons;
  never silently drop material.
- **An STL assembly is a bag of connected bodies, not necessarily semantic parts.** Paint, labels
  and inserts are often separate shells, and a random body can be only a marking layer. Define
  the selection population, use `extract_components.py` with a recorded seed, and state what was
  selected (whole assembly vs named bodies).
- **STL carries no units.** State the assumed unit (normally mm) and verify against the task. A
  wrong scale passes every self-consistent check.
- **Separate measured facts from assumptions.** Mark each dimension as measured, snapped to a
  nominal value, or assumed from a family/standard. Fitted primitives (line/circle/arc) are
  hypotheses until checked against nested sections and whole-surface residuals.
- **"Exact" is bounded by mesh tessellation and measurement uncertainty.** Never claim more
  precision than the STL supports.
- **Vertex-only validation is not enough.** Sign-off needs (1) a valid B-rep with the expected
  bodies, (2) STL-vertex residuals to the B-rep, and (3) an area-sampled mesh comparison with
  component volumes, section IoU and surface distances. A wrong surface between vertices can hide
  from (2); STL export artifacts can also create phantom mismatches in (3) — inspect both.
- **Log time and attempts.** Record wall-clock phases and actual compute times separately. A
  4-hour wall clock is usually reverse engineering, not CAD runtime.

## Workflow

1. **Inspect the mesh.** Run `scripts/mesh_inspect.py` on the reference. Record material volume,
   extents, connected components, watertightness, horizontal feature levels, sliver/tiny-face
   counts and suggested section heights. Treat sliver shells (zero/near-zero volume) as
   tessellation findings, not bodies. For multi-body files, list/extract bodies with
   `extract_components.py`; selection by volume, index or reproducible random sample is recorded
   in a manifest. Decide explicitly whether bodies belonging to one semantic product (base plus
   marking layers) are validated together.
2. **Measure profiles.** Run `scripts/mesh_sections.py` at mid-feature heights, away from fillet
   tangents and vertex planes. For Z layers use one slice in the flat part of each layer; add
   X/Y-normal slices for wall thickness, hole diameters and fillet radii. Read the JSON
   centres/radii/sweeps and fit errors. Check loop-level circle fits for holes/fillets; when a
   curve yields many different local radii it is probably a spline/offset curve, not a set of
   design circles. Write a measurement table with value, method, and confidence. On organic or
   dense freeform meshes (many horizontal levels, thousands of tiny faces, freeform sections),
   fitting still runs but its radii are approximations, not design features; do not promise a
   clean parametric rebuild with this workflow.
3. **Rebuild or hand off.** For parametric CAD, put measured constants at the top of the model,
   preserve the STL frame unless the user asks otherwise (or report the translation/rotation),
   and use the `cad` skill. Run `cad run` and export the requested STEP; export a fine candidate
   STL (e.g. `cad export <id> candidate.stl --tolerance 0.005` or `scripts/check_brep.py
   --stl-out`). If the downstream tool is Blender or another external modeller, use
   `scripts/export_reference.py` and [references/blender.md](references/blender.md) to hand over
   raw sections and measured dimensions instead of pretending this skill builds the model.
4. **Verify independently.**
   - `scripts/check_brep.py` (inside the `cad` environment) for validity, solids, volume, bbox,
     tiny faces/short edges, and optional STL-vertex residuals to the B-rep.
   - `scripts/compare_mesh.py` compares the exported candidate STL to the reference STL with
     trimesh/shapely/scipy: component volumes, section IoU, and 100k area-weighted samples each
     way with exact point-to-mesh distance. Use `--exclude-box` only for documented intentional
     omissions; choose sections outside those regions. Use `--quick` (20k samples, at most 4 auto
     sections) for iteration; use the full profile (100k, explicit key sections) for sign-off.
   - Take snapshots with the `cad` skill (top, iso, bottom if relevant) and inspect geometry and
     expected features visually.
5. **Iterate on failures, then report.** Localize every outlier (coordinates), decide whether it
   is a measurement/nominal assumption, a modeling mistake, or a tessellation artifact; fix real
   mistakes and re-run all checks on the final exports. Report the measurements, assumptions,
   exclusions, residuals, timings, files and limitations.

## Scripts

Resolve script paths against this skill's base directory (set `SKILL_DIR` to the base directory
reported by the skill tool; quote it because it can contain spaces). The five uv-run scripts
(`mesh_inspect`, `mesh_sections`, `export_reference`, `extract_components`, `compare_mesh`) carry
PEP 723 dependency headers; run them with `uv run "$SKILL_DIR/scripts/<name>.py" ...` (or install
those dependencies in an isolated environment). `check_brep.py` must run in the CAD kernel
environment: `cad run "$SKILL_DIR/scripts/check_brep.py" ...`. The optional Blender scripts
(`blender_import_reference.py` for reference curves, and `blender_reference_remesh.py` for a
reference-guided watertight remesh) run inside Blender, not with uv.

```bash
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/mesh_inspect.py" ref.stl \
    --json-out ref.inspect.json --out ref.inspect.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/mesh_sections.py" ref.stl \
    --axis z --at 3.12 --at 9.5 --at 12.001 --json-out ref.z.json --out ref.z.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/mesh_sections.py" ref.stl \
    --axis x --at 720 --json-out ref.x.json
cad run "$SKILL_DIR/scripts/check_brep.py" model.step --stl ref.stl \
    --stl-out candidate.stl --out brep.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/compare_mesh.py" \
    --candidate candidate.stl --reference ref.stl \
    --sections 1.51,4.01,8.49,9.51,11.49,12.21 --samples 100000 --out compare.md
# iterative first pass:
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/compare_mesh.py" \
    --candidate candidate.stl --reference ref.stl --quick --out compare.quick.md
# handoff to Blender: raw loops + dimension dossier, then a reference-curve scene
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/export_reference.py" ref.stl \
    --axis z --at 5 --at 9 --at 15.5 --at 38 --out ref_sections.json --svg-dir ref_sections_svg
blender --background --python "$SKILL_DIR/scripts/blender_import_reference.py" -- \
    ref_sections.json --blend-out ref_reference.blend
# optional reference-guided remesh for an organic source (starts an empty scene):
blender --factory-startup --background --python "$SKILL_DIR/scripts/blender_reference_remesh.py" -- \
    ref.stl --voxel-size 0.15 --decimate-ratio 0.2 --out-blend final.blend --out-stl final.stl
# multi-body input: reproducible selection of 2 main bodies:
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/extract_components.py" assembly.stl \
    --out-dir parts --min-volume 10000 --random 2 --seed 20261217
```

The heights above are examples from one part; choose heights for the part being measured.
When the user asked to omit a feature, add
`--exclude-box x0,x1,y0,y1,z0,z1` (in the reference frame, repeatable) to `check_brep.py` and
`compare_mesh.py`, and choose section heights outside that feature. Never copy an example box
from a different part.

Call `--help` on each script for its full options and defaults. Read JSON/Markdown with the
file-read tools; do not paste huge JSON into the conversation. See
[references/method.md](references/method.md) for measurement and acceptance detail,
[references/pitfalls.md](references/pitfalls.md) for failure modes, and
[references/report-template.md](references/report-template.md) for the final report.

## Acceptance guidance (adapt to the part and the stated tolerance)

- B-rep valid; expected number of solid bodies; every reference solid accounted for (or mismatch
  explained). All dimensions re-measured on the exported STEP/STL, not just the in-memory shape.
- Vertex residuals: no unexplained outlier above the task tolerance; typical first target is
  max ≤ 0.05 mm with the STL tessellation floor considered. Record min/median/p95/p99/max and
  outlier coordinates; report intentional exclusions separately.
- Independent comparison: component volume/bboxes match; section IoU typically ≥ 0.995 (small
  layers or coarse STL tessellation may be lower); surface mean ≈ ≤ 0.01 mm and p99 ≤ 0.05 mm on
  the tolerance scale; any max outlier above ~0.05 mm must be localized and explained. If the
  user gave explicit numeric tolerances, use theirs and do not declare a pass with unexplained
  deviations.
- Candidate STL watertightness is a quality signal, not a substitute for B-rep validity. A valid
  B-rep can tessellate badly; an STL with slivers/open T-junctions must not be presented as
  "proven geometry" without checking the B-rep and an alternate export.
- Report time: wall-clock phases, active attempts, final build/export runtime. Do not imply a
  long wall time was CAD computation.
- `--quick` results are for iteration, not sign-off. Re-run the full profile on the final export.
- For assemblies, validate the whole assembly or the defined bodies; do not compare one marking
  layer and call the whole part verified.
- The mesh comparison uses batch-safe closest-point queries (trimesh can throw MemoryError with
  100k samples on dense candidate meshes); use `--quick` while iterating and the full profile
  for final checks. A full 100k pass may take tens of seconds on dense meshes — that is compute,
  not a failed check.
- For a remeshed organic form, test at **feature-safe** heights, not exact major feature planes.
  A near-horizontal step shifted by a fraction of a voxel can change polygon counts sharply; in
  the Benchy final, z=8.5 gave IoU 0.642 while z=8.4/8.6 gave 0.99993/0.99455, and z=24.611
  gave 0.987 while z=24.5/24.7 were ~0.997. Report the safe heights as validation and any
  exact-plane values separately as diagnostics.

## Capability boundaries observed in validation

- **Mechanical / prismatic / rounded parts** with layered features are the sweet spot: measure
  sections, fit line/arc primitives, rebuild, and verify. The scripts stayed fast on a
  291k-triangle, 116-component assembly and a 225k-triangle 3D Benchy (inspection ~1 s; quick
  mesh comparison of Benchy with 20k samples each way ~5 s; full 100k-profile ~23 s in the test
  environment).
- **Assemblies**: inspection and verification work at 100+ bodies, but grouping bodies into
  semantic parts (base versus marking layers) is not automatic. Extract/report the bodies or the
  selected sample; do not assume one connected body is one product.
- **Organic / freeform / dense scans**: verification (mesh comparison) works and is useful, but
  line/arc section fitting is exploratory rather than a feature tree. A clean parametric CAD
  rebuild of such a part is not produced automatically by this skill; use spline/NURBS/loft or a
  dedicated mesh-to-CAD method and use this skill to verify the result. For a finished Blender
  mesh, the optional source-guided remesh workflow above is a realistic route; label it as a
  dense retopology, not as feature recovery.
- **Verification is not reconstruction**: verifying a pre-existing candidate does not prove the
  skill rebuilt it. Say clearly which candidate was verified and where it came from.
- **Blender / external modelling** (tested 2026-12-17 with Blender 5.3): the skill exports
  accurate raw sections/dimensions and a reference-curve scene. A deliberate simple blockout
  (solid deck/cabin, no windows/arches/wheel, no upper hull flare) matched the lower hull and
  chimney but was 31% too heavy overall — measurement is not a substitute for feature
  decomposition and modelling. The optional reference-guided remesh helper later produced a
  **finished watertight Benchy**: voxel 0.15 mm → shrinkwrap → triangulate → decimate 0.2,
  205,794 triangles, 1 component, 0 non-manifold/boundary edges, extents within 0.005 mm, volume
  +0.0247%, 14 feature-safe section IoU 0.9960–0.9999, 100k-samples mean 0.0018 mm / p99 0.0484
  mm. Max 0.3169 mm is localized at thin step/edge features. This is a dense, triangulated,
  source-constrained retopology — not an editable feature tree or parametric model. See
  [references/blender.md](references/blender.md).

## Known traps (details in references/pitfalls.md)

- Fillet radius equal to the wall height or plan corner radius: OCC refuses or makes tiny
  corner arcs; test a 0.01 mm smaller radius, document it, and re-verify.
- OCC extends fillets along tangent edge chains; the reference may keep the tangent continuation
  sharp. Recover over-cut material from the pre-fillet body if needed. Restoring too much can
  remove a legitimate end blend — surface sampling will find it; iterate and report.
- Invalid B-rep fillet check (`IsDone` true, analyzer false): try direct OCP `MakeFillet` +
  `ShapeFix_Shape`, then re-check validity, volume and surface distances.
- STL tessellation can skip a tiny face and create a multi-mm phantom gap, or produce zero-volume
  sliver shells. Inspect tiny faces/edges in the B-rep, compare exports at another tolerance, and
  never attribute a phantom distance to geometry without that check.
- Underside text/engraving: if required, trace the floor loops at its depth (or fit the actual
  font); if excluded, filter its box from samples and avoid sections through it. In the report,
  say the excluded feature is not verified.

## Automation limits

The scripts reliably measure/slice/fit/verify and can hand raw sections/dimensions to Blender
or another modeller; they do **not** turn an arbitrary STL into a production-ready feature tree
automatically. Feature recognition, design intent, nominal snapping, fillet strategy, topology
changes and deciding what is "the same part" remain agent/user judgement. This is a
semi-automatic, evidence-driven measurement/reconstruction workflow, not a push-button
mesh-to-CAD or mesh-to-Blender converter.
