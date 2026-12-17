# stl-reverse-cad — STL 反推尺寸与重建验证 Skill

给你的 agent 用的一套“从 STL/网格反推尺寸 → 重建参数化 CAD/STEP 或向 Blender/其他建模器交接测量 → 独立验证”的方法、脚本和验收标准。
它不替代 `cad` skill：涉及 build123d、text-to-cad `cad run/export`、CAD Viewer 时仍按 `cad` skill 执行。

**交给 Blender / 其他建模器**：这个 skill 同时是**测量前端**：`mesh_inspect.py` 给出包络/特征高度，`export_reference.py` 导出原始截面环（外轮廓+孔）与尺寸 JSON（可选每层 SVG 参考图），`blender_import_reference.py` 把截面环按真实坐标导入 Blender 作为参考曲线（单位 mm；已在 Blender 5.3 无界面模式实测）。它提供的是精确测量与参考曲线，**不是自动建模器**：在 Blender 中仍要按稳定拓扑区分段建模、处理窗/拱/造型细节，然后回本 skill 用 `compare_mesh.py` 验证。如果源 STL 可用且目标是水密成品的密集网格，可选 `blender_reference_remesh.py` 做参考引导的 voxel remesh+shrinkwrap+减面（注意这会用源表面约束最终形状，不是纯参数化重建）。详见 [`references/blender.md`](references/blender.md)。

**与 `cad` skill 的关系（不冲突）**：`cad` 负责模型契约、build123d / text-to-cad 构建、B-rep 的精确测量（`cad inspect`/模型检查）、导出和预览；本 skill 负责 STL 侧测量、轮廓拟合、独立网格对比（连通体/截面 IoU/表面距离）、装配体抽样和有意排除项。`cad` 的 `read_mesh` 只返回网格数据，网格不能直接当 STEP 导出；要么用 build123d 重建参数化模型，要么从清理后的网格构造 **faceted B-rep**（有效实体但每个面都是平面三角形，需如实标注，不能冒充参数化重建）。本 skill 与建模器无关：text-to-cad/build123d 适合机械参数化建模；有机/高密度网格可借助专门的 mesh-to-CAD/清理工具，再回到这里独立验证。

## 文件

- [`SKILL.md`](SKILL.md) — skill 主说明（agent 载入）
- [`references/method.md`](references/method.md) — 完整方法：测量、拟合、建模或交接、三层验证、迭代与报告
- [`references/blender.md`](references/blender.md) — Blender/外部建模器交接：原始截面导出、导入、建模边界与验证
- [`references/pitfalls.md`](references/pitfalls.md) — 已踩过的坑与处理办法
- [`references/report-template.md`](references/report-template.md) — 最终报告模板
- [`scripts/mesh_inspect.py`](scripts/mesh_inspect.py) — 网格体检：包围盒/体积/连通体/水平层/碎面
- [`scripts/mesh_sections.py`](scripts/mesh_sections.py) — 任意轴向切片 + 直线/圆弧拟合 + 整圈圆拟合
- [`scripts/export_reference.py`](scripts/export_reference.py) — 导出原始截面环/尺寸 JSON（可选每层 SVG），供 Blender 等下游建模器使用
- [`scripts/blender_import_reference.py`](scripts/blender_import_reference.py) — 在 Blender 中导入截面环生成参考曲线（mm 场景）
- [`scripts/blender_reference_remesh.py`](scripts/blender_reference_remesh.py) — 可选：用源 STL 做参考引导的 voxel remesh→shrinkwrap→三角化→减面→清理，生成水密 Blender 网格
- [`scripts/extract_components.py`](scripts/extract_components.py) — 拆分散装 STL 的连通体，按体积/序号/可复现随机抽样导出零件及 manifest
- [`scripts/compare_mesh.py`](scripts/compare_mesh.py) — 独立网格对比：连通体体积、截面 IoU、双向表面采样距离
- [`scripts/check_brep.py`](scripts/check_brep.py) — 在 CAD 环境校验 STEP：有效性、小面/短边、可选 STL 顶点残差
- `scripts/_common.py` — 共享工具

## 方法论摘要

1. **先定边界**：是否做刻字/标识、是否保留 STL 坐标系、单位、目标格式、数值容差；决定不做的东西要记录并从对比中排除。
2. **体检**：`mesh_inspect.py` 得到层高、连通体、水平特征层和水平面建议切片高度；零体积碎片单独报告，不当成实体。装配式 STL 先用 `extract_components.py` 明确候选群体并记录随机种子；一个连通体不一定是一个完整语义零件（标线/贴片可能是独立壳体）。
3. **测量**：`mesh_sections.py` 在特征中部高度切片（Z 层）和竖直剖面（X/Y 厚度、圆角）上拟合直线/圆弧/整圆；圆拟合残差和扫角作为证据。拟合出的半径只是候选，数量多且不断变化时更像样条/偏置曲线，不要硬当成设计圆弧。写出测量表并标注“实测 / 规整 / 假定”。
4. **重建**：用 `cad` skill + text-to-cad 建参数化模型。优先解析几何；保坐标系或报告变换。圆角半径等于壁厚/平面圆角半径时内核可能拒绝；切线链传播会多倒圆；无效 fillet 可试 OCP + ShapeFix；STL 导出可能产生假性缺口/薄片，必须回查 B-rep。
5. **验证**：`check_brep.py`（B-rep、可选顶点残差） + `compare_mesh.py`（连通体体积、截面 IoU、面积加权双向表面距离） + 预览图。**只看顶点不够**：顶点全过仍可能有 0.5 mm 级的局部表面错误；同时要区分真几何误差和 STL 三角化假象。每个超差指向具体坐标并解释。迭代时用 `--quick`（20k 采样、最多 4 个自动截面），最终交付用完整 100k 采样 + 明确关键截面重新验证。
6. **报告**：测量表、假设、排除项、所有校验表、异常点、用时分开记录实际计算与总墙钟、局限。

## 快速开始

脚本用 `uv run` 运行（PEP 723 依赖头）；`check_brep.py` 须在 CAD 内核环境运行：

```bash
uv run .agents/skills/stl-reverse-cad/scripts/mesh_inspect.py ref.stl --json-out ref.inspect.json
uv run .agents/skills/stl-reverse-cad/scripts/mesh_sections.py ref.stl --axis z --at 3.12 --at 9.5 --at 12.001 --json-out ref.z.json
uv run .agents/skills/stl-reverse-cad/scripts/mesh_sections.py ref.stl --axis x --at 720 --json-out ref.x.json
# 装配式 STL：先定义候选群体，再可复现随机抽取
uv run .agents/skills/stl-reverse-cad/scripts/extract_components.py assembly.stl --out-dir parts --min-volume 10000 --random 2 --seed 20261217
# ...按 cad skill 建模并导出 STEP / 细 STL...
cad run .agents/skills/stl-reverse-cad/scripts/check_brep.py model.step --stl ref.stl --stl-out candidate.stl --out brep.md
uv run .agents/skills/stl-reverse-cad/scripts/compare_mesh.py --candidate candidate.stl --reference ref.stl --sections 1.51,4.01,8.49,9.51,11.49,12.21 --samples 100000 --out compare.md
# 迭代用快检（20k 采样）；最终仍须跑上一行完整版
uv run .agents/skills/stl-reverse-cad/scripts/compare_mesh.py --candidate candidate.stl --reference ref.stl --quick --out compare.quick.md
```

选项详见各脚本 `--help` 和 `SKILL.md`。排除项（例如按要求不做的底面刻字）用 `--exclude-box x0,x1,y0,y1,z0,z1`（参考件坐标），并避开被排除区域选截面。

## 可行性与边界

**可行**：切片/拟合、尺寸测量、组件体积、截面 IoU、表面采样、B-rep 校验、报告都能脚本化，并且我们已经在多个零件
（Intersection、Zipper、S Right Single Lane）上实际验证；这次 S Right 的复核还抓到了单靠顶点检查发现不了的
约 0.6 mm 口部过渡差异和 STL 导出假缺口。

**不是全自动**：脚本不能可靠地把任意 STL 变成可直接生产的参数化特征树。特征识别、设计意图、名义尺寸规整、
圆角拆分方式、以及“哪些是真正的几何误差”仍需要 agent/人来判断。对有机曲面、扫描件、螺纹/齿轮、文字等，
需要专门处理，不能靠这套流程一键完成。

> 后续实测（2026-12-17，text-to-cad 建模）：随机零件 A（Intersection Right Female 底板，复用验证过的
> 左 female 模型做 Y 镜像并重新抽取刻字）和 B（Straight FemaleFemale，按测量尺寸用 build123d 建模）均已由
> text-to-cad 构建并导出 STEP。A：100k 采样平均 0.0011 mm、最大 0.0350 mm，无 >0.05 mm 点；
> B：平均 0.0017 mm、p99 0.0122 mm，最大约 0.61 mm 集中在锁孔口部，顶部截面 IoU 0.9975–0.99995。
> Benchy 则用清理/约简后的 22,506 面网格在 build123d/OCP 中构造为 faceted B-rep 并由 text-to-cad 导出 STEP
> （100k 采样平均 0.0015 mm、最大 0.0147 mm，无 >0.05 mm 点），没有冒充参数化重建。
> 这轮也修复了 `compare_mesh` 在高面数候选 + 100k 采样下的 trimesh MemoryError：现在按批次查询
> （`--distance-batch-size`，默认 20k，自动拆分）。构建细节属于本地验证记录，不在本 skill 仓库中；方法与边界已写入 `references/blender.md`。
>
> 后续 Blender 交接实测（2026-12-17，Blender 5.3）：先用测量驱动块体验证交接，z=5 船体截面 IoU 0.996、
> z=38 顶棚投影 0.922、z=45 烟囱 0.999，但整体体积 +31%、外廓短 2.3/5.7 mm——说明仅靠测量和简单放样不够。
> 随后改用**源 STL 参考引导的 retopology**：voxel 0.15 mm → shrinkwrap → 三角化 → decimate 0.2 → 清理，得到
> **205,794 三角面**的水密单实体完成品：体积 +0.0247%、14 个 feature-safe 截面 IoU 0.9960–0.9999、10 万采样
> mean 0.0018 mm / p99 0.0484 mm / max 0.3169 mm（局部薄边），保留船体、开放甲板、窗/拱、顶棚、烟囱、舵轮、
> 舷窗等可见特征。它是参考引导的密集重拓扑网格，不是参数化特征树；流程和边界见
> [`references/blender.md`](references/blender.md)，可选 helper 为 `scripts/blender_reference_remesh.py`。

## 本次验证（2026-12-17，S Right 之外的边界测试）

- **111.stl（装配体）**：145,905 顶点 / 291,346 三角面 / **116 个连通体**（22 个主体 + 94 个标线/装饰层）。
  `mesh_inspect` 约 1.5 s；随机抽取规则：主体（体积 >10,000 mm³）共 22 个，seed=20261217，抽中第 2、18 号
  （178×134×12 mm 的 female 路口底板、80×64×12 mm 的 Straight FemaleFemale 单车道底板）。两者的高度层
  （0/1/9/12 mm，含 1 mm 深刻字层）均被自动发现；两个零件的 Z 截面拟合分析 <1 s。**边界**：一个连通体不等于
  一个完整“产品”，标线层是独立壳体，语义分组不能自动化；随机验证必须声明候选群体和种子。
- **PETg Benchy（复杂有机体）**：112,569 顶点 / 225,154 三角面 / 1 个实体 / 31×60×48 mm；3,830 个面积
  <1e-4 mm² 的小面，检测到 236 个水平层（仅 14 个 major）。`mesh_inspect` 约 1 s；Z=0.15/8.5/15/30 mm 切片
  总计约 1 s，但截面含多组孔洞/轮廓，线弧拟合只是对自由曲面的局部近似，**不能**据此得到干净参数化特征树。
  **验证能力仍然通用**：对工作区里已有的 Benchy 重建候选（非本次/本 skill 新重建），`check_brep` 有效
  （1 实体，22,506 面，约 16 s）；`compare_mesh` 在 z=3/15/30/40 mm 截面 IoU 0.99429–0.99972，100k 采样
  双向表面距离平均 0.0015 mm、最大 0.0147 mm，无 >0.05 mm 样本（完整版约 23 s；`--quick` 约 5 s）。
- **结论**：测量/验证层对装配体和有机复杂体都可通用；自动重建层的能力边界是机械/棱柱/圆角类零件，
  有机自由曲面、扫描件、语义分组和设计意图恢复仍需专门的 NURBS/放样/网格重建方法或人工建模。
- 完整数字、命令和权衡见当前工作区 `skill-validation/REPORT.md`。

## 全局安装

这是项目级 skill（当前工作区 `.agents/skills/`），本会话已能加载。若要在所有项目可用：

```bash
cp -R .agents/skills/stl-reverse-cad ~/.agents/skills/
```

本次 S Right Single Lane 的完整用例和实测报告在 `s_right_single_lane/`（`REPORT.md`、`verify/report.md`）。
