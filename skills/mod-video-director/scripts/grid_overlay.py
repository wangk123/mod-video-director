"""Draw 10x10 selection grids on screenshots/frames and execute confirmed grid crops."""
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
    IMAGE_EXTS,
    VIDEO_EXTS,
    configure_stdio,
    extract_frame,
    load_cjk_font,
    parse_grid_range,
    probe_media,
    run_ffmpeg,
)


def draw_grid_image(src_png: Path, out_png: Path) -> Path:
    with Image.open(src_png) as raw:
        im = raw.convert("RGBA")
    w, h = im.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    label_size = max(16, min(w, h) // 36)
    cell_font = load_cjk_font(label_size)

    for c in range(1, 10):
        x = round(c * w / 10)
        draw.line([(x, 0), (x, h)], fill=(0, 0, 0, 170), width=3)
        draw.line([(x, 0), (x, h)], fill=(255, 255, 255, 210), width=1)
    for r in range(1, 10):
        y = round(r * h / 10)
        draw.line([(0, y), (w, y)], fill=(0, 0, 0, 170), width=3)
        draw.line([(0, y), (w, y)], fill=(255, 255, 255, 210), width=1)

    for r in range(10):
        for c in range(10):
            x0, y0 = round(c * w / 10), round(r * h / 10)
            tag = f"{chr(ord('A') + c)}{r + 1}"
            pad = 4
            bbox = draw.textbbox((0, 0), tag, font=cell_font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            bg_alpha = 200 if (r == 0 or c == 0) else 135
            draw.rectangle([x0 + 2, y0 + 2, x0 + tw + pad * 2 + 2, y0 + th + pad * 2 + 2], fill=(0, 0, 0, bg_alpha))
            color = (255, 214, 10, 255) if (r == 0 or c == 0) else (255, 255, 255, 235)
            draw.text((x0 + pad + 2 - bbox[0], y0 + pad + 2 - bbox[1]), tag, fill=color, font=cell_font)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    Image.alpha_composite(im, overlay).convert("RGB").save(out_png)
    return out_png


def crop_image(src_path: Path, grid_spec: str, out_path: Path) -> tuple[int, int, int, int]:
    with Image.open(src_path) as im:
        w, h = im.size
        x, y, cw, ch = parse_grid_range(grid_spec, w, h)
        cropped = im.crop((x, y, x + cw, y + ch))
        if out_path.suffix.lower() in (".jpg", ".jpeg") and cropped.mode in ("RGBA", "P", "LA"):
            cropped = cropped.convert("RGB")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cropped.save(out_path)
    return x, y, cw, ch


def crop_video(src_path: Path, grid_spec: str, out_path: Path) -> tuple[int, int, int, int]:
    info = probe_media(src_path)
    if not info["has_video"]:
        raise RuntimeError(f"No video stream in {src_path}")
    x, y, cw, ch = parse_grid_range(grid_spec, info["width"], info["height"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "-y", "-i", str(src_path),
        "-vf", f"crop={cw}:{ch}:{x}:{y},format=yuv420p",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast",
        *BT709_FLAGS, "-movflags", "+faststart",
    ]
    args += ["-c:a", "aac", "-ar", "48000", "-ac", "2"] if info["has_audio"] else ["-an"]
    args.append(str(out_path))
    run_ffmpeg(args)
    return x, y, cw, ch


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        description="Generate 10x10 selection grid overlays or crop by confirmed grid range (e.g. B3:F7)."
    )
    parser.add_argument("inputs", nargs="+", type=Path, help="Input image(s) or video file(s).")
    parser.add_argument("--out-dir", type=Path, default=Path("grids"), help="Output directory for batch grid PNGs.")
    parser.add_argument("--at", type=float, default=0.5, help="Timestamp (seconds) when overlaying a video frame.")
    parser.add_argument("--crop", type=str, default=None, help="Confirmed grid range to crop (e.g. B3:F7).")
    parser.add_argument("--out", type=Path, default=None, help="Output file path when using --crop.")
    args = parser.parse_args()

    if args.crop:
        if len(args.inputs) != 1 or args.out is None:
            print("Error: --crop requires exactly 1 input file and --out <path>.", file=sys.stderr)
            return 2
        src = args.inputs[0]
        if not src.exists():
            print(f"Error: input not found: {src}", file=sys.stderr)
            return 1
        ext = src.suffix.lower()
        if ext in IMAGE_EXTS:
            rect = crop_image(src, args.crop, args.out)
        elif ext in VIDEO_EXTS:
            rect = crop_video(src, args.crop, args.out)
        else:
            print(f"Error: unsupported file extension: {ext}", file=sys.stderr)
            return 1
        print(f"Cropped {src.name} [{args.crop}] -> {args.out} (x={rect[0]}, y={rect[1]}, w={rect[2]}, h={rect[3]})")
        return 0

    seen_stems: dict[str, int] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, src in enumerate(args.inputs):
            if not src.exists():
                print(f"Error: input not found: {src}", file=sys.stderr)
                return 1
            ext = src.suffix.lower()
            if ext in IMAGE_EXTS:
                frame = src
            elif ext in VIDEO_EXTS:
                info = probe_media(src)
                frame = extract_frame(src, args.at, tmp_dir / f"frame_{idx}.png", video_duration=info["video_duration"])
            else:
                print(f"Error: unsupported input type: {src}", file=sys.stderr)
                return 1
            count = seen_stems.get(src.stem, 0)
            seen_stems[src.stem] = count + 1
            suffix = f"_{count + 1}" if count > 0 else ""
            out_png = args.out_dir / f"{src.stem}{suffix}_grid.png"
            draw_grid_image(frame, out_png)
            print(f"Grid saved: {out_png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
