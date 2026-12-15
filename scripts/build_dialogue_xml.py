#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把对白 CSV 写回每个关卡的 tempmap.xml。

输入：
    localization/subtitles/ENG/<map>.xml          原版 XML（结构/ID/音频名）
    localization/csv/CHS/Conversations/<map>.csv  三列 CSV（Key,Source,Translation）

输出（默认 out/CHS_PERMAP/update/data/Localization/Maps）：
    <map>.xml

FusionFix 的松散字幕只认 update/data/Localization/Maps/ 下的当前关卡文件：
    data/Localization/Maps/<map>/<exact file>   （可选目录形式）
    data/Localization/Maps/<map>.xml            （默认平面形式）
未命中不回退到全局 TempMap*.xml。
"""

from __future__ import annotations

import argparse
import csv
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAD_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
def read_csv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = row.get("Key", "")
            text = row.get("Translation", "")
            if key and text:
                out[key] = BAD_XML_CHARS.sub("", text)
    return out


def load_xml(path: Path) -> ET.ElementTree:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        text = raw[2:].decode("utf-16-le")
    elif raw[:2] == b"\xfe\xff":
        text = raw[2:].decode("utf-16-be")
    else:
        text = raw.decode("utf-8-sig")
    text = BAD_XML_CHARS.sub("", text)
    return ET.ElementTree(ET.fromstring(text))


def apply_csv(tree: ET.ElementTree, translations: dict[str, str]) -> tuple[int, int]:
    root = tree.getroot()
    total = replaced = 0
    for sm in root.iter("SequencerMap"):
        map_tag = sm.get("Tag", "")
        counts = Counter()
        for seqtype in sm.findall("SequenceType"):
            for seq in seqtype.findall("Sequence"):
                for dl in seq.findall("DialogLine"):
                    did = dl.get("ID", "")
                    counts[(map_tag, did)] += 1
        occ = Counter()
        for seqtype in sm.findall("SequenceType"):
            for seq in seqtype.findall("Sequence"):
                for dl in seq.findall("DialogLine"):
                    local = dl.find("Local")
                    if local is None:
                        continue
                    did = dl.get("ID", "")
                    n = occ[(map_tag, did)]
                    occ[(map_tag, did)] += 1
                    key = f"[{map_tag}].{did}"
                    if counts[(map_tag, did)] > 1:
                        key += f"#{n + 1}"
                    text = translations.get(key)
                    if text:
                        local.set("Text", text)
                        replaced += 1
                    total += 1
    return total, replaced


def xml_bytes(root: ET.Element) -> bytes:
    data = ET.tostring(root, encoding="utf-16-le", xml_declaration=False)
    return b"\xff\xfe" + data


def main() -> None:
    ap = argparse.ArgumentParser(description="生成每关字幕 XML（Localization/Maps/<map>.xml）")
    ap.add_argument("--src", type=Path, default=ROOT / "localization/subtitles/ENG")
    ap.add_argument("--csv", type=Path, default=ROOT / "localization/csv/CHS")
    ap.add_argument("--out", type=Path, default=ROOT / "temp/CHS_PERMAP/update")
    ap.add_argument("--only", default="", help="逗号分隔的关卡 stem")
    args = ap.parse_args()

    only = {x.strip() for x in args.only.split(",") if x.strip()}
    args.out.mkdir(parents=True, exist_ok=True)

    # Old layouts: update/maps/<map>/ and update/<Map>/ + global tempmap.xml.
    # Current: update/data/Localization/Maps/<map>.xml.
    for legacy in (args.out / "maps", args.out / "data" / "Localization" / "Maps"):
        if legacy.exists():
            shutil.rmtree(legacy)
    for old in list(args.out.iterdir()):
        if old.is_dir():
            shutil.rmtree(old)
        elif old.name.startswith("tempmap"):
            old.unlink()

    maps_root = args.out / "data" / "Localization" / "Maps"
    maps_root.mkdir(parents=True, exist_ok=True)

    files = 0
    total_rows = total_replaced = 0

    for xml_path in sorted(args.src.glob("*.xml")):
        stem = xml_path.stem
        if only and stem not in only:
            continue
        csv_path = args.csv / "Conversations" / f"{stem}.csv"
        if not csv_path.exists():
            csv_path = args.csv / "Insurgency" / "Conversations" / f"{stem}.csv"
        if not csv_path.exists():
            print(f"{stem}: 缺少 CSV，跳过")
            continue

        tree = load_xml(xml_path)
        total, replaced = apply_csv(tree, read_csv(csv_path))
        total_rows += total
        total_replaced += replaced

        data = xml_bytes(tree.getroot())
        # .unr package names are lowercase (maps/_single/01_market.unr,
        # maps/_coop/c01_mafiaclub.unr); the flat file matches by stem.
        out_path = maps_root / f"{stem.lower()}.xml"
        out_path.write_bytes(data)
        files += 1
        print(f"{stem}: {replaced}/{total} 行 -> {out_path.relative_to(ROOT)}")

    print(f"关卡 {files}；替换 {total_replaced}/{total_rows} 行；输出 {maps_root}")


if __name__ == "__main__":
    main()
