"""Proves the reading gate goes RED on bad input, not only GREEN on good input."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "skills/reading-time-gate/scripts"))
from reading_gate import check, parse_ass, required

ASS = """[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:02.00,Front,,0,0,0,,{\\fad(220,220)}And the sea was no more
Dialogue: 1,0:00:01.00,0:00:02.00,Glow,,0,0,0,,{\\fad(220,220)}And the sea was no more
Dialogue: 0,0:00:03.00,0:00:06.00,Front,,0,0,0,,{\\fad(220,220)}And the sea was no more
Dialogue: 0,0:00:07.00,0:00:07.20,Karaoke,,0,0,0,,{\\kf20}times.
Dialogue: 0,0:00:08.00,0:00:08.90,Front,,0,0,0,,Done
"""


def test_floor():
    assert required(1) == 0.8 and required(3) == 0.8
    assert required(4) == 1.2 and abs(required(10) - 3.0) < 1e-9


def test_ass_bad_line_fails_and_dupes_count_once():
    fails, warns = check(parse_ass(ASS), flash=0.25)
    # 6 words in 1.0s minus 0.44s of fades -> 0.56s < 1.8s: fails once (Glow dup ignored)
    assert len(fails) == 1 and fails[0]["start"] == 1.0, fails
    # karaoke flash of 0.2s warns, never fails
    assert len(warns) == 1 and warns[0]["text"] == "times."


def test_good_input_is_green():
    items = [{"text": "Done", "start": 0, "end": 1.0},
             {"text": "The rule does not change here", "start": 2, "end": 4.5, "enter": 0.3, "exit": 0.3}]
    assert check(items, 0.25) == ([], [])


def test_caption_style_downgrades_to_warn():
    fails, _ = check(parse_ass(ASS, frozenset({"Front", "Glow"})), 0.25)
    assert fails == []


def test_json_overlay_too_fast_fails():
    items = [{"text": "Founded in 1921", "start": 0, "end": 0.6}]
    fails, _ = check(items, 0.25)
    assert len(fails) == 1


def test_cps_over_17_fails():
    # 4 words held 1.3s passes the word floor (1.2s) but 45 chars / 1.3s = 35 cps
    items = [{"text": "Internationalization considerations matter now", "start": 0, "end": 1.3}]
    fails, _ = check(items, 0.25)
    assert len(fails) == 1 and "cps" in fails[0]["why"], fails


def test_long_line_warns_only():
    items = [{"text": "This single subtitle line is clearly longer than it should", "start": 0, "end": 5}]
    fails, warns = check(items, 0.25)
    assert fails == [] and "chars/line" in warns[0]["why"]


VERT = """[Script Info]
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Low,Arial,70,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,2,100,100,200,1
Style: Safe,Arial,70,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,2,100,100,560,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Low,,0,0,0,,Done
Dialogue: 0,0:00:05.00,0:00:08.00,Safe,,0,0,0,,Done
Dialogue: 0,0:00:09.00,0:00:12.00,Safe,,0,0,0,,{\\an2\\pos(540,1800)}Done
"""


def test_vertical_safe_zone():
    fails, _ = check(parse_ass(VERT), 0.25)
    starts = sorted(f["start"] for f in fails)
    # MarginV 200 < 480 fails; MarginV 560 passes; \\pos y=1800 inside the bottom UI band fails
    assert starts == [1.0, 9.0], fails


def test_horizontal_canvas_has_no_zone():
    fails, _ = check(parse_ass(VERT.replace("PlayResX: 1080", "PlayResX: 2560")), 0.25)
    assert fails == []



GATE = Path(__file__).parents[1] / "skills/reading-time-gate/scripts/reading_gate.py"


def run_gate(*args):
    return subprocess.run([sys.executable, str(GATE), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


def vert(line, style="Safe"):
    head = VERT[:VERT.index("Dialogue:")]
    return parse_ass(head + "Dialogue: 0,0:00:01.00,0:00:04.00," + style + ",,0,0,0,," + line)


@pytest.mark.parametrize("tag", [r"\an8\pos(540,1850)", r"\an2\pos(540,60)", r"\an4\pos(5,900)", r"\an6\pos(1075,900)",
                                 r"\an2\move(540,1850,540,1850)", r"\an5\move(540,900,540,1900)"])
def test_positioned_text_in_a_ui_band_fails(tag):
    assert len(check(vert("{" + tag + "}Done"))[0]) == 1


def test_positioned_text_in_the_middle_passes():
    assert check(vert(r"{\an5\pos(540,900)}Done"))[0] == []


@pytest.mark.parametrize("change", [("2,100,100,560,1", "8,100,100,100,1"), ("2,100,100,560,1", "2,20,100,560,1")])
def test_top_and_side_margins_fail(change):
    head = VERT[:VERT.index("Dialogue:")].replace(*change)
    items = parse_ass(head + "Dialogue: 0,0:00:01.00,0:00:04.00,Safe,,0,0,0,,Done")
    assert len(check(items)[0]) == 1


def test_exact_limit_passes():
    bad = [i for i in range(1000) if check([{"text": "Done", "start": i / 10, "end": i / 10 + 0.8}])[0]]
    assert bad == []


def test_fad_with_spaces_is_subtracted():
    line = ASS[:ASS.index("Dialogue:")] + r"Dialogue: 0,0:00:01.00,0:00:02.00,Front,,0,0,0,,{\fad(300, 300)}Done"
    assert len(check(parse_ass(line))[0]) == 1


def test_vector_drawings_are_not_text():
    assert vert(r"{\p1}m 0 0 l 100 0 100 100 0 100") == []


def test_exit_codes(tmp_path):
    example = Path(__file__).parents[1] / "examples/timeline.json"
    assert run_gate(example).returncode == 1
    good, empty, no_lines = tmp_path / "good.json", tmp_path / "empty.json", tmp_path / "empty.ass"
    good.write_text(json.dumps([{"text": "Done", "start": 0, "end": 2}]), encoding="utf-8")
    empty.write_text("[]", encoding="utf-8")
    no_lines.write_text(ASS[:ASS.index("Dialogue:")], encoding="utf-8")
    assert run_gate(good).returncode == 0
    assert run_gate(empty).returncode == 1 and run_gate(no_lines).returncode == 1
