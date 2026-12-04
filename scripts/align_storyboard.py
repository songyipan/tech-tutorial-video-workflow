#!/usr/bin/env python3
"""Phase 3c: 基于唯一数据源 storyboard.json 执行「语音 ↔ 字幕 ↔ 画面 ↔ 音效」四锁精准对齐 + 口语改词 Diff 检出。

支持两种对齐模式：
1. [首选 · 毫秒级] --asr-dir：读取本地中文 ASR（mlx-whisper / faster-whisper / whisper JSON）对每段
   `*_clean.wav` 生成的词级时间戳，使用单调序列对齐（SequenceMatcher）把真实语速精确锚定到
   storyboard.json 的每一条 lines 原稿（保留原稿零错字 + 毫秒级真实时间戳），并对临场改词超 35%
   的句子自动输出 [DIFF] 实录对比提醒。
2. [兜底 · 拍级锁死] --anchors：当本机无 ASR 时，使用每个 beat 显式绑定的 chunk_idx（严禁跨长段
   按字数均摊！），将每个短 beat（5~15s）内的台词精确映射到该 beat 专属语音块上。

输出：
- work/aligned_timeline.json（Editroom 搭轨唯一蓝图：visual_events + subtitles + sfx_events）
- <project>_字幕.srt（自动去除 **高亮** 标记）
- work/subs.json（保留 **高亮** 标记供 render_subtitle_overlay.py 渲染关键词高亮）
"""

from __future__ import annotations

import argparse
import difflib
import json
import pathlib
import re
from typing import Any


def strip_markup(text: str) -> str:
    """去掉用于关键词高亮的 ** 标记，输出纯文本。"""
    return text.replace("**", "")


def normalize_chars(text: str) -> str:
    """保留中文字与英文数字用于序列匹配，去除标点、高亮标记与空白。"""
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", strip_markup(text)).lower()


def fmt_srt(t: float) -> str:
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_chapter_ts(t: float) -> str:
    sec = max(0, int(round(t)))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def snap_fps(t: float, fps: int) -> float:
    """将时间对齐到精确的整数帧边界（默认 60fps），彻底杜绝 Editroom set_transition 1 帧微缝报错。"""
    return round(round(t * fps) / fps, 6)


def load_asr_chars(asr_json: pathlib.Path, seg_global_start: float) -> list[tuple[str, float, float]]:
    """兼容 mlx-whisper / faster-whisper / openai-whisper 的词级时间戳 JSON，拆成单字符时间戳序列。"""
    data = json.loads(asr_json.read_text(encoding="utf-8"))
    words: list[tuple[str, float, float]] = []

    if isinstance(data, dict) and "segments" in data:
        for seg in data["segments"]:
            w_list = seg.get("words") or []
            if w_list:
                for w in w_list:
                    txt = str(w.get("word", w.get("text", "")))
                    ws = float(w["start"]) + seg_global_start
                    we = float(w["end"]) + seg_global_start
                    words.append((txt, ws, we))
            else:
                txt = str(seg.get("text", ""))
                ws = float(seg["start"]) + seg_global_start
                we = float(seg["end"]) + seg_global_start
                words.append((txt, ws, we))
    elif isinstance(data, list):
        for w in data:
            txt = str(w.get("word", w.get("text", "")))
            ws = float(w["start"]) + seg_global_start
            we = float(w["end"]) + seg_global_start
            words.append((txt, ws, we))

    chars: list[tuple[str, float, float]] = []
    for txt, ws, we in words:
        norm = normalize_chars(txt)
        if not norm:
            continue
        dur = max(0.02, we - ws)
        step = dur / len(norm)
        for i, ch in enumerate(norm):
            chars.append((ch, ws + i * step, ws + (i + 1) * step))
    return chars


def align_segment_with_asr(
    seg: dict[str, Any],
    seg_start: float,
    seg_end: float,
    asr_chars: list[tuple[str, float, float]],
    diff_alerts: list[str],
    diff_threshold: float = 0.65,
) -> list[tuple[str, str, float, float]]:
    """将 storyboard 中该段的所有 lines 与 ASR 字符时间戳单调对齐，并检出口语改词偏差。"""
    flat_lines: list[tuple[str, str, int, int]] = []
    ref_chars: list[str] = []
    for beat in seg["beats"]:
        for line in beat["lines"]:
            norm = normalize_chars(line)
            c0 = len(ref_chars)
            ref_chars.extend(list(norm))
            c1 = len(ref_chars)
            flat_lines.append((beat["id"], line, c0, c1))

    if not ref_chars:
        return []
    if not asr_chars:
        raise ValueError(f"ASR 字符流为空: {seg['segment_id']}")

    hyp_str = "".join(c[0] for c in asr_chars)
    ref_str = "".join(ref_chars)
    sm = difflib.SequenceMatcher(None, ref_str, hyp_str, autojunk=False)

    ref_ts: list[tuple[float, float] | None] = [None] * len(ref_chars)
    ref_matched: list[bool] = [False] * len(ref_chars)
    for block in sm.get_matching_blocks():
        for k in range(block.size):
            _, s, e = asr_chars[block.b + k]
            ref_ts[block.a + k] = (s, e)
            ref_matched[block.a + k] = True

    matched_idx = [i for i, v in enumerate(ref_ts) if v is not None]
    if not matched_idx:
        dur = max(0.5, seg_end - seg_start)
        step = dur / len(ref_chars)
        ref_ts = [(seg_start + i * step, seg_start + (i + 1) * step) for i in range(len(ref_chars))]
    else:
        first_i = matched_idx[0]
        if first_i > 0:
            t0 = seg_start
            t1 = ref_ts[first_i][0]  # type: ignore[index]
            step = max(0.01, (t1 - t0) / first_i)
            for i in range(first_i):
                ref_ts[i] = (t0 + i * step, t0 + (i + 1) * step)
        for a, b in zip(matched_idx, matched_idx[1:]):
            if b - a > 1:
                t0 = ref_ts[a][1]  # type: ignore[index]
                t1 = ref_ts[b][0]  # type: ignore[index]
                gap_n = b - a - 1
                step = max(0.0, (t1 - t0) / gap_n)
                for k in range(1, b - a):
                    ref_ts[a + k] = (t0 + (k - 1) * step, t0 + k * step)
        last_i = matched_idx[-1]
        if last_i < len(ref_chars) - 1:
            t0 = ref_ts[last_i][1]  # type: ignore[index]
            t1 = max(t0 + 0.1, seg_end)
            rem = len(ref_chars) - 1 - last_i
            step = max(0.01, (t1 - t0) / rem)
            for k in range(1, rem + 1):
                ref_ts[last_i + k] = (t0 + (k - 1) * step, t0 + k * step)

    out: list[tuple[str, str, float, float]] = []
    for bid, text, c0, c1 in flat_lines:
        if c1 <= c0:
            st = out[-1][3] if out else seg_start
            et = min(seg_end, st + 0.8)
            match_ratio = 1.0
        else:
            st = ref_ts[c0][0]  # type: ignore[index]
            et = ref_ts[c1 - 1][1]  # type: ignore[index]
            match_ratio = sum(1 for m in ref_matched[c0:c1] if m) / max(1, c1 - c0)

        if match_ratio < diff_threshold:
            spoken = "".join(ch for ch, cs, ce in asr_chars if ce >= st - 0.15 and cs <= et + 0.15)
            diff_alerts.append(
                f"[DIFF] {seg['segment_id']}/{bid} ({st:.2f}s->{et:.2f}s, 匹配度 {match_ratio:.0%})\n"
                f"       原稿: {strip_markup(text).replace(chr(10), ' / ')}\n"
                f"       实录: {spoken}"
            )
        out.append((bid, text, round(st, 3), round(max(st + 0.35, et), 3)))
    return out


def distribute_within_intervals(intervals: list[tuple[float, float]], lines: list[str]) -> list[tuple[float, float, str]]:
    """仅在单个短 beat 的专属语音区间（5~15s）内映射该 beat 的 1~4 条台词。"""
    if not lines:
        return []
    total_spoken = sum(max(0.05, e - s) for s, e in intervals)
    weights = [max(1, len(normalize_chars(l))) for l in lines]
    total_w = sum(weights)

    def sp_to_wall(sp_t: float) -> float:
        acc = 0.0
        for s, e in intervals:
            d = max(0.05, e - s)
            if acc + d >= sp_t or (s, e) == intervals[-1]:
                return min(e, s + max(0.0, sp_t - acc))
            acc += d
        return intervals[-1][1]

    res: list[tuple[float, float, str]] = []
    acc_w = 0
    for txt, w in zip(lines, weights):
        st = sp_to_wall(total_spoken * (acc_w / total_w))
        acc_w += w
        et = sp_to_wall(total_spoken * (acc_w / total_w))
        res.append((round(st, 3), round(max(st + 0.35, et - 0.03), 3), txt))
    return res


def align_segment_with_anchors(
    seg: dict[str, Any],
    seg_chunks: list[list],
    beat_anchor_map: dict[str, int],
    seg_start: float,
    seg_end: float,
) -> list[tuple[str, str, float, float]]:
    """按 beat 级显式 chunk 锚点对齐（无 ASR 时的兜底模式）。"""
    if not seg_chunks:
        intervals = [(seg_start, seg_end)]
        all_lines = [(b["id"], l) for b in seg["beats"] for l in b["lines"]]
        mapped = distribute_within_intervals(intervals, [x[1] for x in all_lines])
        return [(all_lines[i][0], mapped[i][2], mapped[i][0], mapped[i][1]) for i in range(len(mapped))]

    pos_by_orig = {int(row[0]): i for i, row in enumerate(seg_chunks)}
    beats = seg["beats"]

    beat_pos: list[int] = []
    for idx, b in enumerate(beats):
        bid = b["id"]
        if bid in beat_anchor_map and beat_anchor_map[bid] in pos_by_orig:
            beat_pos.append(pos_by_orig[beat_anchor_map[bid]])
        elif idx == 0:
            beat_pos.append(0)
        else:
            raise ValueError(
                f"无 ASR 模式下，分段 {seg['segment_id']} 的拍点 {bid} 缺少 chunk 锚点！"
                "请安装 mlx-whisper 自动对齐，或在 beat_anchors.json 中补齐该 beat 锚点。"
            )

    out: list[tuple[str, str, float, float]] = []
    for i, b in enumerate(beats):
        p0 = beat_pos[i]
        p1 = beat_pos[i + 1] if i + 1 < len(beats) else len(seg_chunks)
        slice_chunks = seg_chunks[p0:max(p0 + 1, p1)]
        intervals = [(float(c[1]), float(c[2])) for c in slice_chunks]
        mapped = distribute_within_intervals(intervals, b["lines"])
        for st, et, txt in mapped:
            out.append((b["id"], txt, st, et))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Beat-locked alignment for storyboard.json")
    parser.add_argument("--storyboard", type=pathlib.Path, required=True)
    parser.add_argument("--plan", type=pathlib.Path, default=pathlib.Path("work/timeline_plan.json"))
    parser.add_argument("--kept", type=pathlib.Path, default=pathlib.Path("work/kept_chunks_global.json"))
    parser.add_argument("--asr-dir", type=pathlib.Path, default=None, help="本地 ASR 词级 JSON 目录（<segment_id>.json）")
    parser.add_argument("--anchors", type=pathlib.Path, default=None, help="无 ASR 时的 beat 级 chunk 锚点 JSON")
    parser.add_argument("--pre-cut", type=float, default=0.05, help="画面切入提前量秒数（默认 0.05s）")
    parser.add_argument("--diff-threshold", type=float, default=0.65, help="口语改词告警阈值（默认 0.65）")
    args = parser.parse_args()

    sb = json.loads(args.storyboard.read_text(encoding="utf-8"))
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    kept = json.loads(args.kept.read_text(encoding="utf-8")) if args.kept.exists() else {}
    anchors = json.loads(args.anchors.read_text(encoding="utf-8")) if (args.anchors and args.anchors.exists()) else {}

    base_dir = args.storyboard.parent
    work_dir = args.plan.parent
    project = sb.get("project", args.storyboard.stem)

    all_subs: list[dict[str, Any]] = []
    beat_starts: list[dict[str, Any]] = []
    warnings: list[str] = []
    diff_alerts: list[str] = []
    modes_used: set[str] = set()

    for seg in sb["segments"]:
        seg_id = seg["segment_id"]
        if seg_id == "00_intro" and "00_intro" not in plan.get("segments", {}):
            seg_start = 0.0
            seg_end = float(plan.get("intro_dur", 0.0))
        else:
            seg_info = plan["segments"][seg_id]
            seg_start = float(seg_info["start"])
            seg_end = float(seg_info["end"])

        asr_file = (args.asr_dir / f"{seg_id}.json") if args.asr_dir else None
        if asr_file and asr_file.exists():
            modes_used.add("asr_word_forced")
            asr_chars = load_asr_chars(asr_file, seg_start)
            aligned_lines = align_segment_with_asr(
                seg, seg_start, seg_end, asr_chars, diff_alerts, args.diff_threshold
            )
        else:
            modes_used.add("beat_chunk_anchor")
            seg_chunks = kept.get(seg_id, [])
            seg_anchors = anchors.get(seg_id, {})
            aligned_lines = align_segment_with_anchors(seg, seg_chunks, seg_anchors, seg_start, seg_end)

        for i in range(len(aligned_lines) - 1):
            bid, txt, st, et = aligned_lines[i]
            nxt_st = aligned_lines[i + 1][2]
            if et > nxt_st - 0.03:
                aligned_lines[i] = (bid, txt, st, round(max(st + 0.25, nxt_st - 0.03), 3))

        first_line_by_beat: dict[str, float] = {}
        for bid, txt, st, et in aligned_lines:
            first_line_by_beat.setdefault(bid, st)
            all_subs.append({
                "segment": seg_id,
                "beat_id": bid,
                "start": st,
                "end": et,
                "dur": round(et - st, 3),
                "text": txt,
            })

        for idx, b in enumerate(seg["beats"]):
            bid = b["id"]
            if idx == 0:
                vis_start = seg_start
            else:
                vis_start = round(max(seg_start, first_line_by_beat[bid] - args.pre_cut), 3)
            beat_starts.append({
                "segment": seg_id,
                "beat_id": bid,
                "label": b["visual"],
                "sfx": b.get("sfx"),
                "transition": b.get("transition"),
                "start": vis_start,
                "char_count": sum(len(normalize_chars(l)) for l in b["lines"]),
            })

    # 将 beat_starts 对齐到精确整数帧并闭合为背靠背零黑帧的 visual_events
    fps = int(sb.get("fps", 60))
    total_dur = snap_fps(float(plan.get("total_dur", 0.0)) + 0.5, fps)
    intro_dur = float(plan.get("intro_dur", 0.0))

    snapped_starts: list[float] = []
    for i, ev in enumerate(beat_starts):
        if i == 0:
            st = 0.0
        elif i == 1 and beat_starts[0]["label"] == "00_intro" and intro_dur > 0:
            # 开头露脸段以实际可用时长封顶，避免与第 1 段之间出现 0.15s 黑缝
            st = snap_fps(min(ev["start"], intro_dur), fps)
        else:
            st = snap_fps(ev["start"], fps)
        if snapped_starts and st <= snapped_starts[-1]:
            st = snap_fps(snapped_starts[-1] + 1.0 / fps, fps)
        snapped_starts.append(st)

    visual_events: list[dict[str, Any]] = []
    sfx_events: list[dict[str, Any]] = []

    for i, ev in enumerate(beat_starts):
        st = snapped_starts[i]
        et = snapped_starts[i + 1] if i + 1 < len(beat_starts) else total_dur
        dur = round(et - st, 6)
        if dur <= 0.1:
            warnings.append(f"[ERROR] 画面拍点 {ev['beat_id']} ({ev['label']}) 时长异常: {dur}s")
        cps = ev["char_count"] / max(0.1, dur)
        if cps < 1.3 or cps > 8.5:
            warnings.append(
                f"[WARN] 拍点 {ev['beat_id']} ({ev['label']}, {st:.2f}s->{et:.2f}s, {dur:.2f}s) "
                f"语速密度异常 ({cps:.1f} 字/秒)，请复核该拍对齐！"
            )
        visual_events.append({
            "segment": ev["segment"],
            "beat_id": ev["beat_id"],
            "label": ev["label"],
            "start": st,
            "end": et,
            "dur": dur,
            "transition": ev["transition"],
        })
        if ev["sfx"]:
            sfx_events.append({
                "beat_id": ev["beat_id"],
                "sfx": ev["sfx"],
                "start": st,
            })

    # 自动派生 B 站 / YouTube 分段章节时间戳（0 Token 附赠！）
    seg_first_start: dict[str, float] = {}
    for ve in visual_events:
        seg_first_start.setdefault(ve["segment"], ve["start"])
    chapter_lines = []
    for seg in sb["segments"]:
        sid = seg["segment_id"]
        if sid in seg_first_start:
            chapter_lines.append(f"{fmt_chapter_ts(seg_first_start[sid])} {seg.get('title', sid)}")
    out_chapters = base_dir / f"{project}_章节时间戳.txt"
    out_chapters.write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")

    aligned = {
        "project": project,
        "fps": fps,
        "alignment_modes": sorted(modes_used),
        "total_dur": total_dur,
        "segments": plan.get("segments", {}),
        "visual_events": visual_events,
        "sfx_events": sfx_events,
        "subtitles": all_subs,
    }
    out_aligned = work_dir / "aligned_timeline.json"
    out_aligned.write_text(json.dumps(aligned, ensure_ascii=False, indent=2), encoding="utf-8")

    out_subs_json = work_dir / "subs.json"
    out_subs_json.write_text(json.dumps(all_subs, ensure_ascii=False, indent=2), encoding="utf-8")

    srt_blocks = []
    for i, s in enumerate(all_subs, 1):
        srt_blocks.append(f"{i}\n{fmt_srt(s['start'])} --> {fmt_srt(s['end'])}\n{strip_markup(s['text'])}\n")
    out_srt = base_dir / f"{project}_字幕.srt"
    out_srt.write_text("\n".join(srt_blocks), encoding="utf-8")

    print(f"OK: 对齐模式 = {sorted(modes_used)} (已精确对齐 {fps}fps 整数帧边界)")
    print(f"OK: {len(visual_events)} 段画面 + {len(sfx_events)} 处音效 + {len(all_subs)} 条字幕 -> {out_aligned}")
    print(f"OK: SRT 字幕 -> {out_srt}")
    print(f"OK: 章节时间戳 -> {out_chapters}")
    if diff_alerts:
        print(f"\n=== 口语临场改词 Diff 提示 ({len(diff_alerts)} 处，建议核对是否同步更新字幕) ===")
        for a in diff_alerts:
            print(" ", a)
    if warnings:
        print("\n=== 同步体检告警 ===")
        for w in warnings:
            print(" ", w)


if __name__ == "__main__":
    main()
