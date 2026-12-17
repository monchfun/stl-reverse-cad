# 示例：Straight FemaleFemale 单车道道路 B 零件（SolidCraft，完整件）

这是“测量包 → SolidCraft 参数化 B-rep（含底面刻字）→ 独立验收”的最小直接接入示例，实测于
2026-12-17（SolidCraft 0.64.0）。参考 STL 是 `80 × 64 × 12 mm` 的道路 B 底板，参考体积
47,906.4221 mm³。

![SolidCraft 重建效果](B_solidcraft_iso.jpg)

## 文件

- [`measurement-package.json`](measurement-package.json)：用 `measurement_package.py` 生成并
  填写的测量包；15 条 `features`。F004/F005/F006/F007/F008/F009/F010/F011/F012/F013 直接驱动
  模型；F014/F015 是刻字深度/面积，已通过 [`engraving-loops.json`](engraving-loops.json) 建模；
- [`engraving-loops.json`](engraving-loops.json)：从参考 STL z=1 刻字地板层追踪的 19 条闭环；
- [`build_solidcraft.py`](build_solidcraft.py)：读取测量包，生成 SolidCraft 命令脚本；
- [`B_solidcraft.json`](B_solidcraft.json)：生成好的 79 条命令（1 个 body，参数 `base_h`、
  `rail_h`、`edge_r`）；
- 参考 STL 未随示例分发（源文件授权未知）；请使用与测量包 `reference.sha256` 相同的文件验收。

## 运行

```bash
# 重新生成命令脚本
python3 build_solidcraft.py

# 在 SolidCraft 中构建/测量，导出 B-rep 与网格
solidcraft-cli eval B_solidcraft.json
solidcraft-cli run B_solidcraft.json --out B_solidcraft.step --out B_solidcraft.stl --save B_solidcraft.sc

# 用本 skill 独立验收（参考 STL 路径按你的本地环境填写）
cad run ../../scripts/check_brep.py B_solidcraft.step --stl reference_part_B.stl --out brep.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run ../../scripts/compare_mesh.py \
    --candidate B_solidcraft.stl --reference reference_part_B.stl \
    --sections 0.61,1.51,3.123,8.523,9.5,11.5 --samples 100000 --out compare.md
```

## 已测结果（完整件，无排除项）

- **B-rep**：`check_brep.py` 报告有效、1 个实体、983 个面、2,838 条边；体积
  **47,915.8430 mm³**（参考 47,906.4221，**+0.0197%**）。
- **100k 双向表面比较**：平均 **0.0012 mm**、p95 0.0073、p99 **0.0104 mm**、max **0.6147 mm**；
  >0.5 mm 的点 8/200,000，集中在锁孔口部局部圆角过渡（与 build123d 版本同类）。
- **截面 IoU**：z=0.61 → 0.99926；z=1.51 → 0.99992；z=3.123 → 0.99993；z=8.523 → 0.99942；
  z=9.5 → 0.99996；z=11.5 → 0.99796。
- **面积**：13,621.13 mm²（参考 13,622.15，-0.0075%），说明刻字细节已恢复。
- 结论：测量包的 features 表可直接驱动 SolidCraft 的设计历史并得到完整件；特征选择、圆角
  顺序和刻字方式仍由 agent/人决定。本示例不是“自动从 STL 生成特征树”。

实现备注：刻字切割放在圆角之后（与本地验证的命令顺序一致）。若把刻字放在圆角之前，
SolidCraft 的评估会明显变慢。

## 测量表要点

| feature | 值 | 状态 |
|---|---:|---|
| F004 底板高度 | 9.0 mm | measured |
| F005 导轨高度 | 3.0 mm | derived |
| F006 导轨宽度 | 12.0 mm | measured |
| F007 外轮廓圆角 | 1.5 mm | fitted |
| F008 锁孔头部半径 | 6.75 mm | fitted |
| F009/F010 锁孔中心 | (714.4, 128.0) / (770.4, 128.0) | fitted |
| F011 槽宽 | 7.5 mm | measured |
| F012 口部圆角 | 1.5 mm | fitted |
| F013 底面/导轨顶/锁孔顶圆角 | 1.49 mm | fitted（名义可能 1.5） |
| F014/F015 刻字深度/面积 | 1.0 mm / 154.181 mm² | measured，已建模 |

更多背景见 [`references/solidcraft.md`](../../references/solidcraft.md) 与
[`references/measurement-contract.md`](../../references/measurement-contract.md)。
