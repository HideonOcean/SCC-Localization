#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 3DM《细胞分裂5：断罪》汉化包中提取 loc-int.um 的全部条目。

原理
----
* loc-int.um 是 Lead 引擎的 EPCK 容器；`unumd -unpack` 解压后得到的是
  “整包载荷”，不是普通 UMD 文件列表（直接 `unumd -out=...` 会报
  `Serialized FString is not null-terminated`）。
* Conviction 的载荷在解压后仍逐字节 XOR 0xB7。
* 载荷尾部 20 字节是目录脚注：
      校验(4) | 目录偏移(4) | 解压总大小(4) | 版本(4) | 校验(4)
  目录从“目录偏移 + 2”开始，逐条为：
      u8 名称长度(含结尾 \0) | 名称 | u32 偏移 | u32 大小 | u32 标志
  条目偏移相对解压载荷起点；87 个条目正好排到脚注前。
* .int 文本条目按自身 BOM 解码（UTF-16LE/BE、UTF-8，否则 GB18030）。

输出
----
    package/3dm/gfx/...                 二进制资源（含中文字体 LocFonts.gfx）
    localization/3dm/int/...            UTF-8 文本，便于阅读与校对
    localization/3dm/manifest.json      条目清单（名称/偏移/大小/编码/SHA1）
    temp/3dm/loc-int.contents/          逐字节原始条目
    temp/loose_update/update/data/...   可直接并入 FusionFix 的松散文件目录

用法
----
    python script/extract_3dm_loc.py
    python script/extract_3dm_loc.py --src package/3dm/loc-int.um

依赖
----
    tool/unumd/unumd.exe（Gildor 的 UMD Unpacker）
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

XOR_KEY = 0xB7
FOOTER_SIZE = 20


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def decode_int(raw: bytes) -> tuple[str, str]:
    """返回 (文本, 编码名)。BOM 会被去掉，换行保持原样。"""
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", "replace"), "utf-16-le"
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "replace"), "utf-16-be"
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace"), "utf-8-sig"
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1"), "latin-1"


def parse_directory(payload: bytes) -> list[dict]:
    if len(payload) < FOOTER_SIZE:
        raise ValueError("载荷过短，不是 EPCK 解压结果")

    dir_offset = int.from_bytes(payload[-16:-12], "little")
    total_size = int.from_bytes(payload[-12:-8], "little")
    if total_size != len(payload):
        raise ValueError(f"脚注总大小 {total_size} 与实际 {len(payload)} 不符")
    if not (0 < dir_offset < len(payload) - FOOTER_SIZE):
        raise ValueError(f"目录偏移非法: {dir_offset}")

    entries: list[dict] = []
    pos = dir_offset + 2  # 目录首 2 字节是版本/哈希，不是条目数
    end = len(payload) - FOOTER_SIZE
    while pos < end:
        name_len = payload[pos]
        pos += 1
        if name_len == 0 or pos + name_len + 12 > end:
            raise ValueError(f"目录条目解析失败: pos={pos}, len={name_len}")
        name = payload[pos : pos + name_len - 1].decode("latin-1")
        pos += name_len
        offset = int.from_bytes(payload[pos : pos + 4], "little")
        size = int.from_bytes(payload[pos + 4 : pos + 8], "little")
        flags = int.from_bytes(payload[pos + 8 : pos + 12], "little")
        pos += 12
        if offset + size > dir_offset:
            raise ValueError(f"条目越界: {name} {offset}+{size} > {dir_offset}")
        entries.append(
            {"name": name, "offset": offset, "size": size, "flags": flags}
        )
    if pos != end:
        raise ValueError(f"目录未对齐: pos={pos}, end={end}")
    return entries


def unpack_package(unumd: Path, src: Path, work: Path) -> bytes:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    # unumd 只扫描 *.umd；3DM 的原名是 loc-int.um，先复制成临时 .umd。
    staged = work / "loc-int-3dm.umd"
    shutil.copyfile(src, staged)
    out = work / "out"
    cmd = [
        str(unumd),
        "-unpack",
        f"-path={work}",
        f"-out={out}",
        staged.name,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout + proc.stderr)
        raise SystemExit(f"unumd 解压失败，退出码 {proc.returncode}")

    raw_path = out / staged.name
    if not raw_path.exists():
        raise SystemExit(f"未找到 unumd 输出: {raw_path}")
    raw = raw_path.read_bytes()
    payload = bytes(b ^ XOR_KEY for b in raw)
    if payload[:2] not in (b"\xff\xfe", b"\xfe\xff") and not payload[:1] == b"[":
        raise SystemExit("XOR 后未识别到文本/BOM，请确认这是 Conviction 的 loc 包")
    return payload


def main() -> None:
    root = project_root()
    parser = argparse.ArgumentParser(description="提取 3DM loc-int.um 的全部条目")
    parser.add_argument(
        "--src",
        type=Path,
        default=root / "package/3dm/loc-int.um",
        help="3DM 汉化包的 loc-int.um（默认 package/3dm/loc-int.um）",
    )
    args = parser.parse_args()
    src = args.src.resolve()
    if not src.exists():
        raise SystemExit(f"找不到源文件: {src}")

    unumd = root / "tool/unumd/unumd.exe"
    if not unumd.exists():
        raise SystemExit(f"找不到 unumd: {unumd}")

    work = root / "temp/3dm/extract_work"
    payload = unpack_package(unumd, src, work)
    entries = parse_directory(payload)

    raw_root = root / "temp/3dm/loc-int.contents"
    gfx_root = root / "package/3dm/gfx"
    text_root = root / "localization/3dm/int"
    update_root = root / "temp/loose_update/update/data"
    for p in (raw_root, gfx_root, text_root, update_root):
        p.mkdir(parents=True, exist_ok=True)

    encodings: Counter[str] = Counter()
    manifest_entries = []
    for entry in entries:
        name: str = entry["name"]
        raw = payload[entry["offset"] : entry["offset"] + entry["size"]]
        rel = Path(*name.replace("\\", "/").split("/"))

        raw_path = raw_root / rel
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(raw)

        # FusionFix 松散文件：update/<相对游戏根目录的路径>。
        # loc-int.um 的条目名是 data 目录内路径，落盘即 update/data/<name>。
        upd_path = update_root / rel
        upd_path.parent.mkdir(parents=True, exist_ok=True)
        upd_path.write_bytes(raw)

        item = {
            "name": name,
            "offset": entry["offset"],
            "size": entry["size"],
            "sha1": hashlib.sha1(raw).hexdigest(),
        }
        if name.lower().endswith(".int"):
            text, enc = decode_int(raw)
            encodings[enc] += 1
            text_path = text_root / rel
            text_path.parent.mkdir(parents=True, exist_ok=True)
            text_path.write_text(text, encoding="utf-8", newline="")
            item["encoding"] = enc
            item["text"] = str(text_path.relative_to(root)).replace("\\", "/")
        else:
            gfx_path = gfx_root / rel
            gfx_path.parent.mkdir(parents=True, exist_ok=True)
            gfx_path.write_bytes(raw)
            item["binary"] = str(gfx_path.relative_to(root)).replace("\\", "/")
        manifest_entries.append(item)

    manifest = {
        "source": str(src.relative_to(root)).replace("\\", "/"),
        "source_sha1": hashlib.sha1(src.read_bytes()).hexdigest(),
        "entry_count": len(entries),
        "encodings": dict(encodings),
        "entries": manifest_entries,
    }
    manifest_path = root / "localization/3dm/manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"条目数: {len(entries)}")
    print(f"文本编码: {dict(encodings)}")
    print(f"文本输出: {text_root}")
    print(f"二进制输出: {gfx_root}")
    print(f"松散文件: {update_root}")
    print(f"清单: {manifest_path}")


if __name__ == "__main__":
    main()
