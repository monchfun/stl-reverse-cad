# 示例：Straight FemaleFemale 单车道道路 B 零件（SolidCraft）

这是“测量包 → SolidCraft 参数化 B-rep → 独立验收”的最小直接接入示例，实测于
2026-12-17（SolidCraft 0.64.0）。参考 STL 是 `80 × 64 × 12 mm` 的道路 B 底板，
参考体积 47,906.4221 mm³。

![SolidCraft 重建效果](B_solidcraft_iso.jpg)

## 文件

- [`measurement-package.json`](measurement-package.json)：用 `measurement_package.py` 生成并
  填写的测量包；包含 15 条 `features`，F004/F005/F006/F007/F008/F009/F010/F011/F012/F013
  直接驱动模型，F014/F015 是底部刻字测量并被 `scope.exclude` 排除；
- [`build_solidcraft.py`](build_solidcraft.py)：读取 `measurement-package.json`，生成
  SolidCraft 命令脚本；保留源 STL 坐标系；
- [`B_solidcraft.json`](B_solidcraft.json)：生成好的 57 条命令（1 个 body，参数 `base_h`、
  `rail_h`、`edge_r`）；
- 参考 STL 未随示例分发（源文件授权未知）；请用与测量包 `reference.sha256` 相同的文件做
  验收。示例运行只需要测量包和生成器，参考 STL 只用于对比。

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
    --exclude-box 711.4,773.5,104.84,113.63,-1,2 \
    --sections 3.123,9.5,11.5 --samples 100000 --out compare.md
```

## 已测结果

- B-rep：`check_brep.py` 报告有效、1 个实体、81 个面、189 条边；体积 48,070.0240 mm³。
  STL 参考体积 47,906.4221 mm³，差 +0.34%，主要因为示例故意不建 1 mm 深的底面刻字
  （刻字层面积 154.181 mm²）。
- 100k 双向表面比较（排除刻字盒）：平均 **0.0013 mm**、p99 **0.0106 mm**、最大 **0.6147 mm**；
  z=3.123/9.5/11.5 截面 IoU 为 **0.99993 / 0.99996 / 0.99796**。最大差值在锁孔口部，
  与同一零件 build123d 重建的局部圆角差同类；主体尺寸、孔位、槽宽和导轨均准确。
- 结论：测量包及其 features 表可直接驱动 SolidCraft 的设计历史；特征选择、圆角分解和
  刻字取舍仍由 agent/人决定。本示例不是“自动从 STL 生成特征树”。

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
| F014/F015 刻字深度/面积 | 1.0 mm / 154.181 mm² | measured，scope.exclude |

更多背景见 [`references/solidcraft.md`](../../references/solidcraft.md) 和
[`references/measurement-contract.md`](../../references/measurement-contract.md)。
