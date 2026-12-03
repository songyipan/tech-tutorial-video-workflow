#!/usr/bin/env python3
"""Phase 4b: 精裁开头露脸视频并预处理静音 1080p60 录屏片段（-an 剥离静音音轨避免覆盖 Editroom A1）。

clips.json 示例：
{
  "intro": {"src": "开头露脸.mp4", "audio": "work/audio_clean/00_intro_clean.wav", "start": 1.20, "end": 8.88, "crop": 0.92},
  "recordings": [
    {"label": "rec_seg1", "src": "录屏/第一段-录屏.mov", "start": 0.0, "end": 8.05}
  ]
}
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description="Prep intro and video-only 1080p60 screen recordings")
    parser.add_argument("--plan", type=pathlib.Path, default=pathlib.Path("work/timeline_plan.json"))
    parser.add_argument("--clips", type=pathlib.Path, required=True)
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("work/clips_ready"))
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    cfg = json.loads(args.clips.read_text(encoding="utf-8"))
    ev_dur = {e["label"]: e.get("dur", e["end"] - e["start"]) for e in plan["visual_events"]}
    args.out_dir.mkdir(parents=True, exist_ok=True)

    intro = cfg.get("intro")
    if intro:
        c = float(intro.get("crop", 0.92))
        dst = args.out_dir / "00_intro_clean.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", str(intro["start"]), "-to", str(intro["end"]), "-i", intro["src"],
            "-i", intro["audio"],
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", f"crop=iw*{c}:ih*{c},scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=60",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(dst),
        ], check=True)
        print(f"Ready: {dst}")

    for rec in cfg.get("recordings", []):
        label = rec["label"]
        s0, s1 = float(rec["start"]), float(rec["end"])
        target = ev_dur[label] + 0.5
        span = max(0.1, s1 - s0)
        pts = target / span
        if pts > 1.8:
            pts = 1.6
            tpad_s = max(0.0, target - span * pts)
            vf = (
                f"setpts={pts:.4f}*PTS,tpad=stop_mode=clone:stop_duration={tpad_s:.2f},"
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#0d1117,fps=60"
            )
        else:
            vf = (
                f"setpts={pts:.4f}*PTS,"
                "scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#0d1117,fps=60"
            )
        dst = args.out_dir / f"{label}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{s0:.2f}", "-to", f"{s1:.2f}", "-i", rec["src"],
            "-an", "-vf", vf, "-t", f"{target:.3f}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
            str(dst),
        ], check=True)
        print(f"Ready: {dst} ({span:.1f}s -> {target:.2f}s)")


if __name__ == "__main__":
    main()
