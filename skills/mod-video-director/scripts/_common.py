"""Shared cross-platform helpers for mod-video-director scripts."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PLATFORM_PRESETS: dict[str, dict[str, int]] = {
    "douyin": {"width": 1080, "height": 1920, "fps": 30, "top": 150, "bottom": 380, "left": 60, "right": 160},
    "bilibili": {"width": 1920, "height": 1080, "fps": 30, "top": 80, "bottom": 140, "left": 80, "right": 80},
}

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".flv", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

BT709_FLAGS = [
    "-video_track_timescale", "90000",
    "-colorspace", "bt709",
    "-color_primaries", "bt709",
    "-color_trc", "bt709",
    "-color_range", "tv",
]

_GRID_RE = re.compile(r"^\s*([A-Ja-j])(10|[1-9])(?:\s*[:\-]\s*([A-Ja-j])(10|[1-9]))?\s*$")


def configure_stdio() -> None:
    """Prevent UnicodeEncodeError on Windows GBK consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def ffmpeg_install_hint() -> str:
    if sys.platform.startswith("win"):
        return "winget install Gyan.FFmpeg (restart terminal after install)"
    return "brew install ffmpeg" if sys.platform == "darwin" else "sudo apt install ffmpeg"


def require_binary(name: str) -> str:
    path = shutil.which(name)
    if path:
        return path
    raise RuntimeError(f"Required binary '{name}' not found in PATH. Install with: {ffmpeg_install_hint()}")


def run_ffmpeg(args: list[str]) -> subprocess.CompletedProcess[str]:
    ffmpeg = require_binary("ffmpeg")
    res = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        tail = (res.stderr or res.stdout or "").strip()[-800:]
        raise RuntimeError(f"ffmpeg failed (exit {res.returncode}): {tail}")
    return res


def _parse_rate(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d else 0.0
        except ValueError:
            return 0.0
    try:
        return float(rate_str)
    except ValueError:
        return 0.0


def _stream_duration(stream: dict[str, Any] | None, fallback: float) -> float:
    if stream and stream.get("duration") is not None:
        try:
            return float(stream["duration"])
        except ValueError:
            pass
    return fallback


def _display_rotation(vstream: dict[str, Any]) -> int:
    for sd in vstream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                return int(round(float(sd["rotation"])))
            except ValueError:
                pass
    rot = (vstream.get("tags") or {}).get("rotate")
    if rot is not None:
        try:
            return int(round(float(rot)))
        except ValueError:
            pass
    return 0


def probe_media(path: Path) -> dict[str, Any]:
    ffprobe = require_binary("ffprobe")
    res = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {path}: {res.stderr.strip()}")

    raw = json.loads(res.stdout)
    streams = raw.get("streams", [])
    fmt = raw.get("format", {})
    vstream = next(
        (s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")),
        None,
    )
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fmt_dur = 0.0
    try:
        if fmt.get("duration") is not None:
            fmt_dur = float(fmt["duration"])
    except ValueError:
        pass
    v_dur = _stream_duration(vstream, fmt_dur) if vstream else 0.0
    a_dur = _stream_duration(astream, fmt_dur) if astream else 0.0
    duration = fmt_dur or v_dur or a_dur

    width = int(vstream.get("width", 0)) if vstream else 0
    height = int(vstream.get("height", 0)) if vstream else 0
    if vstream and abs(_display_rotation(vstream)) % 180 == 90:
        width, height = height, width

    avg_fps = _parse_rate(vstream.get("avg_frame_rate")) if vstream else 0.0
    r_fps = _parse_rate(vstream.get("r_frame_rate")) if vstream else 0.0
    sample_rate = int(astream["sample_rate"]) if astream and str(astream.get("sample_rate", "")).isdigit() else 0

    return {
        "path": str(path),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "duration": duration,
        "video_duration": v_dur,
        "audio_duration": a_dur,
        "has_video": vstream is not None,
        "has_audio": astream is not None,
        "width": width,
        "height": height,
        "fps": avg_fps or r_fps,
        "avg_fps": avg_fps,
        "r_fps": r_fps,
        "pix_fmt": vstream.get("pix_fmt", "") if vstream else "",
        "video_codec": vstream.get("codec_name", "") if vstream else "",
        "video_time_base": vstream.get("time_base", "") if vstream else "",
        "color_space": vstream.get("color_space", "") if vstream else "",
        "sar": vstream.get("sample_aspect_ratio", "") if vstream else "",
        "audio_codec": astream.get("codec_name", "") if astream else "",
        "audio_time_base": astream.get("time_base", "") if astream else "",
        "sample_rate": sample_rate,
        "channels": int(astream.get("channels", 0)) if astream else 0,
    }


def extract_frame(video_path: Path, timestamp: float, out_png: Path, video_duration: float | None = None) -> Path:
    """Safely extract a single PNG frame without silent EOF misses on short clips."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    ts = max(0.0, timestamp)
    if video_duration is not None and video_duration > 0:
        ts = min(ts, max(0.0, video_duration - 0.1))

    run_ffmpeg(["-y", "-ss", f"{ts:.3f}", "-i", str(video_path), "-frames:v", "1", str(out_png)])
    if out_png.exists() and out_png.stat().st_size > 0:
        return out_png
    # Fallback near EOF or frame 0
    for fallback in (["-sseof", "-0.1"], ["-ss", "0.000"]):
        run_ffmpeg(["-y", *fallback, "-i", str(video_path), "-frames:v", "1", str(out_png)])
        if out_png.exists() and out_png.stat().st_size > 0:
            return out_png
    raise RuntimeError(f"Failed to extract video frame from {video_path} at {timestamp:.2f}s.")


def parse_grid_range(spec: str, width: int, height: int) -> tuple[int, int, int, int]:
    """Convert 10x10 grid spec (A1..J10 or B3:F7) into even-sized (x, y, w, h)."""
    m = _GRID_RE.match(spec)
    if not m:
        raise ValueError(f"Invalid grid range '{spec}'. Expected A1..J10 or A1:J10.")
    c1 = ord(m.group(1).upper()) - ord("A")
    r1 = int(m.group(2)) - 1
    c2 = ord(m.group(3).upper()) - ord("A") if m.group(3) else c1
    r2 = int(m.group(4)) - 1 if m.group(4) else r1
    if c2 < c1 or r2 < r1:
        raise ValueError(f"Grid end cell must be >= start cell: '{spec}'.")
    if width < 2 or height < 2:
        raise ValueError(f"Image too small to crop: {width}x{height}.")

    x1, x2 = round(c1 * width / 10), round((c2 + 1) * width / 10)
    y1, y2 = round(r1 * height / 10), round((r2 + 1) * height / 10)
    w = max(2, ((x2 - x1) // 2) * 2)
    h = max(2, ((y2 - y1) // 2) * 2)
    return max(0, min(x1, width - w)), max(0, min(y1, height - h)), w, h


def find_cjk_font_paths() -> list[Path]:
    candidates: list[Path] = []
    if sys.platform.startswith("win"):
        fdir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        udir = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
        for base in (fdir, udir):
            for name in ("msyhbd.ttc", "msyhbd.ttf", "msyh.ttc", "msyh.ttf", "simhei.ttf", "NotoSansCJK-Bold.ttc"):
                candidates.append(base / name)
    elif sys.platform == "darwin":
        candidates = [
            Path("/System/Library/Fonts/STHeiti Medium.ttc"),
            Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
            Path("/System/Library/Fonts/PingFang.ttc"),
            Path("/Library/Fonts/Arial Unicode.ttf"),
        ]
    else:
        candidates = [
            Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
            Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
            Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
        ]
    return [p for p in candidates if p.exists()]


def load_cjk_font(size: int) -> Any:
    from PIL import ImageFont

    for p in find_cjk_font_paths():
        try:
            return ImageFont.truetype(str(p), size=size, index=0)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()
