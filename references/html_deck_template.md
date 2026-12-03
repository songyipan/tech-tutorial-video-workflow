# 补充画面 HTML 视觉规范（1600×900 舞台 · 双风格）

> **默认主风格**：**暖米白手绘漫画白板 60fps 动态风**（适合技术概念科普、架构原理、工作流讲解，生动有呼吸感、零死板 PPT 味）。
> **备选风格**：**暗黑科技代码聚光灯风**（仅当整期以大段真实 IDE 源码逐行拆解为主时选用）。

---

## 一、默认风格：暖米白手绘漫画白板（60fps 动态 MP4）

### 1. 视觉基因与色板
- **背景与纸感**：温暖米白手账点阵纸，彻底告别冷冰冰的黑底 PPT
  - `--bg: #fdf8ee`（主画布）+ 极浅暖灰点阵背景 `radial-gradient(#d8ccb8 1.4px, transparent 1.4px)`（`26px × 26px`）
  - `--ink: #1e2430`（粗墨水手绘描边与主标题，描边统一 `2.5px~3.5px solid #1e2430`，配漫画硬投影 `4px 5px 0 #1e2430` 或 `6px 6px 0 #1e2430`）
  - `--muted: #5c6573`（辅助说明）
- **高饱和手绘彩笔强调色**：
  - 荧光黄 `--yellow: #ffd95a` / `--yellow-bg: #fff5cc`（核心高亮、便签纸、标题下划线）
  - 薄荷绿 `--green: #34c77b` / `--green-bg: #dcfce9`（正确方案、通过、低消耗）
  - 晴空蓝 `--blue: #3b82f6` / `--blue-bg: #dbeafe`（目录、工具、流程节点）
  - 珊瑚红 `--red: #f25f5c` / `--red-bg: #ffe4e6`（踩坑警告、死穴、划掉错误）
  - 香芋紫 `--purple: #8b5cf6` / `--purple-bg: #ede9fe`（抽象总结、高阶能力）
- **常驻漫画角色「小 A」**：
  - 圆角方头小机器人 SVG 吉祥物（头顶天线球、腮红、动态眨眼/招手/汗滴/灯泡灵感表情），作为观众的视觉向导贯穿全片，把枯燥的系统机制演成“小剧场”。
- **留白与字幕安全区（强制）**：
  - 一屏只放 **1 个核心故事/视觉焦点**；主标题 ≤ 20 字，正文字号 ≥ 20px；
  - **画布底部 `y > 0.86`（底部约 `125px`）必须保留纯米白点阵留白**，专供 Editroom `V3` 中文字幕，严禁任何卡片压线！

### 2. 60fps 持续微动画规范（告别静态死板）
每幕画面都必须有**持续循环的柔和动态元素**（录成真实 60fps MP4 片段，而不是静态 PNG）：
- 角色悬浮呼吸（`anim-float`）、头顶灵感灯泡闪烁（`anim-pulse`）、手绘虚线箭头流动（`stroke-dashoffset` 动画）、便利贴轻摆、粒子/数据包沿着路径移动、进度条或计数跳动。
- **SVG 动画防错位铁律（极重要！）**：
  - **绝不允许**在同一个 SVG `<g>` 标签上同时写 SVG `transform="translate(x, y)"` 和带 CSS `transform` 的动画类（CSS `transform` 会直接覆盖 SVG `translate`，导致元素飞到左上角穿帮！）。
  - 正确写法永远是**双层嵌套**：
    ```xml
    <!-- 外层只负责静态定位 -->
    <g transform="translate(420, 260)">
      <!-- 内层只负责 CSS 浮动/摇摆动画 -->
      <g class="anim-float">...</g>
    </g>
    ```

### 3. 全幅满屏无白边渲染铁律（配合 Chrome DevTools 录制 60fps MP4）
- 舞台容器 `#stage` 必须锁死尺寸防止在 flex 居中容器中被压缩出现左右白边：
  ```css
  #stage {
    width: 1600px;
    height: 900px;
    min-width: 1600px;
    min-height: 900px;
    flex-shrink: 0;
    position: relative;
    overflow: hidden;
    background: var(--bg);
  }
  body.pure { margin: 0; background: var(--bg); }
  body.pure #stage { border-radius: 0 !important; box-shadow: none !important; }
  ```
- 必须暴露全局 JS 控制函数 `window.goToState(sceneIdx, beatIdx)`、`?s=<scene>&b=<beat>&pure=1` URL 钩子，以及一键自动连播录屏器 **`window.autoPlayStates(states, holdMs)`**（每切换一个状态前自动全屏闪 `#00ff00` 绿色同步帧 `140ms`，配合 `scripts/slice_recorded_states.py` 全自动精准切片，AI 只需 1 次触发，无需分批手切！）：
  ```js
  window.flashGreen = (ms = 140) => new Promise(resolve => {
    const el = document.createElement('div');
    el.style.cssText = 'position:fixed;inset:0;background:#00ff00;z-index:999999;';
    document.body.appendChild(el);
    setTimeout(() => { el.remove(); resolve(); }, ms);
  });
  // states: work/visual_states.json 中的 [[label, sceneIdx, beatIdx], ...]
  window.autoPlayStates = async (states, holdMs = 4500) => {
    document.body.classList.add('pure');
    for (const [, s, b] of states) {
      await window.flashGreen(140);
      window.goToState(s, b);
      await new Promise(r => setTimeout(r, holdMs));
    }
    return `DONE:${states.length}`;
  };
  ```
- 录制流程：Chrome DevTools MCP 打开 `补充画面.html?pure=1` → `resize_page(1120, 630)`（Retina 2x 精确 `2240×1260` 16:9）→ `screencast_start()` → `evaluate_script` 调用 `await window.autoPlayStates(states, 4500)` → `screencast_stop()` → 交给 `scripts/slice_recorded_states.py` 并行切出全部 `1920×1080 @ 60fps` 无音轨 MP4（`-an`）。

### 4. 必备 5 种手绘漫画版式
1. **痛点 / 对比小剧场**：左右漫画分栏（旧痛点汗流浃背/爆炸红线 vs 新解法轻松发光），用生活类比（如草稿纸、往咖啡加盐、菜谱书脊）一眼讲透。
2. **实物拆解手账本（Notebook Spotlight）**：左侧手绘笔记本/文件夹树，右侧 3 张可逐拍点亮的便签解说卡（当前焦点亮荧光黄/粗黑框，非焦点柔和压暗至 `opacity: 0.30`）。
3. **4 格连环画全链路（Comic Trace）**：用 4 格编号漫画框配具体真实数据（如 `sales.csv` → `read("SKILL.md")` → 后台终端 0 Token 跑脚本 → 成品输出）串起幕后执行步骤。
4. **结构地图 / 优先级分层图**：只画本节真正涉及的 **3~4 个核心节点** 与流动箭头，过滤一切无关噪音。
5. **收尾金句手账海报**：手绘胶带贴纸 + 大号荧光笔划重点金句卡，顶部留出对比演进线，底部留足字幕安全区。

---

## 二、备选风格：暗黑科技聚光灯（仅用于大段真实代码拆解）

当某期视频以大段真实代码逐行剖析为主时，可切回 GitHub Dark 风格：
- **色板**：`--stage: #0d1117`、`--card: #141a23`、`--text: #eef3f8`、`--cyan: #39d0d8`、`--green: #3fb950`、`--red: #ff7b72`。
- **代码聚光灯规范**：顶部加 **GPS 定位面包屑**（如 `入口 → [ 正在看：mcp_server.py ] → 返回`），左栏 Mac 暗黑代码窗（8~12 行骨架 + `.spot-block.lit` 青色发光左边框，其余压暗至 `0.22`），右栏 3 张带真实输入/输出值的要点卡，角落配 **名词小贴士气泡**。
- 同样必须遵守 `body.pure` 全幅满屏、底部 `y > 0.86` 字幕安全区、`?s=X&b=Y&pure=1` 渲染钩子。
