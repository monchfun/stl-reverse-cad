# stl-reverse-cad — 面向参数化 CAD 的 STL 测量与验收 skill

从 STL/网格恢复精确尺寸，为 **build123d、SolidCraft** 等参数化建模流程提供可复核的
测量包、尺寸基准和独立验收；也可以诊断已有重建结果与参考网格的真实差异。

本仓库面向中文用户：主要文档为中文；脚本文件名、命令和 JSON 字段保持英文，以便和
build123d/SolidCraft 以及现有工具链直接配合。

## 定位

- **是**：STL 的测量、尺寸恢复、参数化重建的参考数据包、B-rep/STL 独立验证、误差定位。
- **不是**：交互式网格编辑、雕刻、重拓扑、简单预览、DFM、切片。网格编辑/雕刻类工作流
  不属于这个 skill 的核心范围；本 skill 只在“测量、参考和验收”层面对下游工具有用。
- 测量值不会自动变成特征树。建模器（build123d、SolidCraft 等）和 AI agent 仍要负责特征
  识别、参数组织、圆角策略和设计意图。

## 文件

- [`SKILL.md`](SKILL.md) — 给 AI agent 的使用契约、工作流、脚本、验收规则和能力边界
- [`references/measurement-contract.md`](references/measurement-contract.md) — 测量包/验收协议与字段约定
- [`references/method.md`](references/method.md) — 完整测量、建模、三层验证、迭代和报告方法
- [`references/pitfalls.md`](references/pitfalls.md) — 已踩过的坑和处理办法
- [`references/report-template.md`](references/report-template.md) — 重建报告模板
- [`references/solidcraft.md`](references/solidcraft.md) — SolidCraft 接入方式与试点结果
- [`scripts/`](scripts/) — 测量、原始截面、测量包、组件抽取、对比和 B-rep 检查脚本
- [`schemas/measurement-package.schema.json`](schemas/measurement-package.schema.json) — 测量包 JSON Schema
- [`examples/road-B/`](examples/road-B/) — 从测量包驱动 SolidCraft 的 B 零件示例

## 快速开始

脚本带 PEP 723 依赖头，用 `uv run` 运行；`check_brep.py` 需要 CAD 内核环境，通过
`cad run` 运行。

```bash
# 1. 体检
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/mesh_inspect.py ref.stl \
    --json-out ref.inspect.json --out ref.inspect.md

# 2. 截面与特征测量（选择避开水平面、顶点平面和圆角相切处的高度）
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/mesh_sections.py ref.stl \
    --axis z --at 3.12 --at 9.5 --at 11.5 --json-out ref.z.json --out ref.z.md

# 3. 生成标准测量包，然后由 agent/人填写 features 尺寸表
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/measurement_package.py ref.stl \
    --out ref.measurement.json --md-out ref.measurement.md \
    --part-name "零件名" --axis z --at 3.12 --at 9.5 --at 11.5

# 4. 下游建模并导出 STEP/STL 后，独立验收
cad run scripts/check_brep.py model.step --stl ref.stl --stl-out candidate.stl --out brep.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/compare_mesh.py \
    --candidate candidate.stl --reference ref.stl --samples 100000 \
    --sections 3.12,9.5,11.5 --out compare.md
```

更多命令见 [`SKILL.md`](SKILL.md)；`--quick` 只用于迭代，最终交付使用完整 100k 采样和
B-rep/顶点检查。对刻意省略的特征使用 `--exclude-box`，并在报告中记录。

## 测量与验收协议

本 skill 用一个带版本号的测量包把“测量”和“建模”连接起来：

1. **参考事实**：STL 路径、SHA-256、假定单位、参考坐标系、包络、体积、连通体和水密性；
2. **几何证据**：主要特征层、截面摘要，必要时用 `export_reference.py` 导出原始截面环；
3. **尺寸特征表**：每个尺寸有稳定 ID、值、单位、状态（`measured / derived / fitted /
   nominal / assumed`）、测量方法和来源。模型参数直接读取这份表，不要另抄数字；
4. **验收阈值**：包络、体积、截面 IoU、表面距离等默认目标，可按任务覆盖；
5. **独立验收报告**：B-rep 有效性、B-rep 精确尺寸、顶点残差、组件和面积采样对比、异常点定位。

Schema 在 [`schemas/measurement-package.schema.json`](schemas/measurement-package.schema.json)；
完整约定见 [`references/measurement-contract.md`](references/measurement-contract.md)。

## 已验证场景

### build123d / text-to-cad

- 随机 A（Intersection Right Female 底板）：B-rep 有效；100k 双向表面平均 0.0011 mm、
  p99 0.0191 mm、max 0.0350 mm；安全截面 IoU 0.99798–0.99986。
- 随机 B（Straight FemaleFemale 单车道底板）：B-rep 有效；100k 平均 0.0017 mm、
  p99 0.0122 mm，锁孔口部有约 0.6 mm 的局部过渡差；截面 IoU 0.99746–0.99995。

### SolidCraft

- 从本 skill 的测量包生成检查过的 79 条命令脚本，在 SolidCraft 0.64.0 中重建同款 B 零件
  **完整件（含底面刻字）**：保留源坐标系、参数 `base_h / rail_h / edge_r`，1 个 B-rep 实体；
  输出 STEP 经 `check_brep.py` 验证有效，体积 **47,915.8430 mm³（+0.0197%）**。
- 100k 双向表面平均 **0.0012 mm**、p99 **0.0104 mm**、max 0.6147 mm（锁孔口部局部圆角）；
  截面 z=3.123/9.5/11.5 的 IoU 0.99993/0.99996/0.99796。详细记录见
  [`references/solidcraft.md`](references/solidcraft.md)。
- 同一测量包下 build123d 与 SolidCraft 的完整件体积差都在 +0.02% 左右，互为交叉验证。

### 基准集与示例

- [`benchmarks/`](benchmarks/)：111.stl 两个随机主体（A/B）的可复现测量包与抽样协议
  （seed 20261217，22 个主体中抽 2/18）。
- [`examples/road-B/`](examples/road-B/)：测量包 → SolidCraft 命令脚本 → 独立验收（完整件）。
- [`examples/road-B-build123d/`](examples/road-B-build123d/)：同一测量包 → build123d 模型 →
  独立验收（完整件）。

### 边界提醒

- 一个连通体不等于一个完整语义零件；随机抽取或验收前先定义总体并用 `extract_components.py`
  记录种子/索引。
- 密集/有机曲面：验证可行，但线/圆弧拟合只是近似，不能自动得到干净的参数化 CAD。
- 验证一个已有的候选文件，不等于本 skill 重建了它；报告必须写明候选来源和建模工具。
- “精确”只到网格三角化能支持的程度；拟合半径、规整值和建模假设要分别标注。

## 常用脚本

| 脚本 | 作用 |
|---|---|
| `mesh_inspect.py` | 包络、体积、连通体、水密性、水平层、薄片/小面、建议截面 |
| `mesh_sections.py` | X/Y/Z 切片，直线/圆弧/整圆拟合与残差 |
| `measurement_package.py` | 生成机器可读测量包、验收默认值和 Markdown 测表 |
| `export_reference.py` | 导出原始截面环 JSON（可选 SVG），供样条/放样等下游参考 |
| `extract_components.py` | 拆连通体、过滤薄片、按体积/序号/随机样本导出 |
| `compare_mesh.py` | 组件体积、截面 IoU、双向表面距离、顶点/表面离群定位 |
| `check_brep.py` | STEP 有效性、实体、体积、小面/短边、可选顶点残差 |

## 许可

MIT — 见 [LICENSE](LICENSE)。
