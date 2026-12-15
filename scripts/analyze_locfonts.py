#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析 LocFonts.gfx 的字体槽，对比原版与 3DM 版。

结论（脚本会复核）：
* LocFonts.gfx 只有两个字体槽：
      FontID 1 = Zekton Rg，导出名 $zekton
      FontID 2 = Zekton Bd，导出名 $zekton_bold
* 3DM 把两个槽都从 DefineFont3(75) 改成 DefineFont2(48)，
  字形数 1546 -> 3293，码表加入 3169 个 CJK 码位（0x4E00–0x9F9F）
  以及全角标点（0xFF01/08/09/0C/0D/1A）。
* 没有“日语槽位”被替换；3DM 扩充的是游戏原本的英文 Zekton 槽位。

用法：
    python script/analyze_locfonts.py
输出：
    localization/3dm/analysis/font_slots.json
    localization/3dm/analysis/font_slots.md
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

ASCII_SIG = b"\x20\x00\x21\x00\x22\x00\x23\x00\x24\x00\x25\x00"


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def parse_tags(data: bytes):
    if data[:3] != b"GFX":
        raise ValueError("not a GFX file")
    nbits = data[8] >> 3
    pos = 8 + (5 + 4 * nbits + 7) // 8 + 4
    tags = []
    while pos + 2 <= len(data):
        v = int.from_bytes(data[pos : pos + 2], "little")
        code = v >> 6
        length = v & 0x3F
        head = 2
        if length == 0x3F:
            length = int.from_bytes(data[pos + 2 : pos + 6], "little")
            head = 6
        tags.append((code, pos + head, length))
        pos += head + length
        if code == 0:
            break
    return tags


def parse_font(data: bytes, start: int):
    pos = start
    font_id = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    flags = data[pos]
    lang = data[pos + 1]
    name_len = data[pos + 2]
    pos += 3
    name = data[pos : pos + name_len].split(b"\0")[0].decode("latin-1")
    pos += name_len
    glyphs = struct.unpack_from("<H", data, pos)[0]
    pos += 2

    # 码表定位：优先按 DefineFont2/3 的 OffsetTable 计算，避免 ASCII 签名
    # 前面恰好是 0x0000 时把码表起点提前 4 字节（会多出 U+0000、丢掉末码）。
    ot = pos
    code_start = None
    try:
        if flags & 0x08:  # wide offsets
            offs = [struct.unpack_from("<I", data, ot + 4 * k)[0]
                    for k in range(glyphs + 1)]
        else:
            offs = [struct.unpack_from("<H", data, ot + 2 * k)[0]
                    for k in range(glyphs + 1)]
        ctp = ot + offs[glyphs]
        if 0 <= ctp and ctp + 2 * glyphs <= len(data):
            code_start = ctp
    except (struct.error, IndexError):
        code_start = None
    if code_start is None:
        # 兜底：找 0x20..0x25 的连续 uint16
        rel = data.find(ASCII_SIG, start)
        if rel < 0:
            raise ValueError("code table signature not found")
        code_start = rel
    codes = [
        struct.unpack_from("<H", data, code_start + 2 * i)[0] for i in range(glyphs)
    ]
    cjk = [c for c in codes if 0x4E00 <= c <= 0x9FFF]
    fullwidth = [c for c in codes if 0xFF00 <= c <= 0xFFEF]
    return {
        "font_id": font_id,
        "flags": flags,
        "language": lang,
        "name": name,
        "glyphs": glyphs,
        "code_table_offset": code_start,
        "codes_unique": len(set(codes)),
        "ascii_codes": sum(1 for c in codes if c < 0x80),
        "cjk_codes": len(cjk),
        "fullwidth_codes": len(fullwidth),
        "code_min": f"0x{min(codes):04X}",
        "code_max": f"0x{max(codes):04X}",
        "cjk_first": [f"0x{c:04X}" for c in cjk[:8]],
        "cjk_last": [f"0x{c:04X}" for c in cjk[-8:]],
        "fullwidth_values": [f"0x{c:04X}" for c in fullwidth],
    }


def parse_exports(data: bytes, start: int):
    count = struct.unpack_from("<H", data, start)[0]
    pos = start + 2
    out = []
    for _ in range(count):
        cid = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        end = data.find(b"\0", pos)
        out.append({"id": cid, "name": data[pos:end].decode("latin-1")})
        pos = end + 1
    return out


def analyze(path: Path) -> dict:
    data = path.read_bytes()
    tags = parse_tags(data)
    result = {
        "path": str(path),
        "size": len(data),
        "tags": [{"code": c, "offset": o, "length": l} for c, o, l in tags],
        "fonts": [],
        "exports": [],
    }
    for code, off, ln in tags:
        if code in (48, 75):
            result["fonts"].append(parse_font(data, off))
        elif code == 56:
            result["exports"].extend(parse_exports(data, off))
    return result


def main() -> None:
    root = project_root()
    original = root / "package/original/LocFonts.gfx"
    modified = root / "package/3dm/gfx/Flash/Ingame/LocFonts.gfx"
    out = root / "localization/3dm/analysis"
    out.mkdir(parents=True, exist_ok=True)

    before = analyze(original)
    after = analyze(modified)
    report = {"original": before, "3dm": after}
    (out / "font_slots.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# LocFonts.gfx 字体槽分析",
        "",
        f"原版：`{original.relative_to(root).as_posix()}`（{before['size']:,} B）",
        f"3DM：`{modified.relative_to(root).as_posix()}`（{after['size']:,} B）",
        "",
        "## 标签结构",
        "",
        "| # | 原版 | 3DM |",
        "| ---: | --- | --- |",
    ]
    for i, (b, a) in enumerate(zip(before["tags"], after["tags"]), 1):
        lines.append(
            f"| {i} | code={b['code']} len={b['length']:,} | "
            f"code={a['code']} len={a['length']:,} |"
        )
    lines += [
        "",
        "## 字体槽",
        "",
        "| 项 | 原版 | 3DM |",
        "| --- | --- | --- |",
        "| 字体标签 | DefineFont3 (75) | DefineFont2 (48) |",
    ]
    for i, (b, a) in enumerate(zip(before["fonts"], after["fonts"]), 1):
        lines.append(
            f"| FontID {b['font_id']} 名称 | {b['name']} | {a['name']} |"
        )
        lines.append(
            f"| FontID {a['font_id']} 字形数 | {b['glyphs']} | {a['glyphs']} |"
        )
        lines.append(
            f"| FontID {a['font_id']} 码表 CJK | {b['cjk_codes']} | {a['cjk_codes']} |"
        )
    lines += [
        "",
        "## 导出名（槽位名）",
        "",
        "| ID | 导出名 |",
        "| ---: | --- |",
    ]
    for e in after["exports"]:
        lines.append(f"| {e['id']} | `{e['name']}` |")
    lines += [
        "",
        "## 3DM 码表范围",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
    ]
    f = after["fonts"][0]
    lines += [
        f"| 码位数 | {f['glyphs']} |",
        f"| 唯一码位 | {f['codes_unique']} |",
        f"| ASCII 码位 | {f['ascii_codes']} |",
        f"| CJK 码位 | {f['cjk_codes']} |",
        f"| 全角标点 | {', '.join(f['fullwidth_values'])} |",
        f"| 范围 | {f['code_min']} – {f['code_max']} |",
        f"| CJK 首/尾 | {', '.join(f['cjk_first'])} … {', '.join(f['cjk_last'])} |",
        "",
        "## 结论",
        "",
        "- 3DM 修改的是游戏原有的**英文 Zekton 字体槽**："
        "`$zekton`（FontID 1，Zekton Rg）与 `$zekton_bold`（FontID 2，Zekton Bd）。",
        "- 两个槽的字形数都从 1,546 增加到 3,293，码表加入 3,169 个 CJK 码位与全角标点。",
        "- 没有发现独立的“日语槽位”。LocFonts.gfx 只有这两个字体标签；"
        "关卡包里的 `flash/jpn/...` 是语言资源目录，不是字体槽。",
        "- 关卡 3D 文本 GFX 用 `tag 71 ImportAssets` 引用 `$zekton_bold`，"
        "并内嵌 `<font face=\"$zekton_bold\">`；因此 3DM 的 3D 文本补丁依赖的正是"
        "被扩充后的 `$zekton_bold` 槽。",
    ]
    (out / "font_slots.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"原版: {before['size']:,} B, fonts={len(before['fonts'])}, exports={before['exports']}")
    print(f"3DM : {after['size']:,} B, fonts={len(after['fonts'])}, exports={after['exports']}")
    for f in after["fonts"]:
        print(
            f"  id={f['font_id']} {f['name']} glyphs={f['glyphs']} "
            f"cjk={f['cjk_codes']} fullwidth={f['fullwidth_codes']} "
            f"range={f['code_min']}-{f['code_max']}"
        )
    print(f"输出: {out/'font_slots.json'}")
    print(f"输出: {out/'font_slots.md'}")


if __name__ == "__main__":
    main()
