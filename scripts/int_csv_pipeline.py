#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SCC 文本 csv <-> .int 工作链（模仿 SCSC）。

目录：
    localization/txt/ENG/Localization/*.int   英文原版（含 DLC 键）
    localization/csv/CHS/Localization/*.csv   编辑面：Key,Source,Translation
    localization/txt/CHS/Localization/*.int   交付面（UTF-16LE + BOM）

规则：
* 以英文原版为基底（键最全）；
* 3DM 有该键（按出现序号对齐）→ 用 3DM；
* 3DM 缺失 → 官方繁体（只做 OpenCC 字符级 T→S）补齐；
* 仍缺 → 英文 + TODO；
* 同一文件里重复出现的键（MovieSubTitles 的 FRAME/TEXT 等）用
  `[Section].Key#N` 区分，保证 CSV 内无重复 Key。

命令：
    export-csv / export-int / deploy / coverage / verify / all
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "script"))

from analyze_locfonts import parse_font, parse_tags  # noqa: E402

XOR_KEY = 0xB7
FOOTER_SIZE = 20
BS = chr(92)

# 官方繁体缺少的 DLC 键：按同组模式补一条（已转简体）
MANUAL_FILL = {
    "[GameModeLastStand].SECRET LABS 3": "盐湖城, 犹他州 3",
}


def load_dlc_keys() -> set[str]:
    """DLC(Insurgency) 新增文本键：MapConfigurationDLC.xml 的 map/blackbox name。

    这些键仍会写进最终 .int（英文基底含它们），但在 CSV 编辑面拆到
    `csv/CHS/Insurgency/<同名>.csv`，基础 CSV 不再包含。
    """
    import xml.etree.ElementTree as ET

    path = ROOT / "localization/dlc/MapConfigurationDLC.xml"
    if not path.exists():
        print("警告：未找到 MapConfigurationDLC.xml，DLC 键不拆分")
        return set()
    root = ET.parse(path).getroot()
    return {
        e.get("name")
        for e in root.iter()
        if e.tag in ("map", "blackbox") and e.get("name")
    }


# ---------------------------------------------------------------- 基础工具
def rel_posix(name: str) -> str:
    return name.replace(BS, "/")


def secname(section: str) -> str:
    return section.strip().strip("[]")


def has_cjk(s: str) -> bool:
    return any("一" <= c <= "鿿" for c in s)


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] == b"\xff\xfe":
        return raw[2:].decode("utf-16-le")
    if raw[:2] == b"\xfe\xff":
        return raw[2:].decode("utf-16-be")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8")
    return raw.decode("utf-8", "replace")


def parse_rows(text: str):
    """按出现顺序返回 [section, key, value, occurrence]。"""
    section = ""
    counts = Counter()
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith((";", "//")):
            continue
        if s.startswith("[") and s.endswith("]"):
            section = s
            continue
        if "=" in s:
            key, value = s.split("=", 1)
            key = key.strip()
            occ = counts[(section, key)]
            counts[(section, key)] += 1
            rows.append((section, key, value, occ))
    return rows


def key_ids(rows) -> list[str]:
    totals = Counter((sec, key) for sec, key, _, _ in rows)
    out = []
    for sec, key, _, occ in rows:
        base = f"[{secname(sec)}].{key}" if sec else key
        out.append(base if totals[(sec, key)] == 1 else f"{base}#{occ + 1}")
    return out


def load_char_t2s() -> dict[str, str]:
    """只加载 OpenCC 的 TSCharacters（字符级），不用词组表。"""
    path = ROOT / "script/data/TSCharacters.txt"
    if not path.exists():
        print("警告：未找到 OpenCC TSCharacters.txt，繁转简退化为原样")
        return {}
    table = {}
    for line in path.read_text("utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        k, v = line.split("\t", 1)
        table[k] = v.split()[0]
    return table


def t2s_chars(text: str, table: dict[str, str]) -> str:
    return "".join(table.get(ch, ch) for ch in text)


def load_official(t2s: dict[str, str]) -> dict[str, dict[tuple[str, str, int], str]]:
    manifest = json.loads(
        (ROOT / "localization/official_cht/manifest.json").read_text("utf-8")
    )
    out = {}
    for e in manifest["entries"]:
        if e.get("kind") != "int" or not e.get("game_file"):
            continue
        rel = rel_posix(e["game_file"])
        text = read_text(ROOT / e["text_file"])
        rows = parse_rows(text)
        m = {}
        for sec, key, value, occ in rows:
            m[(sec, key, occ)] = t2s_chars(value, t2s)
        out[rel] = m
    return out


def load_3dm(rel: str) -> dict[tuple[str, str, int], str]:
    p = ROOT / "localization/3dm/int" / rel
    if not p.exists():
        return {}
    rows = parse_rows(read_text(p))
    return {(sec, key, occ): value for sec, key, value, occ in rows}


# ---------------------------------------------------------------- CSV
def cmd_export_csv() -> None:
    t2s = load_char_t2s()
    official = load_official(t2s)
    dlc_keys = load_dlc_keys()
    csv_root = ROOT / "localization/csv/CHS"
    eng_root = ROOT / "localization/txt/ENG"
    provenance = []
    stats = Counter()

    for eng_path in sorted(eng_root.rglob("*.int")):
        rel = eng_path.relative_to(eng_root).as_posix()
        text = read_text(eng_path)
        rows = parse_rows(text)
        ids = key_ids(rows)
        dm = load_3dm(rel)
        om = official.get(rel, {})
        base_rows = []
        dlc_rows = []
        for (sec, key, eng, occ), keyid in zip(rows, ids):
            if dm.get((sec, key, occ)):
                trans, src = dm[(sec, key, occ)], "3DM"
            elif keyid in MANUAL_FILL:
                trans, src = MANUAL_FILL[keyid], "manual"
            elif om.get((sec, key, occ)) and has_cjk(om[(sec, key, occ)]):
                trans, src = om[(sec, key, occ)], "official-CHT"
            elif not eng.strip():
                trans, src = "", "empty"
            elif eng.strip().isdigit():
                trans, src = eng, "number"
            else:
                trans, src = eng, "TODO:no-translation"
            scope = "Insurgency" if key in dlc_keys else "Localization"
            (dlc_rows if scope == "Insurgency" else base_rows).append(
                (keyid, eng, trans)
            )
            provenance.append((rel, keyid, src, scope))
            stats[src] += 1
            stats[f"scope:{scope}"] += 1

        # 同文件内 Key 必须唯一（基础 / DLC 分开检查）
        for label, out_rows in (("base", base_rows), ("dlc", dlc_rows)):
            keys = [r[0] for r in out_rows]
            if len(keys) != len(set(keys)):
                raise SystemExit(f"{label} CSV 内仍有重复 Key: {rel}")

        # 基础 CSV 始终写出（即使只有表头），DLC CSV 有内容才写
        base_out = csv_root / (rel[:-4] + ".csv")
        base_out.parent.mkdir(parents=True, exist_ok=True)
        with base_out.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Key", "Source", "Translation"])
            w.writerows(base_rows)

        rel_no_loc = Path(rel).relative_to("Localization").with_suffix(".csv")
        dlc_out = csv_root / "Insurgency" / rel_no_loc
        if dlc_rows:
            dlc_out.parent.mkdir(parents=True, exist_ok=True)
            with dlc_out.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["Key", "Source", "Translation"])
                w.writerows(dlc_rows)
        elif dlc_out.exists():
            dlc_out.unlink()

    prov = csv_root / "_provenance.csv"
    with prov.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["File", "Key", "SourceKind", "Scope"])
        w.writerows(provenance)

    print(json.dumps({
        "files": len(list(eng_root.rglob("*.int"))),
        "rows": sum(v for k, v in stats.items() if not k.startswith("scope:")),
        "provenance": {k: v for k, v in stats.items() if not k.startswith("scope:")},
        "scope": {k[6:]: v for k, v in stats.items() if k.startswith("scope:")},
        "dlc_keys": len(dlc_keys),
    }, ensure_ascii=False, indent=2))


def apply_text(text: str, mapping: dict[str, str]) -> str:
    section = ""
    counts = Counter()
    totals = Counter()
    rows = parse_rows(text)
    for sec, key, _, _ in rows:
        totals[(sec, key)] += 1

    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
            out.append(line)
            continue
        if "=" in line and not s.startswith((";", "//")):
            key, value = line.split("=", 1)
            k = key.strip()
            occ = counts[(section, k)]
            counts[(section, k)] += 1
            base = f"[{secname(section)}].{k}" if section else k
            keyid = base if totals[(section, k)] == 1 else f"{base}#{occ + 1}"
            if keyid in mapping:
                out.append(f"{key}={mapping[keyid]}")
                continue
        out.append(line)
    return "\r\n".join(out)


def cmd_export_int() -> None:
    csv_root = ROOT / "localization/csv/CHS"
    eng_root = ROOT / "localization/txt/ENG"
    out_root = ROOT / "localization/txt/CHS"
    n = 0
    for eng_path in sorted(eng_root.rglob("*.int")):
        rel = eng_path.relative_to(eng_root).as_posix()
        rel_no_loc = Path(rel).relative_to("Localization")
        base_csv = csv_root / "Localization" / rel_no_loc.with_suffix(".csv")
        dlc_csv = csv_root / "Insurgency" / rel_no_loc.with_suffix(".csv")
        mapping: dict[str, str] = {}
        for csv_path in (base_csv, dlc_csv):
            if not csv_path.exists():
                continue
            with csv_path.open(encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != ["Key", "Source", "Translation"]:
                    raise SystemExit(f"CSV 列不匹配: {csv_path}")
                for row in reader:
                    if row["Key"] in mapping:
                        raise SystemExit(
                            f"Key 在基础/DLC CSV 重复: {row['Key']} ({csv_path})"
                        )
                    mapping[row["Key"]] = row["Translation"]
        text = apply_text(read_text(eng_path), mapping)
        out_path = out_root / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
        n += 1
    print(f"exported {n} .int")


def _read_csv_map(path: Path) -> dict[str, tuple[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["Key", "Source", "Translation"]:
            raise SystemExit(f"CSV 列不匹配: {path}")
        out = {}
        for row in reader:
            if row["Key"] in out:
                raise SystemExit(f"CSV 内重复 Key: {path} {row['Key']}")
            out[row["Key"]] = (row["Source"], row["Translation"])
        return out


def cmd_verify() -> None:
    csv_root = ROOT / "localization/csv/CHS"
    eng_root = ROOT / "localization/txt/ENG"
    bad = 0
    base_rows = dlc_rows = dialogue_rows = 0
    base_files = dlc_files = dialogue_files = 0

    for eng_path in sorted(eng_root.rglob("*.int")):
        rel = eng_path.relative_to(eng_root).as_posix()
        rel_no_loc = Path(rel).relative_to("Localization")
        base_csv = csv_root / "Localization" / rel_no_loc.with_suffix(".csv")
        dlc_csv = csv_root / "Insurgency" / rel_no_loc.with_suffix(".csv")
        base = _read_csv_map(base_csv) if base_csv.exists() else {}
        dlc = _read_csv_map(dlc_csv) if dlc_csv.exists() else {}
        if base_csv.exists():
            base_files += 1
            base_rows += len(base)
        if dlc_csv.exists():
            dlc_files += 1
            dlc_rows += len(dlc)

        rows = parse_rows(read_text(eng_path))
        expected = set(key_ids(rows))
        got = set(base) | set(dlc)
        if expected != got:
            missing = sorted(expected - got)
            extra = sorted(got - expected)
            print(f"键不匹配 {rel}: missing={missing[:8]} extra={extra[:8]}")
            bad += 1
        overlap = set(base) & set(dlc)
        if overlap:
            print(f"基础/DLC 重复 {rel}: {sorted(overlap)[:8]}")
            bad += 1

    # 对白 CSV（Conversations/）单独检查 3 列与唯一 Key
    conv_roots = [csv_root / "Conversations", csv_root / "Insurgency" / "Conversations"]
    for conv_root in conv_roots:
        if not conv_root.exists():
            continue
        for p in sorted(conv_root.rglob("*.csv")):
            if p.name.startswith("_"):
                continue
            mapping = _read_csv_map(p)
            dialogue_files += 1
            dialogue_rows += len(mapping)

    print(
        f"base files={base_files} rows={base_rows}；"
        f"Insurgency files={dlc_files} rows={dlc_rows}；"
        f"Conversations files={dialogue_files} rows={dialogue_rows}；bad={bad}"
    )
    if bad:
        raise SystemExit(1)


def cmd_export_3dm() -> None:
    """仅 3DM 文本：英文基底按 3DM 键回填，缺失/ DLC 保持英文。"""
    src_update = ROOT / "temp/loose_update/update"
    dst_root = ROOT / "temp/loose_update_3dm"
    if dst_root.exists():
        shutil.rmtree(dst_root)
    shutil.copytree(src_update, dst_root / "update")
    dst_loc = dst_root / "update/data/Localization"
    eng_root = ROOT / "localization/txt/ENG"
    stats = Counter()
    n = 0
    for eng_path in sorted(eng_root.rglob("*.int")):
        rel = eng_path.relative_to(eng_root).as_posix()
        rows = parse_rows(read_text(eng_path))
        dm = load_3dm(rel)
        ids = key_ids(rows)
        for sec, key, eng, occ in rows:
            stats["3DM" if dm.get((sec, key, occ)) else "English"] += 1
        mapping = {}
        for (sec, key, eng, occ), keyid in zip(rows, ids):
            if dm.get((sec, key, occ)):
                mapping[keyid] = dm[(sec, key, occ)]
        text = apply_text(read_text(eng_path), mapping)
        out_path = dst_loc / Path(rel).relative_to("Localization")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
        n += 1
    print(f"3DM-only: {n} .int -> {dst_root/'update/data/Localization'}")
    print("rows:", dict(stats))


def cmd_deploy() -> None:
    src = ROOT / "localization/txt/CHS/Localization"
    dst = ROOT / "temp/loose_update/update/data/Localization"
    if not src.exists():
        raise SystemExit("先运行 export-int")
    n = 0
    for p in sorted(src.rglob("*.int")):
        rel = p.relative_to(src)
        q = dst / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, q)
        n += 1
    print(f"deployed {n} .int -> {dst}")


# ---------------------------------------------------------------- 字体覆盖
def font_codes() -> set[int]:
    data = (ROOT / "package/3dm/gfx/Flash/Ingame/LocFonts.gfx").read_bytes()
    codes: set[int] = set()
    for code, start, length in parse_tags(data):
        if code in (48, 75):
            info = parse_font(data, start)
            n = info["glyphs"]
            off = info["code_table_offset"]
            codes.update(struct.unpack_from(f"<{n}H", data, off))
    return codes


def cmd_coverage() -> None:
    codes = font_codes()
    used: dict[int, list[str]] = {}
    for p in sorted((ROOT / "localization/txt/CHS/Localization").rglob("*.int")):
        text = read_text(p)
        for ch in text:
            if ord(ch) > 0x7F:
                used.setdefault(ord(ch), []).append(p.name)
    missing = {c: v for c, v in used.items() if c not in codes}
    print(f"字体码位 {len(codes)}；译文非 ASCII {len(used)}；缺字 {len(missing)}")
    for c, files in sorted(missing.items()):
        print(f"U+{c:04X} {chr(c)}  {', '.join(sorted(set(files))[:4])}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=[
        "export-csv", "export-int", "export-3dm", "deploy", "coverage", "verify", "all"
    ])
    args = ap.parse_args()
    if args.command == "export-csv":
        cmd_export_csv()
    elif args.command == "export-int":
        cmd_export_int()
    elif args.command == "export-3dm":
        cmd_export_3dm()
    elif args.command == "deploy":
        cmd_deploy()
    elif args.command == "coverage":
        cmd_coverage()
    elif args.command == "verify":
        cmd_verify()
    else:
        cmd_export_csv()
        cmd_export_int()
        cmd_verify()
        cmd_deploy()


if __name__ == "__main__":
    main()
