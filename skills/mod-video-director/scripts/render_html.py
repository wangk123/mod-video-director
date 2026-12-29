"""Render deterministic window.seekTo(seconds) HTML animations to preview PNGs or CFR MP4."""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import BT709_FLAGS, PLATFORM_PRESETS, configure_stdio, probe_media, require_binary


def _launch_browser(pw: Any, browser_pref: str) -> Any:
    if browser_pref == "auto":
        order: list[str | None] = ["chrome", "msedge", None]
    elif browser_pref == "chromium":
        order = [None]
    else:
        order = [browser_pref]

    errors: list[str] = []
    for channel in order:
        kwargs: dict[str, Any] = {"headless": True}
        if channel is not None:
            kwargs["channel"] = channel
        try:
            return pw.chromium.launch(**kwargs)
        except Exception as exc:
            errors.append(f"{channel or 'chromium'}: {exc}")
    joined = "\n  ".join(errors)
    raise RuntimeError(
        "Failed to launch Chrome, Edge, or Playwright Chromium.\n"
        f"  {joined}\n"
        "Fix: ensure Google Chrome or Microsoft Edge is installed, or run: python -m playwright install chromium"
    )


def _open_page(browser: Any, html_path: Path, width: int, height: int) -> Any:
    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
    page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded")
    page.evaluate(
        "() => document.fonts ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 3000))]) : Promise.resolve()"
    )
    if not page.evaluate("() => typeof window.seekTo === 'function'"):
        raise RuntimeError(f"HTML file {html_path.name} does not expose window.seekTo(seconds).")
    return page


def render_previews(
    html_path: Path,
    timestamps: list[float],
    out_dir: Path,
    platform: str = "douyin",
    browser_pref: str = "auto",
) -> list[Path]:
    if not timestamps:
        raise ValueError("Provide at least one timestamp for --preview.")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("playwright is not installed. Run: pip install playwright") from exc

    preset = PLATFORM_PRESETS[platform]
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []

    with sync_playwright() as pw:
        browser = _launch_browser(pw, browser_pref)
        try:
            page = _open_page(browser, html_path, preset["width"], preset["height"])
            for idx, ts in enumerate(timestamps):
                page.evaluate("(t) => window.seekTo(t)", float(ts))
                out_png = out_dir / f"{html_path.stem}_preview_{idx:02d}_{ts:.2f}s.png"
                page.screenshot(path=str(out_png), type="png")
                outputs.append(out_png)
        finally:
            browser.close()
    return outputs


def render_video(
    html_path: Path,
    out_mp4: Path,
    platform: str = "douyin",
    duration: float | None = None,
    fps: int = 30,
    audio_path: Path | None = None,
    browser_pref: str = "auto",
) -> Path:
    if fps <= 0:
        raise ValueError(f"--fps must be positive, got {fps}")
    if duration is not None and duration <= 0:
        raise ValueError(f"--duration must be positive, got {duration}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("playwright is not installed. Run: pip install playwright") from exc

    ffmpeg = require_binary("ffmpeg")
    preset = PLATFORM_PRESETS[platform]
    width, height = preset["width"], preset["height"]

    audio_dur: float | None = None
    if audio_path is not None:
        if not audio_path.exists():
            raise RuntimeError(f"--audio file not found: {audio_path}")
        ainfo = probe_media(audio_path)
        if not ainfo["has_audio"] or ainfo["duration"] <= 0:
            raise RuntimeError(f"Invalid --audio file: {audio_path}")
        audio_dur = ainfo["duration"]

    resolved_dur = duration if duration is not None else audio_dur

    with sync_playwright() as pw:
        browser = _launch_browser(pw, browser_pref)
        try:
            page = _open_page(browser, html_path, width, height)
            if resolved_dur is None:
                js_dur = page.evaluate("() => Number(window.__DURATION__ || 0)")
                if js_dur and js_dur > 0:
                    resolved_dur = float(js_dur)
                else:
                    raise RuntimeError("Duration unknown: pass --duration, --audio, or set window.__DURATION__ in HTML.")

            total_frames = max(1, math.ceil(resolved_dur * fps))
            exact_dur = total_frames / fps
            out_mp4.parent.mkdir(parents=True, exist_ok=True)

            v_filter = "scale=in_range=full:out_color_matrix=bt709:out_range=tv,format=yuv420p"
            cmd = [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "image2pipe", "-vcodec", "png", "-framerate", str(fps), "-i", "pipe:0",
            ]
            if audio_path is not None:
                cmd += [
                    "-i", str(audio_path),
                    "-filter_complex",
                    f"[0:v]{v_filter}[vout];[1:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                    f"apad=whole_dur={exact_dur:.3f},atrim=duration={exact_dur:.3f}[aout]",
                    "-map", "[vout]", "-map", "[aout]",
                ]
            else:
                cmd += [
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                    "-filter_complex",
                    f"[0:v]{v_filter}[vout];[1:a]atrim=duration={exact_dur:.3f},asetpts=PTS-STARTPTS[aout]",
                    "-map", "[vout]", "-map", "[aout]",
                ]
            cmd += [
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
                *BT709_FLAGS,
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-t", f"{exact_dur:.3f}", "-movflags", "+faststart", str(out_mp4),
            ]

            with tempfile.TemporaryFile(mode="w+b") as err_file:
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_file)
                assert proc.stdin is not None
                killed = False
                try:
                    for frame_idx in range(total_frames):
                        t = frame_idx / fps
                        page.evaluate("(ts) => window.seekTo(ts)", t)
                        png_bytes = page.screenshot(type="png")
                        try:
                            proc.stdin.write(png_bytes)
                        except OSError:
                            break
                except BaseException:
                    killed = True
                    proc.kill()
                    raise
                finally:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass
                    ret = proc.wait()
                if not killed and ret != 0:
                    err_file.seek(0)
                    stderr = err_file.read().decode("utf-8", errors="replace").strip()
                    raise RuntimeError(f"ffmpeg failed while encoding HTML frames (exit {ret}): {stderr}")
        finally:
            browser.close()
    return out_mp4


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        description="Render a deterministic window.seekTo(t) HTML animation to static preview PNGs or CFR MP4."
    )
    parser.add_argument("html", type=Path, help="Input HTML animation file.")
    parser.add_argument("--platform", choices=sorted(PLATFORM_PRESETS), default="douyin")
    parser.add_argument("--browser", choices=("auto", "chrome", "msedge", "chromium"), default="auto")
    parser.add_argument("--preview", type=str, default=None, help="Comma-separated timestamps for static PNG previews (e.g. 0,1.5,3.0).")
    parser.add_argument("--out-dir", type=Path, default=Path("previews"), help="Output directory when using --preview.")
    parser.add_argument("--out", type=Path, default=None, help="Output MP4 path when rendering motion.")
    parser.add_argument("--duration", type=float, default=None, help="Duration in seconds (defaults to --audio or window.__DURATION__).")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--audio", type=Path, default=None, help="Optional TTS audio track to mux.")
    args = parser.parse_args()

    if not args.html.exists():
        print(f"Error: HTML file not found: {args.html}", file=sys.stderr)
        return 1

    if args.preview is not None:
        ts_list = [float(x.strip()) for x in args.preview.split(",") if x.strip()]
        if not ts_list:
            print("Error: --preview requires at least one numeric timestamp (e.g. 0,1.5,3.0).", file=sys.stderr)
            return 2
        files = render_previews(args.html, ts_list, args.out_dir, platform=args.platform, browser_pref=args.browser)
        for f in files:
            print(f"Preview saved: {f}")
        return 0

    if args.out is None:
        print("Error: specify either --preview <t1,t2,...> or --out <file.mp4>.", file=sys.stderr)
        return 2

    render_video(
        args.html, args.out,
        platform=args.platform, duration=args.duration, fps=args.fps,
        audio_path=args.audio, browser_pref=args.browser,
    )
    print(f"Rendered: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
