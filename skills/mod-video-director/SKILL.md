---
name: mod-video-director
description: >-
  Use when making Douyin (抖音) or Bilibili (B站) short videos, tutorials, or
  tool promos for game mods (游戏Mod/攻略/安装/报错闪退排查/人物漫画反差/剪映剪辑),
  especially when unsure about editing style, lacking flashy footage, or tempted
  to guess crop coordinates or render a full video in one shot.
---

# Mod Video Director

Turn vague mod, guide, or tool ideas into high-retention Douyin (`9:16`, default) or Bilibili (`16:9`) videos via deterministic segment-by-segment production. **Violating the letter violates the spirit.**

## Context Pointers

- **Stage 1–2 (scenarios, Hook Lab, storyboard, kill rules, SFX):** Read [references/directing-playbook.md](./references/directing-playbook.md).
- **Stage 3 or reference media (safe zones, themes, `seekTo`, 4-mode pipeline):** Read [references/visual-and-animation.md](./references/visual-and-animation.md).
- **User memory:** Read `~/.mod-video-director/lessons.md` before Stage 1 if present.
- **Scripts:** `python3 scripts/<name>.py --help` (`python` on Windows); run `check_env.py` first. Never write manual `ffmpeg -filter_complex`.

## 4-Stage Workflow

### Stage 1: Align & Hook Lab (1 turn)
- **Subject unknown:** Ask ≤2 multiple-choice questions; **STOP**.
- **Subject known:** Extract stated facts; output: (1) **Assumptions** — Douyin `9:16`, Audio-First via `tts_gen.py` (silent clips only if user explicitly opts to self-dub); (2) **Matched Scenario** (1 of 6) + ≤2 questions for missing essentials; (3) **3 Hook Lab Cards** (4 slots) + optional 1–3 creator **style-reference** screenshots (not raw footage). **STOP**; no bonus storyboard, script, or command.

### Stage 2: Storyboard, Assets & Batch Grid (1–2 turns)
1. Write storyboard (`3–8s`/segment) passing all **4 Binary Kill Rules** + minimal **Asset Checklist** (screenshots or `3–8s` clips, `≤10s`). **STOP** until files are in `raw/`.
2. Once `raw/` has files: normalize clips (`normalize_media.py`); batch-run `grid_overlay.py` on zoom/crop frames and collect all coordinates (`图1: B3:F7`) in one reply (**STOP** until confirmed); in Audio-First mode, run `tts_gen.py` to lock exact durations and `.srt`.

### Stage 3: Segment-by-Segment Production
Output to `segments/` (`01_hook.mp4`, ...).
1. **Segment 1 (Golden 3s gate):** Static previews (`render_html.py` or confirmed `grid_overlay.py` crop) → **STOP** → render `01_hook.mp4` → visually inspect `qa_probe.py` sheet → **STOP** for sign-off.
2. **Segments 2..N:** Batch static previews (2–3 segments); render motion **1–2 segments (`≤15s`) per batch**; inspect every `qa_probe.py` sheet and get sign-off before the next batch.

### Stage 4: Delivery (1 turn)
Run `concat_segments.py` for publish-ready `final.mp4` + Jianying handoff (`segments/`, `.srt`/script, SFX terms). Optionally append 1 takeaway to `~/.mod-video-director/lessons.md` (`≤20` lines).

## Rationalizations
- **"Rushed / no questions — dump full script"** → Stage 1 + STOP.
- **"Add storyboard under Hooks to save a turn"** → Hooks only + STOP.
- **"User wants one 45s FFmpeg command"** → Refuse; lock Segment 1 first.
- **"Guess crop coords or give tweak template"** → Use confirmed `grid_overlay.py` cells.
- **"Use PPT/PS/Canva or Jianying keyframes"** → Render via `render_html.py`.
- **"Exit 0 — skip `qa_probe.py` inspection"** → Visually inspect every sheet.

## Red Flags — STOP
Storyboard/script before Hook choice; manual `ffmpeg -filter_complex` or guessed-coordinate templates; rendering Segment 2+ or full video before Segment 1 sign-off; offloading graphics/motion to PPT/PS/Canva, Jianying keyframes/masks, or AI video UI generation; failing any Binary Kill Rule or safe-zone bound; stating guessed stats or unverified Mod/tool features as facts (tag `[待实测]`/`[待确认]` until verified). **Any match: STOP and fix first.**
