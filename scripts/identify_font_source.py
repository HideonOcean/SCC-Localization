#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""鉴定 GFX 内嵌字体与 TTF/TTC 字体的同源关系。

做法
----
1. 从 GFX 里取出 DefineFont2(48)/DefineFont3(75) 字体标签；
2. 解析码表、advance、SHAPE 轮廓（复用 IronKit 的 SHAPE 解析）；
3. 用候选 TTF/TTC 的同一批码位，按 advance 中位数推断缩放比；
4. 比较 advance 与轮廓 bbox（x 同向、y 翻转），输出匹配率与差异列表；
5. 可选：逐点比较几个样本字的轮廓点。

用途
----
3DM 的 `LocFonts.gfx` 保留槽名 `Zekton Rg/Bd`，但字形并不是 Zekton。
本脚本用于确认它实际来自哪个字体（结论：Microsoft YaHei）。

用法
----
    python script/identify_font_source.py ^
        --gfx package/3dm/gfx/Flash/Ingame/LocFonts.gfx ^
        --font C:/Windows/Fonts/msyh.ttc --face 0 --samples 中国A

注意
----
* 只做只读分析，不写任何字体/发布文件；
* bbox 容差默认 ±2 字体单位（GFX em=1024），可按需调整。
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tool/IronKit"))

# 控制台默认可能是 GBK；统一用 UTF-8 输出，避免中文乱码（BUG-006）。
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from ironkit.font import _glyph_contours  # noqa: E402


def parse_tags(data: bytes):
    """返回 [(code, body_offset, length)]，body_offset 已跳过标签头。"""
    if data[:3] != b"GFX":
        raise ValueError("不是 GFX 文件")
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


def parse_font(body: bytes) -> dict:
    """解析字体标签体（DefineFont2/3 的公共部分）。"""
    font_id = struct.unpack_from("<H", body, 0)[0]
    flags = body[2]
    lang = body[3]
    nlen = body[4]
    name = body[5 : 5 + nlen].split(b"\0")[0].decode("latin-1")
    p = 5 + nlen
    n = struct.unpack_from("<H", body, p)[0]
    p += 2
    ot = p

    # 偏移宽度：优先按 u32 解析；不成立再退回 u16。
    def try_offsets(size: int):
        if ot + size * (n + 1) + 4 > len(body):
            return None
        if size == 4:
            offs = [struct.unpack_from("<I", body, ot + 4 * k)[0] for k in range(n + 1)]
        else:
            offs = [struct.unpack_from("<H", body, ot + 2 * k)[0] for k in range(n + 1)]
        ctp = ot + offs[n]
        if not (ot <= ctp <= len(body)) or ctp + 2 * n + 6 > len(body):
            return None
        return offs, ctp

    got = try_offsets(4) or try_offsets(2)
    if not got:
        raise ValueError("偏移表解析失败")
    offs, ctp = got
    codes = [struct.unpack_from("<H", body, ctp + 2 * k)[0] for k in range(n)]
    lp = ctp + 2 * n
    ascent, descent, leading = struct.unpack_from("<hhh", body, lp)
    lp += 6
    advances = [struct.unpack_from("<h", body, lp + 2 * k)[0] for k in range(n)]
    shapes = [_glyph_contours(body, ot + offs[g]) for g in range(n)]
    return {
        "id": font_id,
        "flags": flags,
        "lang": lang,
        "name": name,
        "glyphs": n,
        "codes": codes,
        "advances": advances,
        "shapes": shapes,
        "ascent": ascent,
        "descent": descent,
        "leading": leading,
    }


def bbox(shape) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for contour in shape:
        for op in contour:
            if op[0] in ("m", "l"):
                xs.append(op[1])
                ys.append(op[2])
            else:
                xs += [op[1], op[3]]
                ys += [op[2], op[4]]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def load_candidate(path: Path, face: int):
    from fontTools.ttLib import TTCollection, TTFont

    if path.suffix.lower() == ".ttc":
        collection = TTCollection(str(path), lazy=True)
        if face >= len(collection.fonts):
            raise SystemExit(f"{path} 只有 {len(collection.fonts)} 个 face")
        font = collection.fonts[face]
    else:
        font = TTFont(str(path), lazy=True)
    return font


def main() -> None:
    parser = argparse.ArgumentParser(description="鉴定 GFX 内嵌字体与 TTF/TTC 的同源关系")
    parser.add_argument("--gfx", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True, help="候选 TTF/TTC")
    parser.add_argument("--face", type=int, default=0, help="TTC face 序号（默认 0）")
    parser.add_argument("--font-id", type=int, default=None, help="GFX 字体标签序号（默认取第一个）")
    parser.add_argument("--samples", default="", help="逐点比较的样本字，如 中国A")
    parser.add_argument("--tol", type=float, default=2.0, help="bbox 容差（字体单位，默认 2）")
    args = parser.parse_args()

    data = args.gfx.read_bytes()
    fonts = [
        (off, length)
        for code, off, length in parse_tags(data)
        if code in (48, 75)
    ]
    if not fonts:
        raise SystemExit("GFX 内没有字体标签")
    if args.font_id is not None:
        if not 0 <= args.font_id < len(fonts):
            raise SystemExit(f"--font-id 超出范围（0..{len(fonts) - 1}）")
        off, length = fonts[args.font_id]
    else:
        off, length = fonts[0]
    font = parse_font(data[off : off + length])

    from fontTools.pens.recordingPen import RecordingPen  # noqa: F401  (确保 fontTools 可用)

    ttf = load_candidate(args.font, args.face)
    cmap = ttf.getBestCmap() or {}
    glyf = ttf["glyf"]
    hmtx = ttf["hmtx"]
    upm = ttf["head"].unitsPerEm

    # 用共享码位的 advance 比值中位数推断缩放
    ratios = []
    for code, adv in zip(font["codes"], font["advances"]):
        g = cmap.get(code)
        if not g or adv <= 0:
            continue
        cand = hmtx[g][0]
        if cand > 0:
            ratios.append(adv / cand)
    if not ratios:
        raise SystemExit("没有可比较的码位")
    ratios.sort()
    scale = ratios[len(ratios) // 2]

    adv_ok = adv_bad = 0
    box_ok = box_bad = 0
    cjk_ok = cjk_bad = 0
    adv_bad_list = []
    box_bad_list = []
    for code, adv, shape in zip(font["codes"], font["advances"], font["shapes"]):
        g = cmap.get(code)
        if not g:
            continue
        pred_adv = round(hmtx[g][0] * scale)
        if pred_adv == adv:
            adv_ok += 1
        else:
            adv_bad += 1
            if len(adv_bad_list) < 12:
                adv_bad_list.append((f"U+{code:04X}", adv, pred_adv))
        gg = glyf[g]
        bb = bbox(shape)
        if gg.numberOfContours <= 0 or bb is None:
            continue
        pred_box = (
            gg.xMin * scale,
            -gg.yMax * scale,
            gg.xMax * scale,
            -gg.yMin * scale,
        )
        good = all(abs(a - b) <= args.tol for a, b in zip(bb, pred_box))
        if good:
            box_ok += 1
        else:
            box_bad += 1
            if len(box_bad_list) < 20:
                box_bad_list.append(
                    (
                        f"U+{code:04X}",
                        tuple(round(v, 1) for v in bb),
                        tuple(round(v, 1) for v in pred_box),
                    )
                )
        if 0x4E00 <= code <= 0x9FFF:
            cjk_ok += good
            cjk_bad += not good

    name = ttf["name"].getDebugName(1) or "?"
    version = ttf["name"].getDebugName(5) or "?"
    print(f"GFX   : {args.gfx}（FontID {font['id']}，{font['name']}）")
    print(f"候选  : {args.font} face {args.face} = {name} / {version}")
    print(f"字形数: {font['glyphs']}；共享码位: {adv_ok + adv_bad}")
    print(f"缩放比: {scale:.9f}（advance 中位数）")
    print(f"advance 匹配: {adv_ok}/{adv_ok + adv_bad}，偏差 {adv_bad}")
    if adv_bad_list:
        print("  " + "；".join(f"{c}: {a}≠{p}" for c, a, p in adv_bad_list))
    print(f"bbox 匹配(±{args.tol:g}): {box_ok}/{box_ok + box_bad}，偏差 {box_bad}")
    if box_bad_list:
        for c, got, pred in box_bad_list:
            print(f"  {c}: 3DM {got} ≠ 预测 {pred}")
    print(f"CJK bbox: {cjk_ok}/{cjk_ok + cjk_bad}，偏差 {cjk_bad}")
    if cjk_ok + cjk_bad:
        ratio = cjk_ok / (cjk_ok + cjk_bad)
        verdict = "同源" if ratio >= 0.99 else "不同源或版本差异过大"
        print(f"结论: CJK 匹配率 {ratio:.1%} → {verdict}")

    if args.samples:
        print("样本逐点：")
        for ch in args.samples:
            code = ord(ch)
            if code not in font["codes"] or code not in cmap:
                print(f"  {ch}: 缺码位")
                continue
            i = font["codes"].index(code)
            pts = set()
            for contour in font["shapes"][i]:
                for op in contour:
                    if op[0] in ("m", "l"):
                        pts.add((op[1], op[2]))
                    else:
                        pts.add((op[1], op[2]))
                        pts.add((op[3], op[4]))
            coords, _, _ = glyf[cmap[code]].getCoordinates(glyf)
            cand = [(round(x * scale), round(-y * scale)) for x, y in coords]
            dists = [
                min((abs(cx - px) + abs(cy - py) for px, py in pts), default=999)
                for cx, cy in cand
            ]
            near = sum(d <= 3 for d in dists)
            median = sorted(dists)[len(dists) // 2] if dists else 999
            print(
                f"  {ch}: 候选点 {len(cand)} / 3DM 点 {len(pts)}，"
                f"≤3 单位 {near}，中位距离 {median}"
            )


if __name__ == "__main__":
    main()
