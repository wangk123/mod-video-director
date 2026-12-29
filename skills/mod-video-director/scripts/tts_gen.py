"""Audio-First TTS generator using free edge-tts: outputs per-segment MP3s, durations.json, and Douyin-ready SRT."""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from _common import configure_stdio, probe_media

_PUNCT_SPLIT = re.compile(r"([，。！？；、,.!?;])")
_BAD_ID_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def format_srt_ts(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def wrap_caption(text: str, max_chars: int = 14) -> str:
    """Wrap Chinese/mixed captions cleanly to <= max_chars per line for mobile readability."""
    if max_chars < 1:
        raise ValueError(f"max_chars must be >= 1, got {max_chars}")
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= max_chars:
        return cleaned

    tokens = [t for t in _PUNCT_SPLIT.split(cleaned) if t]
    chunks: list[str] = []
    for tok in tokens:
        if _PUNCT_SPLIT.fullmatch(tok) and chunks:
            chunks[-1] += tok
        else:
            chunks.append(tok)

    lines: list[str] = []
    cur = ""
    for chunk in chunks:
        if cur and len(cur) + len(chunk) <= max_chars:
            cur += chunk
        else:
            if cur:
                lines.append(cur.strip())
                cur = ""
            while len(chunk) > max_chars:
                lines.append(chunk[:max_chars])
                chunk = chunk[max_chars:]
            cur = chunk
    if cur:
        lines.append(cur.strip())
    return "\n".join(line for line in lines if line)


def _validate_seg_id(seg_id: str) -> str:
    cleaned = seg_id.strip()
    if not cleaned or cleaned in (".", "..") or _BAD_ID_RE.search(cleaned):
        raise ValueError(f"Invalid segment id for filename: {seg_id!r}")
    return cleaned


async def _synth_one_async(text: str, out_mp3: Path, voice: str, rate: str) -> None:
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("edge-tts is not installed. Run: pip install edge-tts") from exc
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate.strip())
    await comm.save(str(out_mp3))


def synthesize_batch(jobs: list[tuple[str, Path]], voice: str, rate: str) -> None:
    """Run all TTS jobs inside a single event loop to avoid Windows ProactorEventLoop teardown issues."""
    async def _run_all() -> None:
        for text, out_mp3 in jobs:
            await _synth_one_async(text, out_mp3, voice=voice, rate=rate)

    asyncio.run(_run_all())


def generate_from_manifest(
    manifest_path: Path,
    out_dir: Path,
    voice: str = "zh-CN-YunxiNeural",
    rate: str = "+10%",
    max_chars: int = 14,
) -> dict[str, dict[str, Any]]:
    if max_chars < 1:
        raise ValueError(f"max_chars must be >= 1, got {max_chars}")
    items = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not items:
        raise ValueError("Manifest must be a non-empty JSON list of {id, text} objects.")

    out_dir.mkdir(parents=True, exist_ok=True)
    parsed: list[tuple[str, str, Path]] = []
    for idx, entry in enumerate(items, start=1):
        seg_id = _validate_seg_id(str(entry.get("id", "")))
        text = str(entry.get("text", "")).strip()
        if not text:
            raise ValueError(f"Entry #{idx} ({seg_id}) has empty 'text'.")
        parsed.append((seg_id, text, out_dir / f"{seg_id}.mp3"))

    synthesize_batch([(text, mp3) for _, text, mp3 in parsed], voice=voice, rate=rate)

    summary: dict[str, dict[str, Any]] = {}
    srt_blocks: list[str] = []
    cursor = 0.0
    for idx, (seg_id, text, mp3_path) in enumerate(parsed, start=1):
        dur = probe_media(mp3_path)["duration"]
        if dur <= 0:
            raise RuntimeError(f"Synthesized audio has zero duration: {mp3_path}")
        start, end = cursor, cursor + dur
        cursor = end
        summary[seg_id] = {
            "audio": str(mp3_path.resolve()),
            "duration": round(dur, 3),
            "start": round(start, 3),
            "end": round(end, 3),
            "text": text,
        }
        srt_blocks.append(f"{idx}\n{format_srt_ts(start)} --> {format_srt_ts(end)}\n{wrap_caption(text, max_chars=max_chars)}\n")

    with (out_dir / "durations.json").open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    with (out_dir / "subtitles.srt").open("w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(srt_blocks))
    return summary


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(description="Generate per-segment TTS MP3s, exact durations.json, and subtitles.srt.")
    parser.add_argument("--manifest", type=Path, default=None, help="JSON list of [{id, text}, ...].")
    parser.add_argument("--id", dest="seg_id", type=str, default=None, help="Single segment id (alternative to --manifest).")
    parser.add_argument("--text", type=str, default=None, help="Single segment narration text.")
    parser.add_argument("--out-dir", type=Path, default=Path("tts"), help="Output directory for MP3s, durations.json, subtitles.srt.")
    parser.add_argument("--voice", type=str, default="zh-CN-YunxiNeural", help="edge-tts voice (e.g. zh-CN-YunxiNeural, zh-CN-XiaoxiaoNeural).")
    parser.add_argument("--rate", type=str, default="+10%", help="Speech rate offset (for negative rate use --rate=-10%%).")
    parser.add_argument("--max-chars", type=int, default=14, help="Max characters per SRT caption line.")
    args = parser.parse_args()

    if args.manifest:
        if not args.manifest.exists():
            print(f"Error: manifest not found: {args.manifest}", file=sys.stderr)
            return 1
        summary = generate_from_manifest(args.manifest, args.out_dir, voice=args.voice, rate=args.rate.strip(), max_chars=args.max_chars)
        total = sum(v["duration"] for v in summary.values())
        print(f"Generated {len(summary)} segments (total {total:.2f}s) in {args.out_dir}")
        return 0

    if args.seg_id and args.text:
        seg_id = _validate_seg_id(args.seg_id)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        mp3_path = args.out_dir / f"{seg_id}.mp3"
        synthesize_batch([(args.text.strip(), mp3_path)], voice=args.voice, rate=args.rate.strip())
        dur = probe_media(mp3_path)["duration"]
        print(f"Generated {mp3_path} ({dur:.2f}s)")
        return 0

    print("Error: pass either --manifest <script.json> or both --id and --text.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
