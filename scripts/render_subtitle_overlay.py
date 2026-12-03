#!/usr/bin/env python3
"""Phase 4c: 一次性把全部中文字幕渲染为 1 条带透明通道的 Apple ProRes 4444 字幕轨 (.mov)。

为什么这么做？
- 彻底消灭在 Editroom 里对 150 条字幕逐条调用 add_title + set_title_style 的 300 次 MCP 调用黑洞！
- 只需 import_media + add_clip（共 2 次调用）即可把整片字幕铺到 Editroom V3 轨，支持预览、一键隐藏，
  并支持 **关键词高亮**（荧光黄 #FFD95A 描边字），零外部 Python 依赖（调用 macOS 原生 CoreText PingFang SC）。
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import tempfile

SWIFT_RENDERER = r'''
import AppKit
import Foundation

struct SubJob: Codable {
    let file: String
    let text: String
}

struct Config: Codable {
    let width: Int
    let height: Int
    let fontName: String
    let fontSize: Double
    let yRatio: Double
    let strokeWidth: Double
    let jobs: [SubJob]
}

let cfgPath = CommandLine.arguments[1]
let data = try! Data(contentsOf: URL(fileURLWithPath: cfgPath))
let cfg = try! JSONDecoder().decode(Config.self, from: data)
let W = CGFloat(cfg.width)
let H = CGFloat(cfg.height)

let para = NSMutableParagraphStyle()
para.alignment = .center
para.lineSpacing = 8
let font = NSFont(name: cfg.fontName, size: CGFloat(cfg.fontSize))
    ?? NSFont(name: "PingFangSC-Semibold", size: CGFloat(cfg.fontSize))
    ?? NSFont.boldSystemFont(ofSize: CGFloat(cfg.fontSize))

let inkColor = NSColor(calibratedRed: 0.118, green: 0.141, blue: 0.188, alpha: 1.0) // #1E2430
let hiColor = NSColor(calibratedRed: 1.0, green: 0.851, blue: 0.353, alpha: 1.0)    // #FFD95A

let shadow = NSShadow()
shadow.shadowColor = NSColor(calibratedRed: 0.08, green: 0.10, blue: 0.14, alpha: 0.48)
shadow.shadowBlurRadius = 10
shadow.shadowOffset = NSSize(width: 0, height: -3)

func buildAttributed(_ raw: String, isStroke: Bool) -> NSAttributedString {
    let result = NSMutableAttributedString()
    let parts = raw.components(separatedBy: "**")
    for (idx, part) in parts.enumerated() {
        if part.isEmpty { continue }
        let highlighted = (idx % 2 == 1)
        var attrs: [NSAttributedString.Key: Any] = [
            .font: font,
            .paragraphStyle: para
        ]
        if isStroke {
            attrs[.foregroundColor] = inkColor
            attrs[.strokeColor] = inkColor
            attrs[.strokeWidth] = CGFloat(cfg.strokeWidth)
            attrs[.shadow] = shadow
        } else {
            attrs[.foregroundColor] = highlighted ? hiColor : NSColor.white
        }
        result.append(NSAttributedString(string: part, attributes: attrs))
    }
    return result
}

for job in cfg.jobs {
    guard let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: Int(W), pixelsHigh: Int(H),
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    ) else { exit(1) }

    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)!
    NSColor.clear.setFill()
    NSRect(x: 0, y: 0, width: W, height: H).fill()

    if !job.text.isEmpty {
        let attrStroke = buildAttributed(job.text, isStroke: true)
        let attrFill = buildAttributed(job.text, isStroke: false)
        let maxRect = NSSize(width: W - 160, height: 320)
        let bounds = attrFill.boundingRect(with: maxRect, options: [.usesLineFragmentOrigin, .usesFontLeading])
        let centerY = H * CGFloat(1.0 - cfg.yRatio)
        let drawRect = NSRect(
            x: 80,
            y: centerY - bounds.height / 2.0,
            width: W - 160,
            height: bounds.height + 20
        )
        attrStroke.draw(with: drawRect, options: [.usesLineFragmentOrigin, .usesFontLeading])
        attrFill.draw(with: drawRect, options: [.usesLineFragmentOrigin, .usesFontLeading])
    }
    NSGraphicsContext.restoreGraphicsState()
    let png = rep.representation(using: .png, properties: [:])!
    try! png.write(to: URL(fileURLWithPath: job.file))
}
'''


def main() -> None:
    parser = argparse.ArgumentParser(description="Render subtitles into one ProRes 4444 transparent overlay .mov")
    parser.add_argument("--timeline", type=pathlib.Path, required=True, help="work/aligned_timeline.json 或 work/subs.json")
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("work/clips_ready/subtitles_overlay.mov"))
    parser.add_argument("--burn-onto", type=pathlib.Path, default=None, help="可选：直接把透明字幕叠压到指定导出视频上")
    parser.add_argument("--fps", type=int, default=15, help="透明字幕轨帧率（默认 15fps，体积小且 Editroom 60fps 序列无缝兼容）")
    parser.add_argument("--font-size", type=float, default=42.0)
    parser.add_argument("--y-ratio", type=float, default=0.922, help="字幕中心纵向位置 0(顶)~1(底)，默认 0.922")
    parser.add_argument("--stroke-width", type=float, default=18.0)
    args = parser.parse_args()

    raw = json.loads(args.timeline.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        subs = raw["subtitles"]
        total_dur = float(raw.get("total_dur", subs[-1]["end"] + 0.5 if subs else 1.0))
    else:
        subs = raw
        total_dur = float(subs[-1]["end"] + 0.5 if subs else 1.0)

    subs = sorted(subs, key=lambda x: float(x["start"]))
    args.out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="sub_overlay_") as td:
        td_path = pathlib.Path(td)
        blank_png = td_path / "blank.png"
        jobs = [{"file": str(blank_png), "text": ""}]
        sub_pngs: list[pathlib.Path] = []
        for idx, s in enumerate(subs):
            p = td_path / f"sub_{idx:04d}.png"
            sub_pngs.append(p)
            jobs.append({"file": str(p), "text": s["text"]})

        cfg = {
            "width": 1920,
            "height": 1080,
            "fontName": "PingFangSC-Semibold",
            "fontSize": args.font_size,
            "yRatio": args.y_ratio,
            "strokeWidth": args.stroke_width,
            "jobs": jobs,
        }
        cfg_path = td_path / "jobs.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        swift_path = td_path / "render.swift"
        swift_path.write_text(SWIFT_RENDERER, encoding="utf-8")

        print(f"Rendering {len(subs)} transparent subtitle cards via native CoreText...")
        subprocess.run(
            ["swift", "-module-cache-path", "/tmp/swift_modcache", str(swift_path), str(cfg_path)],
            check=True,
        )

        # Build exact timeline concat list (blank gaps + subtitle cards)
        lines: list[str] = []
        cursor = 0.0
        for s, png in zip(subs, sub_pngs):
            st = max(cursor, float(s["start"]))
            et = max(st + 0.1, float(s["end"]))
            if st - cursor >= 0.02:
                lines.append(f"file '{blank_png}'")
                lines.append(f"duration {st - cursor:.4f}")
            lines.append(f"file '{png}'")
            lines.append(f"duration {et - st:.4f}")
            cursor = et
        if total_dur - cursor > 0.02:
            lines.append(f"file '{blank_png}'")
            lines.append(f"duration {total_dur - cursor:.4f}")
        lines.append(f"file '{blank_png}'")

        concat_txt = td_path / "concat.txt"
        concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

        if args.burn_onto:
            print(f"Burning subtitles directly onto {args.burn_onto} -> {args.out}")
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(args.burn_onto),
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-filter_complex", "[0:v][1:v]overlay=0:0:shortest=1",
                "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
                "-c:a", "copy", str(args.out),
            ], check=True)
        else:
            print(f"Encoding single ProRes 4444 Alpha track ({total_dur:.2f}s @ {args.fps}fps) -> {args.out}")
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
                "-vendor", "apl0", "-r", str(args.fps), "-an",
                str(args.out),
            ], check=True)

    size_mb = args.out.stat().st_size / (1024 * 1024)
    print(f"OK: {args.out} ({size_mb:.1f} MB) — 可在 Editroom V3 轨一次性 import_media + add_clip 导入！")


if __name__ == "__main__":
    main()
