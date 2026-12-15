#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成关卡对白 CSV（3DM 优先，官方繁体次之，最后英文原文）。

字幕来源
--------
SCC 的关卡对白不在 `loc-int.umd` 的 `.int` 里，而在每个关卡 UMD 的
`maps/**.unr` 的 Conversations 对象中；`extract_level_dialogues.py`
把它导出成 `localization/subtitles/ENG/<map>.xml`（原版）和
`localization/subtitles/3DM/<map>.xml`（3DM 关卡补丁）。

译文优先级：
    1. 3DM patched `tempmap.xml` 中的简体中文；
    2. 官方繁体 `official_cht/conversations.csv`，TSCharacters 字符级转简；
    3. 英文原文（TODO）。

输出：
    localization/csv/CHS/Conversations/<map>.csv            基础关卡
    localization/csv/CHS/Insurgency/Conversations/<map>.csv  Insurgency DLC

用法：
    python script\\build_dialogue_csv.py
    python script\\build_dialogue_csv.py --only 01_Market,02_Museum
"""

from __future__ import annotations

import argparse
import csv
import html
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "script"))

from int_csv_pipeline import load_char_t2s, t2s_chars  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

DLC_MAPS = {"T05_Docks", "T06_Cemetery", "T07_Jail", "T08_SecretLabs"}
BAD_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def has_cjk(text: str) -> bool:
    return any("一" <= ch <= "鿿" for ch in text)


def read_xml_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        text = raw[2:].decode("utf-16-le", errors="replace")
    elif raw[:2] == b"\xfe\xff":
        text = raw[2:].decode("utf-16-be", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    return BAD_XML_CHARS.sub("", text)


def attr(line: str, name: str) -> str:
    m = re.search(rf'\b{name}="([^"]*)"', line)
    return html.unescape(m.group(1)) if m else ""


def parse_dialogs(path: Path):
    """返回 [(map_tag, type_name, type_tag, seq_name, seq_tag, id, char, char_tag, file, text)]。

    有些 3DM patched XML 含非法控制字符，ElementTree 会失败，用逐行属性解析兜底。
    """
    text = read_xml_text(path)
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        rows = []
        map_tag = type_name = type_tag = seq_name = seq_tag = ""
        did = char = char_tag = audio = ""
        for line in text.splitlines():
            s = line.strip()
            if "<SequencerMap" in s:
                map_tag = attr(s, "Tag")
            elif "<SequenceType" in s:
                type_name, type_tag = attr(s, "Name"), attr(s, "Tag")
            elif "<Sequence " in s or s.startswith("<Sequence"):
                seq_name, seq_tag = attr(s, "Name"), attr(s, "Tag")
            elif "<DialogLine" in s:
                did, char = attr(s, "ID"), attr(s, "CharacterName")
                char_tag, audio = attr(s, "CharacterTag"), attr(s, "File")
            elif "<Local" in s:
                t = attr(s, "Text")
                if t:
                    rows.append((map_tag, type_name, type_tag, seq_name, seq_tag,
                                 did, char, char_tag, audio, t))
        return rows

    rows = []
    for sm in root.iter("SequencerMap"):
        map_tag = sm.get("Tag", "")
        for seqtype in sm.iter("SequenceType"):
            type_name, type_tag = seqtype.get("Name", ""), seqtype.get("Tag", "")
            for seq in seqtype.findall("Sequence"):
                seq_name, seq_tag = seq.get("Name", ""), seq.get("Tag", "")
                for dl in seq.findall("DialogLine"):
                    local = dl.find("Local")
                    if local is None:
                        continue
                    t = local.get("Text", "")
                    if t:
                        rows.append((
                            map_tag, type_name, type_tag, seq_name, seq_tag,
                            dl.get("ID", ""), dl.get("CharacterName", ""),
                            dl.get("CharacterTag", ""), dl.get("File", ""), t,
                        ))
    return rows


def load_3dm() -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    root_dir = ROOT / "localization/subtitles/3DM"
    if not root_dir.exists():
        return out
    for xml_path in sorted(root_dir.glob("*.xml")):
        for r in parse_dialogs(xml_path):
            out.setdefault((r[0], r[5]), r[9])
    return out


def load_official() -> dict[tuple[str, str], str]:
    path = ROOT / "localization/official_cht/conversations.csv"
    out: dict[tuple[str, str], str] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["map_tag"], row["dialog_id"])
            if row["text"]:
                out.setdefault(key, row["text"])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="生成关卡对白 CSV")
    ap.add_argument("--src", type=Path, default=ROOT / "localization/subtitles/ENG")
    ap.add_argument("--out", type=Path, default=ROOT / "localization/csv/CHS")
    ap.add_argument("--only", default="", help="逗号分隔的关卡 stem")
    args = ap.parse_args()

    t2s = load_char_t2s()
    official = load_official()
    three_dm = load_3dm()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    stats = Counter()
    provenance = []
    files = 0
    for xml_path in sorted(args.src.glob("*.xml")):
        stem = xml_path.stem
        if only and stem not in only:
            continue
        rows = parse_dialogs(xml_path)
        counts = Counter((r[0], r[5]) for r in rows)
        occ = Counter()
        out_rows = []
        for r in rows:
            map_tag, type_name, type_tag, seq_name, seq_tag, did, char, char_tag, audio, text = r
            base = f"[{map_tag}].{did}"
            n = occ[(map_tag, did)]
            occ[(map_tag, did)] += 1
            key = base if counts[(map_tag, did)] == 1 else f"{base}#{n + 1}"

            zh3 = three_dm.get((map_tag, did))
            zh = official.get((map_tag, did))
            if zh3 and has_cjk(zh3):
                trans, kind = zh3, "3DM"
            elif zh:
                trans, kind = t2s_chars(zh, t2s), "official-CHT"
            else:
                trans, kind = text, "TODO:no-translation"

            out_rows.append((key, text, trans))
            provenance.append((xml_path.name, key, kind, map_tag, type_name, seq_name, char, audio))
            stats[kind] += 1

        scope = "Insurgency" if stem in DLC_MAPS else ""
        out_dir = args.out / scope / "Conversations"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{stem}.csv"
        with out_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Key", "Source", "Translation"])
            w.writerows(out_rows)
        files += 1
        print(f"{stem}: {len(out_rows)} 行 -> {out_path.relative_to(ROOT)}")

    prov_dir = args.out / "Conversations"
    prov_dir.mkdir(parents=True, exist_ok=True)
    with (prov_dir / "_provenance.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["File", "Key", "SourceKind", "MapTag", "SequenceType", "Sequence",
                    "Character", "AudioFile"])
        w.writerows(provenance)

    print(f"文件 {files}；行 {sum(stats.values())}；来源 {dict(stats)}")


if __name__ == "__main__":
    main()
