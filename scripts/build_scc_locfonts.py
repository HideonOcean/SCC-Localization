#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SCC LocFonts.gfx 重建原型：DefineFont2/3 → DefineCompactedFont(tag 1005)。

背景
----
* SCC 的 `conviction_game.exe` 里有 `DefineCompactedFont` 读取错误字符串和
  `GFxFontCompactor` / `GFxPathData` 符号 → 运行时支持 tag 1005。
* 兄弟项目 SCBL 的 `script/build_font_gfx.py` 已有成熟的 tag 1005 编码器
  （思源黑体 → compacted 字体、Y 翻转、advance/中位归一化、contour 编码）。
* SCBL 的模板是 **GFX 10**；SCC 的 `LocFonts.gfx` 是 **GFX 9**。
  本脚本以 SCC 自己的 `LocFonts.gfx` 为容器：保留 GFX 9 头、tag 1000/69/9、
  两个 ExportAssets（`$zekton` / `$zekton_bold`）与 ShowFrame/End，
  只把两个 DefineFont2/3 字体标签替换为 tag 1005。

当前实现
--------
* 字体：任意 TTF（思源黑体 SC VF / 微软雅黑 6.31 静态 TTF）；
  两个槽默认同一字体，可用 `--bold-font` 指定粗体槽；
* 码位：3DM 字体码表 + ASCII/全角标点 + 合并文本（含 DLC）自动扫描，
  可用 --limit 截断；
* 度量：从 SCC 3DM DefineFont2 layout 提取（nominal 256 / 270 / 67 / 82，
  CJK advance 255），不再用 SCBL 默认；
* 全角标点/下划线的 3DM 位移通过 `template_shifts` 复刻；
* 不保留原 Zekton 拉丁/数字字形，拉丁风格会变（雅黑 6.31 与 3DM 接近）。

用法
----
    python script\\build_scc_locfonts.py --limit 200
    python script\\build_scc_locfonts.py            # 思源全量
    python script\\build_scc_locfonts.py `
        --font temp\\fonts\\msyh631-regular.ttf `
        --out temp\\scc_font_yahei\\LocFonts.gfx    # 雅黑 6.31
输出
----
    temp/scc_font_test/LocFonts.gfx（或 --out 指定）
    <out 目录>/report.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import struct
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "script"))
sys.path.insert(0, str(PROJECT / "tool/IronKit"))

import build_font_gfx as bf  # noqa: E402
import analyze_locfonts as af  # noqa: E402
from ironkit import font as ikfont  # noqa: E402
from fontTools.ttLib import TTFont  # noqa: E402
from fontTools.pens.boundsPen import BoundsPen  # noqa: E402
from fontTools.varLib.instancer import instantiateVariableFont  # noqa: E402


def parse_exports(data: bytes, start: int):
    count = struct.unpack_from("<H", data, start)[0]
    pos = start + 2
    out = []
    for _ in range(count):
        cid = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        end = data.find(b"\0", pos)
        out.append((cid, data[pos:end].decode("latin-1")))
        pos = end + 1
    return out


def parse_definefont_layout(data: bytes, start: int) -> dict:
    """解析 DefineFont2/3 的 layout：ascent/descent/leading 与逐字形 advance。

    3DM 是 DefineFont2（em=1024），原版是 DefineFont3（em=20480）。
    偏移表以 offset table 起点为基准；码表后紧跟 layout。
    """
    pos = start
    font_id = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    flags = data[pos + 0]
    name_len = data[pos + 2]
    pos += 3
    name = data[pos : pos + name_len].split(b"\0")[0].decode("latin-1")
    pos += name_len
    glyphs = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    ot = pos
    if flags & 0x08:  # wide offsets
        offs = [struct.unpack_from("<I", data, ot + 4 * k)[0] for k in range(glyphs + 1)]
    else:
        offs = [struct.unpack_from("<H", data, ot + 2 * k)[0] for k in range(glyphs + 1)]
    ctp = ot + offs[glyphs]
    codes = [struct.unpack_from("<H", data, ctp + 2 * k)[0] for k in range(glyphs)]
    lp = ctp + 2 * glyphs
    ascent, descent, leading = struct.unpack_from("<hhh", data, lp)
    advances = [struct.unpack_from("<h", data, lp + 6 + 2 * k)[0] for k in range(glyphs)]
    return {
        "font_id": font_id,
        "name": name,
        "flags": flags,
        "glyphs": glyphs,
        "ot": ot,
        "offs": offs,
        "codes": codes,
        "advances": advances,
        "ascent": ascent,
        "descent": descent,
        "leading": leading,
    }


def glyph_bbox(data: bytes, layout: dict, index: int):
    """用 IronKit 的 SWF shape 解析器取字形墨迹 bbox（宽, 高）。"""
    rect = glyph_bbox_rect(data, layout, index)
    if not rect:
        return None
    return rect[2] - rect[0], rect[3] - rect[1]


def glyph_bbox_rect(data: bytes, layout: dict, index: int):
    """返回 SWF 坐标下的 (x0, y0, x1, y1)，y 向下。"""
    try:
        cont = ikfont._glyph_contours(data, layout["ot"] + layout["offs"][index])
    except Exception:
        return None
    pts = []
    for c in cont:
        for op in c:
            if op[0] in ("m", "l"):
                pts.append((op[1], op[2]))
            else:
                pts += [(op[1], op[2]), (op[3], op[4])]
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


_SHS_CJK_CACHE: dict[tuple[str, float], float] = {}


def shs_cjk_median_height(font_path: Path, weight: float) -> float:
    """思源黑体指定字重下 CJK 字形墨迹高度的中位数（upm 单位）。"""
    key = (str(font_path), weight)
    if key in _SHS_CJK_CACHE:
        return _SHS_CJK_CACHE[key]
    f = TTFont(str(font_path))
    if weight is not None and "fvar" in f:
        f = instantiateVariableFont(f, {"wght": weight}, inplace=False,
                                    updateFontNames=False)
    cmap = f.getBestCmap() or {}
    gs = f.getGlyphSet()
    hs = []
    for cp, gname in cmap.items():
        if not (0x4E00 <= cp <= 0x9FFF):
            continue
        pen = BoundsPen(gs)
        gs[gname].draw(pen)
        if pen.bounds:
            hs.append(pen.bounds[3] - pen.bounds[1])
    val = statistics.median(hs) if hs else 900.0
    _SHS_CJK_CACHE[key] = val
    return val


def main() -> None:
    ap = argparse.ArgumentParser(description="SCC LocFonts.gfx tag 1005 重建原型")
    ap.add_argument("--template", type=Path,
                    default=PROJECT / "package/3dm/gfx/Flash/Ingame/LocFonts.gfx")
    ap.add_argument("--font", type=Path,
                    default=PROJECT / "tool/fonts/SourceHanSansSC-VF.ttf")
    ap.add_argument("--bold-font", type=Path, default=None,
                    help="粗体槽使用的字体；默认与 --font 相同（3DM 两槽相同）")
    ap.add_argument("--out", type=Path,
                    default=PROJECT / "temp/scc_font_test/LocFonts.gfx")
    ap.add_argument("--limit", type=int, default=0,
                    help="只构建前 N 个码位（0=全量），用于结构验证")
    ap.add_argument("--regular-weight", type=float, default=400.0)
    ap.add_argument("--bold-weight", type=float, default=700.0)
    args = ap.parse_args()

    data = args.template.read_bytes()
    tags = bf.parse_gfx_tags(data)

    # 原字体标签（3DM 为 DefineFont2，原版为 DefineFont3）
    font_tags = [t for t in tags if t["code"] in (48, 75)]
    if len(font_tags) != 2:
        raise SystemExit(f"预期两个字体标签，实际 {len(font_tags)}")

    # 从模板字体提取 layout/advance，避免使用 SCBL 的默认度量
    layouts = [
        parse_definefont_layout(data, tag["body_start"]) for tag in font_tags
    ]
    layout = layouts[0]
    em = 20480 if font_tags[0]["code"] == 75 else 1024
    sc = 256.0 / em
    ascent = round(layout["ascent"] * sc)
    descent = round(layout["descent"] * sc)
    leading = round(layout["leading"] * sc)
    cjk_advs = [
        adv for cp, adv in zip(layout["codes"], layout["advances"])
        if 0x4E00 <= cp <= 0x9FFF and adv > 0
    ]
    cjk_advance = round(statistics.median(cjk_advs) * sc) if cjk_advs else 256
    print(f"模板度量: ascent={ascent} descent={descent} leading={leading} "
          f"cjk_advance={cjk_advance} (em={em})")

    # 码位：以字体 1 的码表为基础，补 ASCII/全角/3DM 缺字
    first = af.parse_font(data, font_tags[0]["body_start"])
    codes = [
        struct.unpack_from("<H", data, first["code_table_offset"] + 2 * i)[0]
        for i in range(first["glyphs"])
    ]
    codes += list(range(0x20, 0x7F))
    codes += [0xFF01, 0xFF08, 0xFF09, 0xFF0C, 0xFF0D, 0xFF1A]
    codes += [0x674E, 0x631F, 0x9ECF, 0x53A2, 0x7F06, 0x83BA, 0x6276,
              0x5537, 0x8D1E, 0x6E1D, 0x96BC, 0x4EAC, 0x874E, 0x8FB0,
              0x64D2, 0x97AD]

    # 以合并后的实际译文为准补码位（含 DLC 的 杉/矶 等新增字）。
    merged_root = PROJECT / "localization/txt/CHS/Localization"
    merged_codes = set()
    if merged_root.exists():
        for p in merged_root.rglob("*.int"):
            text = p.read_bytes()[2:].decode("utf-16-le")
            merged_codes.update(ord(ch) for ch in text if ord(ch) >= 0x20)
        codes += sorted(merged_codes)
        print(f"合并文本码位: {len(merged_codes)}")

    codes = sorted(set(codes))
    if args.limit:
        codes = codes[: args.limit]
    print(f"码位: {len(codes)}")

    # 生成两个 compacted 字体
    compacted = {}
    stats = {}
    for idx, tag in enumerate(font_tags):
        info = af.parse_font(data, tag["body_start"])
        lay = layouts[idx]
        weight = args.regular_weight if idx == 0 else args.bold_weight
        font_path = args.font if idx == 0 or not args.bold_font else args.bold_font
        print(f"构建 FontID {info['font_id']} {info['name']} weight={weight} "
              f"font={font_path.name} ...")

        adv_by_code = {}
        for cp, adv in zip(lay["codes"], lay["advances"]):
            if cp and cp not in adv_by_code and adv > 0:
                adv_by_code[cp] = max(1, round(adv * sc))

        # 目标 CJK 墨迹高度（nominal 单位），与思源黑体实际高度求几何缩放
        cjk_hs = []
        for i, cp in enumerate(lay["codes"]):
            if 0x4E00 <= cp <= 0x9FFF:
                bb = glyph_bbox(data, lay, i)
                if bb:
                    cjk_hs.append(bb[1])
        target_cjk_h = statistics.median(cjk_hs) * sc if cjk_hs else 244.0
        shs_h = shs_cjk_median_height(font_path, weight)
        cjk_scale_i = target_cjk_h / shs_h
        print(f"  CJK 目标高度={target_cjk_h:.1f} / 思源={shs_h:.1f} "
              f"-> cjk_scale={cjk_scale_i:.4f}")

        # 拉丁参考高度：H/A/0 的 3DM bbox 高度，用于统一 latin_scale
        template_heights = {}
        for cp in (0x48, 0x41, 0x30):
            if cp in lay["codes"]:
                i = lay["codes"].index(cp)
                bb = glyph_bbox(data, lay, i)
                if bb:
                    template_heights[cp] = max(1, round(bb[1] * sc))

        # 复刻 3DM 对全角标点（及下划线）的字形位移：
        # 3DM 把全角标点在 1020 advance 内居中，雅黑原文是左/右对齐。
        src_font = TTFont(str(font_path))
        src_cmap = src_font.getBestCmap() or {}
        src_gs = src_font.getGlyphSet()
        latin_scale_i = cjk_scale_i
        if 0x48 in src_cmap and template_heights.get(0x48):
            pen = BoundsPen(src_gs)
            src_gs[src_cmap[0x48]].draw(pen)
            if pen.bounds:
                latin_scale_i = template_heights[0x48] / (pen.bounds[3] - pen.bounds[1])
        template_shifts = {}
        for i, cp in enumerate(lay["codes"]):
            if not (0xFF00 <= cp <= 0xFFEF or cp == 0x5F):
                continue
            gname = src_cmap.get(cp)
            if not gname:
                continue
            rect3 = glyph_bbox_rect(data, lay, i)
            if not rect3:
                continue
            pen = BoundsPen(src_gs)
            src_gs[gname].draw(pen)
            if not pen.bounds:
                continue
            sx = cjk_scale_i if 0xFF00 <= cp <= 0xFFEF else latin_scale_i
            target_cx = (rect3[0] + rect3[2]) * 0.5 * sc
            target_cy = (rect3[1] + rect3[3]) * 0.5 * sc
            src_cx = (pen.bounds[0] + pen.bounds[2]) * 0.5 * sx
            src_cy = -(pen.bounds[1] + pen.bounds[3]) * 0.5 * sx
            dx, dy = target_cx - src_cx, target_cy - src_cy
            if abs(dx) > 1.0 or abs(dy) > 1.0:
                template_shifts[cp] = (dx, dy)
        if template_shifts:
            print(f"  字形位移: {len(template_shifts)} 个（全角标点/下划线）")

        blob, st = bf.build_compacted_font(
            font_path,
            codes,
            weight,
            info["name"],
            flags=0x6000,
            nominal=256,
            ascent=ascent,
            descent=descent,
            leading=leading,
            template_advances={cp: adv_by_code[cp] for cp in codes if cp in adv_by_code},
            template_heights=template_heights,
            template_shifts=template_shifts,
            cjk_advance=cjk_advance,
            cjk_scale=cjk_scale_i,
        )
        compacted[tag["header_start"]] = (info["font_id"], blob)
        stats[str(info["font_id"])] = st

    # 重建 GFX：保留原头/其它标签，只替换字体标签
    header_end = tags[0]["header_start"]
    out = bytearray(data[:header_end])
    for tag in tags:
        if tag["code"] in (48, 75):
            font_id, blob = compacted[tag["header_start"]]
            body = struct.pack("<H", font_id) + blob
            out += struct.pack("<HI", (1005 << 6) | 0x3F, len(body))
            out += body
        else:
            out += data[tag["header_start"]: tag["body_start"] + tag["length"]]
    struct.pack_into("<I", out, 4, len(out))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(out)

    # 校验
    new_tags = bf.parse_gfx_tags(out)
    print(f"输出: {args.out} ({len(out):,} B), GFX version={out[3]}")
    print("标签:", [t["code"] for t in new_tags])
    for t in new_tags:
        if t["code"] == 1005:
            info = bf.parse_compacted(out, t["body_start"], t["length"])
            print(f"  1005 {info['name']} glyphs={info['num_glyphs']} "
                  f"nominal={info['nominal']}")
        if t["code"] == 56:
            print("  export:", parse_exports(out, t["body_start"]))

    report = {
        "template": str(args.template),
        "out": str(args.out),
        "gfx_version": out[3],
        "codes": len(codes),
        "metrics": {
            "em": em,
            "ascent": ascent,
            "descent": descent,
            "leading": leading,
            "cjk_advance": cjk_advance,
        },
        "tag_codes": [t["code"] for t in new_tags],
        "fonts": stats,
    }
    (args.out.parent / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"报告: {args.out.parent / 'report.json'}")


if __name__ == "__main__":
    main()
