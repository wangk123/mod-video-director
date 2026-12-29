# 视觉规范与确定性动画手册（阶段 3 参考）

在拆解参考截图、编写 HTML 动画、生成分片或查看 `qa_probe.py` 审片联系表前读取本文档。

---

## 1. 平台安全区规范（像素唯一真相）

所有文字、关键 UI 高亮与动效视觉重心必须落在安全框内。`qa_probe.py` 会在每张审片联系表上用半透明红色标出避让红区。

| 平台 | 分辨率 | 顶部红区 | 底部红区 | 左侧红区 | 右侧红区 | 安全区范围（`x, y, 宽, 高`） |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **抖音（默认）** | `1080 × 1920` | `0..150px`（状态/搜索栏） | `1540..1920px`（380px 文案/进度） | `0..60px` | `920..1080px`（160px 点赞/头像） | `x=60..920 (860px)`, `y=150..1540 (1390px)` |
| **B站** | `1920 × 1080` | `0..80px` | `940..1080px`（140px 字幕/进度） | `0..80px` | `1840..1920px` | `x=80..1840 (1760px)`, `y=80..940 (860px)` |

### 安全区内三层版式带
- **抖音竖屏（`1080×1920`）**：所有定位元素锁死在 `.safe-stage { left: 70px; top: 165px; width: 840px; height: 1345px; }` 内（距红区多留 10–30px 呼吸边距）：
  - 顶部标签带：`.safe-stage` 内 `0..115px`（画布 `y=165..280px`）
  - 核心画布与爆字带：`.safe-stage` 内 `135..1155px`（画布 `y=300..1320px`）
  - 底部字幕带：`.safe-stage` 内 `1185..1345px`（画布 `y=1350..1510px`）
- **B站横屏（`1920×1080`）**：锁死在 `.safe-stage { left: 90px; top: 90px; width: 1740px; height: 840px; }` 内：
  - 顶部章节条：`0..65px`（`y=90..155px`）
  - 核心画布区：`80..700px`（`y=170..790px`）
  - 底部字幕带：`720..840px`（`y=810..930px`）

### 桌面软件与报错弹窗手机可读性铁律（场景 6）
严禁把整张 `1080p/2K` 桌面软件窗口或整屏英文报错日志硬缩进抖音 `860px` 安全宽（手机上字会缩成蚂蚁）。必须经网格精裁使目标按钮/关键报错区占满安全宽的 **`≥75%`**，或直接用清晰的 HTML/SVG 卡片重绘核心报错项。

---

## 2. 三套内容自适应视觉预设

按内容类型匹配预设，严禁把暗黑赛博风硬套到明亮/治愈系游戏画面上。

```css
/* 预设 A: tool-terminal — Mod安装、报错排查、环境前置工具宣传 */
:root[data-theme="tool-terminal"] {
  --bg: #0f1117; --surface: #1a1f2e; --border: #2e374d;
  --text: #f8fafc; --muted: #94a3b8;
  --accent: #ffd60a; --danger: #ff4d4f; --success: #00e676;
}

/* 预设 B: game-card — 游戏内Mod讲解、QoL机制动画、攻略教程 */
:root[data-theme="game-card"] {
  --bg: #16181d; --surface: rgba(20, 24, 31, 0.88); --border: #f59e0b;
  --text: #ffffff; --muted: #cbd5e1;
  --accent: #fbbf24; --danger: #f43f5e; --success: #22c55e;
}

/* 预设 C: comic-contrast — 人物/NPC/剧情漫画反差叙事 */
:root[data-theme="comic-contrast"] {
  --bg: #f8f5ef; --surface: #ffffff; --border: #111827;
  --text: #111827; --muted: #4b5563;
  --accent: #ef4444; --danger: #dc2626; --success: #16a34a;
}
```

**字号底线（基于 `1080px` 竖屏宽）：**
- 字体栈：`"PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif`，标题与标签一律 `font-weight: 700` 或 `900`。
- 主标题/爆字 `64–88px`；卡片文案 `36–46px`；口播字幕 `44–52px` 配深色描边或投影；全画布严禁出现 `<28px` 小字。

---

## 3. 爆款参考图 / 参考视频拆解（突破预设天花板）

当用户提供 1–3 张喜欢博主的参考截图（或本地参考视频 —— 通过 `qa_probe.py` 抽 6 帧参考表，具体参数见 `--help`）：
1. 亲自看图提取 4 项具体视觉特征：
   - **配色比例**：底色、卡片底、主强调色与警示色。
   - **字号与标签层级**：顶标样式、字幕配色与描边厚度、关键词高亮方式。
   - **构图占比**：实机画面与纯色/模糊底的比例、圆角与边框粗细。
   - **切镜节奏**：视觉状态变化间隔与转场质感（硬切 / 滑动 / 弹入）。
2. 直接覆盖该项目 HTML 内的 CSS 变量与排版层级，不再退回默认预设。

---

## 4. 四类渲染方式与音画对齐统一管线

分镜中的 4 种渲染方式各对应一条确定性脚本路径，产出分片流签名完全一致（`H.264 yuv420p CFR 30fps + BT.709 + 48kHz stereo AAC + faststart`）：

1. **`实机短片`** → 由 `normalize_media.py` 将横屏实机转为竖屏（模糊铺底或已确认的网格精裁），可选加安全区顶标，混入分段 TTS 并自动将原声压低至 `-20dB`，同时精确对齐 TTS 时长（超长裁切，略短则定格尾帧补齐）。
2. **`网格精裁放大`** → 先用 `grid_overlay.py` 按确认格号裁出高清 PNG，再嵌入 `window.seekTo(t)` HTML 场景中制作聚光灯推拉、高亮框与三层文字，最后经 `render_html.py` 合成带音轨的 MP4。
3. **`HTML矢量动画`** → 编写确定性 `window.seekTo(t)` HTML/SVG 场景（箱子流光取材、标签归类、计数器打脸、工具进度条全绿），先出静帧预览，过审后用 `render_html.py` 渲染 MP4。
4. **`漫画静态运镜`** → 先出静态漫画分镜图（锁定游戏原图的人物发型、服饰、光影与角度），再把游戏截图与漫画图放进确定性 HTML 分屏滑块或微推拉（`scale(1.0 → 1.08)`）中由 `render_html.py` 导出。严禁用 AI 生视频模型画人物对话或带中文字的界面。

---

## 5. 确定性 `window.seekTo(t)` HTML 动画契约

1. 画布尺寸精确锁死（抖音 `1080×1920` 或 B站 `1920×1080`），`margin: 0; overflow: hidden;`。
2. **禁止使用真实时钟驱动动效**（严禁 `@keyframes`、`transition`、`setInterval`、`requestAnimationFrame`），所有画面变化必须在 `window.seekTo(seconds)` 内按时间 `t` 纯函数计算。
3. **首帧 `t = 0` 必须立即可读**：主标题与核心画面在 `t = 0` 保持 `opacity: 1`（用轻微缩放或位移弹入增强动感，严禁 0 秒黑屏或透明标题）。
4. **Audio-First 时长强绑定**：Audio-First 模式下，将 `window.__DURATION__` 设为 `tts_gen.py` 报告的精确分段时长，并把全部动画节拍排布在 `[0, window.__DURATION__]` 内，确保音画与字幕零累计漂移。
5. 脚本命令行参数统一通过 `python3 scripts/render_html.py --help` 与 `python3 scripts/qa_probe.py --help`（Windows 用 `python`）查询。

### 安全框 `window.seekTo(t)` 最小参考示例

```html
<!doctype html>
<html lang="zh-CN" data-theme="game-card">
<head>
<meta charset="utf-8" />
<style>
  :root[data-theme="game-card"] {
    --bg: #16181d; --surface: rgba(20, 24, 31, 0.88);
    --text: #ffffff; --accent: #fbbf24; --danger: #f43f5e;
  }
  * { box-sizing: border-box; margin: 0; }
  body {
    position: relative; width: 1080px; height: 1920px; overflow: hidden;
    background: var(--bg); color: var(--text);
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
  }
  /* 绝对定位安全盒：内部即使使用 position:absolute 子元素也无法穿透红区 */
  .safe-stage { position: absolute; left: 70px; top: 165px; width: 840px; height: 1345px; overflow: hidden; }
  .badge { display: inline-block; padding: 14px 28px; border-radius: 14px; background: var(--accent); color: #111; font-size: 38px; font-weight: 900; }
  #title { margin-top: 64px; font-size: 76px; font-weight: 900; transform-origin: left center; }
  #counter { margin-top: 48px; padding: 28px; border-radius: 20px; background: var(--surface); font-size: 54px; font-weight: 900; color: var(--danger); }
</style>
</head>
<body>
  <div class="safe-stage">
    <div class="badge">生存提效 Mod</div>
    <h1 id="title">空背包也能造神装</h1>
    <div id="counter">原版翻箱: 0 次</div>
  </div>
  <script>
    window.__DURATION__ = 3.2; // 严格等于 tts_gen.py 该段实测时长
    const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
    const easeOut = p => 1 - Math.pow(1 - clamp(p), 3);
    window.seekTo = function (t) {
      const pop = 0.94 + 0.06 * easeOut(t / 0.35);
      document.getElementById("title").style.transform = `scale(${pop.toFixed(4)})`;
      const count = Math.round(easeOut((t - 0.3) / 1.8) * 14);
      document.getElementById("counter").textContent = `原版翻箱: ${count} 次`;
    };
    window.seekTo(0);
  </script>
</body>
</html>
```
