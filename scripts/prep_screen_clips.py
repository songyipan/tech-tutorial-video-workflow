#!/usr/bin/env python3
"""Phase 4b: 精裁开头露脸视频并预处理静音 1080p60 录屏片段（全部 -an 剥离音轨避免覆盖 Editroom A1），
同时可自动抽取 1 张 1920x1080 高清封面图 PNG。

clips.json 示例：
{
  "bg_color": "#fdf8ee",
  "intro": {
    "src": "开头真人.mp4",
    "start": 2.68,
    "end": 12.50,
    "crop_box": [122, 106, 2104, 1184]
  },
  "recordings": [
    {"label": "rec_seg1", "src": "录屏/第一段-录屏.mov", "start": 0.0, "end": 8.05}
  ],
  "cover_src": "work/clips_ready/s00_b1.mp4",
  "cover_out": "06_Skill_封面.png"
}
注：intro 也兼容旧式居中比例裁剪 `"crop": 0.92`；默认强制 `-an` 剥音（人声统一走 A1 轨）。
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description="Prep silent video-only 1080p60 intro, recordings, and cover PNG")
    parser.add_argument("--plan", type=pathlib.Path, default=pathlib.Path("work/aligned_timeline.json"))
    parser.add_argument("--clips", type=pathlib.Path, required=True)
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("work/clips_ready"))
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    cfg = json.loads(args.clips.read_text(encoding="utf-8"))
    bg_color = str(cfg.get("bg_color", "#fdf8ee"))
    ev_dur = {e["label"]: float(e.get("dur", e["end"] - e["start"])) for e in plan.get("visual_events", [])}
    args.out_dir.mkdir(parents=True, exist_ok=True)

    intro = cfg.get("intro")
    if intro:
        if "crop_box" in intro and intro["crop_box"]:
            x, y, w, h = intro["crop_box"]
            crop_vf = f"crop={int(w)}:{int(h)}:{int(x)}:{int(y)}"
        else:
            c = float(intro.get("crop", 0.92))
            crop_vf = f"crop=iw*{c}:ih*{c}"
        dst = args.out_dir / "00_intro_clean.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", str(intro["start"]), "-to", str(intro["end"]), "-i", intro["src"],
            "-an",
            "-vf", f"{crop_vf},scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=60",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(dst),
        ], check=True)
        print(f"Ready (video-only -an): {dst}")

    for rec in cfg.get("recordings", []):
        label = rec["label"]
        s0, s1 = float(rec["start"]), float(rec["end"])
        target = ev_dur.get(label, s1 - s0) + 0.5
        span = max(0.1, s1 - s0)
        pts = target / span
        if pts > 1.8:
            pts = 1.6
            tpad_s = max(0.0, target - span * pts)
            vf = (
                f"setpts={pts:.4f}*PTS,tpad=stop_mode=clone:stop_duration={tpad_s:.2f},"
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color={bg_color},fps=60"
            )
        else:
            vf = (
                f"setpts={pts:.4f}*PTS,"
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color={bg_color},fps=60"
            )
        dst = args.out_dir / f"{label}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{s0:.2f}", "-to", f"{s1:.2f}", "-i", rec["src"],
            "-an", "-vf", vf, "-t", f"{target:.3f}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(dst),
        ], check=True)
        print(f"Ready: {dst} ({span:.1f}s -> {target:.2f}s)")

    cover_src = cfg.get("cover_src")
    cover_out = cfg.get("cover_out")
    if cover_src and cover_out and pathlib.Path(cover_src).exists():
        cover_t = float(cfg.get("cover_time", 1.0))
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{cover_t:.2f}", "-i", str(cover_src),
            "-frames:v", "1", str(cover_out),
        ], check=True)
        print(f"Cover PNG ready: {cover_out}")


if __name__ == "__main__":
    main()
