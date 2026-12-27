"""Tests on synthetic clips. They need ffmpeg; the banding one also needs libvmaf."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1] / "skills"
POSTER = ROOT / "poster-frame/scripts/bake_poster.py"
BANDING = ROOT / "banding-check/scripts/banding_check.py"
RIFE = ROOT / "frame-rate-interpolation/scripts/rife_fps.py"

sys.path[:0] = [str(POSTER.parent), str(RIFE.parent), str(BANDING.parent)]
import bake_poster  # noqa: E402
import banding_check  # noqa: E402
import rife_fps  # noqa: E402
from bake_poster import drifted, probe  # noqa: E402


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def py(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)


def mean_luma(video, frame):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{frame}),format=gray",
                          "-frames:v", "1", "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    return sum(raw) / len(raw)


@pytest.fixture
def clip(tmp_path):
    """1 s black, then 1 s white, with audio, in a path with a space."""
    out = tmp_path / "my clip.mp4"
    ff("-f", "lavfi", "-i", "color=black:s=320x240:r=30:d=1", "-f", "lavfi", "-i", "color=white:s=320x240:r=30:d=1",
       "-f", "lavfi", "-i", "sine=d=2", "-filter_complex", "[0][1]concat=n=2[v]", "-map", "[v]", "-map", "2:a",
       "-pix_fmt", "yuv420p", out)
    return out


def test_poster_replaces_only_frame_0_and_keeps_the_input(clip):
    original = clip.read_bytes()
    r = py(POSTER, clip, "--at", "1.5")
    assert r.returncode == 0, r.stderr
    out = clip.with_name("my clip.poster.mp4")
    assert mean_luma(out, 0) > 200 and mean_luma(out, 1) < 40
    assert not drifted(probe(clip), probe(out))
    assert clip.read_bytes() == original


def test_poster_past_the_end_fails(clip):
    r = py(POSTER, clip, "--at", "99")
    assert r.returncode != 0 and not clip.with_name("my clip.poster.mp4").exists()


def test_drift_guard_catches_a_lost_frame():
    ok = {"frames": 60, "fps": "30/1", "duration": 2.0, "audio": True}
    assert drifted(ok, {**ok, "frames": 59}) and drifted(ok, {**ok, "audio": False}) and not drifted(ok, dict(ok))


def has_libvmaf():
    return "libvmaf" in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout


@pytest.mark.skipif(not os.environ.get("REQUIRE_LIBVMAF") and not has_libvmaf(), reason="ffmpeg without libvmaf")
@pytest.mark.parametrize("size", ["1920x1080", "1080x1920"])
def test_banding_red_on_dark_gradient_green_on_texture(tmp_path, size):
    bad, good = tmp_path / "bad.mkv", tmp_path / "good.mkv"
    gradient = "geq=lum='16+14*exp(-(pow(X-W/2,2)+pow(Y-H/2,2))/(2*pow(W/4,2)))':cb=128:cr=128"
    ff("-f", "lavfi", "-i", f"color=black:s={size}:r=5:d=1", "-vf", gradient, "-c:v", "ffv1", bad)
    ff("-f", "lavfi", "-i", f"testsrc2=s={size}:r=5:d=1", "-c:v", "ffv1", good)
    red, green = py(BANDING, bad, "--dur", 1), py(BANDING, good, "--dur", 1)
    assert red.returncode == 1 and "RED" in red.stdout, red.stdout + red.stderr
    assert green.returncode == 0 and "GREEN" in green.stdout, green.stdout + green.stderr


def test_rife_without_binary_explains_itself(clip, tmp_path):
    r = py(RIFE, clip, tmp_path / "o.mp4", "--rife", tmp_path / "nope")
    assert r.returncode != 0 and "not found" in r.stderr


def mean_yuv(video, frame=0):
    w, h = 320, 240
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{frame})", "-pix_fmt", "yuv420p",
                          "-frames:v", "1", "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    y, c = w * h, w * h // 4
    return [sum(p) / len(p) for p in (raw[:y], raw[y:y + c], raw[y + c:])]


@pytest.fixture
def red709(tmp_path):
    """Saturated red, encoded and tagged as bt709 like any HD clip: a wrong matrix shows up here."""
    out = tmp_path / "red.mp4"
    ff("-f", "lavfi", "-i", "color=red:s=320x240:r=24:d=1", "-f", "lavfi", "-i", "sine=d=1",
       "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
       "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", out)
    return out


def close(a, b, tol=4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_poster_keeps_the_color_of_the_frame(red709):
    assert py(POSTER, red709, "--at", "0.5").returncode == 0
    assert close(mean_yuv(red709), mean_yuv(red709.with_name("red.poster.mp4")))


def test_poster_does_not_reuse_an_old_frame(clip, monkeypatch):
    old = clip.with_name("my clip.poster.jpg")
    old.write_bytes(b"old")
    monkeypatch.setattr(bake_poster, "run", lambda cmd: "")  # an ffmpeg that writes nothing and reports success
    with pytest.raises(SystemExit):
        bake_poster.grab(clip, 99, old)


def test_poster_discards_a_drifted_result(clip, monkeypatch):
    out = clip.with_name("out.mp4")
    monkeypatch.setattr(bake_poster, "drifted", lambda *_: True)
    with pytest.raises(SystemExit):
        bake_poster.bake(clip, 1.5, out, 18)
    assert not out.exists() and not list(clip.parent.glob("*poster-tmp*"))


def test_banding_judges_the_encoded_value(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["x", "v.mp4"])
    monkeypatch.setattr(banding_check, "measure", lambda *_: (0.0, 9.0))
    assert banding_check.main() == 1
    monkeypatch.setattr(banding_check, "measure", lambda *_: (9.0, 0.0))
    assert banding_check.main() == 0


@pytest.fixture
def fake_rife(tmp_path, monkeypatch):
    """Stands in for the GPU binary: spreads the input frames over the requested count."""
    real, binary = rife_fps.run, tmp_path / "rife-ncnn-vulkan"
    binary.write_text("")

    def run(cmd):
        if cmd[0] != str(binary):
            return real(cmd)
        src, dst, n = Path(cmd[2]), Path(cmd[4]), int(cmd[6])
        frames = sorted(src.iterdir())
        for i in range(n):
            shutil.copy(frames[i * len(frames) // n], dst / f"{i + 1:08d}.png")
        return ""

    monkeypatch.setattr(rife_fps, "run", run)

    def convert(src, dst, *extra):
        monkeypatch.setattr(sys, "argv", ["x", str(src), str(dst), "--rife", str(binary), *extra])
        rife_fps.main()
    return convert


@pytest.mark.parametrize("ext", ["mp4", "mkv"])
def test_rife_keeps_color_duration_and_audio(red709, tmp_path, fake_rife, ext):
    out = tmp_path / f"out.{ext}"
    fake_rife(red709, out)
    info = rife_fps.probe(str(out))
    assert close(mean_yuv(red709), mean_yuv(out)) and info["color_space"] == "bt709"
    assert abs(info["seconds"] - 1) < 0.06 and probe(out)["frames"] == 30 and probe(out)["audio"]


def test_rife_reads_mkv(red709, tmp_path, fake_rife):
    mkv = tmp_path / "in.mkv"
    ff("-i", red709, "-c", "copy", mkv)
    fake_rife(mkv, tmp_path / "out.mp4")
    assert probe(tmp_path / "out.mp4")["frames"] in (30, 31)


def test_rife_never_overwrites(red709, tmp_path, fake_rife):
    link = tmp_path / "link.mp4"
    os.link(red709, link)
    before = red709.read_bytes()
    for dst in (red709, link):
        with pytest.raises(SystemExit):
            fake_rife(red709, dst)
    assert red709.read_bytes() == before


def test_rife_refuses_variable_frame_rate(clip, tmp_path, fake_rife):
    vfr = tmp_path / "vfr.mp4"
    ff("-i", clip, "-vf", "select='lt(n,20)+gt(n,50)'", "-fps_mode", "vfr", vfr)
    with pytest.raises(SystemExit, match="variable"):
        fake_rife(vfr, tmp_path / "out.mp4")


def test_rife_writes_nothing_when_duration_drifts(red709, tmp_path, fake_rife, monkeypatch):
    real = rife_fps.probe
    monkeypatch.setattr(rife_fps, "probe", lambda p: {**real(p), **({"seconds": 9.0} if "done" in p else {})})
    with pytest.raises(SystemExit, match="drifted"):
        fake_rife(red709, tmp_path / "out.mp4")
    assert not (tmp_path / "out.mp4").exists()


@pytest.mark.parametrize("size,space", [("1280x720", "bt709"), ("320x240", "smpte170m")])
def test_rife_tags_untagged_input_as_players_assume(tmp_path, fake_rife, size, space):
    src, out = tmp_path / "untagged.mp4", tmp_path / "out.mp4"
    ff("-f", "lavfi", "-i", f"testsrc2=s={size}:r=24:d=0.5", "-pix_fmt", "yuv420p", src)
    assert rife_fps.probe(str(src)).get("color_space") in (None, "unknown")
    fake_rife(src, out)
    assert rife_fps.probe(str(out))["color_space"] == space


def test_rife_accepts_24_fps_snapped_to_a_60_fps_grid(tmp_path, fake_rife):
    """How several AI video tools export: declared as 60 fps, 24 real frames per second."""
    src, out = tmp_path / "ai.mp4", tmp_path / "out.mp4"
    ff("-f", "lavfi", "-i", "testsrc2=s=320x240:r=24:d=2", "-vf", "settb=1/60,setpts='round(N*2.5)'",
       "-fps_mode", "passthrough", "-pix_fmt", "yuv420p", src)
    assert probe(src)["frames"] == 48
    fake_rife(src, out)
    assert abs(rife_fps.probe(str(out))["seconds"] - rife_fps.probe(str(src))["seconds"]) < 0.04
    assert probe(out)["frames"] in (60, 61)
