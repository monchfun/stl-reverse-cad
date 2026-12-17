# Method: from STL to verified parametric CAD

This is the expanded recipe for the `stl-reverse-cad` skill. It is written for an agent that
should leave an auditable measurement trail and a reconstruction that has been independently
tested — not for a one-shot approximation.

## 0. Start with the contract

Before touching geometry, settle with the user (or state as assumptions):

- Include underside text/engravings/logos, markings, embossed labels? They are often the most
  expensive feature to recover and may be deliberately omitted. Record the decision.
- Should the model preserve the STL's world frame, or be centered/repositioned? Preserve the
  frame unless told otherwise; record any translation.
- Units (STL is unitless; assume mm only after confirming or by convention), target file format
  (STEP B-rep, STL, 3MF, GLB), intended use (printing, CNC, CAD editing, inspection), and any
  numeric tolerance.
- Do not silently discard components, holes, fillets or features. If something is excluded from
  comparison, say so and list it.

## 1. Inspect and measure: what the mesh actually says

### 1.1 Envelope, bodies, feature levels

`mesh_inspect.py` reports:

- bounds/extents/center, sum of signed volume, area, face/vertex counts;
- watertight/winding status; raw vs solid vs sliver component counts;
- horizontal levels (area-weighted face planes) and suggested midpoints;
- small-face/short-edge counts that flag possible tessellation trouble.

Record the expected body list. A "single part" STL often contains separate marking stripes or
labels; use connectivity and volumes to account for all bodies before building.

#### Multi-body assemblies and random sampling

- `extract_components.py` splits connected bodies, treats zero/near-zero volume shells as
  slivers, and exports a selected subset (all, largest N, sorted indices, or a reproducible
  random sample) with a manifest describing the population rule and seed.
- Define the population **before** sampling. A large assembly may contain 22 main bodies and 94
  small marking layers; a uniform random body is usually a decorative layer, not a complete
  mechanical part. If the requested validation is of "parts", state a population such as main
  bodies above a volume threshold and record it, or group marking layers by footprint with their
  base. Do not silently pick a convenient body after seeing the sample.
- A random sample should be uniform within the declared population; record the seed, the sorted
  population rule and the selected indices/volumes. Preserve the source coordinates when exporting
  bodies so verification can use the original frame if needed.
- Whole-assembly inspection is a topology/count/size check; it does not replace measuring
  representative bodies. For verification, split out the relevant bodies rather than comparing
  every decorative shell in a 100+ body file unless the whole assembly is the deliverable.

### 1.2 Section planes

Use horizontal (Z-normal) planes at heights where the profile is a true boundary, and vertical
(X/Y-normal) planes for thickness, hole diameters and fillet radii.

- **Mid-feature heights** avoid vertex planes and fillet tangents. For a 9 mm base with a
  1.49 mm underside round, z ≈ 3.1 is a clean base section; z = 0 or z = 1.49 is not.
- Do not pick a height equal to a horizontal face height. `mesh_sections.py` warns when a plane
  nearly coincides with a mesh vertex coordinate.
- For each layer, inspect the profile at several heights (near the bottom of a round, just above
  the round, mid-layer, just below the top). The change in section area with height is
  informative: for a straight edge round of radius r, the inset at height h below the top is
  `r - sqrt(r^2 - min(h,r)^2)`; multiply by the boundary length and compare with the measured
  area change. This estimates small rounds and fillets without guessing.
- A vertical section across a round profile (for example at a hole centre) shows the radius
  and its tangent points directly. Use it to measure the underside round, rail-top round and any
  root fillets.

### 1.3 Profile fitting and what it means

`mesh_sections.py` uses:

1. Ramer–Douglas–Peucker simplification of each closed ring (`--simplify`, default 0.008 mm);
2. a greedy longest-segment fit with either a line (chord distance ≤ `--tolerance`) or a
   least-squares circle (radial residual ≤ `--tolerance`, sweep < 175°). The circle is fitted by
   `2ax + 2by + c = x² + y²`, radius `sqrt(c+a²+b²)`;
3. a whole-loop circle fit (`circle_fit`) for holes and round corners. `is_circle` is true when
   the whole ring's radial residual is below `--circle-tolerance`.

Use the fitted result as evidence, not as truth:

- **Lines** give real design directions and edges. Snap obvious cardinals/parallel families
  after checking the residuals.
- **Whole circles** (holes, bosses, corner holes) give reliable centres/diameters. Snap to
  plausible nominal values only if the measured value and geometry support it; report the
  departure.
- **Many small local arcs of varying radius** usually means the original curve is a spline or an
  offset curve, not a set of design arcs. Fitting arcs is still useful for a B-rep approximation,
  but do not invent original "radii" from it. Fitting a spline (or building offset arcs) may be
  cleaner; test the result against the mesh.
- **Small rounds** are often 1.49 rather than 1.5 in these generated parts (the CAD kernel was
  given a slightly smaller radius to avoid a degenerate corner). If the mesh supports 1.49 and
  1.5 both, prefer the value that can actually be modelled and re-verify; state the difference.

#### Organic, dense or scan-like meshes

A dense printed/organic model (for example a 3D Benchy with >200k triangles) can have hundreds of
minor horizontal Z levels and thousands of tiny faces. `mesh_inspect.py` reports the major levels
and suggested heights; treat them as starting points, not a feature list. Section cutting and
line/arc fitting still run (often in about a second), but the resulting set of short lines and
local arcs is an approximation of freeform geometry — **not** a set of nominal design radii or
dimensions. Use sections for qualitative checks (where a hole/window exists, overall envelopes,
layer thickness), and use independent mesh comparison for sign-off. A clean parametric CAD model
of such an organic body is outside this skill's automatic scope: it needs spline/NURBS/loft
modeling or a dedicated mesh-to-CAD tool, then verification with these scripts.

### 1.4 Text and engraving (only if requested)

If the user wants underside/inlaid text:

1. Locate its floor plane: often horizontal triangles at a small depth (for example z = 1 mm in
   a base starting at z = 0).
2. Extract the coplanar floor triangles, trace boundary loops, and treat the glyphs as a
   separate 2D region; identify holes/counters (e.g. `o`, `e`, `©`).
3. Either trace those loops as polygonal B-rep profiles (faithful to the mesh, more edges) or
   identify the font/cap height/baseline/position and create text; verify area, bbox and IoU
   against the mesh floor region.
4. Add the engraving as a cut of measured depth from the base; check that the top face of the
   cut is at the measured depth.
5. Record the text outline method (trace vs font) and its accuracy. If the user excluded text,
   do not quietly model it, and filter its region from surface comparisons.

### 1.5 Measurements table

Before modelling, write a table like:

| Feature | Value | Evidence / method | Status |
|---|---|---|---|
| overall extents | 178 × 107.99 × 12.4 | bbox | measured |
| base thickness | 9.0 | horizontal levels + sections | measured |
| ... | ... | ... | measured / nominal / assumed |

This table is the core of "reverse-engineering the dimensions" and becomes part of the final
report. Keep the JSON section outputs alongside it.

## 2. Build with text-to-cad / build123d

Follow the `cad` skill's model contract. Practical rules specific to reconstruction:

- Put all measured constants at the top of the model script; derive features from them.
- Preserve the STL world frame by default. If you center or move it, report the exact transform.
- Prefer clean analytic primitives for identified features (lines, arcs, circles) and use fitted
  lines/arcs/splines only where the shape is genuinely freeform. Keep the feature count sane.
- Fuse separate components only where the reference is one body (for example rail onto base),
  then label the resulting bodies. Do not merge marking stripes that are separate in the STL.
- Rounds/fillets:
  - OCC refuses a fillet whose radius equals a wall height or the adjacent plan radius (e.g.
    0.4 mm round on a 0.4 mm stripe; 1.5 mm round around a 1.5 mm plan corner). Try 0.01 mm
    smaller and record it; a 0.01 mm deviation is usually far below the STL tessellation. Verify.
  - OCC fillets follow tangent-continuous edge chains. If the reference stops a fillet at a
    tangent vertex while leaving the continuation sharp, OCC may over-round. Options: construct
    the continuation separately, or apply the fillet and restore over-cut material with a boolean
    from the pre-fillet body. Any restore box must be tested by surface sampling; over-restoring
    can remove a legitimate end blend.
  - The fillet builder can report `Build()` done while `BRepCheck_Analyzer` marks the shape
    invalid. Try a direct OCP `BRepFilletAPI_MakeFillet` + `ShapeFix_Shape`, then check validity,
    volume and the final surface comparison. Sometimes the geometry is right except for the
    check; sometimes ShapeFix creates legal but slightly different transitions — verify.
  - Small faces and short edges near where a round meets a corner can break STL tessellation
    later. Inspect `check_brep.py`'s tiny-face/short-edge report; a slightly different radius
    (for example 1.48 instead of 1.49) can fix an export gap at negligible cost. Document it.
- Use `bd.Face`/`Wire`/`Solid.extrude` or the project's existing patterns; keep the model
  deterministic. Label bodies. Export only after the final geometry is valid.

## 2.5 Hand-off to Blender or another external modeller

The measured form of an organic or dense part is often a section profile, not a handful of tidy
parameters. Before a Blender (or Rhino/CAD) session:

1. Run `export_reference.py` at feature levels and at heights chosen to follow topology changes.
   The JSON carries the envelope, the major levels and the ordered outer/hole rings; `--svg-dir`
   writes one reference sheet per slice. Raw rings are usable as Blender curves or loft guides;
   line/arc fits in `mesh_sections.py` remain hypotheses.
2. Add measured feature dimensions (hole centres/radii, slot widths, wall thickness, chimney
   radius profiles and so on) with their source and confidence. A section at one height is not
   a complete feature definition.
3. Import the curves with `blender_import_reference.py` (scene units mm) or recreate them from
   the JSON. Build component by component; stop lofts where topology changes. Do not loft the
   largest outer loop through an open deck, window row or a merging superstructure.
4. If the goal is a **finished watertight Blender mesh** and the source STL is available, an
   optional reference-guided remesh (`blender_reference_remesh.py`: voxel remesh, shrinkwrap to
   the source, triangulate, collapse-decimate, cleanup) is often the practical production route.
   It is a dense, source-constrained retopology — not a feature tree, not editable quads, and not
   a reconstruction from scalar measurements alone. Say so in the report. The Benchy test (voxel
   0.15 mm + decimate 0.2) gave a 205,794-triangle watertight asset: extent error ≤0.005 mm,
   volume +0.0247%, 14 feature-safe section IoU 0.9960–0.9999, 100k-samples mean 0.0018 mm,
   p99 0.0484 mm, max 0.3169 mm localized at thin edges.
5. Verify the Blender STL with `mesh_inspect.py` and `compare_mesh.py`; if the world frame is
   preserved, use `--align none` rather than letting bbox alignment hide a missing flare. For
   organic remeshes choose **feature-safe** heights; exact major feature planes can be
   misleading (Benchy z=8.5 exact IoU 0.642 vs 0.99993/0.99455 at 8.4/8.6; z=24.611 0.987 vs
   ~0.997 at 24.5/24.7). Report exact-plane values separately as diagnostics.
6. State omitted features, simplifications and the retopology method. A reference-curve scene or
   blockout is not a finished reverse-engineered model; a dense retopology is a finished mesh,
   not a parametric feature reconstruction.

See `references/blender.md` for the detailed workflow and the Benchy validation record.

## 3. Verify: three independent layers

### 3.1 B-rep level (`check_brep.py`, in the CAD kernel environment)

- STEP re-import: `is_valid`, number of solids, invalid solids, shells, faces/edges; solid
  volumes; bounds; sum-of-solids volume vs reported shape volume.
- Tiny face/short edge counts/thresholds; they help predict tessellation trouble, not geometry
  correctness.
- Optional STL vertex distances to the B-rep (`--stl reference.stl`). Use exclusion boxes for
  intentionally omitted features. Report min/median/p95/p99/max, threshold counts and the worst
  coordinates. **Do not treat a small vertex max as full validation** — it ignores surfaces
  between vertices.
- Export a fine candidate STL (`--stl-out candidate.stl`, or `cad export id candidate.stl
  --tolerance 0.005`) for the mesh comparison.

### 3.2 Independent mesh level (`compare_mesh.py`)

This is the separate check, modelled after an independently written verification script; using
the same code that generated the model would be a self-check. It uses trimesh, shapely and
scipy:

- **Envelope/mass**: bounds, extents, volume, area, component counts, watertightness. Report
  deltas; note that reference STL area/volume are faceted approximations and may include
  deliberately omitted features.
- **Component volumes** (matched by descending volume). Zero/near-zero volume sliver components
  are reported and excluded from matching; a change in solid-body count is never silently
  ignored.
- **Horizontal sections** at chosen heights: area, intersection/union, polygon IoU. Choose
  mid-feature heights, not vertex planes (the script warns). For large multi-body assemblies,
  select heights that hit the interesting layers. Typical reconstruction target: IoU ≥ 0.995;
  small layers and very coarse STL tessellation can naturally be lower. Adjust to the parts'
  dimensions and tolerance; a 0.99 IoU at a 0.4 mm paint layer may be more than good enough.
- **Surface distance** by area-weighted random samples, both directions, using exact
  point-to-triangle distance in trimesh (`closest_point`). 100 000 samples per direction is a
  good default; more only if needed. Use `--exclude-box` for consciously omitted features. Report
  mean, p95, p99, max, and counts above thresholds (0.05, 0.1, 0.5 mm by default). The mean/p99
  describe the bulk; **max and counts locate local defects**. Always inspect where the max is.
- **Alignment**: default `--align bbox` translates the candidate by bounding-box centre
  difference. This is convenient for shape comparison but can hide translation errors relative to
  the reference. If the frame is required (position-critical), rerun with `--align none` and
  report the shift. Exclusion boxes and section heights are in the reference frame.
- **Interpretation**: distance is measured to sampled triangles. A reference STL's own
  tessellation puts a positive floor under the numbers. If the candidate STL is not watertight
  or has sliver shells, determine whether it is a tessellation/T-junction artifact of a valid
  B-rep or a real open shell; check the B-rep, test another STL tolerance, and report the
  finding. Do not silently repair it away or ignore it.

#### Fast verification ladder and timings

Use a tiered protocol instead of running the most expensive check at every edit:

1. **Preflight (seconds):** `mesh_inspect.py`; the expected body count/volume/envelope; 2-3
   sections chosen for information (one per thick layer, away from vertex planes); `check_brep.py`
   if a STEP exists. This catches scale/unit mistakes, wrong component counts and gross geometry
   errors cheaply. `mesh_inspect` caps long component/level tables by default; JSON keeps all.
2. **Quick independent comparison (seconds):** `compare_mesh.py --quick` (20k area-weighted
   samples each way, up to 4 auto sections) or a targeted `--sections a,b,c --samples 20000`.
   For an iteration, this is usually enough to see whether a change moved the local error.
3. **Triage:** if an outlier exists, localize it (coordinates/feature), inspect whether it is a
   real geometry error, assumption, or STL tessellation artifact. Use an explicit section near
   the feature, a targeted exclusion box for intentional omissions, or extract/compare the
   relevant body from an assembly (whole-assembly comparisons are expensive and hide blame).
4. **Final sign-off (tens of seconds):** full profile with explicit key sections and 100k samples
   each way; vertex residuals to the B-rep; B-rep validity; visual snapshots; re-export and re-run
   for the delivered files. Do not treat a quick pass as final.

Validation-scale examples from the test environment (wall time; indicative only):

| case | mesh | inspection | sections | independent compare |
|---|---|---|---|---|
| multi-part assembly | 291k triangles, 116 bodies | ~1.5 s | <1 s for 2 random bodies × 3 heights | 20k samples × 2 directions, 3 sections: 2–3 s per body |
| dense organic part | 225k triangles, 1 body | ~1 s | 4 slices, 0.15/8.5/15/30 mm: ~1.1 s each pair | 20k samples × 2 directions + 4 sections: ~5 s; 100k: ~23 s |
| B-rep check | 55 MB STEP, 22.5k faces | ~16 s (import included) | n/a | n/a |

The comparison time scales roughly with sample count and candidate face count. Bulk
`closest_point` calls can exceed trimesh's memory limit on dense 30k–80k-face candidate STLs at
100k samples; `compare_mesh.py` now queries in batches (`--distance-batch-size`, default 20k with
automatic split on MemoryError), so expect a full 100k pass on such meshes to take tens of
seconds. For iteration use `--quick`/20k, and consider exporting the candidate STL at a coarser
tolerance when sub-0.01 mm tessellation is unnecessary. Failure to complete is not a geometry
failure; check the log and arguments. Inspection/section scripts are not the bottleneck;
reconstruction reasoning, nominal decisions and iterative trials are.
For very large assemblies, sample relevant bodies and targeted sections rather than every shell.
Not yet implemented but useful future improvements: parallel sampling, adaptive spatial sampling,
and automatic grouping of marking layers with their base. Do not claim those exist.

### 3.3 Visual

Use the `cad` skill snapshots (top, iso, bottom if relevant) and compare against the reference.
Visual checks catch things metrics hide: flipped markings, a missing slot, wrong body labelling,
a mirrored feature, or a sharp edge that should be rounded. Numeric verification cannot judge
intent.

### 3.4 Iteration and exit criteria

When a metric fails:

1. Recompute from the exported final files, not only the in-memory shape.
2. Localize the outliers (coordinates/face) and classify:
   - measurement/fitting error (section fit, wrong height, spline/arc),
   - nominal/assumption error,
   - missing/wrong modeled feature or fillet,
   - tessellation artifact (B-rep fine, STL mesh inconsistent; test another tolerance),
   - intentional omission/exclusion not applied.
3. Fix real geometry; if intentional, document. Re-export and rerun **both** vertex and mesh
   checks.
4. Do not make acceptance thresholds looser just to pass. If the user's tolerance is stricter
   than the achievable fidelity, report the gap.

Suggested default exit gates (scale to size and stated tolerance):

- B-rep valid; expected solid components; no unexplained body/volume differences.
- 0 unexplained STL-vertex outliers above ~0.05 mm; median/p99 well below; exclusions recorded.
- Mesh sections IoU typically ≥ 0.995; surface mean ≈ ≤ 0.01 mm, p99 ≤ 0.05 mm; any max outlier
  above ~0.05 mm localized and explained.
- Raw STL export quality noted (watertight/slivers); if not watertight, B-rep validity confirmed
  and the limitation described.
- Intentional omissions explicitly excluded and not counted as passes.

## 4. Report

Use `report-template.md`. Include: scope/exclusions, input/reference identity, assumed units and
coordinate handling, measurement table with evidence status, build approach and any departures
(effective fillet radii, fitted vs nominal), all verification tables with exact commands/options,
outlier analysis, timings (wall and compute separately), deliverable paths and known limitations.
If only an STL was verified, say so; if the STEP was verified separately, say which file the
numbers apply to.

## 5. Timing and effort accounting

Log at least: start (when the task arrived), measurement started/finished, model build attempts
(count and failures), final build compute time (from the CAD/command output), verification
compute time, report write time, finish. Distinguish wall-clock elapsed (including waiting for
tool responses, user clarifications and thinking) from kernel compute. A four-hour session can
contain only seconds of geometry kernel work; label it honestly.

## 6. What is not automatic

- Feature recognition and parametric design intent: line/arc fitting gives geometry, not an
  engineering feature tree. Choosing which arcs are design features, what nominal sizes are
  intended, how to break a part into features, and how to fillet reliably remain human/agent
  decisions.
- Multi-body semantics: splitting a STL into bodies is automatic; deciding which paint, label or
  insert shells form one semantic product is not. Record the population/grouping rule, and do not
  present one body's verification as verification of the whole product.
- General freeform surfaces, organic shapes and scans: profile fitting and B-rep reconstruction
  may need splines, many sections or a different approach (remeshing, reverse-engineering tools);
  this skill's relative success is highest on prismatic/rounded mechanical parts. Verification of
  a complex organic part is feasible and fast once a candidate exists. For a finished Blender
  mesh, the optional reference-guided remesh helper uses the source surface and labels the result
  as a dense retopology, not as recovered features.
- Threads, gears, knurling, springs, sweeps, lofted transition surfaces and text: expect
  dedicated modelling and verification; do not approximate them silently with a simplified blob.
- Optimisation of every parameter against millions of points: feasible but a different
  workflow; scripts here focus on measurement and honest verification.
- The verification layer can prove sensitivity but not that you rebuilt the part: verifying a
  pre-existing candidate (for example an earlier reconstruction) is a valid use of
  `compare_mesh.py`, but the report must say it was not rebuilt by the current model script.
