# STL → CAD reconstruction report template

Fill every section; delete none of the "Exclusions" or "Limitations" sections. Numbers must come
from the final exported files. Use "—" for not applicable; never leave out a known failure.

```markdown
# <Part name> — STL reconstruction report

## Scope and contract
- Source STL: <path> (<triangles>, <unique vertices>, <n> closed components)
- Requested deliverable: <parametric model / STEP / STL / ...>
- Units: <assumed mm / verified by ...>
- Coordinate handling: <preserved STL frame / translated by ...>
- Included features: <...>
- Exclusions: <none / underside text, ...; reason and exact box>
- Numerical acceptance tolerance: <user-stated or default used>

## Timing
| phase | wall clock (start–end) | active compute / notes |
|---|---|---:|
| inspect | ... | ... |
| measure/fit | ... | ... |
| build attempts | ... | final cold/warm build ... |
| verification | ... | ... |
| report | ... | ... |
- Total wall clock: ...
- Iterations and what took the time: ...

## Measurements and assumptions
| feature | value (used) | measured evidence / method | status |
|---|---|---|---|
| extents | ... | bbox | measured |
| ... | ... | section at z=..., line/arc/circle fit | measured / nominal / assumed |

Assumptions and departures from the measurement (with reason):
- ...

## Reference inspection
- envelope/volume/area; component volumes; watertight; feature levels; slivers/tiny faces.
- key sections used and why they are outside fillet/vertex planes.

## Model
- script path, document id, body labels and counts; parameters at top of script.
- effective fillet/round/engraving values vs nominal; any special handling (tangent chains,
  ShapeFix, restoration boxes); deliberate simplifications.
- exported files and sizes; labels preserved or lost on export.

## Verification (run on final exports)
### B-rep
- STEP: valid?, solid count, invalid solids, shells, faces/edges, volume, bbox.
- tiny faces/short edges and whether they matter.
- vertex residuals (if STL supplied): unique/kept/measured, excluded, min/median/p95/p99/max,
  counts >0.01/0.05/0.1/0.5 mm, worst coordinates.

### Independent mesh comparison
- commands and options (alignment, exclusions, section heights, samples, seed).
- component counts and volumes (reference, candidate, delta; sliver note).
- sections table: z, reference/candidate area, delta, IoU, warnings.
- surface distance table: direction, count, mean, p95, p99, max, outlier counts.
- candidate raw mesh watertight/slivers; B-rep validity; whether a phantom mesh issue was
  distinguished from a real geometry error.

### Visual
- snapshots reviewed (top/iso/bottom); anything notable.

## Outliers / failure analysis
- Each outlier > tolerance: location, feature, classification (measurement assumption, modeling
  error, tessellation artifact, intentional omission), action taken.
- Residual accepted limitations; what would be needed to close them.

## Result and limitations
- Pass/fail against the agreed tolerance with evidence.
- Intentional omissions and what was not verified.
- Units/coordinate caveats; mesh tessellation floor; any features not reconstructed.
- Deliverable paths and a short reproduction command list.

## Files
| path | description |
|---|---|
| ... | ... |
```

## Notes

- Keep the report factual: mention exact exclusions, values and tolerance. If a user requested
  omission of an engraving, the comparison numbers must be read together with that statement.
- If the comparison shows a large local max, do not round it away; include the coordinates and
  explain whether it is real. Include both the vertex result and the surface-sampled result: they
  answer different questions.
- If the output is only a STEP and no candidate STL was made, say the mesh-level verification was
  not run (and preferably run it before signing off).
