# Mesh verification: part_B_candidate.stl vs reference_part_B.stl

- Candidate: `/Users/monch/Desktop/untitled folder/.agents/skills/stl-reverse-cad/examples/road-B-build123d/part_B_candidate.stl`
- Reference: `/Users/monch/Desktop/untitled folder/skill-validation/step-builds/part_B/reference_part_B.stl`
- Units: assumed mm (STL carries no units).
- Profile: standard; surface samples per direction: 100000.
- Alignment: `bbox`; translation applied to candidate: [0.0, 0.0, -0.0] (reference frame: exclusion boxes/sections).

## Mesh quality

| | raw components | solid components | sliver components | raw watertight | solid parts watertight |
|---|---:|---:|---:|---|---|
| reference | 1 | 1 | 0 | True | True |
| candidate | 1 | 1 | 0 | True | True |

## Envelope and mass properties

| metric | reference | candidate | delta |
|---|---:|---:|---:|
| extents (mm) | [80.0, 64.0, 12.0] | [80.0, 64.0, 12.0] | [0.0, 0.0, -0.0] |
| volume (mm³) | 47906.4221 | 47915.9148 | +9.4927 (+0.0198%) |
| area (mm²) | 13622.1499 | 13631.4637 | +9.3138 (+0.0684%) |
| faces | 9592 | 32650 | — |
| solid components | 1 | 1 | — |

## Components (matched by descending volume)

| # | reference volume | candidate volume | Δ | reference watertight | candidate watertight |
|---:|---:|---:|---:|---|---|
| 1 | 47906.422 | 47915.915 | +9.4927 | True | True |

## Horizontal sections

| z (mm) | reference area | candidate area | Δ area | IoU | polygons (ref/cand) | note |
|---:|---:|---:|---:|---:|---|---|
| 0.6100 | 4485.642 | 4486.663 | +1.021 | 0.99898 | 7/7 |  |
| 1.5100 | 4746.014 | 4745.713 | -0.301 | 0.99990 | 1/1 |  |
| 3.1230 | 4746.024 | 4745.713 | -0.310 | 0.99990 | 1/1 |  |
| 8.5230 | 4707.679 | 4708.705 | +1.025 | 0.99924 | 1/1 |  |
| 9.5000 | 1916.019 | 1916.112 | +0.094 | 0.99995 | 2/2 |  |
| 11.5000 | 1774.775 | 1779.296 | +4.521 | 0.99746 | 2/2 |  |

## Surface distance (area-weighted samples)

| direction | count | mean | p95 | p99 | max | >0.05 | >0.1 | >0.5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| candidate → reference | 100000 | 0.0017 | 0.0089 | 0.0122 | 0.5654 | 233 | 182 | 8 |
| reference → candidate | 100000 | 0.0016 | 0.0089 | 0.0121 | 0.6085 | 200 | 148 | 7 |
| symmetric (both) | 200000 | 0.0017 | 0.0089 | 0.0122 | 0.6085 | 433 | 330 | 15 |

Samples requested per direction: 100000; kept: candidate 100000, reference 100000; dropped by exclusion boxes: candidate 0, reference 0. Distances are in the assumed mm; the reference is a faceted mesh, so there is a tessellation floor.

Interpretation: mean/p99 describe the bulk; max and outlier counts locate local detail. A max outlier must be inspected (where is it, is it real? A closed B-rep can still tessellate badly). Excluded regions are intentional omissions, not passes.
