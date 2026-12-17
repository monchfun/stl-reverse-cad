# B-rep check: part_B.step

- STEP: `/Users/monch/Desktop/untitled folder/.agents/skills/stl-reverse-cad/examples/road-B-build123d/part_B.step`
- Valid: **True**; solids: **1**; invalid solids: 0; shells: 1
- Faces: 986; edges: 2855; volume: 47918.2269 mm³ (sum of solid volumes 47918.2269)
- Bounding box min [702.4, 96.0, -0.0]; max [782.4, 160.0, 12.0]; size [80.0, 64.0, 12.0]
- Smallest face area: 0.038205685440797; smallest edge length: 3.333370000291325e-05
- Tiny faces (<0.0001 mm²): 0; short edges (<0.001 mm): 4

**Tessellation risk:** tiny faces/short edges often produce sliver triangles or T-junctions in exported STL. Test STL export watertightness and adjust fillet/edge sizes by a small amount if needed, documenting the change.

## Vertex residuals against the reference STL

- Reference: `/Users/monch/Desktop/untitled folder/skill-validation/step-builds/part_B/reference_part_B.stl` (binary STL); unique vertices 4798; excluded by boxes 0; measured 4798 (all 4798 kept vertices).
- Distance (assumed mm): min 0.00000; median 0.00079; p95 0.00406; p99 0.00413; **max 0.61718**; mean 0.00312
- Vertices over 0.01/0.05/0.1/0.5 mm: 23/20/20/7
- Worst points: 0.61718 at [780.9, 131.75, 0.0]; 0.61718 at [777.7485, 131.75, 0.0]; 0.61208 at [781.0471, 131.7572, 0.0072]; 0.59745 at [777.4336, 131.75, 0.028]; 0.59689 at [781.1926, 131.7788, 0.0288]

Vertex residuals are a screening test only: a surface can be wrong between vertices. Always run the area-sampled mesh comparison too.
