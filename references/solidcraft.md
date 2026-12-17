# 在 SolidCraft 中使用测量包

SolidCraft（CLI 版本 0.64.0 可用）是一个参数化、历史驱动的 B-rep 建模器。本 skill 不替
SolidCraft 决定特征，但可以给它一份可复核的测量包，并在 SolidCraft 导出 STEP/STL 后做独立
验收。适合的场景是：AI/人从 STL 量出尺寸，编写 SolidCraft 命令脚本（或原生设计历史），
让参数由测量表驱动，最后用 `check_brep.py`/`compare_mesh.py` 验证。

## 最简流程

1. 用 `mesh_inspect.py`、`mesh_sections.py`、`measurement_package.py` 得到测量包；填写
   `features`（尺寸、状态、方法和来源）。示例见 `examples/road-B/measurement-package.json`。
2. 生成 SolidCraft 命令脚本（JSON `{"commands":[...]}`）或原生 `.sc` 设计。模型参数应直接
   读取 `features` 的值，并记录 `maps_to` 映射；不要把尺寸再抄一份。
3. 在 SolidCraft 中评估/保存/导出：

   ```bash
   solidcraft-cli eval script.json
   solidcraft-cli run script.json --out part.step --out part.stl --save part.sc
   ```

   SolidCraft 自带的命令指南可用 `solidcraft-cli skill solidcraft-modeling` 和
   `solidcraft-cli skill solidcraft-modeling reference.md` 查看；命令格式为
   `{"commands":[{"command":"solid.extrude","params":{...}}]}`。
4. 用本 skill 独立验收（在 CAD 内核环境检查 B-rep，再用独立网格比较）：

   ```bash
   cad run scripts/check_brep.py part.step --stl reference.stl --out brep.md
   UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/compare_mesh.py \
       --candidate part.stl --reference reference.stl --samples 100000 \
       --sections 3.123,9.5,11.5 --out compare.md
   ```

   有意省略的特征（例如刻字）必须用同一个盒过滤，并在报告中列出。

## 最小直接接入试点：Straight FemaleFemale B 零件

2026-12-17 用 SolidCraft 0.64.0 做了一次从测量包到 B-rep 的直接试点（细节和可运行示例
见仓库 `examples/road-B/`）：

- 参考件：80 × 64 × 12 mm 的 B road body（参考体积 47,906.4221 mm³，单实体）。
- 测量包：`measurement_package.py` 生成并填入 15 条 `features`（F001–F015），包括
  `base_h=9`、`rail_h=3`、`rail_w=12`、外轮廓 R1.5、锁孔 R6.75、左右圆心、槽宽 7.5、
  口部 R1.5、圆角 1.49、刻字深度/面积等。F013 标为 fitted（名义可能 1.5）；F014/F015
  标为 scope.exclude。
- 建模样式：`build_solidcraft.py` 直接读取测量包的 F004/F005/F006/F007/F008/F009/F010/
  F011/F012/F013，生成 79 条 SolidCraft 命令，含 3 个模型参数 `base_h`、`rail_h`、`edge_r`；
  保留源 STL 坐标系，生成 1 个 B-rep 实体（983 面、2,838 边）。底面刻字使用从参考 STL
  z=1 刻字地板层追踪的 19 条闭环（`engraving-loops.json`），按 1 mm 深切出，放在圆角之后执行。
- **B-rep 验收**：`check_brep.py` 报告有效、1 个实体、0 无效；体积 **47,915.8430 mm³**，
  相对参考 **+9.4209 mm³（+0.0197%）**——与 build123d 版本（+0.0198%）量级一致，完整件
  体积闭合。
- **独立网格验收（无排除项，100k 双向）**：平均 **0.0012 mm**、p95 0.0073、p99 **0.0104 mm**、
  max **0.6147 mm**；>0.5 mm 的点 8/200,000，集中在锁孔口部局部圆角过渡。截面 IoU：
  z=0.61 → 0.99926、z=1.51 → 0.99992、z=3.123 → 0.99993、z=8.523 → 0.99942、z=9.5 →
  0.99996、z=11.5 → 0.99796。面积 13,621.13 mm²（-0.0075%），刻字细节已恢复。
- 原生 `.sc`、STEP、STL 均由 `solidcraft-cli run ... --save ... --out ...` 生成；测量包
  未被当作“特征树”。特征划分、圆角和刻字取舍仍是 agent/人的建模决策。

### 这次试点能说明什么

- 测量包可以直接驱动 SolidCraft 的参数化 B-rep 建模，并产生合法的 STEP；本 skill 的独立
  验收也可以直接用于 SolidCraft 导出。
- 它不能说明“AI 参数化建模软件会自动完成逆向”：试点脚本由本 agent 依据测量包编写，特征
  选择和各圆角顺序仍是建模决策；需要更通用的自动化时，应把测量包作为输入，而非期望它
  直接生成特征树。
- 保留源坐标系使验收直接可用；如果 SolidCraft 模型被居中，需要在报告中说明变换并做一致
  的对比。

## 实践建议

- 先用 `solidcraft-cli eval` 检查体积、实体数、faces/edges、closed 和参数值，再导出文件。
- 把主尺寸做成 SolidCraft 参数，并保留原生历史；需要改变圆角/孔位时优先改参数，不要把
  成品重新导出成无历史的网格。
- B-rep 验收用 `check_brep.py`；`compare_mesh.py` 用来检查导出 STL 的三角化/形状偏差，
  注意区分 B-rep 与网格的体积差和截面积差。
- 对刻字，可在测量包中保留深度/面积/位置，并按需要建模（SolidCraft 的 `sketch.text` 或
  轮廓挤出）；如果不建，必须列入 `scope.exclude` 并在验证中过滤。
- 本 skill 不保证 SolidCraft 能自动生成任意零件的命令历史；遇到复杂有机形状仍需要专门
  的建模步骤。
