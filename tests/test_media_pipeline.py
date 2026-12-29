"""Cross-platform tests for _common, check_env, grid_overlay, normalize_media, and concat_segments."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "mod-video-director" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


def run_cli(
    script: str, *args: str, cwd: Path | None = None, safe_path: bool = False
) -> subprocess.CompletedProcess[str]:
    flags = ["-P"] if safe_path else []
    cmd = [sys.executable, *flags, str(SCRIPTS_DIR / script), *args]
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def make_video(
    out: Path, duration: float = 2.0, with_audio: bool = True, size: str = "1280x720", fps: int = 24
) -> Path:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={fps}:duration={duration}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "aac", "-shortest"] if with_audio else ["-an"]
    cmd.append(str(out))
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 0, res.stderr
    return out


def make_audio(out: Path, duration: float = 2.2) -> Path:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"sine=frequency=660:sample_rate=48000:duration={duration}",
        "-c:a", "libmp3lame", str(out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 0, res.stderr
    return out


def make_image(out: Path, size: tuple[int, int] = (1281, 721), mode: str = "RGB") -> Path:
    color = (30, 80, 140, 200) if mode == "RGBA" else (30, 80, 140)
    Image.new(mode, size, color).save(out)
    return out


def test_parse_grid_and_safe_path_import(tmp_path: Path):
    import _common

    x, y, w, h = _common.parse_grid_range("B3:F7", 1281, 721)
    assert w % 2 == 0 and h % 2 == 0
    assert 0 <= x < x + w <= 1281 and 0 <= y < y + h <= 721
    assert _common.parse_grid_range("b3-f7", 1281, 721) == (x, y, w, h)
    assert _common.parse_grid_range("J10", 1000, 1000) == (900, 900, 100, 100)

    with pytest.raises(ValueError):
        _common.parse_grid_range("Z99", 1000, 1000)
    with pytest.raises(ValueError):
        _common.parse_grid_range("F7:B3", 1000, 1000)

    # Invoke from arbitrary cwd under Python -P (isolated sys.path)
    res = run_cli("check_env.py", "--json", cwd=tmp_path, safe_path=True)
    assert res.returncode in (0, 1), res.stderr
    data = json.loads(res.stdout)
    assert data["ffmpeg"]["ok"] is True and "browser" in data


def test_grid_overlay_images_short_video_and_crop(tmp_path: Path):
    work = tmp_path / "素材 文件夹"
    d1, d2 = work / "dir1", work / "dir2"
    d1.mkdir(parents=True)
    d2.mkdir(parents=True)
    img_a = make_image(d1 / "dup.png", size=(1281, 721), mode="RGBA")
    img_b = make_image(d2 / "dup.png", size=(800, 600), mode="RGB")
    short_vid = make_video(work / "短片.mp4", duration=0.3, with_audio=False, size="640x360")

    out_grids = work / "网格 输出"
    r = run_cli("grid_overlay.py", str(img_a), str(img_b), str(short_vid), "--out-dir", str(out_grids))
    assert r.returncode == 0, r.stderr
    assert (out_grids / "dup_grid.png").exists()
    assert (out_grids / "dup_2_grid.png").exists()
    assert (out_grids / "短片_grid.png").exists()

    # RGBA PNG cropped to JPEG must succeed cleanly
    jpg_out = work / "精裁 结果.jpg"
    r2 = run_cli("grid_overlay.py", str(img_a), "--crop", "C3:H8", "--out", str(jpg_out))
    assert r2.returncode == 0, r2.stderr
    with Image.open(jpg_out) as im:
        assert im.size[0] % 2 == 0 and im.size[1] % 2 == 0

    # Video crop with audio
    vid_in = make_video(work / "有声.mp4", duration=1.0, with_audio=True, size="640x360")
    vid_out = work / "cropped.mp4"
    r3 = run_cli("grid_overlay.py", str(vid_in), "--crop", "B2:I9", "--out", str(vid_out))
    assert r3.returncode == 0, r3.stderr
    assert vid_out.exists()


def test_normalize_ducking_trim_badge_and_platforms(tmp_path: Path):
    import _common

    work = tmp_path / "测试 目录"
    work.mkdir()
    silent_raw = make_video(work / "无声 录屏.mp4", duration=1.2, with_audio=False)
    audio_raw = make_video(work / "有声 录屏.mp4", duration=2.4, with_audio=True)
    tts_long = make_audio(work / "配音 长.mp3", duration=2.0)
    tts_short = make_audio(work / "配音 短.mp3", duration=1.1)

    # 1. Original audio + TTS ducking + ultra-long badge (must shrink/ellipsis safely) + clamped trim
    seg1 = work / "01_duck.mp4"
    r1 = run_cli(
        "normalize_media.py", str(audio_raw),
        "--platform", "douyin",
        "--trim", "0.4:9.9",
        "--audio", str(tts_short),
        "--badge", "这是一个非常非常非常长到一定会撑爆普通胶囊的超长标题测试文本",
        "--out", str(seg1),
    )
    assert r1.returncode == 0, r1.stderr
    info1 = _common.probe_media(seg1)
    assert (info1["width"], info1["height"]) == (1080, 1920)
    assert info1["has_audio"] and info1["sample_rate"] == 48000 and info1["audio_codec"] == "aac"
    assert abs(info1["duration"] - 1.1) < 0.25

    # 2. Silent clip + longer TTS -> tail frame hold + crop + fit cover
    seg2 = work / "02_pad.mp4"
    r2 = run_cli(
        "normalize_media.py", str(silent_raw),
        "--platform", "douyin",
        "--crop", "B2:I9",
        "--fit", "cover",
        "--audio", str(tts_long),
        "--out", str(seg2),
    )
    assert r2.returncode == 0, r2.stderr
    info2 = _common.probe_media(seg2)
    assert abs(info2["video_duration"] - 2.0) < 0.25
    assert abs(info2["video_duration"] - info2["audio_duration"]) < 0.25

    # 3. Bilibili 16:9 + contain fit + pure silent clip gets auto silent audio track
    seg3 = work / "03_bili.mp4"
    r3 = run_cli(
        "normalize_media.py", str(silent_raw),
        "--platform", "bilibili",
        "--fit", "contain",
        "--out", str(seg3),
    )
    assert r3.returncode == 0, r3.stderr
    info3 = _common.probe_media(seg3)
    assert (info3["width"], info3["height"]) == (1920, 1080) and info3["has_audio"]

    # 4. Out-of-bounds trim start must fail cleanly
    r_bad = run_cli("normalize_media.py", str(silent_raw), "--trim", "5.0:7.0", "--out", str(work / "bad.mp4"))
    assert r_bad.returncode != 0


def test_concat_copy_reencode_quotes_and_exclude_self(tmp_path: Path):
    import _common

    seg_dir = tmp_path / "O'Brien 分片"
    seg_dir.mkdir()
    raw1 = make_video(tmp_path / "r1.mp4", duration=1.0, with_audio=True)
    raw2 = make_video(tmp_path / "r2.mp4", duration=1.0, with_audio=False)
    s1, s2 = seg_dir / "01_a.mp4", seg_dir / "02_b.mp4"
    assert run_cli("normalize_media.py", str(raw1), "--platform", "douyin", "--out", str(s1)).returncode == 0
    assert run_cli("normalize_media.py", str(raw2), "--platform", "douyin", "--out", str(s2)).returncode == 0

    # Directory input with output inside the same directory (must exclude itself on rerun)
    final_mp4 = seg_dir / "final.mp4"
    handoff = seg_dir / "handoff.md"
    r1 = run_cli("concat_segments.py", str(seg_dir), "--out", str(final_mp4), "--handoff", str(handoff))
    assert r1.returncode == 0 and "(copy)" in r1.stdout, r1.stderr
    r2 = run_cli("concat_segments.py", str(seg_dir), "--out", str(final_mp4))
    assert r2.returncode == 0 and "2 segments" in r2.stdout, r2.stderr

    # Mismatched resolution/fps triggers multi-input filter_complex re-encode safely
    bili_seg = tmp_path / "03_bili.mp4"
    assert run_cli("normalize_media.py", str(raw1), "--platform", "bilibili", "--out", str(bili_seg)).returncode == 0
    mixed_out = tmp_path / "mixed.mp4"
    rmix = run_cli("concat_segments.py", str(s1), str(bili_seg), "--out", str(mixed_out))
    assert rmix.returncode == 0 and "(reencode)" in rmix.stdout, rmix.stderr
    minfo = _common.probe_media(mixed_out)
    assert (minfo["width"], minfo["height"]) == (1080, 1920) and minfo["duration"] > 1.8

    # Missing audio segment must fail clearly
    no_audio = make_video(tmp_path / "no_a.mp4", duration=1.0, with_audio=False)
    rfail = run_cli("concat_segments.py", str(s1), str(no_audio), "--out", str(tmp_path / "fail.mp4"))
    assert rfail.returncode != 0
