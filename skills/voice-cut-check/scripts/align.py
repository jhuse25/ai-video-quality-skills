#!/usr/bin/env python3
"""WhisperX forced alignment of a transcript -> accurate word timestamps [{w, s, e}].

  python align.py voice.wav transcript.json words.json --lang en [--device cuda|cpu]

The alignment model is downloaded per language and has its OWN license. Several, Spanish included,
are non-commercial: see NOTICE before using the result in paid work. --align-model picks another one.
"""
import argparse
import json

p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
p.add_argument("audio")
p.add_argument("transcript")
p.add_argument("out")
p.add_argument("--lang", required=True)
p.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
p.add_argument("--align-model", help="torchaudio pipeline or Hugging Face model id")
a = p.parse_args()

import whisperx  # noqa: E402

with open(a.transcript, encoding="utf-8") as f:
    segments = json.load(f)
audio = whisperx.load_audio(a.audio)
model, meta = whisperx.load_align_model(language_code=a.lang, device=a.device, model_name=a.align_model)
result = whisperx.align(segments, model, meta, audio, a.device, return_char_alignments=False)
words = [{"w": w["word"], "s": w.get("start"), "e": w.get("end")} for s in result["segments"] for w in s["words"]]
with open(a.out, "w", encoding="utf-8") as f:
    json.dump(words, f, ensure_ascii=False)
print(f"{len(words)} words aligned, {sum(w['s'] is None for w in words)} without timing")
