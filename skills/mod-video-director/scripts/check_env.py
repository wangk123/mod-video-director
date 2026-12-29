"""Environment health check for mod-video-director scripts."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import configure_stdio, ffmpeg_install_hint, find_cjk_font_paths


def detect_browsers() -> list[str]:
    found: list[str] = []
    if sys.platform.startswith("win"):
        roots = [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        for label, rel in [
            ("chrome", r"Google\Chrome\Application\chrome.exe"),
            ("msedge", r"Microsoft\Edge\Application\msedge.exe"),
        ]:
            if any(r and (Path(r) / rel).exists() for r in roots):
                found.append(label)
        pw_cache = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    elif sys.platform == "darwin":
        for label, path in [
            ("chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            ("msedge", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]:
            if Path(path).exists():
                found.append(label)
        pw_cache = Path.home() / "Library" / "Caches" / "ms-playwright"
    else:
        for label, bins in [
            ("chrome", ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")),
            ("msedge", ("microsoft-edge", "microsoft-edge-stable")),
        ]:
            if any(shutil.which(b) for b in bins):
                found.append(label)
        pw_cache = Path.home() / ".cache" / "ms-playwright"

    env_cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_cache:
        pw_cache = Path(env_cache)
    if pw_cache.exists() and any(pw_cache.glob("chromium-*")):
        found.append("playwright-chromium")
    return found


def inspect_environment() -> dict[str, dict[str, Any]]:
    py_ok = sys.version_info >= (3, 9)
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    pil_ok = importlib.util.find_spec("PIL") is not None
    pw_ok = importlib.util.find_spec("playwright") is not None
    tts_ok = importlib.util.find_spec("edge_tts") is not None
    browsers = detect_browsers()
    fonts = find_cjk_font_paths()
    hint = ffmpeg_install_hint()

    return {
        "python": {
            "ok": py_ok,
            "required": True,
            "detail": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "fix": "Install Python 3.9+",
        },
        "ffmpeg": {"ok": bool(ffmpeg_path), "required": True, "detail": ffmpeg_path or "missing", "fix": hint},
        "ffprobe": {"ok": bool(ffprobe_path), "required": True, "detail": ffprobe_path or "missing", "fix": hint},
        "pillow": {"ok": pil_ok, "required": True, "detail": "installed" if pil_ok else "missing", "fix": "pip install pillow"},
        "playwright": {"ok": pw_ok, "required": True, "detail": "installed" if pw_ok else "missing", "fix": "pip install playwright"},
        "browser": {
            "ok": bool(browsers),
            "required": True,
            "detail": ", ".join(browsers) if browsers else "no Chrome, Edge, or Playwright Chromium found",
            "fix": "Install Chrome/Edge or run: python -m playwright install chromium",
        },
        "edge_tts": {
            "ok": tts_ok,
            "required": False,
            "detail": "installed" if tts_ok else "missing (needed only for Audio-First TTS)",
            "fix": "pip install edge-tts",
        },
        "cjk_font": {
            "ok": bool(fonts),
            "required": False,
            "detail": str(fonts[0]) if fonts else "fallback default font",
            "fix": "Install a CJK bold font (e.g., Noto Sans CJK)",
        },
    }


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="Check dependencies for mod-video-director scripts.")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    args = parser.parse_args()

    report = inspect_environment()
    core_ok = all(item["ok"] for item in report.values() if item["required"])

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if core_ok else 1

    print("=== mod-video-director environment check ===")
    for name, item in report.items():
        tag = "[OK]" if item["ok"] else ("[MISSING]" if item["required"] else "[WARN]")
        print(f"{tag:9s} {name:12s} {item['detail']}")
        if not item["ok"]:
            print(f"          -> {item['fix']}")
    return 0 if core_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
