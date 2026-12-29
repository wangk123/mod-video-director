# Visual System & Deterministic Animation (Stage 3 Reference)

Read this file before deconstructing reference screenshots, writing HTML animations, producing segments, or inspecting `qa_probe.py` contact sheets.

---

## 1. Platform Safe Zones (Single Source of Truth)

All text, UI highlights, and animation focal points MUST stay inside the safe box. `qa_probe.py` renders the danger margins in translucent red on every contact sheet.

| Platform | Resolution | Top Danger | Bottom Danger | Left Danger | Right Danger | Safe Box (`x, y, w, h`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Douyin (default)** | `1080 × 1920` | `0..150px` (状态/搜索栏) | `1540..1920px` (380px 文案/进度) | `0..60px` | `920..1080px` (160px 点赞/头像) | `x=60..920 (860px)`, `y=150..1540 (1390px)` |
| **Bilibili** | `1920 × 1080` | `0..80px` | `940..1080px` (140px 字幕/进度) | `0..80px` | `1840..1920px` | `x=80..1840 (1760px)`, `y=80..940 (860px)` |

### Three-Layer Layout Bands Inside Safe Box
- **Douyin (`1080×1920`)** — lock all positioned UI inside `.safe-stage { left: 70px; top: 165px; width: 840px; height: 1345px; }` (10–30px breathing room inside the red lines):
  - Top badge band: `0..115px` inside `.safe-stage` (`y=165..280px`)
  - Core canvas & punchline band: `135..1155px` inside `.safe-stage` (`y=300..1320px`)
  - Bottom caption band: `1185..1345px` inside `.safe-stage` (`y=1350..1510px`)
- **Bilibili (`1920×1080`)** — lock inside `.safe-stage { left: 90px; top: 90px; width: 1740px; height: 840px; }`:
  - Top chapter strip: `0..65px` (`y=90..155px`)
  - Core canvas: `80..700px` (`y=170..790px`)
  - Bottom caption strip: `720..840px` (`y=810..930px`)

### Desktop Software / Error Dialog Mobile Readability Rule (Scenario 6)
Never shrink a full `1080p/2K` desktop window or wall of crash logs into Douyin's `860px` safe width (text turns microscopic). Either grid-crop the target button/error block so it fills `≥75%` of the safe width, or redraw the key error/status card in crisp HTML/SVG.

---

## 2. Three Content-Adaptive Visual Presets

Match preset to content; never force dark neon onto bright/cozy games.

```css
/* Preset A: tool-terminal — Mod安装、报错排查、环境前置工具宣传 */
:root[data-theme="tool-terminal"] {
  --bg: #0f1117; --surface: #1a1f2e; --border: #2e374d;
  --text: #f8fafc; --muted: #94a3b8;
  --accent: #ffd60a; --danger: #ff4d4f; --success: #00e676;
}

/* Preset B: game-card — 游戏内Mod讲解、QoL机制动画、攻略教程 */
:root[data-theme="game-card"] {
  --bg: #16181d; --surface: rgba(20, 24, 31, 0.88); --border: #f59e0b;
  --text: #ffffff; --muted: #cbd5e1;
  --accent: #fbbf24; --danger: #f43f5e; --success: #22c55e;
}

/* Preset C: comic-contrast — 人物/NPC/剧情漫画反差叙事 */
:root[data-theme="comic-contrast"] {
  --bg: #f8f5ef; --surface: #ffffff; --border: #111827;
  --text: #111827; --muted: #4b5563;
  --accent: #ef4444; --danger: #dc2626; --success: #16a34a;
}
```

**Typography floor (`1080px` width):**
- Font stack: `"PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif` with `font-weight: 700` or `900`.
- Headline/punchline `64–88px`; card labels `36–46px`; captions `44–52px` with crisp dark stroke/shadow. Minimum font size `28px`.

---

## 3. Reference Screenshot / Video Deconstruction

When the user supplies 1–3 favorite creator screenshots (or a local reference video — extract 6 frames with `qa_probe.py`; run `--help` for flags):
1. Visually inspect the reference images and extract: **Palette** (background/card/highlight), **Typography & Badge** (top banner, caption stroke, keyword pop), **Framing** (footage ratio, border radius), and **Cut Rhythm** (change cadence and transition feel).
2. Override the CSS custom properties in that project's HTML files with the extracted palette and hierarchy.

---

## 4. Unified 4-Mode Production & Audio-Sync Pipeline

Every storyboard segment maps cleanly to one deterministic script path (all outputs share identical `H.264 yuv420p CFR 30fps + 48kHz stereo AAC + faststart` stream signatures):

1. **`实机短片`** → `normalize_media.py` converts `16:9` gameplay into `9:16` (blurred backdrop or confirmed grid crop), applies optional safe-zone top badge, mixes the segment's TTS audio while ducking original game audio to `-20dB`, and aligns clip duration to the TTS duration (trims if longer; brief tail-frame hold if slightly shorter).
2. **`网格精裁放大`** → `grid_overlay.py` crops the confirmed grid range to a clean PNG; embed that PNG inside a `window.seekTo(t)` HTML scene (for smooth push-in, spotlight box, and 3-layer text) and render via `render_html.py` with the segment's TTS audio.
3. **`HTML矢量动画`** → Write a deterministic `window.seekTo(t)` HTML/SVG file (mechanism flows, counters, tool progress, error-to-green cards) and render static previews first, then MP4 via `render_html.py`.
4. **`漫画静态运镜`** → Generate static comic panels locking character face/outfit/lighting from the game screenshot; embed game screenshot + comic panel into a deterministic HTML split-slider or slow push-in (`scale(1.0 → 1.08)`) and render via `render_html.py`. Never use text-to-video models for character dialogue or Chinese UI text.

---

## 5. Deterministic `window.seekTo(t)` HTML Contract

1. Exact viewport (`1080×1920` Douyin or `1920×1080` Bilibili), `margin: 0; overflow: hidden;`.
2. **Never use wall-clock motion** (`@keyframes`, `transition`, `setInterval`, `requestAnimationFrame`). Every visual change MUST be computed deterministically inside `window.seekTo(seconds)`.
3. **Frame `t = 0` MUST be immediately readable** (main headline and focal visual visible at `opacity: 1`; animate entrance with crisp scale/position emphasis, never blank black screen at `t = 0`).
4. **Audio-First Duration Coupling:** In Audio-First mode, set `window.__DURATION__` to the exact segment duration reported by `tts_gen.py` so animation, audio, and SRT timestamps stay frame-synced with zero cumulative drift.
5. Inspect script CLI flags via `python3 scripts/render_html.py --help` and `python3 scripts/qa_probe.py --help` (`python` on Windows).

### Minimal Safe-Box `window.seekTo(t)` Reference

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
  /* Hard safe-zone box: even position:absolute children cannot leak into red zones */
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
    window.__DURATION__ = 3.2; // Match tts_gen.py segment duration + 0.2s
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
