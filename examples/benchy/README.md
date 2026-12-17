# Benchy reverse-engineering example

End-to-end test on `/Users/monch/Desktop/PETg Benchy.3mf.stl` (225,154 triangles,
31.004 × 60.001 × 48.000 mm, 15,550.531 mm³), run 2026-12-17 with Blender 5.3 and
`stl-reverse-cad` v1.4.

![Final Blender Benchy](benchy_final_preview.jpg)

## What was learned

- `mesh_inspect.py`/`mesh_sections.py` accurately measured the envelope, major levels, hull
  section profiles and the chimney wall thickness. A blockout built only from a few measured
  sections matched z=5 at IoU 0.996 and z=45 at 0.999, but was 31% too heavy overall and missed
  the upper flare, open deck and window/roof features. Scalar measurements are not a model.
- For a finished organic mesh, the practical route was **reference-guided retopology** with the
  optional helper:

  ```bash
  Blender --factory-startup --background --python scripts/blender_reference_remesh.py -- \
      "PETg Benchy.3mf.stl" --voxel-size 0.15 --decimate-ratio 0.2 \
      --out-blend benchy_final.blend --out-stl benchy_final.stl
  ```

- The final asset is a dense triangulated retopology (not a quad retopology, feature tree or
  parametric model), one watertight component, 0 non-manifold/boundary edges, 205,794 triangles:
  volume +0.0247%, extents error ≤0.005 mm, 14 feature-safe section IoU 0.9960–0.9999,
  100k samples per direction mean 0.0018 mm, p99 0.0484 mm, max 0.3169 mm at thin step/edge
  features. The preserved world frame, material, units-mm scene and auto-smooth modifier are in
  the final `.blend`.
- **Do not judge organic remeshes at exact major feature planes**: Benchy z=8.5 gave IoU 0.642,
  while 8.4 and 8.6 gave 0.99993 and 0.99455; z=24.611 gave 0.987 vs ~0.997 at 24.5/24.7. The
  final validation used feature-safe heights.
- Reference curves and the measurement package are available from `export_reference.py`
  ([sample measurement JSON](benchy_measurements.json)) and the Blender reference-curve helper.
  The final `.blend`, `.stl`, `.glb`, previews and full validation reports are kept in the
  local build workspace, not in this repository.

## Reproduce the measurement handoff

```bash
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/export_reference.py "PETg Benchy.3mf.stl" \
    --axis z --at 5 --at 9 --at 38 --at 45 --out benchy_sections.json --svg-dir benchy_sections_svg
Blender --background --python scripts/blender_import_reference.py -- \
    benchy_sections.json --blend-out benchy_reference.blend
```

## Verification command used for the final asset

```bash
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/compare_mesh.py \
    --candidate benchy_final.stl --reference "PETg Benchy.3mf.stl" --align none \
    --sections 0.6,2,5,7.5,9,12,18,22.5,28,32,35,38.5,42,46 --samples 100000 \
    --out benchy_final_validation.md
```
