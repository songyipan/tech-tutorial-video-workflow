#!/usr/bin/env python3
"""Phase 3a: 体检人声与录屏素材，生成切片表、轻量听音 MP3 和录屏 3x2 缩略图。"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess


def probe_duration(path: pathlib.Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return float(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect voiceovers and screen recordings")
    parser.add_argument("--intro", type=pathlib.Path, default=None, help="开头露脸视频路径")
    parser.add_argument("--audio-dir", type=pathlib.Path, required=True, help="分段口播音频目录")
    parser.add_argument("--rec-dir", type=pathlib.Path, default=None, help="静音录屏目录")
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("work/inspect"))
    parser.add_argument("--noise-db", default="-36dB", help="静音检测阈值（默认 -36dB）")
    parser.add_argument("--min-silence", type=float, default=0.30, help="最短静音时长秒数")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    audio_exts = {".m4a", ".wav", ".mp3", ".aac", ".flac", ".ogg"}
    video_exts = {".mov", ".mp4", ".mkv"}

    speech_items: list[tuple[str, pathlib.Path]] = []
    if args.intro and args.intro.exists():
        speech_items.append(("00_intro", args.intro))
    for i, f in enumerate(sorted(p for p in args.audio_dir.iterdir() if p.suffix.lower() in audio_exts), 1):
        speech_items.append((f"{i:02d}_{f.stem}", f))

    report: dict[str, dict] = {}
    for key, f in speech_items:
        dur = probe_duration(f)
        mp3 = args.out_dir / f"{key}.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "16000", "-b:a", "32k", str(mp3)],
            check=True,
        )
        p = subprocess.run(
            ["ffmpeg", "-i", str(f), "-af", f"silencedetect=noise={args.noise_db}:d={args.min_silence},volumedetect", "-f", "null", "-"],
            capture_output=True, text=True,
        )
        mean = re.search(r"mean_volume:\s*(-?[\d.]+)", p.stderr)
        starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", p.stderr)]
        ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", p.stderr)]
        if len(starts) > len(ends):
            ends.append(dur)

        chunks = []
        cur = 0.0
        for s, e in zip(starts, ends):
            if s - cur > 0.12:
                chunks.append([round(cur, 3), round(s, 3), round(s - cur, 2)])
            cur = e
        if dur - cur > 0.12:
            chunks.append([round(cur, 3), round(dur, 3), round(dur - cur, 2)])

        report[key] = {
            "file": str(f.resolve()),
            "dur": round(dur, 3),
            "mean_db": float(mean.group(1)) if mean else None,
            "chunks": chunks,
        }
        print(f"=== {key} ({dur:.2f}s, mean {report[key]['mean_db']} dB) -> {len(chunks)} chunks ===")
        for idx, c in enumerate(chunks):
            print(f"  [{idx:02d}] {c[0]:6.2f}s -> {c[1]:6.2f}s ({c[2]:4.2f}s)")

    (args.out_dir / "chunks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    video_items: list[tuple[str, pathlib.Path]] = []
    if args.intro and args.intro.exists():
        video_items.append(("v00_intro", args.intro))
    if args.rec_dir and args.rec_dir.exists():
        for i, f in enumerate(sorted(p for p in args.rec_dir.iterdir() if p.suffix.lower() in video_exts), 1):
            video_items.append((f"v{i:02d}_{f.stem[:20]}", f))

    for tag, vf in video_items:
        dur = probe_duration(vf)
        fps_val = 6.0 / max(dur, 1.0)
        safe_tag = re.sub(r"[^\w\-]+", "_", tag)
        sheet = args.out_dir / f"{safe_tag}_sheet.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(vf), "-vf", f"fps={fps_val:.4f},scale=480:-1,tile=3x2", "-frames:v", "1", str(sheet)],
            check=True,
        )
        print(f"Contact sheet: {sheet} (dur={dur:.1f}s)")


if __name__ == "__main__":
    main()
