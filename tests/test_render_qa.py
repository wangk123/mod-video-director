"""Cross-platform tests for render_html, qa_probe, tts_gen, and mixed HTML+gameplay concat."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "mod-video-director" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))


def run_cli(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def make_audio(out: Path, duration: float = 1.2) -> Path:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"sine=frequency=520:sample_rate=48000:duration={duration}",
        "-c:a", "libmp3lame", str(out),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 0, res.stderr
    return out


def make_video(out: Path, duration: float = 1.2, with_audio: bool = True, size: str = "1280x720") -> Path:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={duration}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "aac", "-shortest"] if with_audio else ["-an"]
    cmd.append(str(out))
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 0, res.stderr
    return out


def _sample_html(path: Path, with_seek: bool = True, duration: float = 0.8) -> Path:
    seek_js = (
        f"window.__DURATION__ = {duration};\n"
        "window.seekTo = function(t){ document.getElementById('box').textContent = '时间 ' + t.toFixed(2) + 's'; };\n"
        "window.seekTo(0);"
        if with_seek
        else "// intentionally missing seekTo"
    )
    path.write_text(
        f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
body {{ margin:0; width:1080px; height:1920px; background:#16181d; color:#fff; overflow:hidden; }}
.safe {{ position:absolute; left:70px; top:165px; width:840px; height:1345px; font-size:72px; font-weight:900; }}
</style></head><body><div class="safe" id="box">首帧标题</div><script>{seek_js}</script></body></html>""",
        encoding="utf-8",
    )
    return path


def test_render_html_previews_audio_duration_and_mixed_lossless_concat(tmp_path: Path):
    import _common

    html = _sample_html(tmp_path / "anim.html", with_seek=True, duration=0.8)
    bad_html = _sample_html(tmp_path / "bad.html", with_seek=False)
    tts_mp3 = make_audio(tmp_path / "voice.mp3", duration=0.9)

    # Empty --preview must exit 2
    r_empty = run_cli("render_html.py", str(html), "--preview", " , ", "--out-dir", str(tmp_path / "p0"))
    assert r_empty.returncode == 2

    # Missing seekTo must fail clearly
    r_noseek = run_cli("render_html.py", str(bad_html), "--preview", "0", "--out-dir", str(tmp_path / "p1"))
    assert r_noseek.returncode != 0 and "seekTo" in r_noseek.stderr

    # Valid previews
    previews = tmp_path / "previews"
    rp = run_cli("render_html.py", str(html), "--platform", "douyin", "--preview", "0,0.4,0.8", "--out-dir", str(previews))
    assert rp.returncode == 0, rp.stderr
    assert len(list(previews.glob("*.png"))) == 3

    # Audio-only duration resolution + 30fps
    seg_html = tmp_path / "01_html.mp4"
    rm = run_cli("render_html.py", str(html), "--platform", "douyin", "--audio", str(tts_mp3), "--out", str(seg_html))
    assert rm.returncode == 0, rm.stderr
    hinfo = _common.probe_media(seg_html)
    assert (hinfo["width"], hinfo["height"]) == (1080, 1920)
    assert hinfo["video_time_base"] == "1/90000" and hinfo["color_space"] == "bt709"
    assert abs(hinfo["video_duration"] - hinfo["audio_duration"]) < 0.15

    # window.__DURATION__ auto-resolve without --duration or --audio
    seg_auto = tmp_path / "01_auto.mp4"
    ra = run_cli("render_html.py", str(html), "--platform", "douyin", "--fps", "15", "--out", str(seg_auto))
    assert ra.returncode == 0, ra.stderr
    assert abs(_common.probe_media(seg_auto)["duration"] - 0.8) < 0.15

    # Mix render_html output + normalize_media output -> MUST stream-copy cleanly!
    raw_game = make_video(tmp_path / "game.mp4", duration=1.0, with_audio=True)
    seg_game = tmp_path / "02_game.mp4"
    assert run_cli("normalize_media.py", str(raw_game), "--platform", "douyin", "--out", str(seg_game)).returncode == 0
    final_mp4 = tmp_path / "final_mixed.mp4"
    rc = run_cli("concat_segments.py", str(seg_html), str(seg_game), "--out", str(final_mp4))
    assert rc.returncode == 0 and "(copy)" in rc.stdout, rc.stderr


def test_qa_probe_pass_and_all_fail_branches(tmp_path: Path):
    raw_game = make_video(tmp_path / "raw.mp4", duration=1.0, with_audio=True)
    good_dy = tmp_path / "good_dy.mp4"
    good_bl = tmp_path / "good_bl.mp4"
    assert run_cli("normalize_media.py", str(raw_game), "--platform", "douyin", "--out", str(good_dy)).returncode == 0
    assert run_cli("normalize_media.py", str(raw_game), "--platform", "bilibili", "--out", str(good_bl)).returncode == 0

    # PASS for both Douyin and Bilibili
    assert run_cli("qa_probe.py", str(good_dy), "--platform", "douyin", "--out", str(tmp_path / "qa_dy.png")).returncode == 0
    assert run_cli("qa_probe.py", str(good_bl), "--platform", "bilibili", "--out", str(tmp_path / "qa_bl.png")).returncode == 0
    assert (tmp_path / "qa_dy.png").exists() and (tmp_path / "qa_bl.png").exists()

    # Reference 6-frame sheet
    ref_out = tmp_path / "ref.png"
    assert run_cli("qa_probe.py", str(raw_game), "--reference", "--out", str(ref_out)).returncode == 0
    assert ref_out.exists()

    # FAIL: wrong resolution (bilibili clip checked as douyin)
    r_res = run_cli("qa_probe.py", str(good_bl), "--platform", "douyin", "--out", str(tmp_path / "fail_res.png"))
    assert r_res.returncode == 1 and "Resolution mismatch" in r_res.stderr

    # FAIL: missing audio stream
    no_a = make_video(tmp_path / "no_a.mp4", duration=1.0, with_audio=False, size="1080x1920")
    r_aud = run_cli("qa_probe.py", str(no_a), "--platform", "douyin", "--out", str(tmp_path / "fail_aud.png"))
    assert r_aud.returncode == 1 and "Audio stream mismatch" in r_aud.stderr

    # FAIL gracefully without crash on audio-only file (no video stream)
    aud_only = make_audio(tmp_path / "only.mp3", duration=1.0)
    r_nov = run_cli("qa_probe.py", str(aud_only), "--platform", "douyin", "--out", str(tmp_path / "fail_nov.png"))
    assert r_nov.returncode == 1 and (tmp_path / "fail_nov.png").exists()


def test_tts_gen_wrapping_rounding_validation_and_batch(tmp_path: Path):
    import tts_gen

    assert tts_gen.format_srt_ts(0.9996) == "00:00:01,000"
    wrapped = tts_gen.wrap_caption("背包里什么材料都没有也能原地手搓神装太爽了", max_chars=14)
    assert all(len(line) <= 14 for line in wrapped.splitlines())

    with pytest.raises(ValueError):
        tts_gen._validate_seg_id("bad:name")
    with pytest.raises(ValueError):
        tts_gen.wrap_caption("测试", max_chars=0)

    manifest = tmp_path / "script.json"
    manifest.write_text(
        json.dumps([
            {"id": "01_hook", "text": "空背包也能原地造装备？"},
            {"id": "02_demo", "text": "全屋箱子自动扣材料，一秒解放双手。"},
        ], ensure_ascii=False),
        encoding="utf-8",
    )

    def fake_batch(jobs, voice: str, rate: str) -> None:
        assert rate == "-10%"
        for _, out_mp3 in jobs:
            make_audio(out_mp3, duration=1.5)

    out_dir = tmp_path / "tts_out"
    with mock.patch.object(tts_gen, "synthesize_batch", side_effect=fake_batch):
        summary = tts_gen.generate_from_manifest(manifest, out_dir, voice="zh-CN-YunxiNeural", rate="-10%")

    assert len(summary) == 2 and "recommended_scene_duration" not in summary["01_hook"]
    assert abs(summary["01_hook"]["duration"] - 1.5) < 0.25
    srt_bytes = (out_dir / "subtitles.srt").read_bytes()
    assert b"\r\n" not in srt_bytes and "空背包也能原地造装备？" in srt_bytes.decode("utf-8")

    # CLI argument validation test (negative rate via --rate=-10% accepted by argparse)
    r_missing = run_cli("tts_gen.py", "--rate=-10%")
    assert r_missing.returncode == 2
