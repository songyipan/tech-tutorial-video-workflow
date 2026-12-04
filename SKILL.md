---
name: tech-tutorial-video-workflow
description: >-
  End-to-end production workflow for high-retention Douyin/Bilibili technical and coding tutorial videos.
  Use when the user wants to plan, script via a single-source-of-truth storyboard.json (binding exact teleprompter/subtitle lines to visual beats),
  build demo code, generate warm hand-drawn comic whiteboard 60fps animated HTML visuals (or dark-mode code spotlight visuals),
  clean and de-retake short-segment human voiceovers, run beat-locked audio-visual-subtitle alignment,
  and automatically assemble a polished 1080p60 multi-track timeline (with transitions, BGM, subtle UI SFX, and synced Chinese subtitles)
  inside Editroom MCP.
---

# 技术教程视频全自动剪辑工作流 v2（JSON 唯一数据源 + 漫画白板动态风 + 四锁对齐）

这套工作流通过 **唯一数据源 `storyboard.json`** 将「提词稿 / 中文字幕 / 暖米白手绘漫画白板 60fps 动态画面 / UI 音效」在源头锁死，并借助**短段录音（25~45s）+ 词级/拍级强制对齐**，彻底消灭长视频音画漂移、字幕错位与重复写稿消耗 Token 的问题，全自动组装成抖音/B站高质感 `1920×1080 @ 60fps` 成片。

---

## 环境依赖（Skill 目录仅存轻脚本，大体积二进制/权重放系统缓存）

| 依赖 | 作用 | 安装/缓存位置（仅首次安装，后续永久离线复用） |
| :--- | :--- | :--- |
| `ffmpeg` / `ffprobe` | 音频精剪、画面切片与字幕合入 | `/opt/homebrew/bin/ffmpeg`（`brew install ffmpeg`） |
| `swift`（macOS 自带） | CoreText `PingFang SC` 渲染暖黄高亮字幕 | 系统自带 `/usr/bin/swift`（零 pip 依赖） |
| `mlx-whisper` | Apple Silicon 离线中文词级 ASR + 挑废句 | `~/.local/bin/mlx_whisper`（首次缺省时执行 `uv tool install --index-url https://pypi.tuna.tsinghua.edu.cn/simple mlx-whisper`） |
| `whisper-large-v3-turbo-q4` | 4-bit 量化中文语音权重（~442 MB） | `~/.cache/mlx-whisper/whisper-large-v3-turbo-q4/`（`run_asr_and_diff.py` 自动从 ModelScope 国内镜像拉取并永久缓存） |

---

## 工作流总览（6 个阶段）

```text
Phase 1 备料与 JSON 契约  →  Phase 2 短段采素材      →  Phase 3 精剪 + 四锁对齐
(storyboard.json + 漫画HTML)   (25~45s/段，按ID命名)      (删废句 + ASR/拍级锚定)
                                                               ↓
Phase 6 声画字幕抽查验收  ←  Phase 5 Editroom 搭轨  ←  Phase 4 60fps动态渲染 + SFX
(get_frame + 同步抽查)        (直读 aligned_timeline)     (DevTools 2K录屏切MP4)
```

---

## Phase 1：备料（`storyboard.json` 唯一数据源 + 漫画白板动态 HTML）

1. **编写唯一数据源 `storyboard.json`（最核心！省 Token + 零错位根基）**：
   - 严格遵循 [storyboard.json 规范](./references/storyboard_schema.md) 一次性定稿：
     - **短段切分铁律**：每个 `segment` 严格控制在 **100~210 字（约 25~45 秒，1 个完整小节 / 2~4 个 beat）**，绝不把 10 分钟视频只切 5~8 个 2 分钟超长段！
     - **口播即字幕**：每个 `beat` 下的 `lines` 数组，每一项就已经按字幕规范断好句（≤2 行，每行 ≤20~22 字），后续**直接作为提词稿与最终字幕原稿，零二次改写**。
     - **画面/音效源头绑定**：每个 `beat` 直接声明 `visual`（如 `s03_b2`）、`sfx`（`whoosh`/`pop`/`ding`/`null`）与 `transition`（`dissolve:0.30`/`dissolve:0.22`/`null`）。
   - **黑话三分类审计（Jargon Audit）**：
     - **A 类（非本节主角的底层黑话）→ 直接删掉改说大白话**；
     - **B 类（核心概念词）→ 首次出现必配半句话生活类比**；
     - **C 类（次要术语）→ 口播轻带过，画面角落弹白话小贴士气泡**。
   - 写完 `storyboard.json` 后，立即运行 [render_teleprompter.py](./scripts/render_teleprompter.py) 自动派生两份产物并体检（超 50s 长段或超长字幕行会自动报警）：
     ```bash
     python3 <skill_dir>/scripts/render_teleprompter.py --storyboard <project>/storyboard.json
     ```
     自动生成 `<project>_纯口播提词稿.md`（按录音文件名分组）与 `work/visual_states.json`（待渲染画面拍点总表）。
   - **重要原则**：用户开始录音后，严禁擅自改动已录正文；只允许增补独立分段。

2. **编写动态补充画面 HTML（默认：暖米白手绘漫画白板 60fps 动态风）**：
   - 严格遵循 [补充画面 HTML 视觉规范](./references/html_deck_template.md)：
     - **默认主风格**：暖米白点阵手账纸 `#fdf8ee` + 粗墨水手绘边框 `#1e2430` + 漫画硬投影 + 常驻小机器人「小 A」+ 60fps 持续微动画（悬浮呼吸、虚线流动、气泡轻摆、粒子流转），彻底告别死板静态黑底 PPT；
     - **备选风格**：仅当整期以大段真实代码逐行拆解为主时，选用暗黑代码聚光灯风（配 GPS 定位面包屑 + 真实数据 Trace）。
     - **防错位与满屏铁律**：
       - `#stage` 必加 `min-width: 1600px; min-height: 900px; flex-shrink: 0;`（防缩屏出现左右白边）；
       - SVG 元素绝不可在同一 `<g>` 上混用 `transform="translate(...)"` 与 CSS 动画类（必须外层 `<g>` 定位、内层 `<g>` 动画）；
       - 画布底部 `y > 0.86` 必须留白给 `V3` 字幕，零遮挡。
   - 若本期含实跑演示代码：先在目标仓跑通最小入口并确认终端输出无截断。

---

## Phase 2：用户极简采素材（声画分离 + 短段录音）

指导用户对照 `<project>_纯口播提词稿.md` 单独采集素材：
1. **开头露脸视频（`8~12s`，带声音）**：看着镜头直拍开场钩子。
2. **短段纯口播录音（`口播/01_xxx.m4a`, `02_xxx.m4a` ...）**：
   - 文件名与 `storyboard.json` 的 `segment_id` 一一对应，**每段 25~45 秒**；
   - 关摄像头放松念稿，念错不停录，停半秒重念该句即可。
3. **（可选）静音录屏（`录屏/*.mov`）**：仅在需要展示真实 IDE/终端实跑时用 Recordly 关摄像头录制。

---

## Phase 3：手术级人声精剪 + 四锁精准对齐（零漂移核心！）

1. **切片体检 + 生成轻量听音 MP3（自动中文数字自然排序 + 绑定 `storyboard.json`）**：
   ```bash
   PATH="/opt/homebrew/bin:$PATH" python3 <skill_dir>/scripts/inspect_audio.py \
     --intro 开头露脸.mp4 --audio-dir 口播 --storyboard storyboard.json --out-dir work/inspect
   ```
2. **听音删废句 + 统一响度精剪**：
   - **自动启用本地中文 ASR（`mlx-whisper`）**：先运行 [run_asr_and_diff.py](./scripts/run_asr_and_diff.py) 自动检测本机 ASR 并标出重复卡壳的 `[SUSPECT]` 候选废块（省掉 80% 听音 Token）；若脚本返回退出码 `2`（尚未安装），**主动发起一次 `uv tool install --index-url https://pypi.tuna.tsinghua.edu.cn/simple mlx-whisper` 安装**（安装后永久留在本机 `~/.local/bin/mlx_whisper`，模型权重会由脚本自动从 ModelScope 拉取缓存至 `~/.cache/mlx-whisper/whisper-large-v3-turbo-q4/`，后续每期完全离线运行）：
     ```bash
     python3 <skill_dir>/scripts/run_asr_and_diff.py --mode retakes --chunks work/inspect/chunks.json --out-dir work/asr_raw
     ```
   - AI 只需用 `read_file` 复核标红 `[SUSPECT]` 的那几秒（无 ASR 时再回退到逐段听 `work/inspect/*.mp3`），在 `manifest.json` 标记 `drops`；
   - 运行 [clean_audio.py](./scripts/clean_audio.py) 剪除废句、压紧句间空白至 `0.14s`（`12ms` 首尾 fade 防爆音）、两遍归一化至 `-16 LUFS`，产出 `work/audio_clean/*_clean.wav`、`work/timeline_plan.json`、`work/kept_chunks_global.json`。
3. **执行「语音 ↔ 字幕 ↔ 画面 ↔ 音效」四锁精准对齐 + 口语改词 Diff 检出（严禁整段按字数均摊！）**：
   运行 [align_storyboard.py](./scripts/align_storyboard.py) 生成唯一搭轨蓝图 `work/aligned_timeline.json` 与 `<project>_字幕.srt`：
   - **模式 A（强烈推荐 · 毫秒级精准）—— 本地中文 ASR 词级强制对齐**：
     先对精剪音频跑词级转写，再执行四锁对齐：
     ```bash
     python3 <skill_dir>/scripts/run_asr_and_diff.py --mode align --audio-dir work/audio_clean --out-dir work/asr
     python3 <skill_dir>/scripts/align_storyboard.py \
       --storyboard storyboard.json --plan work/timeline_plan.json --asr-dir work/asr
     ```
     脚本会自动：① 用单调序列对齐将真实语速时间戳锁定回 `storyboard.json` 原稿（保留原稿零错字 + 专业英文词准确 + 画面在每拍首句开口前 `0.05s` 精准切入）；② 对临场改词偏离度超 35% 的句子输出 `[DIFF]` 实录对照，及时同步字幕避免“嘴型和字幕打架”！
     > 注：不要用 Editroom 内置转写做中文识别（常落入英文 locale）。未装本地 ASR 时执行一次 `uv tool install --index-url https://pypi.tuna.tsinghua.edu.cn/simple mlx-whisper` 即可。
   - **模式 B（无 ASR 时的兜底）—— 拍级 Chunk 显式锚定**：
     在 `work/beat_anchors.json` 中给每个短 `beat_id` 显式绑定其起始保留 `chunk_idx`（因每段仅 25~45s、8~14 个 chunk，核对极准），再运行：
     ```bash
     python3 <skill_dir>/scripts/align_storyboard.py \
       --storyboard storyboard.json --plan work/timeline_plan.json \
       --kept work/kept_chunks_global.json --anchors work/beat_anchors.json
     ```
     脚本**绝不跨整段按字数均摊**，且会自动执行**语速密度体检**（`< 1.3` 或 `> 8.5` 字/秒立即报警），在进 Editroom 前就把错位掐死！

---

## Phase 4：一键录制 60fps 动态画面 + 直合 V1 字幕 + 音效合成

1. **暖米白漫画白板（默认）—— 一键连播录制 + 自动并行切片**：
   - 使用 Chrome DevTools MCP 打开 `补充画面.html?pure=1`，`resize_page(1120, 630)`（Retina 2x 精确 `2240×1260` 16:9 全幅）；
   - 开启 `screencast_start()`（不传自定义 `filePath`），调用 HTML 内置的 **`await window.autoPlayStates(states, 4500)`**（按 `work/visual_states.json` 依次闪绿帧 `#00ff00` 并播放每拍 4.5s，若拍点多于 20 个可分 2 批），完成后 `screencast_stop()`；
   - 运行 [slice_recorded_states.py](./scripts/slice_recorded_states.py) 自动检测绿帧并并行切出全部 `1920×1080 @ 60fps` 无音轨 MP4（`-an`）：
     ```bash
     PATH="/opt/homebrew/bin:$PATH" python3 <skill_dir>/scripts/slice_recorded_states.py \
       --video <screencast.webm> --states work/visual_states.json --timeline work/aligned_timeline.json
     ```
   - **强制抽检**：用 `read_file` 查看至少 2 张切片首帧 JPG，确认 100% 满屏无白边、SVG 元素零飞位。
2. **将毫秒级对齐字幕直接并行合入 V1 画面片段（彻底零 Editroom 字幕 MCP 调用！）**：
   运行 [render_subtitle_overlay.py](./scripts/render_subtitle_overlay.py)：
   ```bash
   PATH="/opt/homebrew/bin:$PATH" python3 <skill_dir>/scripts/render_subtitle_overlay.py \
     --timeline work/aligned_timeline.json \
     --src-clips-dir work/clips_ready --out-clips-dir work/clips_subbed
   ```
   - 在 Phase 3 拿到毫秒级 ASR 对齐时间轴后执行，调用 macOS 原生 CoreText `PingFangSC-Semibold` 渲染透明字幕（自动支持 `**关键词**` 暖黄 `#FFD95A` 高亮 + `#1E2430` 粗墨水描边 + 柔和投影），6 线程并行压入全部 V1 片段（含开头露脸），约 20 秒搞定且完全规避 Editroom 上层视频轨不透明渲染 Alpha 通道的坑；
   - 也可加 `--burn-onto <exported.mp4> --out <final.mp4>` 在导出后一次性压制。
3. **（可选）静态 PNG 模式 + 3 枚轻音效合成**：
   - 若某期采用静态暗黑聚光灯风，或只需生成 `sfx_whoosh.wav` / `sfx_pop.wav` / `sfx_ding.wav`，调用 [render_slides_and_sfx.py](./scripts/render_slides_and_sfx.py)。
4. **预处理开头露脸与静音录屏**：
   - 运行 [prep_screen_clips.py](./scripts/prep_screen_clips.py) 精裁露脸框（去除桌面边框）、`-an` 剥离音轨，统一 `1920×1080 @ 60fps`（先于步骤 2 执行，这样露脸段也会一并合成同款字幕）。

---

## Phase 5：Editroom MCP 极速全自动搭轨（直读 `aligned_timeline.json`）

> **安全红线**：操作前先调用 `get_project` 检查当前时间轴；若用户开着旧工程，**必须先让用户新建空白工程或明确授权清空**，绝不静默覆盖！

1. **序列与标准轨（全程零字幕 MCP 调用！）**：
   - `set_sequence(width=1920, height=1080, fps=60, hdr=false)`
   - **`V1`**：带毫秒级字幕的主画面（直读 `work/clips_subbed/` + `aligned_timeline.json -> visual_events`，背靠背无缝衔接，**零黑帧**；按 `transition` 自动加 `dissolve`，末段加 `fade_out: 1.2`）
   - **`V2`**：（如有真实录屏）顶部场景角标
   - **`V3`**：留空（字幕已在 Phase 4 精准合入 `V1`，并同步留存 `<project>_字幕.srt` 备用；仅当用户明确要求在 Editroom 里逐条手改文字时，才回退到逐条 `add_title`）
   - **`A1`**：精剪归一化纯人声（`gain_db=5`）
   - **`A2`**：轻快垫底 BGM（单 clip `gain_db=-27` + 淡入淡出，轨 `gain_db=-3`）
   - **`A3`**：定制 UI 音效（直读 `aligned_timeline.json -> sfx_events`，轨 `gain_db=-10`）

---

## Phase 6：双维度验收、封面/章节导出与磁盘瘦身

1. **视觉与同步双验收（强制！）**：
   - 检查 `align_storyboard.py` 是否零 `[ERROR]` / 零语速异常告警（所有 `visual_events` 已自动对齐 `60fps` 整数帧边界，确保零黑帧、转场 100% 成功）；
   - 调用 `get_frame` 抽查全片 **前 / 中 / 后至少 4 个代表时间点**，用 `read_file` 肉眼确认：
     - 满屏无黑帧、无白边、无桌面边框；
     - 当前时间点上的 **`V1` 画面拍点内容** 与 **合入画面的底部字幕文字** 100% 匹配，且字幕稳坐底部安全区无遮挡。
2. **附赠发布资产（0 Token）**：
   - `<project>_章节时间戳.txt`：已由 `align_storyboard.py` 自动生成（可直接粘进 B 站/YouTube 简介）；
   - `<project>_封面.png`：可通过 `prep_screen_clips.py`（配置 `cover_src` / `cover_out`）从 `Scene 0` 一键抽取 `1920×1080` 高清封面图。
3. **交付提醒与磁盘瘦身**：
   - 提醒用户在 Editroom 中按 `Command + Shift + S` 另存新工程并空格预览；确认满意后再导出最终成片；
   - 导出前/后可运行 [cleanup_work.py](./scripts/cleanup_work.py) 安全清理 `work/` 中间切片（`--stage pre-export` 保护 Editroom 引用素材；`--stage post-export` 导出后深度瘦身）：
     ```bash
     python3 <skill_dir>/scripts/cleanup_work.py --work-dir work --stage pre-export
     ```
