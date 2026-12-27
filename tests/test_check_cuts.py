import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "skills/voice-cut-check/scripts"))
from check_cuts import clipped  # noqa: E402

CHUNKS = [[0, 30, 1.0], [30, 60, 99999.0], [60, 90, 1.0]]  # removes 1.0-2.0 s at 30 fps


def test_word_inside_a_cut_is_clipped():
    _, hits, _ = clipped(CHUNKS, [{"w": "lost", "s": 1.2, "e": 1.5}])
    assert [h[0] for h in hits] == ["lost"]


def test_words_outside_and_within_tolerance_pass():
    words = [{"w": "before", "s": 0.5, "e": 1.03}, {"w": "after", "s": 2.0, "e": 2.4}]
    assert clipped(CHUNKS, words)[1] == []


def test_untimed_words_are_reported_not_ignored():
    _, hits, untimed = clipped(CHUNKS, [{"w": "1921", "s": None, "e": None}])
    assert hits == [] and untimed == ["1921"]


def test_fps_changes_where_the_cut_lands():
    word = [{"w": "x", "s": 1.2, "e": 1.5}]
    assert clipped(CHUNKS, word, fps=30)[1]
    assert not clipped(CHUNKS, word, fps=60)[1]  # same chunks, cut now at 0.5-1.0 s


def test_exit_codes(tmp_path):
    script = Path(__file__).parents[1] / "skills/voice-cut-check/scripts/check_cuts.py"
    cuts, words = tmp_path / "cuts.json", tmp_path / "words.json"
    cuts.write_text(json.dumps({"chunks": CHUNKS}), encoding="utf-8")

    def code(content):
        words.write_text(json.dumps(content), encoding="utf-8")
        return subprocess.run([sys.executable, str(script), str(cuts), str(words)], capture_output=True).returncode

    assert code([{"w": "lost", "s": 1.2, "e": 1.5}]) == 1
    assert code([{"w": "kept", "s": 0.2, "e": 0.5}]) == 0
    assert code([]) == 1 and code([{"w": "1921", "s": None, "e": None}]) == 1
