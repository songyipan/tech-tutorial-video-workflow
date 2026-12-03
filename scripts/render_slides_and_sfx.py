#!/usr/bin/env python3
"""Phase 4a: 无头 Chrome 渲染 1920x1080 纯净补充画面 PNG + 合成三枚柔和 UI 音效（whoosh / pop / ding）。"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import random
import struct
import subprocess
import wave

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SR = 48000


def write_wav(path: pathlib.Path, samples: list[float]) -> None:
    with wave.open(str(path), "w") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        raw = bytearray()
        for s in samples:
            iv = int(max(-1.0, min(1.0, s)) * 32767)
            raw += struct.pack("<hh", iv, iv)
        w.writeframes(raw)


def synthesize_sfx(sfx_dir: pathlib.Path) -> None:
    sfx_dir.mkdir(parents=True, exist_ok=True)

    # Pop (0.11s)
    pop, phase = [], 0.0
    for i in range(int(SR * 0.11)):
        t = i / SR
        f = 620.0 * math.exp(-t * 16.0) + 180.0
        phase += 2 * math.pi * f / SR
        env = math.sin(math.pi * min(1.0, t / 0.008)) if t < 0.008 else math.exp(-(t - 0.008) * 34.0)
        pop.append(0.32 * env * math.sin(phase))
    write_wav(sfx_dir / "sfx_pop.wav", pop)

    # Ding (0.38s)
    ding = []
    for i in range(int(SR * 0.38)):
        t = i / SR
        env = (t / 0.006) if t < 0.006 else math.exp(-(t - 0.006) * 9.5)
        ding.append(0.24 * env * (0.72 * math.sin(2 * math.pi * 1046.5 * t) + 0.28 * math.sin(2 * math.pi * 1568.0 * t)))
    write_wav(sfx_dir / "sfx_ding.wav", ding)

    # Whoosh (0.28s)
    random.seed(42)
    whoosh, lp = [], 0.0
    for i in range(int(SR * 0.28)):
        p = (i / SR) / 0.28
        env = math.sin(math.pi * p) ** 1.6
        alpha = 0.04 + 0.18 * math.sin(math.pi * p)
        lp = lp + alpha * (random.uniform(-1, 1) - lp)
        whoosh.append(0.35 * env * lp)
    write_wav(sfx_dir / "sfx_whoosh.wav", whoosh)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render 1080p HTML slide states and synthesize UI SFX")
    parser.add_argument("--html", type=pathlib.Path, required=True, help="补充画面 HTML 路径")
    parser.add_argument("--states", type=pathlib.Path, required=True, help="JSON 数组: [[name, sceneIdx, beatIdx], ...]")
    parser.add_argument("--png-dir", type=pathlib.Path, default=pathlib.Path("work/slides_png"))
    parser.add_argument("--sfx-dir", type=pathlib.Path, default=pathlib.Path("work/sfx"))
    args = parser.parse_args()

    src_html = args.html.read_text(encoding="utf-8")
    inject_css = """
      body.snap, body.snap * { transition: none !important; animation: none !important; }
      body.pure #stage { border-radius: 0 !important; box-shadow: none !important; }
    """
    inject_js = """
      (function(){
        const q = new URLSearchParams(location.search);
        if (q.get('pure') === '1') { document.body.classList.add('pure', 'snap'); fit(); }
        if (q.has('s')) {
          const s = Number(q.get('s'));
          const b = Number(q.get('b') || '0');
          renderSlide(s, false);
          if (typeof isSpotlight === 'function' && isSpotlight(s)) { stepCursor = b; applySpotlight(slides[s], b); }
          else {
            const groups = revealsOf(s);
            for (let k = 0; k < Math.min(b, groups.length); k++) groups[k].forEach(el => el && el.classList.add('on'));
            stepCursor = b;
          }
          updateMeta();
        }
      })();
    """
    args.png_dir.mkdir(parents=True, exist_ok=True)
    render_path = (args.png_dir.parent / "slides_render.html").resolve()
    render_path.write_text(
        src_html.replace("</style>", inject_css + "\n</style>").replace("</script>", inject_js + "\n</script>"),
        encoding="utf-8",
    )

    states = json.loads(args.states.read_text(encoding="utf-8"))
    for name, s, b in states:
        out_png = (args.png_dir / f"{name}.png").resolve()
        subprocess.run([
            CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=1", "--window-size=1920,1080",
            "--virtual-time-budget=1200", f"--screenshot={out_png}",
            f"file://{render_path}?s={s}&b={b}&pure=1",
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"Rendered {len(states)} 1920x1080 PNGs to {args.png_dir}")

    synthesize_sfx(args.sfx_dir)
    print(f"Synthesized UI SFX in {args.sfx_dir}")


if __name__ == "__main__":
    main()
