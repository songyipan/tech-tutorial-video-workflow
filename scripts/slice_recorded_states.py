#!/usr/bin/env python3
"""Phase 4a (动态 60fps 模式): 自动检测 Chrome DevTools 录屏中的 #00ff00 绿色同步闪屏，
并行精切所有动态画面拍点并按 aligned_timeline.json 目标时长无缝循环为 1920x1080 @ 60fps 无音轨 MP4。

配合 html_deck_template.md 内置的 window.autoPlayStates(states, holdMs)：
- 每个状态切换前闪屏 120ms 纯绿 #00ff00；
- 本脚本按像素自动定位每一道绿帧（crop=2:2, g > 160 && g - r > 60），跳过入场过渡期（默认 +0.40s），
  截取纯净 60fps 持续微动画片段，并按 timeline 中对应 visual_event 的精确时长无缝循环/裁切。
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import pathlib
import subprocess
import sys


def detect_green_flashes(video_path: pathlib.Path, sample_fps: int = 30, min_gap_sec: float = 1.2) -> list[float]:
    """用 ffmpeg crop=2:2 采样像素，返回每次 #00ff00 绿色同步闪屏的结束时刻（秒）。"""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-vf", f"fps={sample_fps},crop=2:2:10:10",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    frame_bytes = 2 * 2 * 3
    n_frames = len(raw) // frame_bytes

    in_flash = False
    flash_ends: list[float] = []
    last_end = -999.0

    for idx in range(n_frames):
        off = idx * frame_bytes
        r, g, b = raw[off], raw[off + 1], raw[off + 2]
        is_green = (g > 160) and ((g - r) > 60) and ((g - b) > 40)
        t = idx / sample_fps
        if is_green:
            in_flash = True
        elif in_flash:
            in_flash = False
            if t - last_end >= min_gap_sec:
                flash_ends.append(round(t, 3))
                last_end = t
    return flash_ends


def probe_duration(path: pathlib.Path) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            text=True,
        ).strip()
    )


def render_one_clip(
    src_video: pathlib.Path,
    seg_start: float,
    seg_dur: float,
    target_dur: float,
    out_mp4: pathlib.Path,
    tmp_dir: pathlib.Path,
) -> tuple[str, float]:
    """从录屏中切出纯净循环块，并按 target_dur 无缝循环/裁切为 1920x1080 @ 60fps 无音轨 MP4。"""
    base_clip = tmp_dir / f"{out_mp4.stem}_base.mp4"
    # Step 1: 切出纯净 1920x1080@60fps 循环基底
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{seg_start:.3f}", "-t", f"{seg_dur:.3f}", "-i", str(src_video),
        "-an",
        "-vf", "scale=1920:1080:flags=lanczos,fps=60",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(base_clip),
    ], check=True)

    # Step 2: 无限流循环后精确裁到 target_dur（多留 0.15s 安全余量给转场）
    final_dur = round(target_dur + 0.15, 3)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-stream_loop", "-1", "-i", str(base_clip),
        "-t", f"{final_dur:.3f}", "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)
    return out_mp4.name, final_dur


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-slice green-flash Chrome DevTools screencast into 1080p60 loops")
    parser.add_argument("--video", type=pathlib.Path, required=True, help="Chrome DevTools 录制的 WebM/MP4 路径")
    parser.add_argument("--states", type=pathlib.Path, required=True, help="work/visual_states.json（与录屏顺序一一对应）")
    parser.add_argument("--timeline", type=pathlib.Path, required=True, help="work/aligned_timeline.json")
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("work/clips_ready"))
    parser.add_argument("--settle", type=float, default=0.45, help="绿帧结束后跳过入场过渡的秒数（默认 0.45s）")
    parser.add_argument("--tail-trim", type=float, default=0.20, help="下一道绿帧前预留裁切余量秒数（默认 0.20s）")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    states = json.loads(args.states.read_text(encoding="utf-8"))
    timeline = json.loads(args.timeline.read_text(encoding="utf-8"))

    # 统计每个 label 在 timeline 中需要的最长持续时长（支持同一状态复用）
    needed_dur: dict[str, float] = {}
    for ev in timeline.get("visual_events", []):
        lbl = ev["label"]
        d = float(ev.get("dur", ev["end"] - ev["start"]))
        needed_dur[lbl] = max(needed_dur.get(lbl, 0.0), d)

    flashes = detect_green_flashes(args.video)
    total_vid_dur = probe_duration(args.video)
    print(f"Detected {len(flashes)} green sync flashes in {args.video.name} (total {total_vid_dur:.2f}s); states={len(states)}")

    if len(flashes) != len(states):
        print(
            f"[ERROR] 绿帧数量 ({len(flashes)}) 与 visual_states 数量 ({len(states)}) 不一致！\n"
            f"检测到的绿帧时刻: {flashes}",
            file=sys.stderr,
        )
        sys.exit(1)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = args.out_dir.parent / "tmp_slice"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    tasks = []
    for i, item in enumerate(states):
        label = item[0]
        t_start = flashes[i] + args.settle
        t_end = (flashes[i + 1] - args.tail_trim) if (i + 1 < len(flashes)) else (total_vid_dur - 0.15)
        span = max(1.0, t_end - t_start)
        target = needed_dur.get(label, 5.0)
        tasks.append((label, t_start, span, target))

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [
            pool.submit(render_one_clip, args.video, ts, sp, tgt, args.out_dir / f"{lbl}.mp4", tmp_dir)
            for lbl, ts, sp, tgt in tasks
        ]
        for fut in concurrent.futures.as_completed(futs):
            name, dur = fut.result()
            print(f"  Ready: {name} ({dur:.2f}s)")

    print(f"OK: 全部 {len(tasks)} 段 1080p60 动态画面已切片就绪 -> {args.out_dir}")


if __name__ == "__main__":
    main()
