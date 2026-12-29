"""Concatenate verified segments into final.mp4 with strict timebase checks and safe re-encode fallback."""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import BT709_FLAGS, configure_stdio, probe_media, run_ffmpeg


def _escape_concat_path(path: Path) -> str:
    return path.resolve().as_posix().replace("'", r"'\''")


def collect_segments(inputs: list[Path], exclude: Path | None = None) -> list[Path]:
    excl_resolved = exclude.resolve() if exclude is not None else None
    files: list[Path] = []
    for item in inputs:
        if item.is_dir():
            for p in sorted(item.glob("*.mp4")):
                if p.is_file() and (excl_resolved is None or p.resolve() != excl_resolved):
                    files.append(p)
        elif item.is_file():
            files.append(item)
        else:
            raise FileNotFoundError(f"Segment path not found: {item}")
    if not files:
        raise ValueError("No .mp4 segments found to concatenate.")
    return files


def signatures_match(infos: list[dict[str, Any]]) -> bool:
    ref = infos[0]
    for info in infos[1:]:
        if (
            info["width"] != ref["width"]
            or info["height"] != ref["height"]
            or info["pix_fmt"] != ref["pix_fmt"]
            or info["video_codec"] != ref["video_codec"]
            or info["video_time_base"] != ref["video_time_base"]
            or info["color_space"] != ref["color_space"]
            or info["has_audio"] != ref["has_audio"]
            or info["audio_codec"] != ref["audio_codec"]
            or info["audio_time_base"] != ref["audio_time_base"]
            or info["sample_rate"] != ref["sample_rate"]
            or info["channels"] != ref["channels"]
            or abs(info["fps"] - ref["fps"]) > 0.05
        ):
            return False
    return True


def _reencode_concat(segment_paths: list[Path], infos: list[dict[str, Any]], out_mp4: Path) -> None:
    ref = infos[0]
    w, h = ref["width"], ref["height"]
    fps = round(ref["fps"] or 30)
    inputs: list[str] = ["-y"]
    filters: list[str] = []
    concat_inputs: list[str] = []

    for idx, p in enumerate(segment_paths):
        inputs += ["-i", str(p)]
        filters.append(
            f"[{idx}:v]fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=#111318,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{idx}]"
        )
        filters.append(
            f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a{idx}]"
        )
        concat_inputs.append(f"[v{idx}][a{idx}]")

    filters.append(f"{''.join(concat_inputs)}concat=n={len(segment_paths)}:v=1:a=1[vout][aout]")
    run_ffmpeg([
        *inputs,
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
        *BT709_FLAGS,
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", str(out_mp4),
    ])


def concat_segments(
    segment_paths: list[Path],
    out_mp4: Path,
    force_reencode: bool = False,
    handoff_path: Path | None = None,
    srt_path: Path | None = None,
) -> tuple[Path, bool]:
    infos = [probe_media(p) for p in segment_paths]
    for info in infos:
        if not info["has_video"]:
            raise RuntimeError(f"Segment missing video stream: {info['path']}")
        if not info["has_audio"]:
            raise RuntimeError(f"Segment missing audio track (re-run normalize_media.py/render_html.py): {info['path']}")

    can_copy = (not force_reencode) and signatures_match(infos)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    if can_copy:
        with tempfile.TemporaryDirectory() as tmp:
            list_file = Path(tmp) / "concat_list.txt"
            lines = [f"file '{_escape_concat_path(p)}'" for p in segment_paths]
            with list_file.open("w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(lines) + "\n")
            run_ffmpeg(["-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", "-movflags", "+faststart", str(out_mp4)])
    else:
        _reencode_concat(segment_paths, infos, out_mp4)

    if handoff_path is not None:
        total_dur = sum(i["duration"] for i in infos)
        rows = [
            "# 剪映微调交付清单",
            "",
            f"- 合成成片：`{out_mp4.name}`（总时长 `{total_dur:.2f}s`，模式：`{'无损拼接' if can_copy else '标准化重编码'}`）",
            f"- 字幕文件：`{srt_path}`" if srt_path else "- 字幕文件：如使用 Audio-First，导入 `tts/subtitles.srt`；否则导入分镜提词稿",
            "",
            "## 独立分片顺序（可直接拖进剪映时间轴叠加免费音效/BGM）",
            "",
        ]
        for idx, (p, info) in enumerate(zip(segment_paths, infos), start=1):
            rows.append(f"{idx}. `{p.name}` — `{info['duration']:.2f}s` ({info['width']}x{info['height']})")
        handoff_path.parent.mkdir(parents=True, exist_ok=True)
        with handoff_path.open("w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(rows) + "\n")

    return out_mp4, can_copy


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="Concatenate verified MP4 segments into a publish-ready final video.")
    parser.add_argument("inputs", nargs="+", type=Path, help="Ordered segment MP4 files or a directory containing numbered MP4s.")
    parser.add_argument("--out", required=True, type=Path, help="Output final MP4 path.")
    parser.add_argument("--reencode", action="store_true", help="Force re-encoding instead of stream copy.")
    parser.add_argument("--handoff", type=Path, default=None, help="Optional Jianying handoff Markdown path.")
    parser.add_argument("--srt", type=Path, default=None, help="Optional SRT path to mention in handoff.")
    args = parser.parse_args()

    segments = collect_segments(args.inputs, exclude=args.out)
    _, copied = concat_segments(segments, args.out, force_reencode=args.reencode, handoff_path=args.handoff, srt_path=args.srt)
    mode = "copy" if copied else "reencode"
    print(f"Concatenated {len(segments)} segments ({mode}) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
