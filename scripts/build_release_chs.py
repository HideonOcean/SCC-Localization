#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构建 out/CHS 发布包：只放游戏运行所需文件。

包含
----
    src/system/dinput8.dll                     Ultimate ASI Loader（由 zip version.dll 改名）
    src/system/version.dll                     Xidi 代理（由 zip dinput8.dll 改名）
    src/system/Xidi.32.dll                     Xidi 主体
    src/system/Xidi.ini                        Xidi 配置
    src/system/scripts/SplinterCellConviction.FusionFix.asi
    src/system/scripts/SplinterCellConviction.FusionFix.ini
    src/system/update/**                       FusionFix 自带 update + 我们的汉化 update

不含
----
    任何文档、脚本、工具、temp 产物

用法
----
    python script/build_release_chs.py --force

部署（手动）
------------
    把 out/CHS 下的 src 目录合并到游戏根目录：
        <游戏>\src\system\...
    游戏语言设为 English / int；原版 loc-int.umd 不需要改动。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

# 实测结论（BUG-029）：FusionFix zip 里的两个代理 DLL 必须在部署时交换文件名：
#   zip version.dll (5,418,336 B) = Ultimate ASI Loader -> 输出 dinput8.dll
#   zip dinput8.dll (157,696 B)   = Xidi 代理          -> 输出 version.dll
#   Xidi.32.dll / Xidi.ini 原样保留。
# 不交换时：本机 version.dll 形式不加载 ASI，dinput8 形式也不加载 Xidi，
# 汉化 / 宽屏 / 手柄全部不生效。交换后三者同时正常（游戏内实测）。
# 注意：conviction_game.exe 由 SecuROM 保护（.bind，.text 熵 8.0），
# 磁盘上的导入表不可作为判断依据，以游戏内结果为准。
FF_REQUIRED = [
    "src/system/version.dll",      # UAL 二进制
    "src/system/dinput8.dll",      # Xidi 代理
    "src/system/Xidi.32.dll",      # Xidi 主体
    "src/system/Xidi.ini",         # Xidi 配置
    "src/system/scripts/SplinterCellConviction.FusionFix.asi",
    "src/system/scripts/SplinterCellConviction.FusionFix.ini",
]
RENAME = {
    "src/system/version.dll": "src/system/dinput8.dll",   # UAL -> dinput8
    "src/system/dinput8.dll": "src/system/version.dll",   # Xidi 代理 -> version
}


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def main() -> None:
    root = project_root()
    parser = argparse.ArgumentParser(description="构建 out/CHS 发布包")
    parser.add_argument(
        "--fusionfix-zip",
        type=Path,
        default=root / "backup/SplinterCellConviction.FusionFix.zip",
    )
    parser.add_argument(
        "--localization",
        type=Path,
        default=root / "temp/loose_update/update",
        help="extract_3dm_loc.py 生成的 update 目录",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=root / "out/CHS",
    )
    parser.add_argument(
        "--with-xidi",
        action="store_true",
        help="已废弃：Xidi 现在始终打包（代理改名为 version.dll）",
    )
    parser.add_argument("--force", action="store_true", help="允许覆盖非空 out/CHS")
    parser.add_argument(
        "--font",
        type=Path,
        default=None,
        help="可选：用指定 LocFonts.gfx 替换发布包内的 3DM 字体（需 GFX 9）",
    )
    parser.add_argument(
        "--asi",
        type=Path,
        default=None,
        help="可选：用指定 FusionFix ASI 替换 zip 内的版本（测试新修复）",
    )
    args = parser.parse_args()
    if args.with_xidi:
        print("提示：--with-xidi 已无作用；Xidi 代理固定输出为 version.dll。")

    out = args.out.resolve()
    if out.exists() and any(out.iterdir()) and not args.force:
        raise SystemExit(f"{out} 非空；加 --force 覆盖")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    if not args.localization.exists():
        print("未找到松散文件，先运行 extract_3dm_loc.py ...")
        subprocess.run(
            [sys.executable, str(root / "script/extract_3dm_loc.py")], check=True
        )

    ff_zip = args.fusionfix_zip.resolve()
    if not ff_zip.exists():
        raise SystemExit(f"找不到 FusionFix zip: {ff_zip}")

    written: list[tuple[str, int]] = []
    with zipfile.ZipFile(ff_zip) as z:
        names = z.namelist()
        for name in FF_REQUIRED:
            if name not in names:
                raise SystemExit(f"FusionFix zip 缺少: {name}")
            data = z.read(name)
            out_name = RENAME.get(name, name)
            dst = out / out_name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            written.append((out_name, len(data)))

        # FusionFix 的 update 目录整体保留（含 Blacklist 控件/序列、菜单 GFX 等）
        for name in names:
            if not name.startswith("src/system/update/") or name.endswith("/"):
                continue
            data = z.read(name)
            dst = out / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            written.append((name, len(data)))

    # 我们的汉化 update（覆盖/补充 FusionFix update 中的同路径文件）
    loc_root = args.localization.resolve()
    for src in sorted(loc_root.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(loc_root)
        dst = out / "src/system/update" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        written.append((f"src/system/update/{rel.as_posix()}", src.stat().st_size))

    # 可选：用指定的 FusionFix ASI 替换 zip 内版本（例如 CI 构建含 DLC 修复）
    if args.asi:
        asi_src = args.asi.resolve()
        if not asi_src.exists():
            raise SystemExit(f"找不到 ASI: {asi_src}")
        rel = "src/system/scripts/SplinterCellConviction.FusionFix.asi"
        dst = out / rel
        if not dst.exists():
            raise SystemExit("FusionFix zip 内没有 ASI，无法替换")
        shutil.copyfile(asi_src, dst)
        written = [(p, s) for p, s in written if p != rel]
        written.append((rel, dst.stat().st_size))
        print(f"ASI: 使用 {asi_src} ({dst.stat().st_size:,} B)")

    # 可选：用重建的 LocFonts.gfx 替换 3DM 字体（默认仍用 3DM）
    if args.font:
        font_src = args.font.resolve()
        if not font_src.exists():
            raise SystemExit(f"找不到字体: {font_src}")
        head = font_src.read_bytes()[:4]
        if head[:3] != b"GFX":
            raise SystemExit(f"不是 GFX 文件: {font_src}")
        if head[3] != 9:
            print(f"警告：字体 GFX 版本 {head[3]}，SCC 需要 GFX 9")
        rel = "src/system/update/data/Flash/Ingame/LocFonts.gfx"
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(font_src, dst)
        written = [(p, s) for p, s in written if p != rel]
        written.append((rel, dst.stat().st_size))
        print(f"字体: 使用 {font_src} ({dst.stat().st_size:,} B)")

    # 关键文件校验
    checks = [
        "src/system/dinput8.dll",
        "src/system/version.dll",
        "src/system/Xidi.32.dll",
        "src/system/scripts/SplinterCellConviction.FusionFix.asi",
        "src/system/update/data/Localization/Menus.int",
        "src/system/update/data/Flash/Ingame/LocFonts.gfx",
    ]
    for rel in checks:
        if not (out / rel).exists():
            raise SystemExit(f"发布包缺少关键文件: {rel}")
    # 交换后：dinput8 = UAL（约 5.4 MB），version = Xidi 代理（约 154 KB）
    if (out / "src/system/dinput8.dll").stat().st_size < 5_000_000:
        raise SystemExit("dinput8.dll 不是 Ultimate ASI Loader（大小异常）")
    if (out / "src/system/version.dll").stat().st_size > 1_000_000:
        raise SystemExit("version.dll 不是 Xidi 代理（大小异常）")

    total = sum(size for _, size in written)
    manifest = {
        "files": len(written),
        "bytes": total,
        "asi_loader": "dinput8.dll (Ultimate ASI Loader, renamed from zip version.dll)",
        "xidi_proxy": "version.dll (renamed from zip dinput8.dll) + Xidi.32.dll",
        "font": str(args.font.resolve()) if args.font else "3DM LocFonts.gfx",
        "asi": str(args.asi.resolve()) if args.asi else "FusionFix zip",
        "with_xidi": True,
        "entries": [{"path": p, "size": s} for p, s in written],
    }
    (root / "temp/release_chs_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 定稿校验清单：与 out/CHS 同级，不放进发布包内
    sha_lines = []
    for p in sorted(out.rglob("*")):
        if p.is_file():
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            sha_lines.append(f"{digest}  {p.relative_to(out).as_posix()}")
    (out.parent / f"{out.name}_SHA256.txt").write_text(
        "\n".join(sha_lines) + "\n", encoding="utf-8"
    )

    print(f"发布包: {out}")
    print(f"文件数: {len(written)}，总大小: {total:,} B")
    print("关键文件:")
    for rel in checks:
        print(f"  OK  {rel} ({(out / rel).stat().st_size:,} B)")
    print("ASI loader : dinput8.dll（zip version.dll / UAL 改名）")
    print("Xidi 代理  : version.dll（zip dinput8.dll 改名，加载 Xidi.32.dll）")


if __name__ == "__main__":
    main()
