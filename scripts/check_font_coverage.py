#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查 GFX 字库对一组 `.int` 文本的覆盖率。

支持 tag 1005（compacted）、DefineFont2(48)、DefineFont3(75)。
文本按 BOM 解码（UTF-16LE/BE、UTF-8），只统计 U+0020 以上字符。

用法
----
    python script\\check_font_coverage.py ^
        --gfx temp\\scc_font_yahei\\LocFonts.gfx ^
        --text-dir localization\\txt\\CHS\\Localization

    # 对照 3DM 字体（会报告 16 个缺字，含 DLC 杉/矶）
    python script\\check_font_coverage.py ^
        --gfx package\\3dm\\gfx\\Flash\\Ingame\\LocFonts.gfx ^
        --text-dir localization\\txt\\CHS\\Localization
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "script"))

import analyze_locfonts as af  # noqa: E402
import build_font_gfx as bf  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def gfx_codes(path: Path) -> tuple[set[int], list[str]]:
    data = path.read_bytes()
    codes: set[int] = set()
    names: list[str] = []
    for tag in bf.parse_gfx_tags(data):
        if tag["code"] == 1005:
            info = bf.parse_compacted(data, tag["body_start"], tag["length"])
            codes.update(entry[0] for entry in info["entries"])
            names.append(f"{info['name']} ({info['num_glyphs']} glyphs)")
        elif tag["code"] in (48, 75):
            info = af.parse_font(data, tag["body_start"])
            start = info["code_table_offset"]
            codes.update(
                struct.unpack_from("<H", data, start + 2 * i)[0]
                for i in range(info["glyphs"])
            )
            names.append(f"{info['name']} ({info['glyphs']} glyphs)")
    if not codes:
        raise SystemExit("GFX 内没有可解析的字体标签")
    return codes, names


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-16", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def main() -> None:
    ap = argparse.ArgumentParser(description="检查 GFX 字库对 .int 文本的覆盖率")
    ap.add_argument("--gfx", type=Path, required=True)
    ap.add_argument("--text-dir", type=Path, required=True)
    args = ap.parse_args()

    codes, names = gfx_codes(args.gfx)
    chars: dict[int, set[str]] = {}
    for path in sorted(args.text_dir.rglob("*.int")):
        for ch in read_text(path):
            if ord(ch) >= 0x20:
                chars.setdefault(ord(ch), set()).add(path.name)

    missing = {cp: fs for cp, fs in chars.items() if cp not in codes}
    print(f"GFX : {args.gfx}（{', '.join(names)}）")
    print(f"字体码位: {len(codes)}；文本唯一可见字符: {len(chars)}")
    pre = [cp for cp in missing if 0xFF00 <= cp <= 0xFFEF]
    cjk = [cp for cp in missing if 0x4E00 <= cp <= 0x9FFF]
    print(f"缺字: {len(missing)}（CJK {len(cjk)}，全角 {len(pre)}）")
    for cp in sorted(missing):
        fnames = ", ".join(sorted(missing[cp])[:4])
        print(f"  U+{cp:04X} {chr(cp)!r}  {fnames}")
    if not missing:
        print("覆盖完整")


if __name__ == "__main__":
    main()
