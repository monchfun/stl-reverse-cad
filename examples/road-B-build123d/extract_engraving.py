"""Extract the engraved underside lettering outlines from the source STL.

The lettering floor is the coplanar triangle patch at global Z = 1 mm,
extending 1 mm into the base from its Z = 0 underside.  Its boundary edges
give closed planar loops: negative signed area = outer contour, positive =
island (hole) inside a glyph.  Writes engraving-loops.json beside this script.
"""
import json
import struct
from pathlib import Path
import sys

import numpy as np

here = Path(__file__).resolve().parent
source = Path(sys.argv[1]) if len(sys.argv) > 1 else here / "reference_part_B.stl"
raw = source.read_bytes()
tri = np.frombuffer(raw, dtype="3f4,(3,3)f4,u2", offset=84)["f1"].astype(np.float64)
floor = tri[np.isclose(tri[:, :, 2], 1.0, atol=1e-4).all(axis=1)]


def key(p):
    return (round(float(p[0]), 5), round(float(p[1]), 5))


edges = {}
for t in floor:
    pts = [key(t[0]), key(t[1]), key(t[2])]
    for i in range(3):
        e = (pts[i], pts[(i + 1) % 3])
        edges[e] = edges.get(e, 0) + 1
boundary = [e for e in edges if (e[1], e[0]) not in edges]
nxt = dict(boundary)
used = set()
loops = []
for start in boundary:
    if start in used:
        continue
    loop = [start[0]]
    e = start
    while e not in used:
        used.add(e)
        loop.append(e[1])
        e = (e[1], nxt[e[1]])
    assert loop[-1] == loop[0], "open outline loop"
    loops.append(loop[:-1])


def area(loop):
    return sum(
        loop[i][0] * loop[(i + 1) % len(loop)][1]
        - loop[(i + 1) % len(loop)][0] * loop[i][1]
        for i in range(len(loop))
    ) / 2


def inside(pt, loop):
    x, y = pt
    hit = False
    for i in range(len(loop)):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % len(loop)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


outers = [l for l in loops if area(l) < 0]
holes = [l for l in loops if area(l) > 0]
glyphs = [{"outer": o, "holes": []} for o in outers]
for hole in holes:
    probe = (sum(p[0] for p in hole) / len(hole), sum(p[1] for p in hole) / len(hole))
    parent = min(
        (o for o in outers if inside(probe, o)), key=lambda o: abs(area(o))
    )
    next(g for g in glyphs if g["outer"] is parent)["holes"].append(hole)

payload = {"depth": 1.0, "glyphs": glyphs}
(here / "engraving-loops.json").write_text(json.dumps(payload, separators=(",", ":")))
print(
    f"floor triangles {len(floor)}, loops {len(loops)}: "
    f"{len(outers)} glyphs + {len(holes)} holes; "
    f"points {sum(len(l) for l in loops)}"
)
