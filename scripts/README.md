# Scripts

自建工作链路脚本。第三方工具（unumd、OpenCC 字符表等）不在此仓库，
见根 README 的参考链接。

## 文本

| 脚本 | 作用 |
| --- | --- |
| `extract_3dm_loc.py` | 解包 3DM `loc-int.um` 的 87 条目（unumd -unpack + XOR + 尾目录） |
| `int_csv_pipeline.py` | 英文基底 + 3DM + 官方繁体 → CSV/.int；DLC 键拆分；`export-3dm` |
| `extract_official_cht.py` | 官方繁体 LG_Data → `.int`/对白 XML |
| `analyze_locfonts.py` | `LocFonts.gfx` 标签/码表/字体槽分析 |
| `identify_font_source.py` | 鉴定 GFX 字体与 TTF/TTC 是否同源 |
| `check_font_coverage.py` | 检查字库对文本的覆盖率 |

## 字幕

| 脚本 | 作用 |
| --- | --- |
| `apply_vpatch.py` | 直接解析 3DM `patch.exe` 的 VPAT overlay，应用到 UMD 副本 |
| `extract_level_dialogues.py` | 从关卡 UMD 提取 `tempmap.xml` |
| `build_dialogue_csv.py` | 对白 XML → 三列 CSV（3DM > 官方繁体 > 英文） |
| `build_dialogue_xml.py` | CSV → `update/data/Localization/Maps/<map>.xml` |
| `smoke_permap.py` | 20 关布局/5,809 行/示例译文/无全局回退 |

## 字库 / 发布

| 脚本 | 作用 |
| --- | --- |
| `build_scc_locfonts.py` | tag 1005 字库重建（思源/雅黑） |
| `build_font_gfx.py` | 本地 tag 1005 编码器（vendored/derived，见文件头） |
| `build_release_chs.py` | 生成发布包（`--font`/`--asi`） |

## 说明

- 文本/字体/关卡资产不在此仓库；脚本中的路径按项目根目录约定。
- `script/data/TSCharacters.txt` 来自 OpenCC，未在仓库重复分发。
