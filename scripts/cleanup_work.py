#!/usr/bin/env python3
"""Phase 6 磁盘瘦身：安全清理渲染中间文件，同时严密保护 Editroom 工程引用素材与文本原稿。

两种模式：
- --stage pre-export ：导出前安全清理（仅删除 tmp_slice* / clips_ready* / 单句音频切片 *_c*.wav / *_fullnorm.wav，
                       保留 clips_subbed/、*_clean.wav、sfx/、json、srt，完全不影响 Editroom 当前工程！）
- --stage post-export：导出最终 MP4 后深度瘦身（清空 work/ 内所有大体积音视频中间目录，仅保留 json/asr 等极小元数据）。
"""

from __future__ import annotations

import argparse
import pathlib
import shutil


def dir_bytes(path: pathlib.Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def remove_target(path: pathlib.Path, dry_run: bool) -> int:
    if not path.exists():
        return 0
    sz = dir_bytes(path)
    if dry_run:
        print(f"  [DRY-RUN] would delete {path} ({sz / 1048576:.1f} MB)")
    else:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        print(f"  Deleted {path} ({sz / 1048576:.1f} MB)")
    return sz


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean temporary render caches in work/ safely")
    parser.add_argument("--work-dir", type=pathlib.Path, required=True, help="项目 work/ 目录路径")
    parser.add_argument("--stage", choices=["pre-export", "post-export"], default="pre-export")
    parser.add_argument("--dry-run", action="store_true", help="只预览将被删除的文件和体积，不真正删除")
    args = parser.parse_args()

    w = args.work_dir
    if not w.exists():
        raise SystemExit(f"目录不存在: {w}")

    freed = 0
    # 1. pre-export & post-export 都可安全清理的废弃中间物
    for pat in ("tmp_slice*", "clips_ready", "clips_ready_v2", "slides_png"):
        for p in sorted(w.glob(pat)):
            freed += remove_target(p, args.dry_run)

    ac = w / "audio_clean"
    if ac.exists():
        for p in sorted(ac.iterdir()):
            if args.stage == "post-export" or not p.name.endswith("_clean.wav"):
                freed += remove_target(p, args.dry_run)

    # 2. post-export 才清理 Editroom 引用的渲染视频/体检 MP3
    if args.stage == "post-export":
        for name in ("clips_subbed", "inspect", "sfx"):
            freed += remove_target(w / name, args.dry_run)

    action = "预计可释放" if args.dry_run else "已释放"
    print(f"OK ({args.stage}): {action} {freed / 1048576:.1f} MB")


if __name__ == "__main__":
    main()
