"""Technical QA validation + safe-zone contact sheet generator (and 6-frame reference extractor)."""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import PLATFORM_PRESETS, configure_stdio, extract_frame, load_cjk_font, probe_media


def _draw_label_pill(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, font: object, fg: tuple[int, ...], bg: tuple[int, ...]) -> None:
    pad_x, pad_y = 12, 8
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.rectangle([x, y, x + tw + pad_x * 2, y + th + pad_y * 2], fill=bg)
    draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, fill=fg, font=font)


def _draw_safe_zone_mask(im: Image.Image, preset: dict[str, int], label: str) -> Image.Image:
    base = im.convert("RGBA")
    w, h = base.size
    sx, sy = w / preset["width"], h / preset["height"]
    top = round(preset["top"] * sy)
    bottom = round(preset["bottom"] * sy)
    left = round(preset["left"] * sx)
    right = round(preset["right"] * sx)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    red = (239, 68, 68, 95)
    # Non-overlapping danger bands
    if top > 0:
        draw.rectangle([0, 0, w - 1, top - 1], fill=red)
    if bottom > 0:
        draw.rectangle([0, h - bottom, w - 1, h - 1], fill=red)
    if left > 0 and h - bottom > top:
        draw.rectangle([0, top, left - 1, h - bottom - 1], fill=red)
    if right > 0 and h - bottom > top:
        draw.rectangle([w - right, top, w - 1, h - bottom - 1], fill=red)
    draw.rectangle([left, top, w - right - 1, h - bottom - 1], outline=(34, 197, 94, 230), width=4)

    font = load_cjk_font(max(22, min(w, h) // 28))
    _draw_label_pill(draw, 16, 16, label, font, (255, 255, 255, 255), (0, 0, 0, 200))
    return Image.alpha_composite(base, overlay).convert("RGB")


def run_qa_check(video: Path, out_sheet: Path, platform: str = "douyin", expected_fps: int = 30) -> tuple[bool, list[str]]:
    preset = PLATFORM_PRESETS[platform]
    info = probe_media(video)
    issues: list[str] = []

    if not info["has_video"] or info["video_codec"] != "h264" or info["pix_fmt"] != "yuv420p":
        issues.append(f"Video stream invalid: codec={info['video_codec']} pix_fmt={info['pix_fmt']} (need h264/yuv420p)")
    if (info["width"], info["height"]) != (preset["width"], preset["height"]):
        issues.append(f"Resolution mismatch: {info['width']}x{info['height']} (need {preset['width']}x{preset['height']})")
    if info["duration"] <= 0.3 or abs(info["fps"] - expected_fps) > 1.5:
        issues.append(f"Timing mismatch: duration={info['duration']:.2f}s fps={info['fps']:.2f} (need ~{expected_fps}fps)")
    if info["avg_fps"] > 0 and info["r_fps"] > 0 and abs(info["avg_fps"] - info["r_fps"]) > 0.5:
        issues.append(f"VFR detected: avg_fps={info['avg_fps']:.2f} vs r_fps={info['r_fps']:.2f}")
    if (
        not info["has_audio"]
        or info["audio_codec"] != "aac"
        or info["sample_rate"] != 48000
        or info["channels"] != 2
    ):
        issues.append(
            f"Audio stream mismatch: has_audio={info['has_audio']} codec={info['audio_codec']} "
            f"rate={info['sample_rate']} ch={info['channels']} (need aac 48000Hz stereo)"
        )
    if info["has_video"] and info["has_audio"] and abs(info["video_duration"] - info["audio_duration"]) > 0.25:
        issues.append(
            f"A/V duration drift: video={info['video_duration']:.2f}s audio={info['audio_duration']:.2f}s"
        )
    if info["size_bytes"] < 1024:
        issues.append(f"File too small: {info['size_bytes']} bytes")

    if not info["has_video"]:
        sheet = Image.new("RGB", (960, 220), (24, 24, 30))
        d = ImageDraw.Draw(sheet)
        d.text((24, 28), f"[FAIL] {video.name}: no video stream found", fill=(239, 68, 68), font=load_cjk_font(28))
        out_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_sheet)
        return False, issues

    v_dur = max(0.2, info["video_duration"] or info["duration"])
    stamps = [min(0.1, v_dur * 0.1), v_dur * 0.5, max(0.0, v_dur - 0.15)]
    labels = [f"START {stamps[0]:.2f}s", f"MID {stamps[1]:.2f}s", f"END {stamps[2]:.2f}s"]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        panels: list[Image.Image] = []
        thumb_w = 540 if preset["width"] < preset["height"] else 640
        thumb_h = round(thumb_w * preset["height"] / preset["width"])
        for idx, (ts, lbl) in enumerate(zip(stamps, labels)):
            fp = extract_frame(video, ts, tmp_dir / f"f{idx}.png", video_duration=v_dur)
            with Image.open(fp) as frame:
                marked = _draw_safe_zone_mask(frame, preset, lbl)
                panels.append(marked.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS))

        header_h, gap = 72, 12
        sheet = Image.new("RGB", (thumb_w * 3 + gap * 4, header_h + thumb_h + gap * 2), (18, 20, 26))
        draw = ImageDraw.Draw(sheet)
        status = "PASS" if not issues else f"FAIL ({len(issues)} issues)"
        hdr_color = (34, 197, 94) if not issues else (239, 68, 68)
        draw.text(
            (gap, 18),
            f"[{status}] {video.name} | {info['width']}x{info['height']} {info['fps']:.1f}fps {v_dur:.2f}s | red=UI danger zone",
            fill=hdr_color,
            font=load_cjk_font(26),
        )
        for idx, panel in enumerate(panels):
            sheet.paste(panel, (gap + idx * (thumb_w + gap), header_h))

        out_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_sheet)
    return len(issues) == 0, issues


def extract_reference_sheet(video: Path, out_sheet: Path, count: int = 6) -> Path:
    info = probe_media(video)
    v_dur = info["video_duration"] or info["duration"]
    if not info["has_video"] or v_dur <= 0:
        raise RuntimeError(f"Invalid reference video: {video}")
    stamps = [v_dur * (i + 0.5) / count for i in range(count)]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        thumbs: list[Image.Image] = []
        tw = 480
        th = max(64, round(tw * info["height"] / max(1, info["width"])))
        font = load_cjk_font(22)
        for idx, ts in enumerate(stamps):
            fp = extract_frame(video, ts, tmp_dir / f"r{idx}.png", video_duration=v_dur)
            with Image.open(fp) as frame:
                t_im = frame.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
                _draw_label_pill(ImageDraw.Draw(t_im), 8, 8, f"{ts:.2f}s", font, (255, 214, 10), (0, 0, 0))
                thumbs.append(t_im)

        cols, rows, gap = 3, 2, 10
        sheet = Image.new("RGB", (tw * cols + gap * (cols + 1), th * rows + gap * (rows + 1)), (18, 20, 26))
        for idx, im in enumerate(thumbs):
            r, c = divmod(idx, cols)
            sheet.paste(im, (gap + c * (tw + gap), gap + r * (th + gap)))
        out_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_sheet)
    return out_sheet


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="Validate a rendered video segment or extract a 6-frame reference sheet.")
    parser.add_argument("video", type=Path, help="Input MP4 video.")
    parser.add_argument("--out", required=True, type=Path, help="Output contact sheet PNG path.")
    parser.add_argument("--platform", choices=sorted(PLATFORM_PRESETS), default="douyin")
    parser.add_argument("--fps", type=int, default=30, help="Expected CFR frame rate.")
    parser.add_argument("--reference", action="store_true", help="Extract 6 evenly spaced frames for style deconstruction.")
    args = parser.parse_args()

    if not args.video.exists():
        print(f"Error: video not found: {args.video}", file=sys.stderr)
        return 1
    if args.reference:
        extract_reference_sheet(args.video, args.out)
        print(f"Reference 6-frame sheet saved: {args.out}")
        return 0

    ok, issues = run_qa_check(args.video, args.out, platform=args.platform, expected_fps=args.fps)
    print(f"QA contact sheet saved: {args.out}")
    if ok:
        print("[PASS] All technical checks passed. Visually inspect the contact sheet before showing the user.")
        return 0
    for item in issues:
        print(f"[FAIL] {item}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
