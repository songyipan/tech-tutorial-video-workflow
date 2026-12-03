#!/usr/bin/env python3
"""Phase 3b: 按审核确认的 drops 与 cues 精剪人声、压紧气口、两遍 -16 LUFS 归一化，输出主时间轴表。

manifest.json 示例：
{
  "intro_key": "00_intro",
  "intro_range": [1.20, 8.88],
  "segment_order": ["01_seg1", "02_seg2"],
  "drops": {"01_seg1": [], "02_seg2": [0, 9]},
  "cues": {
    "01_seg1": [[0, "scene0_all"], [2, "rec_seg1"]],
    "02_seg2": [[0, "scene1_b0"], [8, "scene1_b1"]]
  },
  "gap": 0.14,
  "pad": 0.04,
  "chapter_gap": 0.30
}
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess


def probe_duration(path: pathlib.Path) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            text=True,
        ).strip()
    )


def two_pass_loudnorm(src: pathlib.Path, dst: pathlib.Path) -> None:
    pre = "highpass=f=85,afftdn=nf=-26,acompressor=threshold=-20dB:ratio=2.5:attack=10:release=120"
    p1 = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(src), "-af", f"{pre},loudnorm=I=-16:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    m = re.search(r'\{[\s\S]*?"input_i"[\s\S]*?\}', p1.stderr)
    if m:
        v = json.loads(m.group(0))
        af = (
            f"{pre},loudnorm=I=-16:TP=-1.5:LRA=9:"
            f"measured_I={v['input_i']}:measured_TP={v['input_tp']}:measured_LRA={v['input_lra']}:"
            f"measured_thresh={v['input_thresh']}:offset={v['target_offset']}:linear=true"
        )
    else:
        af = f"{pre},loudnorm=I=-16:TP=-1.5:LRA=9"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", af, "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(dst)],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean voiceovers and build master timeline plan")
    parser.add_argument("--chunks", type=pathlib.Path, default=pathlib.Path("work/inspect/chunks.json"))
    parser.add_argument("--manifest", type=pathlib.Path, required=True)
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("work/audio_clean"))
    args = parser.parse_args()

    chunks_data = json.loads(args.chunks.read_text(encoding="utf-8"))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    args.out_dir.mkdir(parents=True, exist_ok=True)

    gap = float(manifest.get("gap", 0.14))
    pad = float(manifest.get("pad", 0.04))
    chapter_gap = float(manifest.get("chapter_gap", 0.30))

    gap_wav = args.out_dir / "gap.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(gap), "-c:a", "pcm_s16le", str(gap_wav)],
        check=True,
    )

    timeline = {"intro_dur": 0.0, "segments": {}, "visual_events": []}
    kept_global: dict[str, list] = {}
    cursor = 0.0

    # Intro audio extraction & loudness normalization
    intro_key = manifest.get("intro_key")
    if intro_key and intro_key in chunks_data:
        s0, s1 = manifest["intro_range"]
        raw_wav = args.out_dir / "00_intro_raw.wav"
        clean_wav = args.out_dir / "00_intro_clean.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", str(s0), "-to", str(s1), "-i", chunks_data[intro_key]["file"], "-vn", "-ac", "2", "-ar", "48000", str(raw_wav)],
            check=True,
        )
        two_pass_loudnorm(raw_wav, clean_wav)
        intro_dur = probe_duration(clean_wav)
        timeline["intro_dur"] = round(intro_dur, 3)
        timeline["visual_events"].append({"label": "00_intro", "start": 0.0, "end": round(intro_dur, 3), "dur": round(intro_dur, 3)})
        cursor = intro_dur + 0.15

    # Voiceover segments
    for key in manifest["segment_order"]:
        src = pathlib.Path(chunks_data[key]["file"])
        dur_total = chunks_data[key]["dur"]
        chunks = chunks_data[key]["chunks"]
        drops = set(manifest.get("drops", {}).get(key, []))
        cue_map = {int(idx): lbl for idx, lbl in manifest.get("cues", {}).get(key, [])}

        norm_src = args.out_dir / f"{key}_fullnorm.wav"
        two_pass_loudnorm(src, norm_src)

        parts: list[pathlib.Path] = []
        seg_t = 0.0
        seg_events = []
        kept_rows = []

        for idx, (s, e, _) in enumerate(chunks):
            if idx in drops:
                continue
            if idx in cue_map:
                seg_events.append({"label": cue_map[idx], "local_start": round(seg_t, 3), "global_start": round(cursor + seg_t, 3)})
            s_pad = max(0.0, s - pad)
            e_pad = min(dur_total, e + pad)
            c_dur = e_pad - s_pad
            c_wav = args.out_dir / f"{key}_c{idx:02d}.wav"
            af_fade = f"afade=t=in:st=0:d=0.012,afade=t=out:st={max(0, c_dur - 0.012):.4f}:d=0.012"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{s_pad:.3f}", "-to", f"{e_pad:.3f}", "-i", str(norm_src), "-af", af_fade, "-c:a", "pcm_s16le", str(c_wav)],
                check=True,
            )
            parts.append(c_wav)
            kept_rows.append([idx, round(cursor + seg_t, 2), round(cursor + seg_t + c_dur, 2), round(c_dur, 2)])
            seg_t += c_dur
            parts.append(gap_wav)
            seg_t += gap

        if parts and parts[-1] == gap_wav:
            parts.pop()
            seg_t -= gap

        lst = args.out_dir / f"{key}_concat.txt"
        lst.write_text("\n".join(f"file '{p.resolve()}'" for p in parts), encoding="utf-8")
        out_wav = args.out_dir / f"{key}_clean.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(out_wav)], check=True)
        real_dur = probe_duration(out_wav)

        for i, ev in enumerate(seg_events):
            next_local = seg_events[i + 1]["local_start"] if i + 1 < len(seg_events) else real_dur
            ev_end = round(cursor + next_local, 3)
            timeline["visual_events"].append({
                "segment": key, "label": ev["label"],
                "start": ev["global_start"], "end": ev_end,
                "dur": round(ev_end - ev["global_start"], 3),
            })

        timeline["segments"][key] = {
            "clean_wav": str(out_wav.resolve()),
            "start": round(cursor, 3),
            "end": round(cursor + real_dur, 3),
            "dur": round(real_dur, 3),
            "orig_dur": dur_total,
            "dropped_chunks": sorted(drops),
        }
        kept_global[key] = kept_rows
        print(f"{key}: {dur_total:6.2f}s -> {real_dur:6.2f}s (saved {dur_total - real_dur:5.2f}s)")
        cursor += real_dur + chapter_gap

    timeline["total_dur"] = round(cursor - chapter_gap, 3)
    args.out_dir.parent.mkdir(parents=True, exist_ok=True)
    (args.out_dir.parent / "timeline_plan.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.out_dir.parent / "kept_chunks_global.json").write_text(json.dumps(kept_global, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"TOTAL TIMELINE: {timeline['total_dur']:.2f}s")


if __name__ == "__main__":
    main()
