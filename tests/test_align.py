import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "skills/voice-cut-check/scripts"))
import align


def chars(word, start, last_end):
    out = [{"char": c, "start": start + i * 0.1, "end": start + (i + 1) * 0.1} for i, c in enumerate(word)]
    out[-1]["end"] = last_end
    return out


def test_punctuation_is_removed_but_not_accents_or_inner_marks():
    assert align.spoken("\u00bfQui\u00e9n, el co-autor? - don't...") == [
        ("\u00bfQui\u00e9n,", "Qui\u00e9n"), ("el", "el"), ("co-autor?", "co-autor"), ("don't...", "don't")]


def test_pause_stuck_to_the_last_letter_is_trimmed_and_text_restored():
    seg = {"words": [{"word": "fin", "start": 1.0, "end": 3.0}, {"word": "ya", "start": 3.1, "end": 3.3}],
           "chars": chars("fin", 1.0, 3.0) + [{"char": " "}] + chars("ya", 3.1, 3.3)}
    words = align.to_words([seg], [{"text": "Fin. Ya!"}])
    assert words == [{"w": "Fin.", "s": 1.0, "e": 1.35}, {"w": "Ya!", "s": 3.1, "e": 3.3}]


def test_word_without_timing_stays_without_timing():
    seg = {"words": [{"word": "11"}], "chars": [{"char": "1"}, {"char": "1"}]}
    assert align.to_words([seg], [{"text": "11"}]) == [{"w": "11", "s": None, "e": None}]


def test_spanish_default_is_not_the_non_commercial_model():
    assert align.FREE_MODELS["es"].startswith("jonatasgrosman/")
