# 示例：Straight FemaleFemale 单车道道路 B 零件（build123d / text-to-cad，完整件）

与 [`../road-B/`](../road-B/) 同一个零件、同一份测量包、同一套验收；这里用 build123d
（通过 text-to-cad 的 `cad run`）建模。实测于 2026-12-17。


本仓库不保存二进制 STEP/STL。重建命令见下，结果记录在 [`compare_100k.md`](compare_100k.md)
与 [`brep.md`](brep.md)。

## 文件

- [`measurement-package.json`](measurement-package.json)：与 SolidCraft 示例相同的测量包（15 条 features）；
- [`model.py`](model.py)：build123d 模型，所有尺寸从 `features` 读取（`F004/F005/F006/F007/F008/
  F009/F010/F011/F012/F013`），刻字来自 `engraving-loops.json`；
- [`engraving-loops.json`](engraving-loops.json)：从参考 STL z=1 刻字地板层追踪的 19 条闭环；
- [`extract_engraving.py`](extract_engraving.py)：从参考 STL 重新追踪刻字轮廓的脚本
  （`python3 extract_engraving.py reference_part_B.stl`）；
- [`brep.md`](brep.md)、[`compare_100k.md`](compare_100k.md)：最终导出的 B-rep 与 100k 网格验证报告。

## 运行

```bash
# 在 text-to-cad 中构建（需要 cad 环境）
cad run model.py
# 导出（把 <docid> 换成 cad run 输出的 id）
cad export <docid> part_B.step
cad export <docid> part_B_candidate.stl --tolerance 0.005

# 独立验收（参考 STL 路径按本地环境填写）
cad run ../../scripts/check_brep.py part_B.step --stl reference_part_B.stl --out brep.md
UV_CACHE_DIR="$PWD/.uv-cache" uv run ../../scripts/compare_mesh.py \
    --candidate part_B_candidate.stl --reference reference_part_B.stl \
    --sections 0.61,1.51,3.123,8.523,9.5,11.5 --samples 100000 --out compare_100k.md
```

## 已测结果（完整件，无排除项）

- **B-rep**：有效，1 个实体、986 个面、2,855 条边；体积 **47,918.2269 mm³**
  （参考 47,906.4221，**+0.0198%**）；相对参考 STL 的唯一顶点残差 max 0.61718 mm（锁孔口部）。
- **100k 双向表面比较**：平均 **0.0017 mm**、p95 0.0089、p99 **0.0122 mm**、max **0.6085 mm**；
  >0.5 mm 的点 15/200,000，位于锁孔口部局部圆角过渡。
- **截面 IoU**：z=0.61 → 0.99898；z=1.51 → 0.99990；z=3.123 → 0.99990；z=8.523 → 0.99924；
  z=9.5 → 0.99995；z=11.5 → 0.99746。
- 已知偏差：锁孔口部圆角与参考的过渡形态不完全一致（约 0.6 mm 局部），主体尺寸、孔位、
  槽宽、导轨、刻字均吻合。

## 与 SolidCraft 版本的对照

同一个测量包、同一个零件、同一个验收口径：

| 工具 | 体积 (mm³) | 体积差 | 100k 平均 / p99 / max (mm) | 截面 IoU |
|---|---:|---:|---|---|
| build123d | 47,918.2269 | +0.0198% | 0.0017 / 0.0122 / 0.6085 | 0.99746–0.99995 |
| SolidCraft | 47,915.8430 | +0.0197% | 0.0012 / 0.0104 / 0.6147 | 0.99796–0.99996 |

两者在测量包驱动下得到互为量级一致的结果；差异来自各自的圆角/布尔实现与导出精度。
