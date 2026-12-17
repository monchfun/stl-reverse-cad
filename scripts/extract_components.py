#!/usr/bin/env python3
"""Split a triangle mesh into connected components and export selected ones.

Built for assembly-style STLs (many independent solids in one file).  The
selection can be reproducible random sampling, specific sorted indices, the
largest bodies, or all solid bodies.  Always record the population rule and
seed in the manifest.

Population order is by descending absolute volume, with a deterministic
tie-break on bbox min and face count, so a random sample from the same file
and seed is reproducible.  Near-zero volume sliver shells are excluded before
selection.

# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "trimesh", "scipy", "networkx", "rtree"]
# ///
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

import numpy as np

from _common import all_components, load_mesh


def _volume(comp) -> float:
    try:
        value = float(comp.volume)
    except Exception:
        return 0.0
    return value if math.isfinite(value) else 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", help="input triangle mesh (typically an assembly STL)")
    parser.add_argument("--out-dir", required=True, help="directory for exported component STLs and manifest")
    parser.add_argument("--prefix", default="component", help="filename prefix for exported parts")
    parser.add_argument("--min-component-volume", type=float, default=1e-3,
                        help="components with |volume| <= this are treated as slivers")
    parser.add_argument("--min-volume", type=float, default=0.0,
                        help="selection population only includes bodies with |volume| >= this")
    parser.add_argument("--max-volume", type=float, default=None,
                        help="optional upper volume bound for the selection population")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="export every body in the selection population")
    group.add_argument("--random", type=int, metavar="N", help="randomly select N bodies from the population")
    group.add_argument("--indices", metavar="I,J,...", help="select zero-based sorted indices (e.g. 2,18)")
    group.add_argument("--largest", type=int, metavar="N", help="select the N largest bodies")
    parser.add_argument("--seed", type=int, default=0, help="random seed for --random")
    args = parser.parse_args()

    mesh = load_mesh(args.mesh)
    components_raw = all_components(mesh)
    bodies = [c for c in components_raw if abs(_volume(c)) > args.min_component_volume]
    sliver_count = len(components_raw) - len(bodies)
    population = [
        c for c in bodies
        if abs(_volume(c)) >= args.min_volume
        and (args.max_volume is None or abs(_volume(c)) <= args.max_volume)
    ]
    population.sort(
        key=lambda c: (
            -round(abs(_volume(c)), 3),
            tuple(np.round(c.bounds[0], 3).tolist()),
            len(c.faces),
        )
    )

    if args.all:
        selected = list(range(len(population)))
        selection = {"mode": "all"}
    elif args.random is not None:
        if args.random < 0 or args.random > len(population):
            raise SystemExit(f"--random {args.random} outside population of {len(population)}")
        rng = random.Random(args.seed)
        selected = sorted(rng.sample(range(len(population)), args.random))
        selection = {"mode": "random", "seed": args.seed, "count": args.random}
    elif args.largest is not None:
        selected = list(range(min(args.largest, len(population))))
        selection = {"mode": "largest", "count": len(selected)}
    else:
        try:
            selected = sorted(int(p.strip()) for p in args.indices.split(",") if p.strip())
        except ValueError as exc:
            raise SystemExit(f"bad --indices: {args.indices}") from exc
        if any(i < 0 or i >= len(population) for i in selected):
            raise SystemExit(f"--indices outside population of {len(population)}: {selected}")
        selection = {"mode": "indices", "indices": selected}

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for i in selected:
        comp = population[i]
        filename = f"{args.prefix}_{i:03d}.stl"
        target = out_dir / filename
        comp.export(str(target))
        entries.append({
            "population_index": int(i),
            "file": str(target),
            "volume": float(_volume(comp)),
            "area": float(comp.area),
            "faces": int(len(comp.faces)),
            "watertight": bool(comp.is_watertight),
            "bounds_min": [float(v) for v in comp.bounds[0]],
            "bounds_max": [float(v) for v in comp.bounds[1]],
            "extents": [float(v) for v in comp.extents],
        })
        print(f"[{i}] {filename}  volume={_volume(comp):.4f}  faces={len(comp.faces)}  "
              f"bbox={np.round(comp.bounds, 3).tolist()}")

    manifest = {
        "mesh": str(Path(args.mesh).resolve()),
        "units": "assumed mm; STL carries no units",
        "spatial_frame": "preserved source coordinates (no translation)",
        "raw_component_count": len(components_raw),
        "sliver_component_count": sliver_count,
        "bodies_count": len(bodies),
        "population": {
            "description": "non-sliver bodies with min_volume <= |volume| <= max_volume",
            "min_component_volume": args.min_component_volume,
            "min_volume": args.min_volume,
            "max_volume": args.max_volume,
            "population_count": len(population),
            "sort": "descending |volume|, then bbox min (rounded), then face count",
        },
        "selection": selection,
        "selected": entries,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {len(entries)} part(s) to {out_dir} and manifest {manifest_path}")
    if sliver_count:
        print(f"note: {sliver_count} zero/near-zero volume sliver component(s) were excluded")


if __name__ == "__main__":
    main()
