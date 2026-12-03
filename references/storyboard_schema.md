# `storyboard.json` 唯一数据源规范（Single Source of Truth）

> **核心原则**：口播提词稿、最终字幕、画面切换拍点、UI 音效踩点，**全部由同一份 `storyboard.json` 派生**，严禁手写多份割裂的文本或按整段字数硬均摊字幕！

## 1. JSON 结构定义

```json
{
  "project": "06_Skill",
  "title": "到底什么是 AI Agent Skill？",
  "style": "comic_whiteboard",
  "fps": 60,
  "segments": [
    {
      "segment_id": "00_intro",
      "title": "开场钩子（真人露脸）",
      "record_type": "facecam",
      "beats": [
        {
          "id": "b001",
          "visual": "00_intro",
          "sfx": null,
          "transition": null,
          "lines": [
            "Skill 是我们工作和面试中\n经常提到的一个东西",
            "它没你想的那么简单",
            "它不只是一个文件夹\n但它又没你想的那么难，它只是一个文件夹"
          ]
        }
      ]
    },
    {
      "segment_id": "01_scratchpad",
      "title": "第 1 段：先搞懂草稿纸",
      "record_type": "voiceover",
      "beats": [
        {
          "id": "b002",
          "visual": "s00_b1",
          "sfx": "whoosh",
          "transition": "dissolve:0.30",
          "lines": [
            "在正式拆解 Skill 之前\n咱们先花 20 秒对齐一个最基础的概念",
            "保证哪怕你是纯小白\n后面也能一路秒懂"
          ]
        },
        {
          "id": "b003",
          "visual": "s01_b0",
          "sfx": "pop",
          "transition": "dissolve:0.22",
          "lines": [
            "平时你跟 AI 聊天可以想象\nAI 面前铺着一张有限大小的草稿纸",
            "行业里面叫它上下文"
          ]
        }
      ]
    }
  ]
}
```

## 2. 字段铁律

| 字段 | 说明 | 约束 |
| :--- | :--- | :--- |
| `segment_id` | 录音分段唯一 ID，直接对应用户录音文件名（如 `01_scratchpad.m4a`） | 必须以两位数字递增前缀开头，排序即播放顺序 |
| `record_type` | `facecam`（露脸开场） / `voiceover`（纯口播） / `screen_rec`（录屏配合） | 除开场外默认 `voiceover` |
| `beats[].id` | 画面拍点全局唯一 ID（`b001`, `b002`...） | 全片不可重复 |
| `beats[].visual` | 画面素材标识：HTML 动画拍点固定用 `s<两位幕号>_b<拍号>`（如 `s01_b0`），露脸用 `00_intro`，录屏用 `rec_<名>` | 必须与 HTML 中的 `(scene, beat)` 严格一一对应 |
| `beats[].sfx` | 切入本拍时叠加在 `A3` 的音效：`whoosh`（切大章）/ `pop`（局部推进）/ `ding`（核心金句）/ `null` | 克制使用，避免每句都响 |
| `beats[].transition` | 与上一拍衔接转场：`dissolve:0.30` / `dissolve:0.22` / `null`（硬切） | 大章切 `0.30`，同幕推进 `0.22` 或硬切 |
| `beats[].lines` | **口播即字幕**！数组每一项就是一条最终字幕卡片；支持用 `**关键词**` 标出暖黄高亮词（透明字幕轨自动渲染为 `#FFD95A`，`.srt` 自动去除星号） | **每条 ≤ 2 行，每行 ≤ 20~22 个中文字**（换行用 `\n`），标点简洁、去掉句末多余句号 |

## 3. 彻底杜绝长视频漂移的 3 条硬规则

1. **短段录音铁律（25~45 秒 / 段）**：
   - 每个 `segment` 的总字数严格控制在 **100 ~ 210 字（约 25 ~ 45 秒，1 个完整小节 / 2~4 个 beat）**。
   - 哪怕整期视频长达 12~15 分钟，也必须拆成 18~25 个短段，绝不允许出现超过 60 秒的超长单段录音！
   - 好处：① 念错重录成本极低；② 时间轴误差被物理锁死在单个短段内，绝不跨段滚雪球；③ 对齐与精剪耗费的 Token 锐减。
2. **一拍多句、原子绑定**：
   - 画面切换点永远绑定在 `beat` 的第一条 `lines[0]` 开口瞬间（提前 `0.05s` 预切更显利落），严禁凭感觉手猜时间戳。
3. **三锁派生（口播 ↔ 字幕 ↔ 画面）**：
   - Phase 1 写完 `storyboard.json` 后，立刻跑 `scripts/render_teleprompter.py` 自动生成提词稿 `.md` 与 `visual_states.json`；
   - Phase 3 精剪音频后，立刻跑 `scripts/align_storyboard.py` 生成唯一时间轴 `aligned_timeline.json`（含 `visual_events`、`subtitles`、`sfx_events`）与 `.srt`；
   - Phase 5 Editroom 搭轨只读取 `aligned_timeline.json`，**彻底消除二次抄写文本与手动换算时间戳**。
