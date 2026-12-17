# 基准集：111.stl 的两个随机主体

这里保存从 `/Users/monch/Desktop/111.stl`（291,346 三角面、116 个连通体）按固定协议抽取的
两个道路底板的测量包，供 build123d 和 SolidCraft 的重建与回归测试共用。参考 STL 因体积/授权
原因不随仓库分发；请用相同字节的源文件复算 SHA-256 后再使用。

## 抽样协议（可复现）

1. 源文件：`111.stl`，116 个连通体。
2. 候选总体：|体积| > 10,000 mm³ 的主体，共 22 个（其余 94 个为标线/装饰层，不参与抽样）。
3. 排序：按体积降序（`-round(volume,3)`），bbox min、面数打破平局。
4. 随机种子 `20261217`，`random.sample` 抽 2 个，得到下标 **2** 与 **18**（0 起）。
5. 复算命令：

   ```bash
   UV_CACHE_DIR="$PWD/.uv-cache" uv run scripts/extract_components.py 111.stl \
       --out-dir parts --min-volume 10000 --random 2 --seed 20261217
   ```

   抽出的 `component_002.stl` 与 `component_018.stl` 应分别与下面两个包的 `reference.sha256` 一致
   （提取脚本输出为二进制 STL，大小写/字节与原 STL 内主体一致）。

## 两个基准

| 文件 | 零件 | 体积 (mm³) | 尺寸 (mm) | 说明 |
|---|---|---:|---|---|
| [`111/partA-measurement-package.json`](111/partA-measurement-package.json) | Intersection Right Female Road（A） | 181,144.4625 | 178 × 134 × 12 | 含底面刻字；16 条 features |
| [`111/partB-measurement-package.json`](111/partB-measurement-package.json) | Straight FemaleFemale Single Lane Road（B） | 47,906.4221 | 80 × 64 × 12 | 含底面刻字；15 条 features，完整件已在两个建模器中重建并验收 |

两个包都由 `scripts/measurement_package.py` 生成，再按截面对照与已验证重建填入 `features`；
字段状态有 `measured`、`derived`、`fitted`。每个尺寸都记录方法和来源，便于回归比较。

## 已记录的重建结果

| 建模器 | 零件 | 100k 采样（每方向） | 截面 IoU（安全高度） | 体积差 | 已知偏差 |
|---|---|---|---|---|---|
| build123d | A | mean 0.0011、p99 0.0191、max 0.0350 mm；无 >0.05 mm | 0.99798–0.99986（z=3.123/9.5/11.5） | +14.39 mm³（+0.0079%） | 无大偏差 |
| build123d | B（含刻字） | mean 0.0017、p99 0.0122、max 0.6085 mm | 0.99746–0.99995（6 个高度） | +9.49 mm³（+0.0198%） | 锁孔口部局部圆角过渡约 0.6 mm |
| SolidCraft | B（含刻字，完整件） | mean 0.0012、p99 0.0104、max 0.6147 mm | 0.99796–0.99996（z=3.123/9.5/11.5 等 6 个高度） | +9.42 mm³（+0.0197%） | 锁孔口部局部圆角过渡约 0.6 mm |

这些结果来自 2026-12-17 的验证记录。两个建模器在同一个测量包驱动下，B 零件的完整件体积都
比参考高约 0.02%（约 9.4 mm³），差异主要来自锁孔口部的局部圆角实现；截面与整体形状高度一致。
仓库中的示例（`examples/road-B/`、`examples/road-B-build123d/`）给出对应的测量包、源码和复算方式。
