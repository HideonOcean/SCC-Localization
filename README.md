# Splinter Cell: Conviction — Localization Analysis & Tools / 《细胞分裂5：断罪》汉化分析与工具

[中文](#中文) | [English](#english)

---

## 中文

### 项目背景

本仓库是《细胞分裂5：断罪》（Splinter Cell: Conviction，UE3/LEAD，Steam v1.04）
的汉化分析与工具集，包含：

- **本地化分析**：`loc-int.umd` 的 73 个 `.int`、关卡 UMD、Scaleform
  `LocFonts.gfx`、3DM/官方繁体文本与字体；
- **字体**：3DM 字体实际是 **Microsoft YaHei Regular 子集**（1020/2048）；
  使用 tag 1005 compacted font 重建雅黑 6.31 字库；
- **字幕**：关卡对白在关卡 UMD 的 `tempmap.xml`，不在 `.int`；
  FusionFix 修改版按当前 `.unr` 读取
  `update/data/Localization/Maps/<map>.xml`；
- **工具**：文本 CSV ↔ `.int`、字幕 CSV/XML、字库重建、发布包构建、
  `SC5Guard.asi`（日志/崩溃转储）。

本项目**不修改原版 UMD/关卡包**，全部通过 FusionFix 的 `update` 松散文件加载。

### 仓库结构

```text
fusionfix/
  upstream-dc0127d/      FusionFix 官方 release scc（dc0127d）源码快照
  modified-dc0127d/      我们修改后的源码（Localization/Maps 松散字幕）
  patches/               修改补丁
guard/
  SC5Guard.cpp           单文件 Guard ASI 源码
  build_sc5guard.bat     Win32 MSVC 构建脚本
scripts/                 自建工作链路脚本（文本/字幕/字库/打包/冒烟）
docs/                    分析、DLC、工作流、发布包说明
```

### 关键结论

- `loc-int.umd` 是“载荷 + 尾部目录 + XOR 0xB7”，不是普通文件列表；
- `.int` 编码逐个不同（UTF-16LE/BE/UTF-8/GB18030）；
- 3DM 字体是微软雅黑 Regular 子集，两个字体槽内容相同（无真粗体）；
- 3DM 文本 4,022 行；官方繁体补充 DLC 键后合并为 4,401 行；
- 关卡对白不在 `.int`，在关卡 UMD 的 `tempmap.xml`，共 20 关 / 5,809 行；
- 3DM patched `.unr` 不含字幕文本，字幕必须走 XML；
- FusionFix `ResolveOverride` 是通用 UAL 路径覆盖，可在其中按当前关卡重定向。

### SC5Guard

单文件 `SC5Guard.asi`，放在 `src/system/scripts/`，不需要 ini/cfg：

- 日志：`src/system/dump/SC5Guard.log`
- 崩溃：`src/system/dump/SC5Guard_crash_<时间>_<pid>.dmp/.txt`

记录 FusionFix/UAL/Xidi 版本与 SHA256、模块列表、
`update/data/Localization/Maps` 状态与 `*.xml` 数量、DLL 加载事件；
未处理异常写 MiniDump。

### 构建

```powershell
# SC5Guard
cmd /c guard\build_sc5guard.bat

# FusionFix：上游 dc0127d + patch，见 fusionfix/README.md
```

发布包构建需要本地游戏资产与 3DM/官方繁体文本，仓库不包含这些内容。

### 参考与帮助

- [ThirteenAG/WidescreenFixesPack](https://github.com/ThirteenAG/WidescreenFixesPack)
  — FusionFix 上游
- [ThirteenAG/Ultimate-ASI-Loader](https://github.com/ThirteenAG/Ultimate-ASI-Loader)
  — ASI/松散文件加载
- [Gildor UEViewer](https://github.com/gildor2/UEViewer) / `unumd` — UMD 解包
- [OpenCC](https://github.com/BYVoid/OpenCC) — `TSCharacters` 繁转简字符表
- [samuelgr/Xidi](https://github.com/samuelgr/Xidi) — 手柄支持/代理
- 兄弟项目：`SC1Subtitle`、`SC2Subtitle`、`SCBL_CHT2CHS`、`I-Am-Alive-Localization-Kit`

### 声明

- 仓库只包含源码、脚本与分析文档，**不包含游戏原始资产、翻译文本包、
  3DM/官方补丁、DLC 或发布包二进制**。
- 雅黑为微软专有字体，仅用于个人测试，不要公开分发。
- 本项目与 Ubisoft / 3DM / 官方繁体补丁作者无隶属关系。

---

## English

### Background

This repository contains localization analysis and tooling for
**Tom Clancy's Splinter Cell: Conviction** (UE3/LEAD, Steam v1.04):

- **Analysis**: the 73 `.int` files in `loc-int.umd`, level UMDs, Scaleform
  `LocFonts.gfx`, 3DM and official Traditional Chinese text/fonts.
- **Fonts**: the 3DM font is a **Microsoft YaHei Regular subset**
  (1020/2048). The toolkit rebuilds a YaHei 6.31 font using Scaleform
  tag 1005 compacted fonts.
- **Subtitles**: level dialogue lives in each level UMD's `tempmap.xml`,
  not in the `.int` files. A modified FusionFix resolves
  `update/data/Localization/Maps/<map>.xml` based on the current `.unr`.
- **Tools**: CSV ↔ `.int`, subtitle CSV/XML, font rebuild, release packaging,
  and `SC5Guard.asi` (logging/minidumps).

Original UMDs and level packages are **never modified**; everything is loaded
as loose files through FusionFix's `update` directory.

### Layout

```text
fusionfix/
  upstream-dc0127d/      upstream FusionFix `scc` release (dc0127d) source snapshot
  modified-dc0127d/      our modified source (Localization/Maps loose subtitles)
  patches/               diff patches
guard/
  SC5Guard.cpp           single-file Guard ASI source
  build_sc5guard.bat     Win32 MSVC build script
scripts/                 our text/subtitle/font/package/smoke scripts
docs/                    analysis, DLC, workflow and packaging notes
```

### Key findings

- `loc-int.umd` is a payload + tail directory + XOR 0xB7, not a normal file list.
- `.int` encodings differ per file (UTF-16LE/BE, UTF-8, GB18030).
- The 3DM font is a YaHei Regular subset; both font slots are identical
  (there is no real bold face).
- 3DM supplies 4,022 text rows; official Traditional Chinese fills the DLC
  keys, producing 4,401 rows.
- Level dialogue is stored in `tempmap.xml`, 20 levels / 5,809 lines.
- 3DM-patched `.unr` files contain no subtitle text; subtitles must come
  from XML.
- FusionFix's `ResolveOverride` is a generic UAL path override, so it can
  redirect `TempMap*.xml` by the current level name.

### SC5Guard

Single-file `SC5Guard.asi`, deployed next to `SplinterCellConviction.FusionFix.asi`
under `src/system/scripts/`; no ini/cfg is required.

- Log: `src/system/dump/SC5Guard.log`
- Crash: `src/system/dump/SC5Guard_crash_<time>_<pid>.dmp/.txt`

It records FusionFix/UAL/Xidi versions and SHA256, loaded modules,
`update/data/Localization/Maps` state and `*.xml` count, and DLL load events.
Unhandled exceptions produce a minidump.

### Build

```powershell
cmd /c guard\build_sc5guard.bat
```

For FusionFix, apply `fusionfix/patches/` to the upstream `dc0127d` source;
see `fusionfix/README.md`.

Release packaging requires local game assets and the 3DM/official text packs,
which are not included in this repository.

### References / help

- [ThirteenAG/WidescreenFixesPack](https://github.com/ThirteenAG/WidescreenFixesPack)
- [ThirteenAG/Ultimate-ASI-Loader](https://github.com/ThirteenAG/Ultimate-ASI-Loader)
- [Gildor UEViewer](https://github.com/gildor2/UEViewer)
- [OpenCC](https://github.com/BYVoid/OpenCC)
- [samuelgr/Xidi](https://github.com/samuelgr/Xidi)
- Sibling projects: `SC1Subtitle`, `SC2Subtitle`, `SCBL_CHT2CHS`,
  `I-Am-Alive-Localization-Kit`

### Disclaimer

This repository contains source code, scripts and analysis notes only.
It does **not** include game assets, translation data packs, 3DM/official
patches, DLC, or release binaries. Microsoft YaHei is proprietary; use it
for personal testing only. This project is not affiliated with Ubisoft,
3DM, or the official Traditional Chinese patch authors.
