---
name: stl-reverse-cad
description: 面向参数化 CAD（build123d、SolidCraft 等）的 STL 逆向测量与独立验收：从网格恢复精确尺寸，输出可复核的测量包/验收基准，并验证 B-rep、STEP 与 STL。适用于 STL 逆向、尺寸测量、截面/圆弧/圆角分析、组件抽取、网格与模型对比、误差定位；不用于网格编辑或重拓扑、简单预览、DFM 与切片。
license: MIT
metadata:
  version: "1.5"
---

# STL 逆向测量、参数化重建与独立验收

当输入是网格（通常为 STL），任务是**测量真实尺寸、给下游参数化建模提供参考、重建可验证的 CAD/STEP，或验收一个已有模型**时，使用本 skill。

本 skill 的核心是**测量与验证**：把 STL 中可测的几何变成可追溯的尺寸、截面和测量包，并把重建结果与参考件独立比较。它不生成特征树，也不做交互式网格编辑。

## 定位与边界

- 面向 **build123d、SolidCraft 等参数化 CAD 工作流**：测量输入、给建模器提供尺寸约束、独立验收输出。
- 适用对象：机械、棱柱、带层高/圆角/孔槽的零件及装配体；这类零件的尺寸可以在网格中被可靠测量、在 B-rep 中被可靠验证。
- 不适用：网格雕刻、重拓扑、网格修复、交互式网格编辑、简单预览、DFM 或切片。对有机/扫描类网格可以做测量和验收，但不能承诺自动得到干净的参数化 CAD。
- 需要时，本 skill 也提供原始截面环和机器可读的测量包，但这不等于已经完成建模；建模和设计意图判断仍由下游 agent 负责。

## 与 `cad` skill 的关系

两者互补，不冲突：

| 事项 | `cad` skill | 本 skill |
|---|---|---|
| build123d 的模型契约、`cad run`、导出、快照 | 负责 | 调用它，不重复定义 |
| B-rep 的精确测量与检查（`cad inspect`、模型内断言） | 负责 | 作为最终 B-rep 数据的来源之一 |
| STL/网格测量、切片与拟合 | 未深入覆盖 | 负责 |
| 原始截面与测量包 | 未覆盖 | 负责 |
| 独立网格与参考对比、组件/截面/表面误差 | 未覆盖 | 负责 |
| 装配体抽样与有意排除项 | 未覆盖 | 负责 |

- 三角形网格是数据，不是 B-rep；`cad` 的 `read_mesh` 只给出网格数据，网格不能直接当 STEP 导出。需要参数化模型时，用 build123d/SolidCraft 等建模器重建，再用本 skill 验收。
- 不要把网格查看器里的近似测量当作精确尺寸；反之，合法的 B-rep 或“顶点残差通过”也不能证明导出的 STL 与源 STL 一致，必须做面积采样的独立比较。
- 本 skill 与建模器无关：build123d、SolidCraft 或其他参数化工具都可以使用同一份测量包，最后由 `check_brep.py` 和 `compare_mesh.py` 给出同一口径的验收结果。

## 测量与验收契约

建议每次逆向先建立一份**测量包**，而不是把尺寸散落在聊天和代码里：

- `scripts/measurement_package.py` 生成机器可读 JSON：参考文件/哈希/单位/坐标系、包络、体积、连通体、特征层、截面摘要，并预留 `features` 尺寸表；
- 由 agent/人依据截面与孔测量填写 `features`：每项含 `id`、名称、数值、单位、状态、测量方法和来源；状态为 `measured / derived / fitted / nominal / assumed` 之一；
- 用同一份 `features` 驱动 build123d 或 SolidCraft 的模型参数，不要另抄一份数字；
- 用 `schemas/measurement-package.schema.json` 校验字段；用 `references/measurement-contract.md` 约定验收流程与默认阈值。

**“测量值”与“名义值”必须分开。** 拟合圆弧、规整到整数尺寸、为建模稳定性调整的半径（例如 1.49 mm）都不是直接测量事实，应在 `status`、备注和报告中说明。

## 防止虚假信心的规则

- **先确认范围再测量。** 是否包含底面刻字/logo/标记？保留 STL 坐标系还是重新定位？目标格式、单位、数值公差是什么？有意省略的特征必须记录并从采样中排除，不能悄悄丢掉。
- **STL 装配体是一组连通体，不一定是语义零件。** 涂装、刻字、嵌件常是独立壳体。定义候选总体，使用 `extract_components.py` 并记录随机种子/索引，说明选择了整个装配体还是某些实体。
- **STL 不自带单位。** 写明假定单位（通常为 mm）并核对；尺度错误会让所有自洽检查一起通过。
- **区分测量事实与假设。** 实测、推导、拟合、规整名义值、建模假设分开标注；拟合出的直线/圆弧只是候选，必须与相邻截面和整体表面残差交叉验证。
- **“精确”受限于网格三角化与测量不确定度。** 不要声称超出 STL 精度的结论。
- **只看顶点不够。** 签核至少需要：(1) 合法 B-rep 且实体数量符合预期；(2) 参考 STL 顶点到 B-rep 的残差；(3) 面积采样的独立网格对比（组件体积、截面 IoU、表面距离）。三者缺一不可。
- **记录时间与尝试。** 总实际耗时、有效建模/验证耗时分开记录；四小时的等待不等于四小时的几何内核计算。

## 工作流

1. **检查网格。** 运行 `scripts/mesh_inspect.py`：记录体积、包络、连通体、水密性、水平特征层、薄片/小面数量和建议截面高度。薄片（零/近零体积）按三角化问题报告，不当成实体。多实体文件先用 `extract_components.py` 定义并抽取候选总体，记录随机种子；决定是否把属于同一产品的基底与涂装/标记层一起验证。
2. **测量截面与特征。** 用 `scripts/mesh_sections.py` 在特征中部高度切片，避免圆角相切处、顶点平面和水平面；Z 向层取平整区域，另加 X/Y 向切片测壁厚、孔径和圆角。读取真实值、圆心、半径、扫角、拟合误差。对孔/圆角做整圈圆拟合；当曲线给出很多不同局部半径时，它可能是样条或偏置曲线，不是一组设计圆弧。写成测量表，标出测量方法、置信度以及实测/拟合/规整/假设。
3. **建立测量包。** 用 `scripts/measurement_package.py` 生成包并填写 `features`；对于装配体先抽取实体后传入。需要给下游草图/放样提供原始轮廓时，用 `scripts/export_reference.py` 导出原始截面 JSON（可选 SVG）；不要直接把拟合圆弧当成自由曲面轮廓。
4. **建模。** 对 build123d 使用 `cad` skill：把测量包中的特征落成模型参数，在构建体内用断言检查关键尺寸；保持参考坐标系或记录变换；运行 `cad run` 并导出 STEP/STL。对 SolidCraft 用 CLI/命令脚本，参数从同一份 `features` 读取；其原生历史文件应保留设计意图和参数。模型完成后，用 `check_brep.py`（B-rep）和 `compare_mesh.py`（网格）验收。
5. **迭代与报告。** 定位每一个超差：是测量/名义假设、建模错误，还是三角化假象。修复真实错误并重新运行全部检查；报告测量表、假设、排除项、所有指标、异常点坐标、耗时和局限。

## 脚本

脚本路径相对本 skill 的基础目录（把 `SKILL_DIR` 设为 skill 工具报告的基础目录；路径可能包含空格，要加引号）。以下脚本带 PEP 723 依赖头，用 `uv run` 运行：
`mesh_inspect.py`、`mesh_sections.py`、`measurement_package.py`、`export_reference.py`、`extract_components.py`、`compare_mesh.py`。
`check_brep.py` 必须在 CAD 内核环境中运行：`cad run "$SKILL_DIR/scripts/check_brep.py" ...`。

```bash
# 体检与特征层
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/mesh_inspect.py" ref.stl \
    --json-out ref.inspect.json --out ref.inspect.md
# 截面拟合（特征中部高度）
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/mesh_sections.py" ref.stl \
    --axis z --at 3.12 --at 9.5 --at 12.001 --json-out ref.z.json --out ref.z.md
# 机器可读测量包（随后填写 features）
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/measurement_package.py" ref.stl \
    --out ref.measurement.json --md-out ref.measurement.md \
    --part-name "零件名" --axis z --at 3.12 --at 9.5 --at 11.5
# 需要原始截面环/参考 SVG 时
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/export_reference.py" ref.stl \
    --axis z --at 5 --at 9 --out ref.sections.json --svg-dir ref.sections_svg
# B-rep 检查（cad 环境）
cad run "$SKILL_DIR/scripts/check_brep.py" model.step --stl ref.stl \
    --stl-out candidate.stl --out brep.md
# 独立网格对比；迭代先用 --quick，最终用完整采样
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/compare_mesh.py" \
    --candidate candidate.stl --reference ref.stl \
    --sections 1.51,4.01,8.49,9.51,11.49,12.21 --samples 100000 --out compare.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/compare_mesh.py" \
    --candidate candidate.stl --reference ref.stl --quick --out compare.quick.md
# 装配体：定义总体并抽取 2 个主要实体
UV_CACHE_DIR="$PWD/.uv-cache" uv run "$SKILL_DIR/scripts/extract_components.py" assembly.stl \
    --out-dir parts --min-volume 10000 --random 2 --seed 20261217
```

以上高度只是示例，必须按具体零件选择。用户要求省略某特征时，给 `check_brep.py`/`compare_mesh.py` 加 `--exclude-box x0,x1,y0,y1,z0,z1`（参考件坐标系，可重复），并避开该特征选截面。不同零件的盒坐标不能照搬。

每个脚本都有 `--help`；用文件读取工具读 JSON/Markdown，不要把大 JSON 粘进对话。更多方法、陷阱、报告模板见：
[references/method.md](references/method.md)、[references/pitfalls.md](references/pitfalls.md)、
[references/report-template.md](references/report-template.md)、[references/measurement-contract.md](references/measurement-contract.md)、
[references/solidcraft.md](references/solidcraft.md)。

## 验收建议

默认阈值可在测量包的 `acceptance` 中覆盖；用户给出数值公差时以用户为准。

- B-rep 有效，实体数量与预期一致；每个参考实体的尺寸都在最终导出的 STEP/STL 上重新测量，而不只是在内存中检查。
- 顶点残差：没有无法解释的超差；常规目标是 max ≤ 0.05 mm，并考虑 STL 三角化底噪；记录 min/median/p95/p99/max 和离群点坐标。排除项单独报告。
- 独立对比：各组件体积/包络一致；截面 IoU 通常 ≥ 0.995（小特征或粗网格可能更低）；表面平均约 ≤ 0.01 mm、p99 ≤ 0.05 mm（按任务容差调整）；任何约 >0.05 mm 的 max 要定位并解释。
- **截面高度要选在特征安全处。** 不要用恰好落在水平面、顶点平面或圆角相切处的单个截面代替整体判断；看到“near vertex plane”警告时，换到附近但避开该特征的高度，并报告原始截面结果作为诊断。
- 候选 STL 的水密性是信号，不是 B-rep 有效的替代品。合法的 B-rep 可能三角化很差；有薄片/开放 T 形连接的 STL 不能在未检查 B-rep 与另一导出公差前当作“几何已证明”。
- `--quick` 只用于迭代，不能作为签核；最终导出必须重新运行完整采样和 B-rep/顶点检查。
- 装配体验证要覆盖整个装配体或明确的实体范围；不要拿一个标线层的结果声称整件已验证。
- 100k 采样对高面数网格可能触发内存限制；`compare_mesh.py` 自动分批（`--distance-batch-size`，默认 20k，遇到 MemoryError 会继续拆分）。完整扫描可能需要数十秒，这是计算成本，不是失败。
- 默认验收阈值见 `measurement_package.py` 和 `references/measurement-contract.md`。

## 已验证的能力与边界

- **机械/棱柱/圆角件是强项。** 从测量到参数化建模和验收的闭环已经跑通：
  - build123d：随机 A（Intersection Right Female 底板）10 万采样表面最大偏差 0.035 mm，无 >0.05 mm 点；随机 B（Straight FemaleFemale 单车道底板）100k 平均 0.0017 mm、p99 0.0122 mm，锁孔口部存在约 0.6 mm 的局部过渡差，已在报告中定位。
  - SolidCraft：从本 skill 的测量包生成命令脚本，重建相同的 B 零件完整件（含底面刻字）；100k 采样平均 0.0012 mm、p99 0.0104 mm，z=3.123/9.5/11.5 截面 IoU 0.99993/0.99996/0.99796；体积 +0.0197%，与 build123d 版本量级一致；锁孔口部有约 0.6 mm 局部圆角差。该试点证明测量包可以直接驱动参数化 B-rep 建模，但特征树和设计意图仍由建模器/agent 决定。
- **装配体：** 检查、抽样和验证可处理 100+ 实体，但语义分组（基底 vs 标线/刻字）需要人工/agent 判断。
- **有机/自由曲面/密集扫描：** 验证是可行的，线条/圆弧拟合只能作为探索，不是特征树。不承诺自动得到干净参数化 CAD；需要样条/NURBS/专用建模，再用本 skill 验收。
- **验证不是重建。** 验证一个预存的候选文件，不等于本 skill 重建了它；必须说明候选来源、建模工具和是否使用了源网格做参考。
- **原始截面与测量包**是给下游建模器的输入，不是 finished CAD；建模器仍要负责特征识别、参数组织、圆角策略和设计意图。

## 已知陷阱

细节见 [references/pitfalls.md](references/pitfalls.md)。

- 圆角半径等于壁高或平面拐角半径时内核可能拒绝或产生极小面；可尝试小 0.01 mm 的半径，但必须记录偏差并复核。
- OCC 会沿相切边链扩展圆角；参考件在延续处可能是尖角。需要时可从圆角前的实体恢复过切材料，并重新验证；恢复过多会破坏合法的端部过渡。
- 圆角 `IsDone` 为真但 `BRepCheck_Analyzer` 无效时，尝试直接 OCP `MakeFillet` + `ShapeFix_Shape`，再验证有效性、体积和独立网格对比。
- STL 三角化可能跳过小面造成假缺口，或产生零体积薄片；要检查 B-rep 小面/短边、换导出公差，别把假距离当真实几何误差。
- 底面刻字/文字：需要时追踪 z=深度处的轮廓或拟合真实字体；不需要时用盒过滤采样并在报告中说明该特征未验证。

## 自动化限度

本 skill 可靠地完成测量、切片、拟合、测量包生成、参数化模型的独立验证和误差定位；**不会**把任意 STL 自动变成可直接生产的特征树。特征识别、设计意图、名义尺寸规整、圆角分解策略、拓扑变化判断以及“哪些是真正的几何误差”仍由 agent/人决定。这是一个以证据驱动的半自动测量/验收工作流，不是一键式网格到 CAD 转换器。
