# Failure modes and fixes

A compact checklist. Each item has a symptom, why it happens, and what to do.

## Fillets and topology (OpenCascade / build123d)

| Symptom | Likely cause | Action |
|---|---|---|
| `Failed creating a fillet ... try a smaller value` at exactly the measured radius | radius equals wall height (0.4 mm on a 0.4 mm stripe) or plan-corner radius (1.5 mm around a 1.5 mm corner) | try 0.01 mm smaller (e.g. 0.399 / 1.49 / 1.48), re-check STL residuals, document the deviation; never silently use a much larger reduction |
| One fillet selection unexpectedly changes distant edges | OCC propagates a fillet along tangent edge chains | inspect the resulting faces/tiny edges; if the reference is sharp there, restore over-cut material from the pre-fillet body; test with surface sampling; don't assume a box restore is right |
| Restore box fixes a bulge but creates a new small surface error | over-restoration removes a legitimate tangent end-blend | shrink/offset the restore region or build the blend explicitly; localize with sampled points and iterate |
| `Build()` done but `BRepCheck_Analyzer`/`is_valid` false | OCC's fillet result can be invalid in a check sense while geometrically close | use OCP `MakeFillet`, try `ShapeFix_Shape`, then verify validity, volume and the independent mesh compare; if still bad, change the fillet decomposition (order, tangent chains, radii) |
| Tiny corner arcs/faces after filleting | fillet radius almost equal to plan-corner radius | expect tiny faces/short edges; inspect `check_brep.py` tiny counts; consider a 0.01 mm radius change; always test STL export watertightness |
| Boolean fusion creates slivers at flush boundaries | independently fitted profiles differ by a few microns at an interface | align/reuse the shared boundary profile, or clean/snap near-coincident profiles; a 3D fuse can leave tiny faces; verify with B-rep tiny-face counts; consider 2D boolean of profiles before extrusion |
| Fillet radius equal to half of a thin wall | both sides can consume the wall | expect failure; adjust or split the feature |

## Mesh / STL tessellation

| Symptom | Likely cause | Action |
|---|---|---|
| B-rep valid, but exported STL has zero-volume 2-triangle shells or T-junctions | tessellator handling of tiny faces/near-tangent edges | report it; validate B-rep; test another export tolerance/exporter; remove tiny features or adjust radius slightly; do not count raw STL watertightness as B-rep validity |
| A locally huge surface-distance outlier (e.g. 2 mm) where all vertices are fine | STL export skipped/flipped a triangle, leaving a hole; or a fillet corner blend | inspect B-rep directly, check `check_brep.py` tiny faces; try another tessellation tolerance; never "fix" the geometry based only on a phantom mesh distance |
| Volume/area differ by ~1% even when extents and vertices look right | coarse faceting of curved surfaces; omitted text/engraving adds/removes area; different tessellation density | report both raw and expected (e.g. reference plus omitted feature); use sections and sampled distances for shape; don't use area alone |
| Section at a height returns loops with wrong counts or fails | plane lies on a vertex/horizontal face | pick a height at a true mid-feature value; avoid coordinates equal to mesh z-levels; use `mesh_sections.py` warnings |
| A section returns strangely many tiny polygons | the plane grazes a curved face or intersects thin features | shift the height; inspect outline count; avoid reporting that section |
| Mesh volume is nonsense | non-watertight/open mesh; inverted normals | check watertight/winding; repair only if the task permits; otherwise treat volume as unreliable and rely on sections/surfaces |
| Candidate mesh has concatenated distinct bodies | STL has multiple closed components (markings, inserts, etc.) | split by connectivity; compare component counts/volumes; don't merge unrelated bodies in the model or the check |

## Assemblies, density and verifier traps

- **A connected body is not necessarily a semantic part.** An assembly STL can contain main
  bodies plus separate paint, label or insert shells (e.g. 22 main bodies + 94 marking layers).
  Sampling all 116 bodies uniformly will usually hit decorative layers. State the population
  (e.g. main bodies above a volume threshold), record the seed and indices, or group marking
  layers with the base they sit on. Do not cherry-pick after seeing the sample.
- **Whole-assembly metrics can hide blame.** A 100-body comparison produces aggregate volumes and
  distances; a missing top round on one body can be averaged away. Extract relevant bodies with
  `extract_components.py` or the equivalent, and validate those with component/section metrics.
- **Dense organic/dense scan meshes explode "feature" lists.** A 3D Benchy-type body can have
  hundreds of horizontal Z levels, thousands of tiny faces, and many holes per section. Arc/line
  fits are then approximations, not nominal dimensions. Use sections qualitatively, rely on
  independent mesh comparison, and do not claim an automatic clean parametric CAD rebuild.
- **Auto-suggested sections can hit busy layers.** On organic meshes, a midpoint such as z=0.15
  (just above the build plate) can have many holes/loops while z=15 is simpler. Choose explicit
  heights by inspecting the geometry; don't treat auto heights as authoritative.
- **Validating at an exact feature plane.** On remeshed organic surfaces, a near-horizontal step
  shifted by a fraction of a voxel can change polygon counts and IoU dramatically at a major
  plane. In the finished Benchy, z=8.5 was an exact feature plane (IoU 0.642), while z=8.4 and
  z=8.6 were 0.99993/0.99455; z=24.611 was 0.987 versus ~0.997 at 24.5/24.7. Choose feature-safe
  heights for sign-off and report exact-plane values only as diagnostics.
- **Voxel remesh cannot recreate topology it loses.** Shrinkwrap moves vertices to the source
  surface but cannot add missing holes/edges. If voxel size is too coarse for a thin feature,
  holes merge or details round over. Check the sections/topology against the source, and reduce
  the voxel size or repair locally if a feature matters. Benchy's voxel 0.15 mm + decimate 0.2
  final was watertight and accurate to mean 0.0018 mm, but its max 0.3169 mm remained at thin
  step/edge features.
- **Lofting through topology changes.** A section stack is a guide, not a sweeper. Where a solid
  hull becomes an open deck, a window row appears, or a cabin/roof merges, the outer loop count
  and correspondence change. Stop the loft at a stable zone, model the next component separately,
  and merge with a deliberate boolean; check watertightness and component count. In the Benchy
  test, a naive hull-only blockout matched the lower hull (z=5, IoU 0.996) but missed the upper
  flare, open interior, windows and roof top, and was ~31% too heavy overall.
- **Quick pass treated as final proof.** `compare_mesh.py --quick` (20k samples, up to 4 auto
  sections) is for iteration. Re-run the full profile (100k samples, explicit key sections) and
  B-rep/vertex checks on the final exports before sign-off. Keep the same seed/sections when
  comparing iterations so changes are attributable.
- **MemoryError in closest-point queries on dense candidate meshes.** With 100k samples and a
  candidate STL of tens of thousands of fine faces, trimesh's unbatched closest_point can exceed
  its 16 GB intermediate limit. `compare_mesh.py` batches queries automatically
  (`--distance-batch-size`) and splits a batch on MemoryError; if a run is slow, use --quick or a
  coarser candidate tessellation. A MemoryError aborted run means no result, not a pass/fail.
- **Verifying a prior candidate is not rebuilding it.** If you validate an earlier
  reconstruction with the mesh comparison, state its origin; never let it read as the skill's own
  output. This is still useful for testing sensitivity: a good candidate should show near-zero
  bulk error and no outliers; a candidate missing fillets/text should light up at the corresponding
  sections/regions.
- **Threshold/cap blindness.** `mesh_inspect` caps component/level displays by default and JSON
  still holds everything; read JSON when the summary is truncated. `--exclude-box` filters whole
  boxes—keep boxes tight and state them. `--align bbox` can hide translation errors; use
  `--align none` when frame matters.

## Measuring / fitting mistakes

- **Vertex-only validation.** A surface can be wrong between vertices. The S Right Single Lane
  case passed all vertex checks (max ≈0.03 mm) while area sampling found ~0.6 mm at a keyhole
  mouth transition. Always run `compare_mesh.py` and examine max/outlier counts.
- **Arc-fit hallucinated radii.** Splines and offset curves produce many locally fitted arcs with
  changing centres/radii. Do not treat those numbers as nominal design radii. Use vertical
  sections, curvature analysis, spline fits or repeated-radius families. Test downstream.
- **Snapping too early.** Clean values (R6.75, 1.5, 1.49, ...) are useful hypotheses, but their
  adoption must be checked against residuals and sections. Report both measured and used values.
- **Section height in a round.** Slicing at the start/end of a round gives an inset profile; you
  may think the part is narrower or a corner has the wrong radius. Take nested heights and compute
  the inset from the known layer/top.
- **Casting shadows between layers.** The base outline at z=3.1 and the rail footprint at z=9.5
  are different features; don't use one profile for both. Rebuild each layer from its own slice.
- **Missing coordinate transforms.** Compare in one coordinate frame explicitly. `--align bbox`
  can hide a translation error; use `--align none` when position matters and report the shift.
- **Reading top vs bottom.** Engraved/mirrored text, keyhole/peg orientation, and asymmetric
  features flip easily. Compare top/iso/bottom snapshots and check orientation signs.
- **Excluding features loosely.** Excluding a whole box that contains legitimate geometry hides
  real errors; excluding nothing when features were omitted guarantees a false failure. Choose
  the box tightly around the omitted region, state it, and keep section heights outside it (or
  report sections as unaffected/skipped).
- **Ignoring text/logo decisions.** Text can be the largest source of time and precision error.
  Clarify whether it must be reproduced. If traced, verify its region separately (area/bbox/IoU).

## Verification methodology traps

- **Same code generates and checks.** Use an independent toolchain/mesh comparison for sign-off;
  at minimum export a mesh and compare it with another implementation (trimesh/shapely/scipy).
- **Max without location.** Always print the coordinates (and inspect the face/feature) of
  outliers. Decide real vs tessellation.
- **Mean-only metrics.** Mean and p95 can look good while a local 0.5–2 mm hole/wrong corner hides
  in the tail. Report max, p99, threshold counts and the worst point locations.
- **Component count differences hidden by sorting.** A missing small body can be masked if you
  only compare total volumes; match per component and handle unequal counts explicitly.
- **Asymmetric comparison.** Area-weighted sampling in both directions matters: candidate→
  reference finds extra/misplaced candidate surface; reference→candidate finds missing
  candidate surface. Run both.
- **Thresholds adjusted to pass.** Acceptance thresholds should be set before looking at the
  final numbers (or from the user's stated tolerance). If a model cannot meet them, state the
  limitation.
- **Testing the in-memory shape, not the export.** The deliverable is the STEP/STL file. Re-import
  the final file and run checks on that; export can lose labels, merge/split bodies or change
  volume slightly.

## Time accounting

- Do not confuse wall-clock latency with compute. Log per-phase times and final build/export
  runtime; note tool waits and user clarifications. Report iteration count and what consumed the
  time (font fitting, fillet trials, verification iterations, report writing). This is useful
  feedback for the user and for improving the workflow.
