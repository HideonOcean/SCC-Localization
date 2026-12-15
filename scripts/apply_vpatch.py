#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 VPatch(VPAT) 数据把 3DM patch.exe 的 19 个关卡补丁应用到原版 UMD 副本。

背景
----
3DM 的 `patch.exe` 是 UPX + VPatch 运行时，overlay 里是标准的 VPatch
(VPAT, MD5 模式) 数据。VPatch 格式（Koen van de Sande, NSIS Contrib）：
    magic "VPAT"
    u32 patches（bit31=MD5 模式；低 24 位数量）
    每个 patch:
        u32 patch_blocks
        16B source_md5
        16B dest_md5
        u32 patch_size
        patch_blocks 条指令:
            1/2/3 = 从源文件复制：u8/u16/u32 长度 + u32 源偏移
            5/6/7 = 从补丁读取字面量：u8/u16/u32 长度 + 数据
            255   = 8B FILETIME（忽略）
输出按 dest_md5 校验。

用法
----
    python script\\apply_vpatch.py `
        --patch tool\\3dm-patch\\patch.exe `
        --umds "E:\\...\\src\\system\\UMDS" `
        --out temp\\3dm\\maps_patched

不执行 patch.exe，只读取它的 overlay 数据。
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def find_vpat(data: bytes) -> int:
    # patch.exe 里既有运行时字符串 "VPAT"，也有真正的 overlay 头；
    # 选择后面跟 MD5 模式、数量合理的那个。
    cand = []
    pos = 0
    while True:
        off = data.find(b"VPAT", pos)
        if off < 0:
            break
        if off + 8 <= len(data):
            v = struct.unpack_from("<I", data, off + 4)[0]
            if (v & 0x80000000) and 0 < (v & 0x00FFFFFF) < 0x10000:
                cand.append(off)
        pos = off + 1
    if cand:
        return cand[0]
    if data[:4] == b"VPAT":
        return 0
    if len(data) >= 4:
        ptr = struct.unpack_from("<I", data, len(data) - 4)[0]
        if data[ptr : ptr + 4] == b"VPAT":
            return ptr
    raise SystemExit("找不到 VPAT 数据")


def md5_file(path: Path) -> bytes:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.digest()


def main() -> None:
    ap = argparse.ArgumentParser(description="应用 3DM patch.exe 的 VPAT 补丁到 UMD 副本")
    ap.add_argument("--patch", type=Path, default=Path("tool/3dm-patch/patch.exe"))
    ap.add_argument(
        "--umds",
        type=Path,
        default=Path(
            r"E:\SteamLibrary\steamapps\common\Tom Clancy's Splinter Cell Conviction\src\system\UMDS"
        ),
    )
    ap.add_argument("--out", type=Path, default=Path("temp/3dm/maps_patched"))
    args = ap.parse_args()

    data = args.patch.read_bytes()
    pos = find_vpat(data) + 4
    patches = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    md5_mode = bool(patches & 0x80000000)
    patches &= 0x00FFFFFF
    print(f"VPAT @ {find_vpat(data):#x}，MD5={md5_mode}，patches={patches}")
    if not md5_mode:
        raise SystemExit("只支持 MD5 模式")

    # 原版 UMD 的 MD5 -> 文件
    sources: dict[bytes, Path] = {}
    for p in sorted(args.umds.glob("*.umd")):
        sources.setdefault(md5_file(p), p)
    print(f"原版 UMD: {len(sources)} 个")

    args.out.mkdir(parents=True, exist_ok=True)
    ok = failed = 0
    for idx in range(patches):
        (blocks,) = struct.unpack_from("<I", data, pos)
        pos += 4
        src_md5 = data[pos : pos + 16]
        pos += 16
        dst_md5 = data[pos : pos + 16]
        pos += 16
        (patch_size,) = struct.unpack_from("<I", data, pos)
        pos += 4
        start = pos
        src = sources.get(src_md5)
        if not src:
            print(f"[{idx}] 找不到源文件，跳过（src={src_md5.hex()}）")
            pos = start + patch_size
            failed += 1
            continue

        out = bytearray()
        for _ in range(blocks):
            btype = data[pos]
            pos += 1
            if btype in (1, 2, 3):
                if btype == 1:
                    size = data[pos]
                    pos += 1
                elif btype == 2:
                    size = struct.unpack_from("<H", data, pos)[0]
                    pos += 2
                else:
                    size = struct.unpack_from("<I", data, pos)[0]
                    pos += 4
                (off,) = struct.unpack_from("<I", data, pos)
                pos += 4
                with src.open("rb") as f:
                    f.seek(off)
                    out += f.read(size)
            elif btype in (5, 6, 7):
                if btype == 5:
                    size = data[pos]
                    pos += 1
                elif btype == 6:
                    size = struct.unpack_from("<H", data, pos)[0]
                    pos += 2
                else:
                    size = struct.unpack_from("<I", data, pos)[0]
                    pos += 4
                out += data[pos : pos + size]
                pos += size
            elif btype == 255:
                pos += 8
            else:
                raise SystemExit(f"[{idx}] 未知块类型 {btype} @ {pos - 1:#x}")

        if pos != start + patch_size:
            print(f"[{idx}] 警告：指令结束 {pos:#x} != patch_size 结束 {start + patch_size:#x}")
            pos = start + patch_size

        got = hashlib.md5(out).digest()
        if got != dst_md5:
            print(f"[{idx}] FAIL {src.stem}: md5 {got.hex()} != {dst_md5.hex()}")
            failed += 1
            continue
        dst = args.out / src.name
        dst.write_bytes(out)
        ok += 1
        print(f"[{idx}] OK {src.name} -> {len(out):,} B")

    print(f"完成：OK {ok}，失败 {failed} -> {args.out}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
