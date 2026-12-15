# Insurgency Pack（DLC）分析与 TODO

> 文件名说明：Windows 不允许文件名包含 `<` `>`，故用 `TODO` 代替 `<todo>`。
> 本文档是 DLC 的唯一入口文档；分析结论与待办都在这里。

---

## 1. 结论

| 问题 | 结论 |
| --- | --- |
| Steam 基础版是否包含 DLC | **不包含**：安装目录没有 T05–T08、`MapConfigurationDLC.xml`、DLC 动画/音效；appmanifest 只有 33221 + 1716751 |
| 3DM 是否翻译 DLC | **不包含**：`DLC.int` 只有预购/独占物品；`MPGame.int` 没有 `T05_Docks` 等键 |
| 官方繁体是否翻译 DLC | **包含**：`FB713C09h.int` 有 `T05_Docks=舊金山, 加州`、`DOCKS 1` 等 |
| 当前发布包是否含 DLC 文本 | **已合并**：以英文原版为基底，3DM 为主译文，官方繁体补 26 个缺失键 + 1 个手工键 |
| 雅黑 6.31 字库是否覆盖 DLC | **覆盖**：合并文本 1,456 字 0 缺字，含 `杉`/`矶`/`黏`；见 `out/CHS_FF` |
| DLC 进入 GPF | **根因已定位**：旧 FusionFix `dc0127d` 缺 `ChallengeMapStart` 过滤，本地分屏 Guest 档案在 DLC 地图 challenge 条目为 null；当前 `out/CHS`/`out/CHS_FF` 均未附 35ba25e 修复版 ASI |

---

## 2. DLC 包内容

`backup/Insurgency Pack(DLC).7z`（689,650,623 B；解压 931,454,401 B / 53 文件）：

| 内容 | 路径 |
| --- | --- |
| 4 张地图 | `src/system/UMDS/T05_Docks.umd`、`T06_Cemetery`、`T07_Jail`、`T08_SecretLabs`（各含 `.ass` + `Sparse.*`） |
| 地图配置 | `src/system/MapConfigurationDLC.xml`（6,150 B） |
| 动画 | `data/AnimationsBundle/Pc/Auto/T05..T08` |
| 音效 | `data/Sounds/PC/HDD/Packages/T05..T08.*` |
| 语言包 | 9 个 `loc-*.umd`；`loc-int.umd` 与基础版**逐字节相同**（`b40001f8…`） |

DLC 地图名/描述是文本键：`T05_Docks`、`T06_Cemetery`、`T07_Jail`、
`T08_SecretLabs`，Last Stand 变体 `DOCKS/CEMETERY/JAIL/SECRET LABS 1–3`。

---

## 3. Steam 基础版

检查 `E:\SteamLibrary\steamapps\common\Tom Clancy's Splinter Cell Conviction`：

- `src/system/UMDS/` 只有 T01/T03/T04 与 C01–C05，没有 T05–T08；
- 没有 `MapConfigurationDLC.xml`；
- `data/AnimationsBundle/Pc/Auto/` 没有 T05–T08；
- `steamapps/appmanifest_33220.acf` 的 `InstalledDepots` 只有 `33221`、`1716751`；
- Steam `appinfo` 中有独立 DLC 条目
  “Tom Clancy's Splinter Cell Conviction - Insurgency Pack”。

→ DLC 是独立内容，需要单独安装；本机当前只装了基础版。

---

## 4. 3DM 与官方繁体

### 3DM

- `DLC.int`：36 个 `ExclusiveContent*` 键，都是预购/独占物品
  （P99、VIKHR、MP7A1、FAMAS G2、M3、感应地雷、服装、第三梯队总部地图等）；
- `MPGame.int`：没有 `T05_Docks` / `DOCKS 1` 等键；
- 3DM 补丁的关卡列表不包含 DLC 地图 T05–T08。

→ 安装 DLC 后，3DM 原文案会让四图名称/描述显示英文。

### 官方繁体

`localization/official_cht/int/FB713C09h.int`（`Localization/MPGame.int`）：

```
T05_Docks=舊金山, 加州
T06_Cemetery=紐奧良, 洛杉磯
T07_Jail=波特蘭, 緬因州
T08_SecretLabs=鹽湖城, 猶他州
DOCKS 1=舊金山, 加州 1
...
```

官方缺少 `SECRET LABS 3` 的有效译文（值为英文），已按同组模式手工补为
“盐湖城, 犹他州 3”。

---

## 5. csv <-> txt 工作链（模仿 SCSC）

脚本：[script/int_csv_pipeline.py](script/int_csv_pipeline.py)

```
localization/txt/ENG/Localization/*.int   英文原版（含 DLC 键，UTF-16LE）
localization/csv/CHS/Localization/*.csv   编辑面：Key,Source,Translation,Context
localization/txt/CHS/Localization/*.int   交付面（UTF-16LE + BOM）
        ↓ deploy
temp/loose_update/update/data/Localization/*.int
        ↓ build_release_chs.py
out/CHS/src/system/update/data/Localization/*.int
```

命令：

```powershell
python script\int_csv_pipeline.py export-csv   # 英文基底 + 3DM + 官方繁体 -> CSV
python script\int_csv_pipeline.py export-int   # CSV -> txt/CHS/*.int
python script\int_csv_pipeline.py deploy       # 写入 temp/loose_update
python script\int_csv_pipeline.py coverage     # 对比 3DM 字体码表
python script\int_csv_pipeline.py all          # 前三条
python script\build_release_chs.py --force     # 重建发布包
```

本次合并统计：

| 项 | 值 |
| --- | --- |
| `.int` 文件 | 73 |
| 英文基底键 | 4,401 |
| 3DM 译文 | 4,022 |
| 官方繁体补齐（OpenCC **字符级** TSCharacters） | 26 |
| 手工补齐 | 1（`SECRET LABS 3`） |
| 空值 | 350 |
| 剩余 TODO | 2 |
| 发布包 | 基线 `out/CHS` 147 文件 / **18,414,607 B**（雅黑 + 混合文本 + SC5Guard） |

---

## 6. TODO

- [x] **字体缺字**：雅黑 6.31 重建 `temp/scc_font_yahei/LocFonts.gfx`
      （3,315,671 B / 3,315 字形×2），合并文本 1,456 字 0 缺字，
      含 `杉`/`矶`/`黏`；当前用于 `out/CHS` 与 `out/CHS_FF`，
      游戏内已验证（2026-12-15，无崩溃/无缺字报告）。
- [ ] **2 个未翻译键**（`_provenance.csv` 的 `TODO:no-translation`）：
      - `[TUTORIALS].glb_tuto_22 = New gadget: portable EMP device...`
      - `[MAPINFO].objectives = blalblabla`（原文为占位符，可保持）
- [ ] **DLC 3D 文字**：T05–T08 的 UMD 内 3D 文字未 patch，仍为英文；
      3DM 也只 patch 19 个基础关卡。
- [ ] **DLC 对白 XML**：T05–T08 的 UMD 没有导出 `tempmap.xml`
      （无 Conversations 对白），当前 per-map XML 只覆盖 20 个基础关卡；
      DLC 字幕需另查是否走其他资源。
- [x] **DLC GPF 根因**：DLC 53/53 文件完整；字库换成雅黑 6.31 全覆盖后仍崩，
      排除字库/文本。崩溃地址落在 `UEChallengeManager` 的 `sub_580503` /
      `sub_580E1D`；旧 FusionFix `dc0127d`（2026-10-04）缺少
      2026-11-09 提交 `a8985416` 的 `ChallengeMapStart` 过滤。本地分屏
      登录的 Guest 档案在 DLC 地图 challenge 条目为 null → GPF。
- [ ] **游戏内验证修复**：当前两包用 dc0127d，DLC 仍需 35ba25e ASI（未打包）
      或把 `[SPLITSCREEN] Enable` 设为 `0`；重装 DLC 后不要再校验。
- [ ] **`MapConfigurationDLC.xml`**：是配置/键名，不要翻译成中文，
      否则可能匹配不到 `MPGame.int` 的文本键。
- [ ] 如要分发 DLC 补丁，建议单独出包，不混入基础版 `out/CHS`。
- [ ] 官方繁体把 `T06_Cemetery` 的 `LA` 译成“洛杉矶”（应为路易斯安那州），
      当前合并文本继承了“纽奥良, 洛杉矶”；建议后续人工改成
      “纽奥良, 路易斯安那”。

### 6.1 DLC 重装清单（缺一可能导致 GPF）

```powershell
& "C:\Program Files\Bandizip\bz.exe" x -y `
    -o:"E:\SteamLibrary\steamapps\common\Tom Clancy's Splinter Cell Conviction" `
    "D:\Code_GL\SCC\backup\Insurgency Pack(DLC).7z"
```

解到游戏根目录后，确认：

- `src/system/MapConfigurationDLC.xml`；
- `src/system/UMDS/T05_Docks.umd`、`T06_Cemetery.umd`、
  `T07_Jail.umd`、`T08_SecretLabs.umd`，以及同名 `.ass`；
- `src/system/UMDS/Sparse.T05_Docks.umd`、`Sparse.T06_Cemetery.umd`、
  `Sparse.T07_Jail.umd`、`Sparse.T08_SecretLabs.umd`；
- `data/AnimationsBundle/Pc/Auto/T05..T08/Animations.bundle`
  + `Animations.bundleDebugInfo`；
- `data/Sounds/PC/HDD/Packages/T05..T08.{cpk,pk}` 与
  `Packages/English/T05..T08.{lcpk,lpk}`，以及压缩包内的
  `*.spk`/`*.hpk`；
- `src/system/loc-*.umd`（`loc-int.umd` 与基础版相同，可保留）。

Steam 校验会移除这些手动文件；重装后不要在校验游戏完整性。

---

## 7. 相关文件

| 类型 | 路径 |
| --- | --- |
| DLC 原始包 | `backup/Insurgency Pack(DLC).7z` |
| DLC 样本解包 | `temp/dlc_insurgency/` |
| 英文基底 | `localization/txt/ENG/` |
| CSV 编辑面 | `localization/csv/CHS/` |
| 合并 .int | `localization/txt/CHS/` |
| 转换脚本 | `script/int_csv_pipeline.py` |
| 基线包 | `out/CHS/`（雅黑 + 混合文本/DLC） |
| 支线包 | `out/CHS_FF/`（雅黑 + 混合文本/DLC + 松散字幕） |
| 雅黑字库 | `temp/scc_font_yahei/LocFonts.gfx` |
