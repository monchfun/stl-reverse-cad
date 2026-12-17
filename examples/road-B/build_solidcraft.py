#!/usr/bin/env python3
"""从测量包生成 PETg 道路 B 零件的 SolidCraft 命令脚本（含底面刻字）。

所有几何尺寸从同目录 measurement-package.json 的 features 表读取；坐标保持源 STL
坐标系（mm）。底面刻字轮廓来自 engraving-loops.json（从参考 STL z=1 刻字地板层追踪的
19 条闭环），按 1 mm 深切成。本示例即完整件试点：不排除任何特征。
"""
import json, math
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "B_solidcraft.json"
PKG = HERE / "measurement-package.json"

# 模型尺寸直接读取测量包的 features 表（单一事实来源）。
_PKG = json.loads(PKG.read_text())
_FEAT = {f["id"]: f["value"] for f in _PKG["features"]}
_BOUNDS = _PKG["reference"]["summary"]["bounds"]

X0, X1 = _BOUNDS[0][0], _BOUNDS[1][0]
Y0, Y1 = _BOUNDS[0][1], _BOUNDS[1][1]
CX, CY = (X0 + X1) / 2.0, (Y0 + Y1) / 2.0
BASE_H = _FEAT["F004"]
RAIL_H = _FEAT["F005"]
RAIL_W = _FEAT["F006"]
PLAN_R = _FEAT["F007"]
KEY_R = _FEAT["F008"]
KEY_L, KEY_R_X = _FEAT["F009"][0], _FEAT["F010"][0]
SLOT_HALF = _FEAT["F011"] / 2.0
MOUTH_R = _FEAT["F012"]
EDGE_R = _FEAT["F013"]

PARAMS = [
    ("base_h", f"{BASE_H:g} mm", "底板高度（F004）"),
    ("rail_h", f"{RAIL_H:g} mm", "导轨高出底板（F005）"),
    ("edge_r", f"{EDGE_R:g} mm", "底面/导轨顶/锁孔顶圆角（F013）"),
]


def arc(start, through, end):
    return ("arc", start, through, end)


def line(start, end):
    return ("line", start, end)


def arc_center(center, radius, a0, sweep):
    c = center
    def pt(a):
        t = math.radians(a)
        return (c[0] + radius * math.cos(t), c[1] + radius * math.sin(t))
    return arc(pt(a0), pt(a0 + sweep / 2.0), pt(a0 + sweep))


def rrect(x0, y0, x1, y1, r):
    return [
        arc_center((x0 + r, y0 + r), r, 180, 90),
        line((x0 + r, y0), (x1 - r, y0)),
        arc_center((x1 - r, y0 + r), r, 270, 90),
        line((x1, y0 + r), (x1, y1 - r)),
        arc_center((x1 - r, y1 - r), r, 0, 90),
        line((x1 - r, y1), (x0 + r, y1)),
        arc_center((x0 + r, y1 - r), r, 90, 90),
        line((x0, y1 - r), (x0, y0 + r)),
    ]


class Script:
    def __init__(self):
        self.commands = []

    def add(self, command, **params):
        self.commands.append({"command": command, "params": params})

    def sketch(self, name, segments):
        self.add("sketch.create", plane="XY", name=name)
        for seg in segments:
            if seg[0] == "line":
                _, a, b = seg
                self.add("sketch.line", points=[[round(a[0], 5), round(a[1], 5)], [round(b[0], 5), round(b[1], 5)]], infer=False)
            else:
                _, a, m, b = seg
                self.add("sketch.arc.three_point",
                         start=[round(a[0], 5), round(a[1], 5)],
                         through=[round(m[0], 5), round(m[1], 5)],
                         end=[round(b[0], 5), round(b[1], 5)])
        self.add("sketch.finish", name=name)

    def sketch_circle(self, name, center, radius):
        self.add("sketch.create", plane="XY", name=name)
        self.add("sketch.circle.center", center=[center[0], center[1]], radius=radius)
        self.add("sketch.finish", name=name)

    def sketch_rect(self, name, x0, y0, x1, y1):
        self.add("sketch.create", plane="XY", name=name)
        self.add("sketch.rectangle.two_point", p0=[x0, y0], p1=[x1, y1])
        self.add("sketch.finish", name=name)

    def sketch_polylines(self, name, loops):
        self.add("sketch.create", plane="XY", name=name)
        for loop in loops:
            pts = [[round(float(x), 5), round(float(y), 5)] for x, y in loop]
            self.add("sketch.line", points=pts, closed=True, infer=False)
        self.add("sketch.finish", name=name)

    def extrude(self, name, sketch, distance, start=0.0, operation="new", body_name=None, targets=None):
        params = {"sketch": sketch, "distance": distance, "start_offset": start, "operation": operation, "name": name}
        if body_name:
            params["body_name"] = body_name
        if targets:
            params["targets"] = targets
        self.add("solid.extrude", **params)


def build():
    s = Script()
    for name, expr, note in PARAMS:
        s.add("parameters.add", name=name, expression=expr, note=note)

    # 带圆角平面外轮廓的底板。
    s.sketch("Base outline", rrect(X0, Y0, X1, Y1, PLAN_R))
    s.extrude("Base plate", "Base outline", "base_h", 0.0, "new", "Road")

    # 锁孔切割：圆孔 + 槽；切割体向板外延伸，保证布尔稳健。
    for tag, kx, slot_x0, slot_x1 in (
        ("L", KEY_L, X0 - 2.0, KEY_L),
        ("R", KEY_R_X, KEY_R_X, X1 + 2.0),
    ):
        s.sketch_circle(f"Keyhole {tag} head", (kx, CY), KEY_R)
        s.extrude(f"Keyhole {tag} head cut", f"Keyhole {tag} head", "base_h + 1", -0.5, "cut", targets=["Road"])
        s.sketch_rect(f"Keyhole {tag} slot", slot_x0, CY - SLOT_HALF, slot_x1, CY + SLOT_HALF)
        s.extrude(f"Keyhole {tag} slot cut", f"Keyhole {tag} slot", "base_h + 1", -0.5, "cut", targets=["Road"])

    # 锁孔口部圆角 R1.5（位于板两侧的竖直边）。
    s.add("solid.fillet", body="Road",
          edges=[[X0, CY - SLOT_HALF, BASE_H / 2], [X0, CY + SLOT_HALF, BASE_H / 2],
                 [X1, CY - SLOT_HALF, BASE_H / 2], [X1, CY + SLOT_HALF, BASE_H / 2]],
          radius=MOUTH_R, tangent_chain=False, name="Keyhole mouth corners")

    # 两条 12 mm 宽、与外板齐平的凸起导轨。
    s.sketch("Lower rail outline", rrect(X0, Y0, X1, Y0 + RAIL_W, PLAN_R))
    s.extrude("Lower rail", "Lower rail outline", "rail_h", "base_h", "join", targets=["Road"])
    s.sketch("Upper rail outline", rrect(X0, Y1 - RAIL_W, X1, Y1, PLAN_R))
    s.extrude("Upper rail", "Upper rail outline", "rail_h", "base_h", "join", targets=["Road"])

    # 底面与导轨顶面的圆角（按面拾取）。
    s.add("solid.fillet", body="Road", faces=[[CX, CY, 0.0]], radius="edge_r", name="Underside round")
    s.add("solid.fillet", body="Road", faces=[[CX, Y0 + RAIL_W / 2, BASE_H + RAIL_H]], radius="edge_r", name="Lower rail top round")
    s.add("solid.fillet", body="Road", faces=[[CX, Y1 - RAIL_W / 2, BASE_H + RAIL_H]], radius="edge_r", name="Upper rail top round")

    # 底面刻字：从参考 STL z=1 刻字地板层追踪的闭环，向底板内切 1 mm。
    _loops = json.loads((HERE / "engraving-loops.json").read_text())
    all_loops = [g["outer"] for g in _loops["glyphs"]] + [h for g in _loops["glyphs"] for h in g["holes"]]
    s.sketch_polylines("CreatorPaul text", all_loops)
    s.add("solid.extrude", sketch="CreatorPaul text", distance=str(_loops["depth"]), start_offset=0.0,
          operation="cut", targets=["Road"], name="CreatorPaul engraving")

    # 锁孔顶部圆角。拾取点为 z=9 处的边/弧中点，由测量包中的锁孔几何计算。
    tangent_dx = math.sqrt(KEY_R**2 - SLOT_HALF**2)
    left_slot_x = ((X0 + MOUTH_R) + (KEY_L - tangent_dx)) / 2.0
    right_slot_x = ((KEY_R_X + tangent_dx) + (X1 - MOUTH_R)) / 2.0
    root2 = math.sqrt(2.0)
    keyhole_top_edges = [
        # left keyhole: head far-side arc, slot top/bottom lines, mouth corner arcs
        [KEY_L + KEY_R, CY, BASE_H],
        [left_slot_x, CY + SLOT_HALF, BASE_H],
        [left_slot_x, CY - SLOT_HALF, BASE_H],
        [X0 + MOUTH_R - MOUTH_R / root2, CY - SLOT_HALF - MOUTH_R + MOUTH_R / root2, BASE_H],
        [X0 + MOUTH_R - MOUTH_R / root2, CY + SLOT_HALF + MOUTH_R - MOUTH_R / root2, BASE_H],
        # right keyhole
        [KEY_R_X - KEY_R, CY, BASE_H],
        [right_slot_x, CY + SLOT_HALF, BASE_H],
        [right_slot_x, CY - SLOT_HALF, BASE_H],
        [X1 - MOUTH_R + MOUTH_R / root2, CY - SLOT_HALF - MOUTH_R + MOUTH_R / root2, BASE_H],
        [X1 - MOUTH_R + MOUTH_R / root2, CY + SLOT_HALF + MOUTH_R - MOUTH_R / root2, BASE_H],
    ]
    s.add("solid.fillet", body="Road", edges=keyhole_top_edges, radius="edge_r", tangent_chain=False, name="Keyhole top rounds")

    return s


def main():
    s = build()
    payload = {"commands": s.commands}
    OUT.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {OUT} with {len(s.commands)} commands")


if __name__ == "__main__":
    main()
