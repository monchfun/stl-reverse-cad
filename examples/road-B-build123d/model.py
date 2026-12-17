"""build123d 重建：Straight FemaleFemale 单车道道路 B 零件。

所有几何尺寸从同目录 measurement-package.json 的 features 表读取（单一事实来源），
保留源 STL 参考坐标系。底面刻字轮廓来自 engraving-loops.json（从参考 STL z=1 刻字地板层
追踪的 19 条闭环），按 1 mm 深切成。
"""
import build123d as bd
from cad import model
import json
from pathlib import Path

_PKG = json.loads((Path(__file__).parent / "measurement-package.json").read_text())
_FEAT = {f["id"]: f["value"] for f in _PKG["features"]}
_BOUNDS = _PKG["reference"]["summary"]["bounds"]

EDGE_R = _FEAT["F013"]                     # 实测/拟合 1.49，名义可能 1.5
BASE_H = _FEAT["F004"]                     # 底板高度 9
RAIL_H = _FEAT["F005"]                     # 导轨高度 3
X0, X1 = _BOUNDS[0][0], _BOUNDS[1][0]      # 总长 80
Y0, Y1 = _BOUNDS[0][1], _BOUNDS[1][1]      # 总宽 64
CX, CY = (X0 + X1) / 2.0, (Y0 + Y1) / 2.0
KEY_R = _FEAT["F008"]                      # 锁孔头部半径 6.75
KEY_L, KEY_R_C = _FEAT["F009"][0], _FEAT["F010"][0]
SLOT_HALF = _FEAT["F011"] / 2.0            # 槽宽 7.5 -> 半宽
RAIL_W = _FEAT["F006"]                     # 导轨宽 12
MOUTH_R = _FEAT["F012"]                    # 口部圆角 1.5
PLAN_R = _FEAT["F007"]                     # 平面外圆角 1.5


def box_span(x0, x1, y0, y1, z0, z1):
    return bd.Box(x1 - x0, y1 - y0, z1 - z0).translate(
        ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    )


def vertical_edges_at(shape, points, tol=1e-3):
    found = []
    for e in shape.edges():
        bb = e.bounding_box()
        if bb.size.Z < 1.0:
            continue
        if bb.max.X - bb.min.X > 1e-3 or bb.max.Y - bb.min.Y > 1e-3:
            continue
        cx, cy = (bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2
        if any(abs(cx - x) < tol and abs(cy - y) < tol for x, y in points):
            found.append(e)
    return found


def engraving():
    data = json.loads((Path(__file__).parent / "engraving-loops.json").read_text())

    def signed_area(points):
        return sum(
            points[i][0] * points[(i + 1) % len(points)][1]
            - points[(i + 1) % len(points)][0] * points[i][1]
            for i in range(len(points))
        ) / 2

    def wire(points, counter_clockwise):
        if (signed_area(points) > 0) != counter_clockwise:
            points = points[::-1]
        return bd.Wire.make_polygon([(x, y, -0.5) for x, y in points])

    solids = []
    for glyph in data["glyphs"]:
        face = bd.Face(
            wire(glyph["outer"], True),
            [wire(hole, False) for hole in glyph["holes"]],
        )
        solids.append(bd.Solid.extrude(face, (0, 0, 0.5 + data["depth"])))
    return bd.Compound(children=solids)


@model
def part_b():
    base = box_span(X0, X1, Y0, Y1, 0.0, BASE_H)
    # keyhole cutouts (female connectors on both ends)
    for cx in (KEY_L, KEY_R_C):
        base = base - bd.Cylinder(KEY_R, BASE_H + 2).translate((cx, CY, BASE_H / 2))
    base = base - box_span(X0 - 1, KEY_L, CY - SLOT_HALF, CY + SLOT_HALF, -0.5, BASE_H + 0.5)
    base = base - box_span(KEY_R_C, X1 + 1, CY - SLOT_HALF, CY + SLOT_HALF, -0.5, BASE_H + 0.5)

    # outer plan corners and keyhole mouth corners: R1.5 vertical rounds
    corners = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    mouth = [
        (X0, CY - SLOT_HALF), (X0, CY + SLOT_HALF),
        (X1, CY - SLOT_HALF), (X1, CY + SLOT_HALF),
    ]
    edges = vertical_edges_at(base, corners + mouth)
    assert len(edges) == 8, f"expected 8 vertical corner edges, got {len(edges)}"
    base = base.fillet(PLAN_R, edges)

    # two raised rails, 12 mm wide, at the top and bottom edges
    for cy in (Y0 + RAIL_W / 2, Y1 - RAIL_W / 2):
        rail = bd.Box(X1 - X0, RAIL_W, RAIL_H).translate((CX, cy, BASE_H + RAIL_H / 2))
        rail_edges = [
            e for e in rail.edges()
            if e.bounding_box().size.Z > RAIL_H * 0.75
            and e.bounding_box().max.X - e.bounding_box().min.X < 1e-3
            and e.bounding_box().max.Y - e.bounding_box().min.Y < 1e-3
        ]
        assert len(rail_edges) == 4, f"expected 4 rail vertical edges, got {len(rail_edges)}"
        rail = rail.fillet(PLAN_R, rail_edges)
        base = base.fuse(rail)
    body = base.clean()

    # underside round on all bottom perimeter edges
    bottom = [
        e for e in body.edges()
        if abs(e.bounding_box().min.Z) < 1e-5 and abs(e.bounding_box().max.Z) < 1e-5
    ]
    body = body.fillet(EDGE_R, bottom)

    # top rounds on the two rail top faces (z = 12)
    for _ in range(2):
        faces = [
            f for f in body.faces()
            if abs(f.bounding_box().min.Z - (BASE_H + RAIL_H)) < 1e-5
            and abs(f.bounding_box().max.Z - (BASE_H + RAIL_H)) < 1e-5
        ]
        face = max(faces, key=lambda f: f.area)
        body = body.fillet(EDGE_R, face.edges())

    # keyhole top rounds at z = 9.  The mouth arcs are tangent to the left/right
    # outer top edges, so OCC will round those outer edges too; restore them
    # from the pre-fillet body (the reference keeps the outer end top edges
    # sharp and only rounds the keyhole boundary).
    before = body
    key_edges = []
    for e in body.edges():
        bb = e.bounding_box()
        if (
            abs(bb.min.Z - BASE_H) < 1e-5 and abs(bb.max.Z - BASE_H) < 1e-5
            and bb.min.X > X0 - 1 and bb.max.X < X1 + 1
            and bb.min.Y > CY - 8.5 and bb.max.Y < CY + 8.5
        ):
            key_edges.append(e)
    body = body.fillet(EDGE_R, key_edges)

    def restore(x0, x1, y0, y1, z0, z1):
        box = box_span(x0, x1, y0, y1, z0, z1)
        return before & box

    for x0, x1 in ((X0, X0 + EDGE_R + 0.1), (X1 - EDGE_R - 0.1, X1)):
        for y0, y1 in ((Y0 + RAIL_W, CY - SLOT_HALF), (CY + SLOT_HALF, Y1 - RAIL_W)):
            body = body.fuse(restore(x0, x1, y0, y1, BASE_H - EDGE_R - 0.1, BASE_H + 0.1))
    body = body.clean()

    body = body - engraving()
    body.label = "Part B - Straight FemaleFemale Single Lane road"
    bb = body.bounding_box()
    assert abs(bb.size.X - 80.0) < 1e-3 and abs(bb.size.Y - 64.0) < 1e-3 and abs(bb.size.Z - 12.0) < 1e-3, bb.size
    return body


if __name__ == "__main__":
    part_b()
