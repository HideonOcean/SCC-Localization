# 3DM 简中字体参数分析与思源黑体匹配

> 日期：2026-12-13
> 对象：`package/3dm/gfx/Flash/Ingame/LocFonts.gfx`（1,187,425 B）
> 原版对照：`package/original/LocFonts.gfx`（83,671 B）

---

## 1. 3DM 字体容器与标签

| 项 | 值 |
| --- | --- |
| GFX 版本 | 9 |
| 标签序列 | `[1000, 69, 9, 48, 56, 48, 56, 1, 0]` |
| 字体标签 | 两个 `DefineFont2`（tag 48），各 593,658 B |
| 导出 | `$zekton`（FontID 1）、`$zekton_bold`（FontID 2） |
| 原版标签 | 两个 `DefineFont3`（tag 75），1,546 字形 |

3DM 把原版 **DefineFont3 换成了 DefineFont2**，但保留原字体名和导出名，
所以游戏侧仍然按 `$zekton` / `$zekton_bold` 取字。

---

## 2. DefineFont2 全部头字段

两个字体头结构相同（值取 FontID 1）：

| 字段 | 值 | 说明 |
| --- | --- | --- |
| FontID | 1 | 1=Rg，2=Bd |
| FontFlags | `0x8C` | `0x80 HasLayout` + `0x08 WideOffsets` + `0x04 WideCodes` |
| LangCode | 4 | SWF 语言码：4 = 简体中文 |
| FontName | `Zekton Rg` | ASCII + NUL；沿用原 Slot 名 |
| NumGlyphs | 3,293 | 码位唯一数也是 3,293 |
| OffsetTable | 3,294 × u32 = 13,176 B | 32 位偏移；首字形偏移 13,176 |
| GlyphData | 560,699 B | 字形 SHAPE 数据 |
| CodeTable | 3,293 × u16 = 6,586 B | 首码 `0x0009`，末码 `0xFF1F` |
| Layout | 3 × i16 + 3,293 × i16 + 尾部 | ascent/descent/leading + advance |
| Tail | 6,588 B | 3,293 × u16（均为 `0x0008`）+ u16 `0` |

### 码位构成

| 类别 | 数量 | 说明 |
| --- | --- | --- |
| ASCII（0x20–0x7E） | 91 | 含可打印字符 |
| 数字（0x30–0x39） | 10 | 与 ASCII 统计重叠 |
| CJK（0x4E00–0x9FFF） | **3,169** | 主体 |
| 全角（0xFF00–0xFFEF） | 7 | 全角标点 |
| 其他 | 26 | 0x09/0x7F、Latin-1、希腊字母、破折号/引号/省略号、CJK 标点 |

---

## 3. Layout 与 advance

### 3.1 Layout（em = 1,024）

| 字段 | 值 | 换算 nominal 256 |
| --- | --- | --- |
| Ascent | 1,079 | **270** |
| Descent | 267 | **67** |
| Leading | 326 | **82** |
| 行高 | 1,672 | **419** |

### 3.2 Advance 统计（字体单位）

| 类别 | min | median | max |
| --- | --- | --- | --- |
| ASCII | 246 | **598** | 1,052 |
| 数字 | 598 | **598** | 598 |
| CJK | 1,020 | **1,020** | 1,020 |
| 全角 | 1,020 | **1,020** | 1,020 |

抽样：空格 302、A 718、H 789、a 564、g 652、0 598。
换算到 nominal 256 时统一乘 **0.25**：空格 76、A 180、H 197、
a 141、g 163、0 150、CJK 255。

---

## 4. 字形墨迹 bbox（SHAPE 解析）

| 类别 | 宽中位 | 高中位 | 备注 |
| --- | --- | --- | --- |
| ASCII | 475 | **771** | cap height ≈ 0.753 em |
| 数字 | 494.5 | **792** | 比 cap 略高 |
| CJK | 988 | **976** | 接近满格 |
| 全角 | 263 | 783 | 仅 7 个标点 |

代表字形（SWF 坐标，y 向下为负）：

| 字符 | advance | bbox（x0,y0,x1,y1） | 宽 × 高 |
| --- | --- | --- | --- |
| A | 718 | 11, -771, 705, 0 | 694 × 771 |
| H | 789 | 99, -771, 689, 0 | 590 × 771 |
| a | 564 | 46, -563, 489, 13 | 443 × 576 |
| g | 652 | 50, -563, 565, 260 | 515 × 823 |
| 0 | 598 | 45, -784, 554, 13 | 509 × 797 |
| 中 | 1020 | 83, -850, 940, 138 | 857 × 988 |
| 国 | 1020 | 74, -796, 946, 134 | 872 × 930 |
| ， | 1020 | 408, -123, 562, 142 | 154 × 265 |

字形数据：最小 2 B（空白），中位 170 B，最大 419 B。

---

## 5. 与原版 Zekton（DefineFont3）对比

| 项 | 原版 | 3DM |
| --- | --- | --- |
| 标签 | DefineFont3 | DefineFont2 |
| 语言码 | 1（Latin） | 4（简体中文） |
| 字形 | 1,546 | 3,293 |
| em | 20,480 | 1,024 |
| ascent/descent/leading | 21,100 / 3,480 / 4,100 | 1,079 / 267 / 326 |
| H 高度 | 16,060（0.784 em） | 771（0.753 em） |
| H advance | 14,060（0.686 em） | 789（0.770 em） |
| 空格 advance | 5,320（0.260 em） | 302（0.295 em） |

3DM 的拉丁**不是原 Zekton**：字面略矮、advance 更宽，第 9 节鉴定为
**微软雅黑（Microsoft YaHei）** 的拉丁。因此用思源黑体时，按
“目标墨迹高度”匹配比按原 Zekton 比例更合理。

---

## 6. 思源黑体如何调整

### 6.1 目标值（3DM 换算到 nominal 256）

- CJK 墨迹高度：976 × 0.25 = **244**
- H/A 墨迹高度：771 × 0.25 = **193**
- 0 高度：797 × 0.25 = **199**
- CJK advance：1,020 × 0.25 = **255**
- Layout：**270 / 67 / 82**

### 6.2 思源黑体实测（upm = 1000）

| 字重 | H 高 | a 高 | g 高 | 0 高 | CJK 高中位 | CJK 宽中位 | 全角逗号高 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 400 | 733 | 570 | 807 | 760 | 919.5 | 922.8 | 342 |
| 700 | 741 | 587 | 817 | 768 | 939.2 | 943.9 | 380 |

### 6.3 推荐缩放

| 项 | 400 | 700 | 说明 |
| --- | --- | --- | --- |
| CJK 几何缩放 | **0.2654** | **0.2598** | 244 / 919.5、244 / 939.2 |
| 拉丁缩放（按 H） | **0.2633** | **0.2605** | 193 / 733、193 / 741 |
| 0 缩放 | 0.262 | 0.259 | 199 / 760、199 / 768 |
| CJK advance | 255 | 255 | 保持 3DM 值，不随几何缩放 |
| 逐码 advance | 3DM × 0.25 | 3DM × 0.25 | 保留原字距 |

要点：

- **几何缩放与 advance 解耦**：CJK 字形放大到 0.265，但 advance 仍是 255；
  不能直接用 advance 当缩放比例（0.255 会让字面偏小约 4%）。
- 拉丁用统一 cap-height 缩放（约 0.263），x-height 会比 3DM 略高约 4%
  （思源 x-height/cap = 0.778，3DM = 0.747）。
- 全角标点差异最大：3DM 全角逗号高 265（66 nominal），
  思源 342 × 0.263 = 90 nominal，约高 36%；需要游戏内看是否可接受，
  或单独换用更矮的标点字形。
- 垂直位置：3DM CJK bbox 约 -850..+138，思源 -79..840（y 向上）；
  3DM 整体略低约 59/1,024 em ≈ 15 nominal；若游戏内偏高，需要再加
  Y 偏移。

---

## 7. 重建结果

`script/build_scc_locfonts.py` 已改为：

- 使用本地 `script/build_font_gfx.py`（不再依赖 SCBL 目录）；
- 字体用 `tool/fonts/SourceHanSansSC-VF.ttf`；
- 用 IronKit 解析 3DM 字形 bbox，自动算 CJK/拉丁目标高度；
- 传入独立的 `cjk_scale`、`template_heights`、`template_advances`。

最新产物：

```
temp/scc_font_test/LocFonts.gfx
  6,554,489 B
  GFX 9
  两个 tag 1005：Zekton Rg / Zekton Bd
  各 3,313 字形
  ascent/descent/leading = 270/67/82
  cjk_scale = 0.2654（400）/ 0.2598（700）
  advance：空格 76、A 180、H 197、CJK 255
```

接入发布包：

```powershell
python script\build_release_chs.py --force `
    --font temp\scc_font_test\LocFonts.gfx
```

默认仍用 3DM 字体；字体尚未游戏内验证。

---

## 8. 仅 3DM 字体 + 3DM 文本的发布包（历史）

该对照包 `out/CHS_3DM` 已在 2026-12-14 清理；保留结论：146 文件 /
**16,133,967 B**，使用 3DM 字体和 3DM 回填文本，DLC 键保持英文。
3DM 回填 4,022 行，英文回退 379 行。

---

## 9. 字体来源鉴定：微软雅黑

### 9.1 有没有记录？

**没有。** 3DM 补丁包内没有独立字体文件，`汉化说明.txt` 和两个 `.bat`
也都没有提到字体；GFX 里的 FontName 仍是 `Zekton Rg` / `Zekton Bd`
（沿用游戏原槽名），不能代表实际字形来源。

- 安装器清单（`innoextract -l`）：`loc-int.ba`、`loc-int.um`、
  `UMDS/patch.exe`、`UMDS/tmp`、`3DMHOSTFIX.exe`、两个 bat，
  **无 ttf/otf**；
- 字体实际嵌在 `loc-int.um` 的 `Flash/Ingame/LocFonts.gfx` 里，
  以 DefineFont2 SHAPE 轮廓保存。

### 9.2 鉴定方法与结果

用 [script/identify_font_source.py](script/identify_font_source.py) 将 3DM
DefineFont2 与本机 `C:\Windows\Fonts\msyh.ttc`（Microsoft YaHei 6.31）
逐码位对比：

| 项 | 结果 |
| --- | --- |
| 推断缩放比 | **0.498046875 = 1,020 / 2,048** |
| advance 匹配 | 3,286 / 3,292 |
| 轮廓 bbox 匹配（±2 单位） | 3,271 / 3,285 |
| **CJK bbox 匹配** | **3,169 / 3,169（100%）** |
| 样本逐点（中 / 国 / A） | 24/24、38/38、16/16 点 ≤3 单位，中位距离 1 |
| 对照 Microsoft JhengHei | CJK 0 / 3,169（排除） |

结论：3DM 的 CJK 字形是 **Microsoft YaHei（微软雅黑）Regular** 的子集，
按 `1020/2048` 缩放到 em 1024；两个字体标签（`Zekton Rg` / `Zekton Bd`）
的码表、advance、轮廓**完全相同**，即“粗体槽”实际也是 Regular，
没有真正的粗体字形。

### 9.3 与当前雅黑 6.31 的差异

- advance 例外 6 个：`C`、`J`、`T`、`j`、`U+2018`、`U+2019`；
- bbox 例外 14 个：数字 `1/2/4/7/8`、`I`、`Q`、`_`，
  以及全角 `！（） ，：？`；
- 全角标点是 3DM 在 1,020 advance 内**手动居中**（水平移动 ±255），
  不是雅黑原位置；
- 数字 / `I` / `Q` 的差异与 2010 年雅黑（Windows Vista/7 的 5.x）
  到 6.x 的拉丁改版一致；本机只有 6.31，无法用旧版逐点复核。

复现：

```powershell
python script\identify_font_source.py `
    --gfx package\3dm\gfx\Flash\Ingame\LocFonts.gfx `
    --font C:\Windows\Fonts\msyh.ttc --face 0 --samples 中国A
```

### 9.4 对字库重建的意义

- 3DM 字体是“雅黑子集”，不是定制字体；雅黑 CJK 墨迹比思源黑体更满、
  更高，所以第 6 节按墨迹高度而不是按 em 比例缩放；
- 微软雅黑是专有字体，不能再随发布包分发；现有发布包直接使用 3DM
  已嵌入的 `LocFonts.gfx`。自建字体继续用 OFL 授权的思源黑体。

---

## 10. 微软雅黑 6.31 重建（原版 + DLC 文本）

### 10.1 字体源

- `C:\Windows\Fonts\msyh.ttc` face 0 = **Microsoft YaHei 6.31**；
- 用 fontTools 导出为 `temp/fonts/msyh631-regular.ttf`（19,583,608 B），
  构建脚本只读该临时文件，不把雅黑复制进项目；
- 两个字体槽默认都用 Regular，与 3DM 两槽相同；需要真粗体时可加
  `--bold-font temp/fonts/msyh631-bold.ttf`（由 `msyhbd.ttc` 导出）。

### 10.2 构建

```powershell
python script\build_scc_locfonts.py `
    --font temp\fonts\msyh631-regular.ttf `
    --out temp\scc_font_yahei\LocFonts.gfx
```

- 模板度量仍取 3DM DefineFont2：`270 / 67 / 82`，CJK advance `255`；
- CJK 目标墨迹高度 244 nominal；雅黑 CJK 中位高度 1,960（upm 2048）
  → `cjk_scale = 0.1245`；
- 逐码 advance 优先用 3DM 值；新码位按雅黑 advance × `255/2048`；
- 复刻 3DM 对 6 个全角标点和 `_` 的位移（全角标点在 1,020 advance 内居中，
  下划线下移），共 7 个字形带 `dx/dy`；
- 控制码 U+0009 / U+007F 保留空字形与 3DM advance。

产物：

```
temp/scc_font_yahei/LocFonts.gfx
  3,315,671 B
  GFX 9
  两个 tag 1005：Zekton Rg / Zekton Bd
  各 3,315 字形
  码表 0x0009 – 0xFF1F，0 缺项
  度量 270 / 67 / 82，cjk_advance 255
  SHA256 2b3031223ea8f9280bcc3372d5ef75c63b5a4b6f7e8e70e983ea522f4475ebd0
```

### 10.3 覆盖率

| 文本 | 唯一可见字符 | 缺字 |
| --- | ---: | ---: |
| `localization/txt/CHS`（原版 + DLC 合并） | 1,456 | **0** |
| `temp/loose_update_3dm`（仅 3DM 文本） | 1,441 | **0** |

复现：

```powershell
python script\check_font_coverage.py `
    --gfx temp\scc_font_yahei\LocFonts.gfx `
    --text-dir localization\txt\CHS\Localization
```

对照 3DM 字体（同一文本）会报告 **18 个缺字**，包括 `杉`/`矶`（DLC 地名）
和 `黏`（DLC/Menus/PEC 的感应地雷说明）。

DLC 新字 `杉`（U+6749）、`矶`（U+77F6）和 3DM 缺失的 `黏`（U+9ECF）
均已覆盖；3DM 字体原先缺的 16 字全部补齐。

### 10.4 测试发布包

| 包 | 文件数 | 大小 | 文本 | 字体 |
| --- | ---: | ---: | --- | --- |
| `out/CHS_FF` | 167 | **17,683,153 B** | 合并（3DM + 官方 DLC）+ 松散字幕 | 雅黑 6.31，3,315,671 B |
| `out/CHS` | 147 | **18,414,607 B** | 混合（3DM + 官方 DLC） | 雅黑 6.31，3,315,671 B |

两个包都带各自的 `*_SHA256.txt`。**尚未游戏内验证**；雅黑为微软专有字体，
仅建议个人测试，不要公开分发。

注意：雅黑全码表字体上线后，DLC 进入 GPF **仍然复现**，说明该 GPF 与字库无关；
根因是旧 FusionFix 缺少 DLC 挑战统计过滤，见 `工作记录.md` BUG-042；
当前 `out/CHS_FF` 用 dc0127d，未含该修复。

### 10.5 与 3DM 字体的差别

- CJK 轮廓与 3DM 一致（3DM 本身是雅黑 5.x 子集，6.31 的 CJK 与之一致）：
  3,169 个 CJK 码位的墨迹 bbox 与 3DM 对比，中位差 2、最大差 3（em=1024）；
- 数字 `1/2/4/7/8`、`I`、`Q` 使用 6.31 的新版拉丁，与 3DM 的 2010 版略有差异；
- 全角标点已按 3DM 位置居中；下划线已按 3DM 下移；
- 两槽均为 Regular；若用 `--bold-font` 才会得到真粗体槽。
