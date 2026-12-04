<div align="center">

# 🎬 Tech Tutorial Video Workflow v2

**技术教程视频全自动剪辑工作流 · AI Agent Skill**

*唯一数据源 `storyboard.json` × 暖米白漫画白板 60fps 动态画面 × Apple Silicon 离线词级四锁对齐 × Editroom MCP 全自动搭轨*

[![Resolution](https://img.shields.io/badge/Output-1920%C3%971080%20%40%2060fps-3b82f6?style=for-the-badge)](./SKILL.md)
[![ASR](https://img.shields.io/badge/ASR-mlx--whisper%20Offline-34c77b?style=for-the-badge)](./scripts/run_asr_and_diff.py)
[![Subtitles](https://img.shields.io/badge/Subtitles-macOS%20CoreText%20Zero--MCP-ffd95a?style=for-the-badge&labelColor=1e2430)](./scripts/render_subtitle_overlay.py)
[![Timeline](https://img.shields.io/badge/Editroom-MCP%20Auto--Assembly-8b5cf6?style=for-the-badge)](./SKILL.md)
[![Platform](https://img.shields.io/badge/macOS-Apple%20Silicon-1e2430?style=for-the-badge&logo=apple&logoColor=white)](#环境准备)

[核心亮点](#-为什么需要这套工作流) · [六阶段流水线](#-六阶段全自动流水线) · [视觉风格](#-双视觉主题规范) · [快速上手](#-快速上手) · [工具链一览](#-仓库结构与脚本清单) · [轨道蓝图](#-editroom-多轨成品蓝图)

</div>

---

## ✨ 为什么需要这套工作流？

传统 AI 辅助剪辑长技术教程（8～15 分钟）有四大顽疾：**多份文稿反复抄写耗光 Token、中后段音画/字幕越漂越远、静态黑底 PPT 留存低、逐条调 MCP 插几百条字幕慢到崩溃**。

本 Skill 用一套工程化流水线从根源解决上述全部痛点：

| 传统痛点 | Tech Tutorial Video Workflow v2 解法 |
| :--- | :--- |
| 📝 提词稿、字幕稿、分镜表各写一份，改一处漏三处 | **唯一数据源 [`storyboard.json`](./references/storyboard_schema.md)**：口播即字幕、拍点即画面/音效/转场，一次定稿自动派生提词稿、字幕、时间轴与 B 站章节 |
| 🐌 10 分钟长录音越往后音画漂移越严重 | **25～45s 短段铁律 + 四锁对齐**：`mlx-whisper` 离线词级强制对齐（毫秒级）+ 拍级兜底 + 语速密度异常自动报警，零跨段误差累积 |
| 🗣️ 录口播念错卡壳，人工/AI 逐段听音费时费钱 | **离线 ASR 自动挑废句 (`--mode retakes`)**：自动标红重复卡壳 `[SUSPECT]` 块，省掉 80% 听音 Token；一键压紧气口至 `0.14s` 并归一化至 `-16 LUFS` |
| 😴 黑底静态 PPT 像念经，观众 15 秒划走 | **暖米白手绘漫画白板 60fps 动态风**：手账点阵纸 + 粗墨水硬投影 + 常驻小机器人「小 A」+ 持续微动画；Chrome DevTools 闪绿帧一键连播 + 多线程无缝循环切片 |
| 💥 调 300 次字幕 MCP 慢如蜗牛且透明轨踩坑 | **macOS 原生 CoreText 并行直合 V1**：零外部依赖渲染 `PingFangSC-Semibold` + `**关键词**` 暖黄高亮描边，20 秒压完 40 段 1080p60 视频，**0 次字幕 MCP 调用** |
| 🗂️ 剪完一期硬盘暴涨十几 GB，又怕误删工程素材 | **两阶段安全瘦身 [`cleanup_work.py`](./scripts/cleanup_work.py)**：`pre-export` 严格保护 Editroom 引用文件，`post-export` 导出成片后一键释放大体积中间切片 |

---

## 🚀 六阶段全自动流水线

```mermaid
flowchart LR
    subgraph P1["Phase 1 · 唯一数据源"]
        SB["storyboard.json<br/>短段25~45s · 黑话审计"]
        TP["纯口播提词稿.md"]
        VS["visual_states.json"]
        HTML["60fps 漫画白板 HTML"]
        SB --> TP
        SB --> VS
        SB --> HTML
    end

    subgraph P2["Phase 2 · 极简采集"]
        REC["开场露脸 8~12s<br/>+ 短段纯口播 m4a<br/>(+ 可选静音录屏)"]
        TP -.-> REC
    end

    subgraph P3["Phase 3 · 精剪与四锁对齐"]
        INS["inspect_audio.py<br/>自然排序 + 切片体检"]
        ASR["run_asr_and_diff.py<br/>挑废句 + 词级转写"]
        CLN["clean_audio.py<br/>去废句 + -16 LUFS"]
        ALN["align_storyboard.py<br/>四锁对齐 + 改词Diff"]
        REC --> INS --> ASR --> CLN --> ALN
    end

    subgraph P4["Phase 4 · 60fps 动态与字幕"]
        CAP["DevTools 一键连播<br/>#00ff00 绿帧同步"]
        SLC["slice_recorded_states.py<br/>并行切片 1080p60"]
        PRP["prep_screen_clips.py<br/>露脸/录屏精裁 + 封面"]
        SUB["render_subtitle_overlay.py<br/>CoreText 并行直合 V1"]
        SFX["render_slides_and_sfx.py<br/>whoosh / pop / ding"]
        HTML --> CAP --> SLC --> SUB
        PRP --> SUB
        ALN --> SLC
        ALN --> SUB
    end

    subgraph P5["Phase 5 · Editroom MCP"]
        ER["自动建轨搭片<br/>V1 主画面含字幕 · A1 人声<br/>A2 BGM · A3 UI音效"]
        SUB --> ER
        CLN --> ER
        SFX --> ER
    end

    subgraph P6["Phase 6 · 验收与交付"]
        QA["get_frame 四点抽检<br/>章节.txt · 封面.png · .srt<br/>cleanup_work.py 瘦身"]
        ER --> QA
    end
```

---

## 🎨 双视觉主题规范

详见 [`references/html_deck_template.md`](./references/html_deck_template.md)，内置 1600×900 舞台满屏无白边锁定与底部 `y > 0.86` 字幕绝对安全区：

### 1. 默认主风格：暖米白手绘漫画白板（60fps 动态 MP4）
专为概念科普、架构原理与 AI 工作流打造，自带常驻小机器人「小 A」和 5 套漫画版式（痛点小剧场 / 手账拆解本 / 4 格连环画 / 结构优先级图 / 金句手账海报）：

| 角色 | 色值 | 用途 |
| :--- | :--- | :--- |
| 🧻 手账点阵底纸 | `#fdf8ee` + `#d8ccb8` 点阵 | 温暖明亮、告别冰冷黑底 PPT |
| 🖋️ 粗墨水描边 | `#1e2430` (`2.5~3.5px` + 硬投影) | 漫画手绘质感、强视觉锚点 |
| 💛 荧光黄高亮 | `#ffd95a` / `#fff5cc` | 关键词字幕高亮、聚焦便签纸 |
| 💚 薄荷绿 | `#34c77b` / `#dcfce9` | 正确解法、低消耗、通过态 |
| 💙 晴空蓝 | `#3b82f6` / `#dbeafe` | 目录节点、工具链、执行流 |
| ❤️ 珊瑚红 | `#f25f5c` / `#ffe4e6` | 踩坑警告、死穴、划掉误区 |
| 💜 香芋紫 | `#8b5cf6` / `#ede9fe` | 抽象总结、高阶能力演进 |

### 2. 备选风格：暗黑科技代码聚光灯
当整期视频以大段真实 IDE 源码逐行剖析为主时切换，采用 GitHub Dark 色板（`#0d1117` / `#39d0d8`），配备 **GPS 定位面包屑 + 聚光灯代码高亮 + 真实数据 Trace 卡 + 角落名词小贴士气泡**。

---

## ⚡ 快速上手

### 1. 安装 Skill 到本地 Agent

```bash
# 克隆到 Antigravity 全局 Skills 目录
git clone https://github.com/songyipan/tech-tutorial-video-workflow.git \
  ~/.gemini/config/skills/tech-tutorial-video-workflow
```

### 2. 环境准备（仅首次安装，后续全离线复用）

Skill 仓库本身仅保留轻量 Python 脚本与规范文档，所有大体积二进制与模型权重均存放在系统缓存目录：

```bash
# 1) 音视频处理核心
brew install ffmpeg

# 2) Apple Silicon 本地离线中文词级 ASR（强烈推荐，秒级转写 + 自动挑废句）
uv tool install --index-url https://pypi.tuna.tsinghua.edu.cn/simple mlx-whisper
```

> **零配置说明**：
> - **字幕渲染**：直接调用 macOS 系统自带 `/usr/bin/swift` + CoreText `PingFangSC-Semibold`，**零 pip 依赖**。
> - **中文 ASR 模型权重**：首次运行 `run_asr_and_diff.py` 时，会自动从 ModelScope 国内镜像满速拉取 `whisper-large-v3-turbo-q4`（约 442 MB）并永久缓存至 `~/.cache/mlx-whisper/whisper-large-v3-turbo-q4/`。
> - **MCP 依赖**：需在 Agent 环境中启用 **Chrome DevTools MCP**（60fps 自动化录屏）与 **Editroom MCP**（全自动多轨组装与视觉验收）。

### 3. 直接在对话中召唤它

只需告诉你的 AI Agent：

> *"用 `tech-tutorial-video-workflow` 帮我策划并制作一期 8 分钟的《xxx》技术教程视频，先写 `storyboard.json` 提词稿和暖米白漫画白板动态 HTML。"*

当你录完开场视频和几段 30 秒口播 `.m4a` 后，直接把素材目录丢给 Agent，后续的 **挑废句 → 精剪归一化 → 词级四锁对齐 → DevTools 60fps 连播切片 → CoreText 并行压字幕 → Editroom 多轨搭片 → 抽帧验收与生成封面/章节** 全程自动完成。

---

## 🧰 仓库结构与脚本清单

```text
tech-tutorial-video-workflow/
├── SKILL.md                              # 核心工作流总控 SOP（Phase 1 ~ Phase 6）
├── README.md                             # 项目说明文档
├── references/
│   ├── storyboard_schema.md              # storyboard.json 唯一数据源字段契约与防漂移铁律
│   └── html_deck_template.md             # 漫画白板 60fps & 暗黑代码聚光灯双风格 HTML 规范
└── scripts/
    ├── render_teleprompter.py            # [Phase 1] 从 storyboard.json 派生提词稿 .md + visual_states.json 并体检
    ├── inspect_audio.py                  # [Phase 3a] 中文/阿拉伯数字自然排序、静音切片体检、生成听音 MP3
    ├── run_asr_and_diff.py               # [Phase 3b] mlx-whisper 离线单进程批量转写 & 自动标红重录废句
    ├── clean_audio.py                    # [Phase 3b] 剪废句、0.14s 紧气口、12ms 防爆音淡化、两遍 -16 LUFS 归一化
    ├── align_storyboard.py               # [Phase 3c] 四锁精准对齐（ASR 毫秒级 / 拍级兜底）+ 改词 Diff + B站章节生成
    ├── slice_recorded_states.py          # [Phase 4a] 自动识别 #00ff00 绿帧，多线程切出 1080p60 无缝循环 MP4
    ├── render_slides_and_sfx.py          # [Phase 4a] 静态 PNG 渲染 + 物理合成柔和 UI 音效（whoosh / pop / ding）
    ├── prep_screen_clips.py              # [Phase 4b] 露脸框/静音录屏统一精裁 1080p60 (-an) + 一键抽 1080p 封面
    ├── render_subtitle_overlay.py        # [Phase 4c] macOS CoreText 渲染暖黄高亮字幕并 6~8 线程直合 V1 片段
    └── cleanup_work.py                   # [Phase 6] 两阶段安全磁盘瘦身（pre-export 护轨 / post-export 深度清理）
```

---

## 🎚️ Editroom 多轨成品蓝图

Phase 5 由 Agent 直读 `work/aligned_timeline.json` 自动组装（所有画面边界已自动对齐 `60fps` 整数帧，零黑帧、转场 100% 生效）：

```text
Sequence: 1920×1080 @ 60fps (SDR)

V3  [ 留空 — 字幕已毫秒级直合 V1，同步交付 .srt 备用 ]
V2  [ (可选) 真实录屏顶部场景角标 ]
V1  [ 00_intro 露脸 ]──dissolve──[ s00_b1 漫画60fps + 高亮字幕 ]──[ s01_b0 ... ]──fade_out(1.2s)
───────────────────────────────────────────────────────────────────────────────────────────────
A1  [ 精剪归一化纯人声 (-16 LUFS) · 0.14s 紧气口 · gain +5 dB ]
A2  [ 轻快垫底 BGM · clip -27 dB + 淡入淡出 · track -3 dB ]
A3  [ whoosh ]           [ pop ]                [ ding ]         (UI 音效 · track -10 dB)
```

### 🎁 0 Token 附赠发布资产
成片搭轨完成的同时，工作流会自动产出可直接用于 B 站 / 抖音 / YouTube 发布的配套文件：
- `*_纯口播提词稿.md`：按录音分段编号的清爽提词稿
- `*_字幕.srt`：与口播毫秒锁死、自动剥离高亮星号的标准外挂字幕
- `*_章节时间戳.txt`：可直接粘贴进 B 站 / YouTube 简介栏的章节目录
- `*_封面.png`：`1920×1080` 高清首帧封面图

---

## 🛡️ 内置工程红线

1. **黑话三分类审计（Jargon Audit）**：非主角黑话直接改大白话；核心术语首次出现必配半句生活类比；次要术语画面角落弹白话贴士。
2. **SVG 动画零飞位铁律**：绝不在同一 `<g>` 混用 SVG `transform="translate(...)"` 与 CSS 动画类，强制外层定位、内层动画。
3. **Editroom 工程保护红线**：搭轨前强制 `get_project` 检查，若当前打开着旧工程必须经用户明确确认，绝不静默覆盖。
4. **声画字幕双验收**：交付前必查 `align_storyboard.py` 语速体检零异常，并用 `get_frame` 抽查全片前/中/后至少 4 个时间点肉眼核对。

---

<div align="center">

Made with ❤️ for high-retention tech creators · Powered by **Storyboard SSOT + MLX + CoreText + Editroom MCP**

</div>
