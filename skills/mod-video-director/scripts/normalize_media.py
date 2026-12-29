"""Normalize raw gameplay clips to glitch-free CFR MP4 with optional audio mix and top badge."""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import (
    BT709_FLAGS,
    PLATFORM_PRESETS,
    configure_stdio,
    load_cjk_font,
    parse_grid_range,
    probe_media,
    run_ffmpeg,
)


def parse_trim(spec: str) -> tuple[float, float]:
    parts = spec.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid --trim '{spec}'. Expected START:END in seconds (e.g. 2.5:8.0).")
    start, end = float(parts[0]), float(parts[1])
    if start < 0 or end <= start:
        raise ValueError(f"Invalid --trim range: {start}..{end}")
    return start, end


def render_badge_png(text: str, preset: dict[str, int], out_png: Path) -> Path:
    w, h = preset["width"], preset["height"]
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    pad_x, pad_y = 28, 14
    max_box_w = w - preset["left"] - preset["right"] - 24
    max_text_w = max(80, max_box_w - pad_x * 2)

    font_size = 40 if w < h else 36
    font = load_cjk_font(font_size)
    display = text.strip()
    bbox = draw.textbbox((0, 0), display, font=font)
    while (bbox[2] - bbox[0]) > max_text_w and font_size > 24:
        font_size -= 2
        font = load_cjk_font(font_size)
        bbox = draw.textbbox((0, 0), display, font=font)

    while (bbox[2] - bbox[0]) > max_text_w and len(display) > 2:
        display = display[:-2] + "…"
        bbox = draw.textbbox((0, 0), display, font=font)

    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    box_w, box_h = min(tw + pad_x * 2, max_box_w), th + pad_y * 2
    x0, y0 = preset["left"] + 16, preset["top"] + 18
    draw.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=14, fill=(251, 191, 36, 245))
    draw.text((x0 + pad_x - bbox[0], y0 + pad_y - bbox[1]), display, fill=(17, 24, 39, 255), font=font)
    canvas.save(out_png)
    return out_png


def normalize_clip(
    src: Path,
    out: Path,
    platform: str = "douyin",
    trim: tuple[float, float] | None = None,
    crop_grid: str | None = None,
    fit: str = "blur",
    audio_path: Path | None = None,
    duck_db: float = -20.0,
    badge: str | None = None,
    fps: int = 30,
) -> Path:
    preset = PLATFORM_PRESETS[platform]
    w, h = preset["width"], preset["height"]
    info = probe_media(src)
    if not info["has_video"]:
        raise RuntimeError(f"No video stream in {src}")

    src_dur = info["video_duration"] or info["duration"]
    if trim:
        if src_dur > 0 and trim[0] >= src_dur:
            raise ValueError(f"--trim start {trim[0]:.2f}s exceeds video duration {src_dur:.2f}s")
        actual_end = min(trim[1], src_dur) if src_dur > 0 else trim[1]
        if actual_end <= trim[0]:
            raise ValueError(f"--trim window empty after clamping to source duration {src_dur:.2f}s")
        clip_dur = actual_end - trim[0]
    else:
        clip_dur = src_dur

    target_dur = clip_dur
    if audio_path:
        ainfo = probe_media(audio_path)
        if not ainfo["has_audio"] or ainfo["duration"] <= 0:
            raise RuntimeError(f"Invalid --audio file: {audio_path}")
        target_dur = ainfo["duration"]
    if target_dur <= 0:
        raise RuntimeError(f"Could not determine duration for {src}")

    with tempfile.TemporaryDirectory() as tmp:
        inputs: list[str] = ["-y"]
        if trim:
            inputs += ["-ss", f"{trim[0]:.3f}", "-t", f"{clip_dur:.3f}"]
        inputs += ["-i", str(src)]

        audio_idx = 1 if audio_path else None
        if audio_path:
            inputs += ["-i", str(audio_path)]

        badge_idx: int | None = None
        if badge:
            badge_png = render_badge_png(badge, preset, Path(tmp) / "badge.png")
            badge_idx = 1 + (1 if audio_path else 0)
            inputs += ["-i", str(badge_png)]

        v_chain: list[str] = ["[0:v]setpts=PTS-STARTPTS[v0]"]
        cur = "v0"
        if crop_grid:
            cx, cy, cw, ch = parse_grid_range(crop_grid, info["width"], info["height"])
            v_chain.append(f"[{cur}]crop={cw}:{ch}:{cx}:{cy}[vcrop]")
            cur = "vcrop"

        if fit == "blur":
            v_chain.append(f"[{cur}]fps={fps},split=2[bg][fg]")
            v_chain.append(f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:2[bgb]")
            v_chain.append(f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs]")
            v_chain.append("[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[vfit]")
            cur = "vfit"
        elif fit == "cover":
            v_chain.append(f"[{cur}]fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1[vfit]")
            cur = "vfit"
        else:
            v_chain.append(
                f"[{cur}]fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#111318,setsar=1[vfit]"
            )
            cur = "vfit"

        if audio_path or target_dur > clip_dur - 0.2:
            pad_sec = max(0.5, target_dur - clip_dur + 0.5)
            v_chain.append(f"[{cur}]tpad=stop_mode=clone:stop_duration={pad_sec:.3f}[vpad]")
            cur = "vpad"

        if badge_idx is not None:
            v_chain.append(f"[{cur}][{badge_idx}:v]overlay=0:0[vbadged]")
            cur = "vbadged"

        v_chain.append(f"[{cur}]trim=duration={target_dur:.3f},setpts=PTS-STARTPTS,format=yuv420p[vout]")

        a_chain: list[str] = []
        if audio_idx is not None:
            atts_lbl = "atts" if info["has_audio"] else "aout"
            a_chain.append(
                f"[{audio_idx}:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                f"apad=whole_dur={target_dur:.3f},atrim=duration={target_dur:.3f}[{atts_lbl}]"
            )
            if info["has_audio"]:
                a_chain.append(
                    f"[0:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,volume={duck_db}dB,"
                    f"apad=whole_dur={target_dur:.3f},atrim=duration={target_dur:.3f}[agame]"
                )
                a_chain.append("[agame][atts]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.98[aout]")
        elif info["has_audio"]:
            a_chain.append(
                f"[0:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                f"apad=whole_dur={target_dur:.3f},atrim=duration={target_dur:.3f}[aout]"
            )
        else:
            a_chain.append(
                f"anullsrc=channel_layout=stereo:sample_rate=48000,atrim=duration={target_dur:.3f},asetpts=PTS-STARTPTS[aout]"
            )

        out.parent.mkdir(parents=True, exist_ok=True)
        run_ffmpeg([
            *inputs,
            "-filter_complex", ";".join(v_chain + a_chain),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(fps),
            *BT709_FLAGS,
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(out),
        ])
    return out


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="Normalize raw gameplay video into a standard CFR segment.")
    parser.add_argument("input", type=Path, help="Input raw video file.")
    parser.add_argument("--out", required=True, type=Path, help="Output normalized MP4 path.")
    parser.add_argument("--platform", choices=sorted(PLATFORM_PRESETS), default="douyin")
    parser.add_argument("--trim", type=str, default=None, help="Trim window START:END in seconds (e.g. 3.0:8.5).")
    parser.add_argument("--crop", type=str, default=None, help="Confirmed grid crop range (e.g. B3:F7).")
    parser.add_argument("--fit", choices=("blur", "contain", "cover"), default="blur")
    parser.add_argument("--audio", type=Path, default=None, help="Optional TTS audio to mix and lock duration.")
    parser.add_argument("--duck-db", type=float, default=-20.0, help="Original game audio volume when mixing --audio.")
    parser.add_argument("--badge", type=str, default=None, help="Optional safe-zone top badge label.")
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Error: input not found: {args.input}", file=sys.stderr)
        return 1
    normalize_clip(
        args.input, args.out,
        platform=args.platform,
        trim=parse_trim(args.trim) if args.trim else None,
        crop_grid=args.crop,
        fit=args.fit,
        audio_path=args.audio,
        duck_db=args.duck_db,
        badge=args.badge,
        fps=args.fps,
    )
    print(f"Normalized: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
