# mod-video-director

面向游戏 Mod 宣传（含无特效 QoL 功能 Mod）、攻略教程、人物/剧情漫画反差、以及 Mod 安装排错与配套工具宣传的 Agent Skill。默认适配**抖音 `9:16` 竖屏**，兼顾**B站 `16:9` 横屏**，采用**需求引导 + 黄金 3 秒钩子实验室 + 分段先静后动 + 确定性代码动画 + 抽帧质检**工作流。

## 快速安装（Windows / macOS 通用）

### 1. 克隆仓库并挂载 Skill

```bash
# 首次克隆私有仓库按弹窗登录 GitHub 账号即可
git clone https://github.com/wangk123/mod-video-director.git
cd mod-video-director
```

将 `skills/mod-video-director` 目录复制（或软链接）到你使用的 AI 客户端技能目录：

| 客户端 | 技能目录（Windows） | 技能目录（macOS / Linux） |
| :--- | :--- | :--- |
| **Claude Code** | `%USERPROFILE%\.claude\skills\mod-video-director` | `~/.claude/skills/mod-video-director` |
| **Codex / 通用** | `%USERPROFILE%\.agents\skills\mod-video-director` | `~/.agents/skills/mod-video-director` |
| **Antigravity** | `%USERPROFILE%\.gemini\config\skills\mod-video-director` | `~/.gemini/config/skills/mod-video-director` |

> Windows PowerShell 一键联接（在 `mod-video-director` 仓库根目录执行，按上表将 `.agents\skills` 替换为你的客户端目录；以后只需 `git pull` 即自动更新）：
> ```powershell
> New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills" | Out-Null
> New-Item -ItemType Junction -Path "$env:USERPROFILE\.agents\skills\mod-video-director" -Target "$PWD\skills\mod-video-director"
> ```

### 2. 安装轻量依赖并体检

需要 **Python 3.9+**、**FFmpeg**，以及本机已安装的 **Google Chrome 或 Microsoft Edge**（直接复用，无需额外下载浏览器）：

```bash
# Windows 安装 FFmpeg（安装后重启终端）
winget install Gyan.FFmpeg

# 安装 Python 依赖（edge-tts 仅在启用免费自动配音时需要）
pip install pillow playwright edge-tts

# 重启终端后重新进入仓库目录，运行环境体检
cd mod-video-director
python skills/mod-video-director/scripts/check_env.py
```

## 怎么用

直接用大白话跟 AI 提需求即可自动触发，例如：
- “帮我给我的生存游戏全屋自动取材 Mod 做个抖音视频，没什么特效，我不太会剪”
- “给我的 Mod 一键前置环境修复工具做个抖音宣传和红字报错排查视频”
- “我有几张人物 Mod 截图，想做漫画反差对比发 B站”

个人复盘偏好（可选）保存在仓库外的 `~/.mod-video-director/lessons.md`，不会与 `git pull` 冲突。

## 仓库结构

```text
skills/mod-video-director/
├── SKILL.md                          # 核心 4 阶段导演流程与纪律闸门
├── references/
│   ├── directing-playbook.md         # 6大场景 / 4槽Hook / 算法结构 / 4条硬淘汰线 / 剪映免费音效词
│   └── visual-and-animation.md       # 抖音B站安全区 / 3套视觉预设 / 对标拆解 / seekTo HTML 规范
└── scripts/
    ├── check_env.py                  # 环境体检
    ├── tts_gen.py                    # 免费 edge-tts 分段配音 + durations.json + subtitles.srt
    ├── normalize_media.py            # 防花屏预处理（统一 CFR/BT.709/48kHz 音轨/自动压低原声/安全区顶标）
    ├── grid_overlay.py               # 批量 10x10 网格选区图 + 确认坐标精确裁切
    ├── render_html.py                # 复用本机 Chrome/Edge 确定性渲染 PNG 静帧与 CFR MP4
    ├── qa_probe.py                   # 7项硬技术验收 + 红区安全线联系表 / 6帧参考抽帧
    └── concat_segments.py            # 严格校验无损拼接 + 剪映微调交付清单
```
