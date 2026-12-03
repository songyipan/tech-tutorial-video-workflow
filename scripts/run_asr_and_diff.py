#!/usr/bin/env python3
"""Phase 3b (可选但强烈推荐): 调用本机离线中文 ASR（mlx-whisper / faster-whisper）自动转写词级时间戳，
并在精剪前自动标出疑似重录/口误废句 chunk（替 AI 省掉 80% 听音 Token）。

用法：
1) 精剪前找重录废句（对 work/inspect/*.mp3 转写并结合 chunks.json 标记重复开头块）：
   python3 run_asr_and_diff.py --mode retakes --chunks work/inspect/chunks.json --out-dir work/asr_raw

2) 精剪后做毫秒级四锁对齐（对 work/audio_clean/*_clean.wav 转写，直接喂给 align_storyboard.py）：
   python3 run_asr_and_diff.py --mode align --audio-dir work/audio_clean --out-dir work/asr
"""

from __future__ import annotations

import argparse
import difflib
import json
import pathlib
import re
import shutil
import subprocess
import sys
from typing import Any


def find_mlx_cli() -> str | None:
    found = shutil.which("mlx_whisper")
    if found:
        return found
    local_bin = pathlib.Path.home() / ".local" / "bin" / "mlx_whisper"
    if local_bin.exists():
        return str(local_bin)
    return None


def detect_engine() -> str | None:
    if find_mlx_cli():
        return "mlx_whisper_cli"
    for mod in ("mlx_whisper", "faster_whisper", "whisper"):
        try:
            __import__(mod)
            return mod
        except Exception:
            continue
    return None


def transcribe_file(engine: str, audio_path: pathlib.Path, out_json: pathlib.Path, model: str) -> dict[str, Any]:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    if engine == "mlx_whisper_cli":
        import os
        env = os.environ.copy()
        env.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
        cli = find_mlx_cli() or "mlx_whisper"
        subprocess.run([
            cli, str(audio_path),
            "--model", model,
            "--language", "zh",
            "--word-timestamps", "True",
            "--output-format", "json",
            "--output-dir", str(out_json.parent),
        ], check=True, env=env)
        generated = out_json.parent / f"{audio_path.stem}.json"
        if generated != out_json and generated.exists():
            generated.replace(out_json)
        return json.loads(out_json.read_text(encoding="utf-8"))

    if engine == "mlx_whisper":
        import mlx_whisper  # type: ignore
        res = mlx_whisper.transcribe(str(audio_path), path_or_hf_repo=model, language="zh", word_timestamps=True)
        out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        return res

    if engine == "faster_whisper":
        from faster_whisper import WhisperModel  # type: ignore
        wm = WhisperModel(model if "/" not in model else "large-v3-turbo", device="cpu", compute_type="int8")
        segs, _ = wm.transcribe(str(audio_path), language="zh", word_timestamps=True)
        out = {
            "segments": [
                {
                    "start": s.start,
                    "end": s.end,
                    "text": s.text,
                    "words": [{"word": w.word, "start": w.start, "end": w.end} for w in (s.words or [])],
                }
                for s in segs
            ]
        }
        out_json.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        return out

    import whisper  # type: ignore
    wm = whisper.load_model("turbo")
    res = wm.transcribe(str(audio_path), language="zh", word_timestamps=True)
    out_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def norm(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", s).lower()


def extract_chunk_texts(asr_data: dict[str, Any], chunks: list[list]) -> list[str]:
    words: list[tuple[float, float, str]] = []
    for seg in asr_data.get("segments", []):
        for w in seg.get("words") or []:
            words.append((float(w["start"]), float(w["end"]), str(w.get("word", w.get("text", "")))))
        if not seg.get("words"):
            words.append((float(seg["start"]), float(seg["end"]), str(seg.get("text", ""))))

    texts = []
    for s, e, _ in chunks:
        mid_words = [w for ws, we, w in words if (ws + we) / 2.0 >= s - 0.1 and (ws + we) / 2.0 <= e + 0.1]
        texts.append("".join(mid_words).strip())
    return texts


def flag_retakes(key: str, chunks: list[list], chunk_texts: list[str]) -> list[int]:
    suspects: list[int] = []
    print(f"\n=== {key} ({len(chunks)} chunks) ===")
    for i, (c, txt) in enumerate(zip(chunks, chunk_texts)):
        flag = ""
        n_cur = norm(txt)
        if not n_cur and c[2] < 0.45:
            flag = " [SUSPECT: 短杂音/空吸气]"
            suspects.append(i)
        elif i + 1 < len(chunk_texts):
            n_nxt = norm(chunk_texts[i + 1])
            if len(n_cur) >= 2 and len(n_nxt) >= 2:
                # 连续两块开头高度重复，或当前块文本被下一块包含 -> 典型卡壳重录
                prefix_sim = difflib.SequenceMatcher(None, n_cur[:6], n_nxt[:6]).ratio()
                if (len(n_cur) <= 12 and n_cur in n_nxt) or prefix_sim >= 0.75:
                    flag = " [SUSPECT: 疑似卡壳重录，下块重念了开头]"
                    suspects.append(i)
        print(f"  [{i:02d}] {c[0]:6.2f}s->{c[1]:6.2f}s ({c[2]:4.2f}s) | {txt}{flag}")
    return suspects


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Chinese ASR runner & retake detector")
    parser.add_argument("--mode", choices=["retakes", "align"], required=True)
    parser.add_argument("--chunks", type=pathlib.Path, default=pathlib.Path("work/inspect/chunks.json"))
    parser.add_argument("--audio-dir", type=pathlib.Path, default=pathlib.Path("work/audio_clean"))
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("work/asr"))
    parser.add_argument("--model", default="mlx-community/whisper-large-v3-turbo", help="ASR 模型名称")
    args = parser.parse_args()

    engine = detect_engine()
    if not engine:
        print(
            "未检测到本地中文 ASR 引擎。\n"
            "建议在 Apple Silicon Mac 上执行一次安装（离线免费、秒级转写）：\n"
            "  uv tool install mlx-whisper\n"
            "安装后重新运行本脚本即可自动检出重录废句并实现毫秒级四锁对齐。",
            file=sys.stderr,
        )
        sys.exit(2)

    print(f"Using local ASR engine: {engine} (model={args.model})")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.mode == "retakes":
        chunks_data = json.loads(args.chunks.read_text(encoding="utf-8"))
        suspect_map: dict[str, list[int]] = {}
        for key, info in chunks_data.items():
            src = pathlib.Path(info["file"])
            out_json = args.out_dir / f"{key}.json"
            data = json.loads(out_json.read_text(encoding="utf-8")) if out_json.exists() else transcribe_file(engine, src, out_json, args.model)
            c_texts = extract_chunk_texts(data, info["chunks"])
            suspect_map[key] = flag_retakes(key, info["chunks"], c_texts)
        report_path = args.out_dir / "retake_candidates.json"
        report_path.write_text(json.dumps(suspect_map, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nOK: 候选废句报告已保存 -> {report_path}（请仅复核带 [SUSPECT] 标记的块）")
    else:
        wavs = sorted(args.audio_dir.glob("*_clean.wav"))
        if not wavs:
            print(f"未在 {args.audio_dir} 找到 *_clean.wav", file=sys.stderr)
            sys.exit(1)
        for wav in wavs:
            seg_id = wav.stem.removesuffix("_clean")
            out_json = args.out_dir / f"{seg_id}.json"
            print(f"Transcribing {wav.name} -> {out_json.name} ...")
            transcribe_file(engine, wav, out_json, args.model)
        print(f"OK: 已完成 {len(wavs)} 段精剪音频的词级转写 -> {args.out_dir}")


if __name__ == "__main__":
    main()
