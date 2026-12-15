#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冒烟/回归测试：Localization/Maps 字幕 XML 布局与内容。

检查：
1. update/data/Localization/Maps/<map>.xml 与 20 个 ENG 关卡一一对应；
2. 每关一个 XML，可解析、Conversations/SequencerMap 结构正确、总计 5,809 行；
3. 示例 [M01_MARKT].80222 / 80241 译文正确；
4. 不存在全局 update/tempmap*.xml、旧 update/maps/ 或 update/<Map>/；
5. 指定发布包的 data/Localization/Maps 布局与生成目录一致，ASI 存在。

退出码 0 表示通过；任何一项失败返回 1。
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "temp/CHS_PERMAP/update"
SAMPLES = {
    "80222": "就跟以前一样, 不是么, 格伦?",
    "80241": "给我留点面子吧, 山姆. 别说你认不出我的声音, 即使是过了这么久了.",
}
EXPECTED_ROWS = 5809


def fail(message: str) -> None:
    print(f"FAIL: {message}")


def read_xml(path: Path) -> ET.Element:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        text = raw[2:].decode("utf-16-le")
    elif raw[:2] == b"\xfe\xff":
        text = raw[2:].decode("utf-16-be")
    else:
        text = raw.decode("utf-8-sig")
    return ET.fromstring(text)


def check_tree(root: Path, label: str) -> list[str]:
    errors: list[str] = []
    stems = {p.stem.lower() for p in (ROOT / "localization/subtitles/ENG").glob("*.xml")}
    maps = root / "data" / "Localization" / "Maps"
    if not maps.is_dir():
        return [f"{label}: missing {maps}"]

    files = {p.stem.lower() for p in maps.glob("*.xml") if p.is_file()}
    if files != stems:
        errors.append(f"{label}: map files differ, missing={sorted(stems - files)} extra={sorted(files - stems)}")

    rows = 0
    for stem in sorted(stems & files):
        path = maps / f"{stem}.xml"
        try:
            tree = read_xml(path)
        except Exception as e:
            errors.append(f"{label}/{stem}.xml: parse {e}")
            continue
        if tree.tag != "Conversations":
            errors.append(f"{label}/{stem}.xml: root={tree.tag}")
        maps_nodes = tree.findall("SequencerMap")
        if len(maps_nodes) != 1:
            errors.append(f"{label}/{stem}.xml: SequencerMap={len(maps_nodes)}")
        count = sum(1 for _ in tree.iter("DialogLine"))
        rows += count
        if count == 0:
            errors.append(f"{label}/{stem}.xml: no DialogLine")

    if rows != EXPECTED_ROWS:
        errors.append(f"{label}: rows={rows}, expected {EXPECTED_ROWS}")

    # No global TempMap*.xml, no old update/maps/, no old update/<Map>/.
    for p in root.iterdir():
        if p.is_file() and p.name.lower().startswith("tempmap"):
            errors.append(f"{label}: global temp file {p.name}")
        if p.is_dir() and p.name.lower() in stems | {"maps"}:
            errors.append(f"{label}: old layout dir {p.name}")
    # Maps/ also holds the game's .int subfolders (Teams, _Single, ...); only
    # the flat <map>.xml files are subtitle overrides.
    sample_path = maps / "01_market.xml"
    if sample_path.exists():
        tree = read_xml(sample_path)
        found = {}
        for dl in tree.iter("DialogLine"):
            local = dl.find("Local")
            if local is not None and dl.get("ID") in SAMPLES:
                found[dl.get("ID")] = local.get("Text")
        for did, expected in SAMPLES.items():
            if found.get(did) != expected:
                errors.append(f"{label}: sample {did} mismatch: {found.get(did)!r}")
    else:
        errors.append(f"{label}: missing sample {sample_path}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="per-map XML 冒烟/回归测试")
    ap.add_argument("--package", type=Path, default=ROOT / "out/CHS_FF")
    ap.add_argument("--patch", type=Path, default=ROOT / "script/fusionfix_dc0127d_permap_tempmap.patch")
    args = ap.parse_args()
    package = args.package.resolve()
    asi = package / "src/system/scripts/SplinterCellConviction.FusionFix.asi"

    errors = check_tree(GEN, "generated")
    errors += check_tree(package / "src/system/update", "package")

    patch = args.patch
    if not patch.is_file():
        errors.append(f"missing patch {patch}")
    else:
        text = patch.read_text(encoding="utf-8", errors="replace")
        if r"data\\Localization\\Maps" not in text:
            errors.append("patch: data\\Localization\\Maps candidate missing")
        if 'candidate = "maps' in text:
            errors.append("patch: old update/maps candidate still present")
        if "return ResolveTempmapOverride(tempmapFile);" not in text:
            errors.append("patch: strict early return missing")

    if not asi.is_file() or asi.stat().st_size == 0:
        errors.append(f"missing ASI {asi}")
    else:
        print(f"ASI: {asi.stat().st_size} B SHA256 {hashlib.sha256(asi.read_bytes()).hexdigest()}")

    if errors:
        for e in errors:
            fail(e)
        return 1
    print(f"PASS: 20 maps, 5,809 rows, update/data/Localization/Maps layout [{package.name}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
