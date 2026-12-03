#!/usr/bin/env python3
"""Phase 1: 从唯一数据源 storyboard.json 自动生成纯口播提词稿 (.md) 与画面状态清单 (visual_states.json)，并做质量体检。"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys


def count_spoken_chars(text: str) -> int:
    """估算口播有效字数（汉字算1，英文单词按音节粗估）。"""
    clean = text.replace("\n", " ").strip()
    cjk = len(re.findall(r"[\u4e00-\u9fff]", clean))
    latin_words = re.findall(r"[A-Za-z0-9_.\-/]+", clean)
    latin_equiv = sum(max(1, min(4, len(w) // 3 + 1)) for w in latin_words)
    return cjk + latin_equiv


def main() -> None:
    parser = argparse.ArgumentParser(description="Render teleprompter & visual state list from storyboard.json")
    parser.add_argument("--storyboard", type=pathlib.Path, required=True, help="storyboard.json 路径")
    parser.add_argument("--out-md", type=pathlib.Path, default=None, help="输出纯口播提词稿路径（默认同目录 <project>_纯口播提词稿.md）")
    parser.add_argument("--out-states", type=pathlib.Path, default=None, help="输出 visual_states.json 路径（默认 work/visual_states.json）")
    parser.add_argument("--chars-per-sec", type=float, default=4.5, help="预估语速（字/秒，默认 4.5）")
    args = parser.parse_args()

    sb = json.loads(args.storyboard.read_text(encoding="utf-8"))
    project = sb.get("project", args.storyboard.stem)
    title = sb.get("title", project)
    base_dir = args.storyboard.parent

    out_md = args.out_md or (base_dir / f"{project}_纯口播提词稿.md")
    out_states = args.out_states or (base_dir / "work" / "visual_states.json")

    warnings: list[str] = []
    seen_segs: set[str] = set()
    seen_beats: set[str] = set()
    visual_states: list[list] = []
    seen_visuals: set[str] = set()

    md_lines = [
        f"# {title} — 纯口播提词稿",
        "",
        "> **录音须知**：本提词稿由 `storyboard.json` 自动生成，**每一行就是最终字幕原稿**。",
        "> 请严格按下方分段文件名单独录音（每段仅 25~45 秒），念错不必停录，停半秒重念该句即可。",
        "",
        "---",
        "",
    ]

    total_chars = 0
    total_lines = 0

    for seg in sb.get("segments", []):
        seg_id = seg["segment_id"]
        if seg_id in seen_segs:
            warnings.append(f"[ERROR] 重复 segment_id: {seg_id}")
        seen_segs.add(seg_id)

        rec_type = seg.get("record_type", "voiceover")
        ext = "mp4（真人露脸）" if rec_type == "facecam" else "m4a（纯口播）"
        seg_chars = 0
        seg_beats_md: list[str] = []

        for beat in seg.get("beats", []):
            bid = beat["id"]
            if bid in seen_beats:
                warnings.append(f"[ERROR] 重复 beat.id: {bid}")
            seen_beats.add(bid)

            vis = beat["visual"]
            m = re.fullmatch(r"s(\d+)_b(\d+)", vis)
            if m and vis not in seen_visuals:
                seen_visuals.add(vis)
                visual_states.append([vis, int(m.group(1)), int(m.group(2))])

            lines = beat.get("lines", [])
            if not lines:
                warnings.append(f"[WARN] {seg_id}/{bid} 没有 lines 口播台词")

            seg_beats_md.append(f"<!-- beat:{bid} visual:{vis} -->")
            seg_beats_md.append(f"> `[{bid} · 画面 {vis}]`")
            seg_beats_md.append("")
            for idx, line in enumerate(lines, 1):
                total_lines += 1
                sub_rows = line.split("\n")
                if len(sub_rows) > 2:
                    warnings.append(f"[WARN] {seg_id}/{bid} 第{idx}条字幕超过 2 行：{line!r}")
                for r in sub_rows:
                    if len(r) > 24:
                        warnings.append(f"[WARN] {seg_id}/{bid} 第{idx}条单行超 24 字（{len(r)}字）：{r}")
                seg_chars += count_spoken_chars(line)
                # 提词稿里把换行渲染成空格或自然断句，方便顺畅朗读
                seg_beats_md.append(line.replace("\n", "，") if "，" not in line and "？" not in line and "！" not in line and "：" not in line and "\n" in line else line.replace("\n", " "))
                seg_beats_md.append("")

        est_sec = round(seg_chars / args.chars_per_sec, 1)
        total_chars += seg_chars
        if rec_type != "facecam" and est_sec > 52.0:
            warnings.append(
                f"[WARN] 分段 {seg_id} 预估 {est_sec}s（约 {seg_chars} 字），超过 50s 漂移安全线！建议拆成两段（每段 25~45s）。"
            )

        md_lines.append(f"## `{seg_id}.{ext}` — {seg.get('title', seg_id)}（约 {est_sec}s / {seg_chars} 字）")
        md_lines.append("")
        md_lines.extend(seg_beats_md)
        md_lines.append("---")
        md_lines.append("")

    total_est = round(total_chars / args.chars_per_sec, 1)
    md_lines.insert(4, f"> **全片统计**：共 `{len(sb.get('segments', []))}` 段 · `{total_lines}` 条字幕 · 约 `{total_chars}` 字 · 预计成片 `{int(total_est // 60)}分{int(total_est % 60):02d}秒`。")

    out_md.write_text("\n".join(md_lines), encoding="utf-8")
    out_states.parent.mkdir(parents=True, exist_ok=True)
    out_states.write_text(json.dumps(visual_states, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OK: 提词稿已生成 -> {out_md}")
    print(f"OK: 画面状态清单 ({len(visual_states)} 个 HTML 拍点) -> {out_states}")
    print(f"全片预估: {len(sb.get('segments', []))} 段, {total_lines} 条字幕, ~{total_chars} 字 (~{total_est:.1f}s)")
    if warnings:
        print("\n=== 质量体检提示 ===")
        for w in warnings:
            print(" ", w)
        if any(w.startswith("[ERROR]") for w in warnings):
            sys.exit(1)


if __name__ == "__main__":
    main()
