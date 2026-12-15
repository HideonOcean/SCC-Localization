#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提取官方繁体中文补丁（LG_Data）的明文文本，并映射回游戏 .int。

官方补丁结构（Inno Setup 5.3.7）：
    src/system/LG_Data/
      LGCStringDict_02.txt        GB18030 母字典（xfhsm_res_No + ENG token + CHI）
      LG_Font_02.tga              6080x4032 RGBA 位图字体图集
      LG_01_0011.dll              LG 语言插件
      data/*.h                    58 个 UTF-16LE 文本文件：
                                  - 43 个 [SECTION]/key=value（UI/关卡文本）
                                  - 15 个 <Conversations> 对白 XML
    src/system/binkw32.dll        1.9n（加载 LG_01_0011.dll；当前游戏是 1.9r）

输出：
    localization/official_cht/int/*.int        解码后的 UTF-8 文本
    localization/official_cht/conversations.csv 对白明细（4,299 行）
    localization/official_cht/manifest.json     分类/映射/统计
    localization/official_cht/official_cht_text.md
    package/official_cht/                       原始资产副本

用法：
    python script/extract_official_cht.py
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

CJK = ("一", "鿿")


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def has_cjk(text: str) -> bool:
    return any(CJK[0] <= c <= CJK[1] for c in text)


def parse_int(text: str):
    sections = []
    section = ""
    keys = 0
    cjk = 0
    unique = set()
    image = ""
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(";") or s.startswith("//") or s.startswith("<"):
            continue
        if s.startswith("[") and s.endswith("]"):
            section = s
            sections.append(s)
            continue
        if "=" in s:
            k, v = s.split("=", 1)
            keys += 1
            cjk += sum(1 for c in v if CJK[0] <= c <= CJK[1])
            unique.add((section, k))
            if k == "image":
                image = v.strip()
    return {
        "sections": sections,
        "keys": keys,
        "cjk": cjk,
        "unique": unique,
        "image": image,
    }


def parse_conv(text: str):
    root = ET.fromstring(text)
    rows = []
    for smap in root.iter("SequencerMap"):
        map_name = smap.get("Name", "")
        map_tag = smap.get("Tag", "")
        for stype in smap.iter("SequenceType"):
            st_name = stype.get("Name", "")
            for seq in stype.findall("Sequence"):
                seq_name = seq.get("Name", "")
                for line in seq.findall("DialogLine"):
                    local = line.find("Local")
                    value = local.get("Text", "") if local is not None else ""
                    rows.append(
                        {
                            "map_name": map_name,
                            "map_tag": map_tag,
                            "sequence_type": st_name,
                            "sequence_name": seq_name,
                            "dialog_id": line.get("ID", ""),
                            "character": line.get("CharacterName", ""),
                            "character_tag": line.get("CharacterTag", ""),
                            "parenthetical": line.get("Parenthetical", ""),
                            "audio_file": line.get("File", ""),
                            "text": value,
                        }
                    )
    return rows


def load_reference(ref_root: Path):
    refs = {}
    images = {}
    for p in ref_root.rglob("*.int"):
        rel = p.relative_to(ref_root).as_posix()
        info = parse_int(p.read_text(encoding="utf-8"))
        refs[rel] = info["unique"]
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("image="):
                images[line.split("=", 1)[1].strip()] = rel
    return refs, images


def best_match(unique: set, image: str, refs: dict, images: dict):
    if image and image in images:
        return images[image], 1.0
    best = (None, 0.0)
    for rel, keys in refs.items():
        inter = len(unique & keys)
        union = len(unique | keys)
        score = inter / union if union else 0.0
        if score > best[1]:
            best = (rel, score)
    return best


def main() -> None:
    root = project_root()
    parser = argparse.ArgumentParser(description="提取官方繁体 LG_Data 文本")
    parser.add_argument(
        "--src",
        type=Path,
        default=root / "temp/official_cht/setup/app/src/system",
        help="官方安装包解包后的 src/system 目录",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=root / "localization/official_cht",
    )
    parser.add_argument(
        "--package",
        type=Path,
        default=root / "package/official_cht",
    )
    args = parser.parse_args()

    src = args.src.resolve()
    lg = src / "LG_Data"
    if not (lg / "data").is_dir():
        raise SystemExit(f"找不到 LG_Data/data: {lg}")

    out = args.out.resolve()
    int_out = out / "int"
    int_out.mkdir(parents=True, exist_ok=True)

    # 原始资产副本
    pkg = args.package.resolve()
    if pkg.exists():
        shutil.rmtree(pkg)
    (pkg / "data").mkdir(parents=True)
    for name in ("LGCStringDict_02.txt", "LG_Font_02.tga", "LG_01_0011.dll"):
        shutil.copyfile(lg / name, pkg / name)
    shutil.copyfile(src / "binkw32.dll", pkg / "binkw32.dll")
    for p in sorted((lg / "data").iterdir()):
        shutil.copyfile(p, pkg / "data" / p.name)

    # 母字典（GB18030）
    master = (lg / "LGCStringDict_02.txt").read_bytes().decode("gb18030", "replace")
    (out / "LGCStringDict_02.utf8.txt").write_text(master, encoding="utf-8")

    refs, images = load_reference(root / "localization/3dm/int")

    entries = []
    conv_rows = []
    for p in sorted((lg / "data").iterdir()):
        raw = p.read_bytes()
        text = raw.decode("utf-16")
        utf8_path = int_out / (p.stem + ".int")
        utf8_path.write_text(text, encoding="utf-8", newline="")

        if "<Conversations>" in text:
            rows = parse_conv(text)
            conv_rows.extend(rows)
            cjk = sum(
                sum(1 for c in r["text"] if CJK[0] <= c <= CJK[1]) for r in rows
            )
            chars = sum(len(r["text"]) for r in rows)
            maps = sorted({(r["map_tag"], r["map_name"]) for r in rows})
            entries.append(
                {
                    "hash": p.name,
                    "kind": "conversation",
                    "text_file": utf8_path.relative_to(root).as_posix(),
                    "dialog_lines": len(rows),
                    "chars": chars,
                    "cjk": cjk,
                    "maps": [{"tag": t, "name": n} for t, n in maps],
                }
            )
        else:
            info = parse_int(text)
            game_file, score = best_match(info["unique"], info["image"], refs, images)
            entries.append(
                {
                    "hash": p.name,
                    "kind": "int",
                    "text_file": utf8_path.relative_to(root).as_posix(),
                    "sections": len(info["sections"]),
                    "keys": info["keys"],
                    "cjk": info["cjk"],
                    "image": info["image"],
                    "game_file": game_file,
                    "score": round(score, 3),
                }
            )

    csv_path = out / "conversations.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "map_name",
                "map_tag",
                "sequence_type",
                "sequence_name",
                "dialog_id",
                "character",
                "character_tag",
                "parenthetical",
                "audio_file",
                "text",
            ],
        )
        writer.writeheader()
        writer.writerows(conv_rows)

    ints = [e for e in entries if e["kind"] == "int"]
    convs = [e for e in entries if e["kind"] == "conversation"]
    manifest = {
        "source": str(src.relative_to(root)).replace("\\", "/"),
        "master_dict_records": master.count("xfhsm_res_No."),
        "totals": {
            "int_files": len(ints),
            "int_keys": sum(e["keys"] for e in ints),
            "int_cjk": sum(e["cjk"] for e in ints),
            "conversation_files": len(convs),
            "dialog_lines": sum(e["dialog_lines"] for e in convs),
            "dialog_cjk": sum(e["cjk"] for e in convs),
            "cjk_total": sum(e["cjk"] for e in entries),
        },
        "entries": entries,
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# 官方繁体中文补丁：明文文本清单",
        "",
        f"- 母字典记录：{manifest['master_dict_records']:,}",
        f"- `.int` 文件：{len(ints)}，键 {manifest['totals']['int_keys']:,}，"
        f"中文 {manifest['totals']['int_cjk']:,}",
        f"- 对白文件：{len(convs)}，对白行 {manifest['totals']['dialog_lines']:,}，"
        f"中文 {manifest['totals']['dialog_cjk']:,}",
        f"- 合计中文字符：{manifest['totals']['cjk_total']:,}",
        "",
        "## 对白文件（按关卡）",
        "",
        "| 哈希 | 关卡 Tag | 关卡名 | 对白行 | 中文字符 |",
        "| --- | --- | --- | ---: | ---: |",
    ]
    for e in convs:
        m = e["maps"][0] if e["maps"] else {"tag": "", "name": ""}
        lines.append(
            f"| `{e['hash']}` | {m['tag']} | {m['name']} | "
            f"{e['dialog_lines']} | {e['cjk']} |"
        )
    lines += [
        "",
        "## `.int` 映射（按键集合相似度 / MAPINFO image）",
        "",
        "| 哈希 | 游戏文件 | 分数 | 键 | 中文字符 |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for e in ints:
        lines.append(
            f"| `{e['hash']}` | `{e['game_file'] or '未匹配'}` | "
            f"{e['score']:.2f} | {e['keys']} | {e['cjk']} |"
        )
    (out / "official_cht_text.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps(manifest["totals"], ensure_ascii=False, indent=2))
    print(f"输出: {out}")
    print(f"原始资产: {pkg}")


if __name__ == "__main__":
    main()
