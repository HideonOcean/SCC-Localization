#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从关卡 UMD 提取对白（Conversations / tempmap.xml）。

SCC 的关卡对白不在 loc-int.umd 的 .int 里，而在每个关卡 UMD 的
`maps/**.unr` 的 Conversations 对象中；unumd -out 会把它导出成
`tempmap.xml`（英文）和 `tempmap<lang>.xml`。

本脚本逐个 UMD 解包到临时目录，只保留 `tempmap.xml`，然后删除
临时资产（单关卡解包约 4 GB）。

用法
----
    python script\\extract_level_dialogues.py
    python script\\extract_level_dialogues.py --only 01_Market,02_Museum
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UMDS = Path(
    r"E:\SteamLibrary\steamapps\common\Tom Clancy's Splinter Cell Conviction\src\system\UMDS"
)
DEFAULT_UNUMD = ROOT / "tool/unumd/unumd.exe"
DEFAULT_OUT = ROOT / "localization/subtitles/ENG"
WORK = ROOT / "temp/level_dialogue_work"

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# 没有对白的纯流式/PEC 包，跳过
SKIP_PREFIX = ("Sparse.", "PEC-")


def main() -> None:
    ap = argparse.ArgumentParser(description="提取关卡 tempmap.xml 对白")
    ap.add_argument("--umds", type=Path, default=DEFAULT_UMDS)
    ap.add_argument("--unumd", type=Path, default=DEFAULT_UNUMD)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", default="", help="逗号分隔的 UMD 名（不含 .umd）")
    ap.add_argument("--keep-work", action="store_true", help="保留临时解包目录")
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    umds = []
    for p in sorted(args.umds.glob("*.umd")):
        if p.name.startswith(SKIP_PREFIX):
            continue
        if only and p.stem not in only:
            continue
        umds.append(p)
    print(f"待处理 {len(umds)} 个 UMD -> {args.out}")

    ok = failed = skipped = 0
    for p in umds:
        dst = args.out / f"{p.stem}.xml"
        if dst.exists() and not only:
            print(f"skip {p.stem}（已存在）")
            skipped += 1
            continue
        work = WORK / p.stem
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True, exist_ok=True)
        print(f"unpack {p.name} ...", flush=True)
        # unumd 使用 -path=... / -out=... 形式
        cmd = [str(args.unumd), f"-path={args.umds}", f"-out={work}", p.name]
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        src = work / "tempmap.xml"
        if r.returncode == 0 and src.exists():
            shutil.copyfile(src, dst)
            ok += 1
            print(f"  OK {dst} ({dst.stat().st_size:,} B)")
        elif r.returncode == 0:
            # 部分 UMD（menu/Conviction/T 系列）没有对白，属正常
            skipped += 1
            print(f"  -- {p.name} 没有 tempmap.xml（无对白）")
        else:
            failed += 1
            print(f"  FAIL {p.name}（exit {r.returncode}）")
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)

    print(f"完成：OK {ok}，跳过 {skipped}，失败 {failed}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
