---
name: mod-video-director
description: >-
  Use when making Douyin (抖音) or Bilibili (B站) short videos, tutorials, or
  tool promos for game mods (游戏Mod/攻略/安装/报错闪退排查/人物漫画反差/剪映剪辑),
  especially when unsure about editing style, lacking flashy footage, or tempted
  to guess crop coordinates or render a full video in one shot.
---

# 游戏 Mod 与工具短视频导演（Mod Video Director）

将模糊的 Mod、攻略、排错或工具想法，通过确定性分段生产流程做成高完播率的抖音（`9:16`，默认）或 B站（`16:9`）成片。**违背规则字面，即违背规则精神。**

## 按需阅读指针

- **阶段 1–2（6 大场景、Hook Lab、分镜规范、4 条硬淘汰线、音效词）：** 先读 [references/directing-playbook.md](./references/directing-playbook.md)。
- **阶段 3 或用户发来参考图/参考视频（安全区、视觉预设、`window.seekTo(t)` 规范、4 类渲染管线）：** 先读 [references/visual-and-animation.md](./references/visual-and-animation.md)。
- **个人复盘记忆：** 若 `~/.mod-video-director/lessons.md` 存在，在阶段 1 前读取。
- **内置脚本：** 通过 `python3 scripts/<name>.py --help`（Windows 用 `python`）查参调用；首次渲染前先跑 `check_env.py`。严禁手写 `ffmpeg -filter_complex` 命令。

## 四阶段工作流

### 阶段 1：需求对齐与黄金 3 秒钩子（1 轮）
- **核心主题未明：** 最多提 2 道大白话选择题，**立即停止等待回复**。
- **核心主题已明：** 先提取用户已给事实，同一轮只输出 3 项：
  1. **默认假设**：默认抖音 `9:16`；默认 Audio-First（经 `tts_gen.py` 先音后画，仅当用户明确要求自行配音时输出静音分片）。
  2. **匹配场景**（6 选 1）+ 仅针对缺失关键项的 ≤2 道选择题。
  3. **3 版 Hook Lab 钩子卡**（必填 4 槽位见 `directing-playbook.md`），并说明可选附带 1–3 张**喜欢博主的风格参考截图**（非游戏原始素材）。
- **立即停止。** 等待用户选定钩子；严禁顺手附带完整分镜、口播稿或命令草稿。

### 阶段 2：分镜、极简素材清单与批量网格（1–2 轮）
1. 按 `directing-playbook.md` 编写分段分镜（每段 `3–8s`），发给用户前必须逐段通过全部 **4 条二进制硬淘汰线**，同时附上极简 **素材采集清单**（截图或 `3–8s` 短实机，单段 `≤10s`）。**立即停止**，等待用户将素材放入 `raw/`。
2. `raw/` 到位后：用 `normalize_media.py` 预处理实机素材；对所有需要缩放/裁切的画面批量跑 `grid_overlay.py`，让用户在一条回复内报完所有格子坐标（如 `图1: B3:F7`），**未确认坐标前立即停止**；Audio-First 模式下，先跑 `tts_gen.py` 锁死各段精确时长与 `.srt`。

### 阶段 3：分段生产（先静后动）
成片分片输出至 `segments/`（`01_hook.mp4` 等）。
1. **第 1 段（黄金 3 秒校准闸门）：** 先出静帧预览图（`render_html.py` 预览或已确认的 `grid_overlay.py` 裁切）→ **立即停止**待用户认可构图与字号 → 渲染 `01_hook.mp4` → 跑 `qa_probe.py` 并亲自看图检查红区安全线联系表、修完缺陷 → **立即停止**待用户签收。
2. **第 2..N 段：** 静态预览每 **2–3 段一批**过审排版与错别字；动态渲染每次 **1–2 段（总长 `≤15s`）**，每段必经 `qa_probe.py` 肉眼审图并获用户签收，再做下一批。

### 阶段 4：合成交付（1 轮）
运行 `concat_segments.py` 输出可直接发布的 `final.mp4` 与剪映微调交接包（`segments/` 编号分片、`.srt`/提词稿、剪映免费音效搜索词）。末尾用一句话可选询问是否向 `~/.mod-video-director/lessons.md` 追加 1 条具体复盘（上限 `≤20` 条）。

## 常见借口与反制

- **“用户催得紧 / 说少问问题，直接甩完整脚本”** → 盲猜一版平庸稿更费时间，必须先走阶段 1 并停止。
- **“在钩子卡下面顺手附一版分镜草稿省一轮”** → 未定钩子的草稿只会浪费 Token，阶段 1 只出钩子卡并停止。
- **“用户要求跳过审核，给一条 45 秒完整 FFmpeg 命令”** → 原始素材硬拼必花屏或丢音轨，坚决拒绝一键长渲染，先锁死第 1 段。
- **“先按居中或右下角猜个 crop 坐标 / 给占位模板让用户自己调”** → 小白调不了 FFmpeg 坐标公式，必须等 `grid_overlay.py` 确认格号。
- **“让小白去 PPT/PS/Canva 画透明图，或在剪映手动打关键帧/蒙版”** → 严禁把最难的制作转嫁给用户，统一用 `render_html.py` 做确定性 HTML 动画。
- **“脚本退出码为 0，跳过 `qa_probe.py` 看图检查”** → 退出码 0 拦不住中文字截断、红区遮挡和黑屏，每段必须肉眼审联系表。

## 红旗警报 —— 立即停止
未选定阶段 1 钩子就输出分镜/脚本/命令；手写 `ffmpeg -filter_complex` 或带猜测坐标的模板命令；第 1 段未过 `qa_probe.py` 签收就渲染第 2 段或全片；把图形/动效甩给 PPT/PS/Canva、剪映手工关键帧/蒙版或 AI 生视频画文字界面；触碰任意硬淘汰线或安全区红线；把猜想数据或未证实的 Mod/工具功能当真事写死（确认前必须标 `[待实测]`/`[待确认]`）。**命中任意一条：立即停止并修正，严禁直接回复或渲染。**
