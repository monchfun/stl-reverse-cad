# 测量包与验收协议（measurement / acceptance contract）

本文件定义 `stl-reverse-cad` 怎样向参数化建模工具（build123d、SolidCraft 等）交付**可复核的
尺寸基准**，以及建模完成后怎样判定“是否符合参考 STL”。它不是行业标准，也不是完整设计规范；
它是本项目使用的一套可版本化、可重复的测量与验收约定。

## 0. 目标与不做什么

- 目标：把 STL 中能够测量的几何，整理成机器可读的参考事实和尺寸表，使 AI/人建模时有单一
  事实来源，并让最终 STEP/STL 的偏差可定位、可比较。
- 输入是**一个语义零件的网格**。装配体先用 `extract_components.py` 拆分、定义总体并记录
  选择规则；不要让测量包混入多个不相关实体。
- 本协议不把测量变成特征树，不替建模器决定特征划分/设计意图，也不做网格修复、重拓扑、
  雕刻、DFM 或切片。网格编辑/重拓扑不是核心目标。

## 1. 生成测量包

```bash
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/measurement_package.py part.stl \
    --part-name "零件名" --axis z --at 3.12 --at 9.5 --at 11.5 \
    --out part.measurement.json --md-out part.measurement.md
```

- 不指定 `--at` 时会使用主要水平层的中点；对机械件应显式给出避开水平面/顶点平面/圆角相切处
  的截面高度。
- `--raw-loops` 会把截面的有序轮廓点也写入 JSON；数据量较大，只在需要给草图/样条/下游轮廓
  参考时使用。也可以单独用 `export_reference.py` 导出原始截面。
- JSON 必须通过 `schemas/measurement-package.schema.json` 校验。脚本输出是自动事实，
  **`features` 需要由 agent/人依据截面、孔和圆角测量填写**。

## 2. 测量包的字段

顶层结构（版本 `stl-reverse-cad.measurement.v1`）：

| 字段 | 含义 |
|---|---|
| `schema_version` | 协议版本；字段语义改变时递增 |
| `reference` | STL 路径、SHA-256、大小、假定单位、包围盒/体积/面积/面数/顶点数、水密性、连通体/薄片、组件体积 |
| `scope` | `part_name`、包含的特征、排除特征（可带盒）、说明。排除项必须写原因；验收时使用同一盒过滤 |
| `feature_levels` | 主要水平层（z/面积/面数）、全部层数、建议截面高度 |
| `sections` | 每个截面的轴/坐标、净面积、多边形/孔数量、各 outliner/hole 的面积和 bbox（可选轮廓点） |
| `features` | **尺寸特征表**：建模参数的单一事实来源（见下） |
| `acceptance` | 默认验收阈值；任务给出的容差覆盖它 |
| `plane_axes` / `notes` / `features_guide` | 截面平面坐标、假设、填写提示 |

### 2.1 `features` 条目

```json
{
  "id": "F008",
  "name": "锁孔头部半径",
  "value": 6.75,
  "unit": "mm",
  "status": "fitted",
  "method": "circle_fit",
  "source": "z=3.123 截面左锁孔圆拟合；残差约 0 mm",
  "confidence": "high",
  "tolerance": 0.01,
  "maps_to": ["keyhole_r"],
  "notes": ""
}
```

- `id` 稳定且不复用；报告和模型参数都引用它。
- `value` 是数或数组（例如圆心 `[714.4, 128.0]`）。`unit` 标明单位（长度用 mm，角度用 deg）。
- `status` 必须是以下之一：

| 状态 | 含义 |
|---|---|
| `measured` | 直接从网格测量得到，有明确位置/方法 |
| `derived` | 由其他测量推导（例如高度差、两点距离） |
| `fitted` | 由圆/圆弧/直线拟合得到的设计参数假设；要给出残差或 confidence |
| `nominal` | 规整到标准/设计意图的名义值（不是 STL 的直接读数） |
| `assumed` | 建模者选定的假设，必须说明理由 |

- `method`/`source` 要能追溯到具体截面、拟合或脚本输出；不要只写“由 STL 得到”。
- 拟合半径与建模实用半径不一致时（比如参考约 1.5 mm、为了内核稳定性用 1.49 mm），
  保留实测/拟合值与模型值的区别并在备注说明。
- 不在 `scope.exclude` 中的参考特征，如果没有测量或没有建模，必须在报告中列为缺失/未验证，
  不能悄悄忽略。

### 2.2 排除项与参考系

- 排除特征（如底面刻字）写入 `scope.exclude`，包含 `feature`、`reason`、可选的 `box`
  `[xmin,xmax,ymin,ymax,zmin,zmax]`（参考件坐标系）。验收时使用同一个盒子。
- 尽量保留源 STL 的坐标系；如果模型被居中/旋转/缩放，记录变换，并在验收时用 `--align none`
  前先应用同一个已知变换。不要用 bbox 自动对齐掩盖缺失的外扩或特征。
- STL 无单位。假定 mm 时在 `reference.units`、报告和模型参数中都明确写出。

## 3. 建模阶段的约定

1. 建模器先读 `features`，把需要驱动的尺寸映射到模型参数（`maps_to` 可记录映射）；不要
   再手抄另一份数字。SolidCraft 的示例见 `references/solidcraft.md`。
2. build123d 的模型参数和断言可参考 `cad` skill 的约定；SolidCraft 可用参数 + 命令脚本或
   原生设计历史。两者都应保留设计历史，准备接受参数变化。
3. 期望的模型实体、排除特征和坐标系在开始建模前固定；如中途变更，更新测量包和报告。
4. 对关键尺寸可以在模型内写断言（例如高度、孔径、孔距、包络）；但断言通过不是签核，
   仍要做独立网格比较。

## 4. 验收流程

```bash
# B-rep（在 CAD 内核环境）
cad run scripts/check_brep.py model.step --stl reference.stl --out brep.md
# 独立网格对比；最终用完整采样
UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/compare_mesh.py \
    --candidate candidate.stl --reference reference.stl \
    --samples 100000 --sections 3.12,9.5,11.5 --out compare.md
```

- **B-rep**：有效；实体数量/名称符合预期；体积、包围盒、面/边；小面/短边；存在顶点残差报告时
  说明是否包含排除项。
- **网格**：连通体体积/数量、截面 IoU、双向面积加权表面距离、超出阈值的点坐标；
  候选 STL 的水密性是额外信号，不替代 B-rep 检查。
- **截面**：选择 feature-safe 高度；不要使用恰好落在水平面、顶点平面或圆角相切处的单个截面
  代表整体。`compare_mesh.py` 的 “near vertex plane” 提示应触发换高度复测。
- **签核**：用默认阈值（可被 `acceptance` 覆盖），并且逐项解释超差。`quick` 仅用于迭代。

### 默认验收目标

| 项 | 默认目标 |
|---|---|
| B-rep | 有效；实体数量符合预期 |
| 包络 | 绝对误差 ≤ 0.1 mm（任务可要求更严） |
| 体积 | 相对误差 ≤ 0.5% |
| 截面 IoU | ≥ 0.995（小特征/粗网格按实际调整） |
| 采样 | 每方向 100,000 点 |
| 表面平均距离 | ≤ 0.01 mm |
| 表面 p99 | ≤ 0.05 mm |
| 面外点 | > 0.05 mm 的 max 必须定位并解释 |
| 排除项 | 明确列出；使用同一个盒过滤采样 |

这些都是**相对参考 STL 的几何验收目标**，不是对原始设计名义值、制造公差、装配配合或
材料性能的认证。用户给出更严或不同口径的容差时，以用户为准。

## 5. 报告必须包含

- 测量包的版本、参考文件 SHA-256、单位、坐标系/变换；
- 特征表（或引用测量包）及每个值的测量/拟合/假设状态；
- 建模工具、源码/命令脚本、参数映射、是否使用了源网格做任何参考；
- B-rep 和独立网格检查的结果、关键截面高度、所有排除项和超差点坐标；
- 尚未解决的差异、局限，以及总实际耗时与计算耗时（分开记录）。

## 6. 版本化与未来标准化的前提

当前版本是 `stl-reverse-cad.measurement.v1`。要把它升级为跨工具可依赖的“标准”，还需要：
多零件基准集、跨工具（build123d/SolidCraft）复现实验、稳定的字段/验收版本策略，以及独立的
第三方复测。现在最准确的叫法是**测量与验收协议**，不是行业标准。

参考实现：`scripts/measurement_package.py`；Schema：`schemas/measurement-package.schema.json`。
