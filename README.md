# stl-reverse-cad

An agent skill and script toolkit for STL/mesh reverse engineering: measure dimensions, rebuild
parametric CAD/STEP, hand accurate reference geometry to downstream modellers such as Blender,
and verify the result independently.

- **[SKILL.md](SKILL.md)** — agent contract, workflow, scripts, acceptance rules and boundaries
- **[README.zh.md](README.zh.md)** — detailed Chinese guide and validation notes
- **[references/](references/)** — method, pitfalls, report template and Blender handoff workflow
- **[scripts/](scripts/)** — measurement, raw-section export, verification and optional Blender helpers

## Quick start

```bash
SKILL_DIR="$(pwd)"   # when cloned directly
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/mesh_inspect.py ref.stl \
    --out ref.inspect.md --json-out ref.inspect.json
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/export_reference.py ref.stl \
    --axis z --at 5 --at 20 --at 40 --out ref_sections.json --svg-dir ref_sections_svg
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/compare_mesh.py \
    --candidate candidate.stl --reference ref.stl --quick --out compare.quick.md
```

`check_brep.py` is for parametric exports and runs in the text-to-cad/CAD kernel environment
(`cad run scripts/check_brep.py ...`). The Blender helpers run inside Blender.

## What is included

- Mesh inspection: envelope, volumes, connected components, slivers, feature levels and suggested
  section heights.
- Section measurement: X/Y/Z sections, line/arc/circle fitting with residuals, and raw
  outer/hole loops export for downstream reference curves.
- Component extraction and reproducible random sampling for assemblies.
- Independent comparison: component volumes, section IoU, bidirectional area-weighted surface
  distances, and vertex residuals to a B-rep.
- Optional Blender handoff: reference-curve import, and a tested reference-guided voxel
  remesh + shrinkwrap + decimation helper for producing a clean watertight Blender mesh from an
  organic source. This helper uses the source surface — it is a dense retopology, not a
  feature-by-feature reconstruction.

## Validation example

The repository documents an end-to-end test on a 225,154-triangle PETg Benchy:

- measured dimensions: 31.004 × 60.001 × 48.000 mm, volume 15,550.531 mm³;
- a blockout from a few measured sections was not production quality (31% volume error);
- reference-guided Blender remesh (voxel 0.15 mm → shrinkwrap → triangulate → decimate 0.2) gave
  a **205,794-triangle, watertight, one-component** mesh: volume +0.0247%, 14 feature-safe section
  IoU 0.9960–0.9999, 100k-sample mean 0.0018 mm, p99 0.0484 mm; the max 0.3169 mm is localized at
  thin edge features. It preserves the source frame and visible features, but is a dense retopology,
  not an editable feature tree or parametric model.

See [examples/benchy](examples/benchy/) for the example summary and measurement JSON.
The Blender handoff workflow and the exact feature-plane caveat are in
[references/blender.md](references/blender.md).

## License

MIT — see [LICENSE](LICENSE).
