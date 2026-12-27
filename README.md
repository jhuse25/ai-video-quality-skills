# AI Video Quality Skills

**Five checks and fixes for video made with AI or code: text that leaves too soon, banding in dark
gradients, clipped words, judder and black previews.**

They are [Claude Code](https://code.claude.com/docs) skills, and each one is also a plain Python script you
can run by hand or in CI. The checks measure and answer GREEN or RED; they do not ask a model for an opinion.

| Skill | Problem | Needs |
|---|---|---|
| [`reading-time-gate`](skills/reading-time-gate/SKILL.md) | Titles and overlays nobody has time to read, or hidden under the TikTok and Reels UI | Python |
| [`banding-check`](skills/banding-check/SKILL.md) | Rings in dark gradients after YouTube compresses the video | ffmpeg with libvmaf |
| [`voice-cut-check`](skills/voice-cut-check/SKILL.md) | Silence removal that eats the ends of words | auto-editor, faster-whisper, WhisperX |
| [`frame-rate-interpolation`](skills/frame-rate-interpolation/SKILL.md) | Judder when 24 fps AI clips go into a 30 or 60 fps timeline | ffmpeg, rife-ncnn-vulkan |
| [`poster-frame`](skills/poster-frame/SKILL.md) | A black or empty preview on WhatsApp, Slack or X | ffmpeg |

## Example

```console
$ python skills/reading-time-gate/scripts/reading_gate.py examples/timeline.json
timeline.json: 3 lines (3 overlay) -> 1 FAIL, 0 warn
  FAIL    5.00s settled 0.90s < 1.80s (6w); 38.9 cps > 17: Three mistakes that ruin dark video
RESULT: RED
```

## Install

As a Claude Code plugin:

```
/plugin marketplace add jhuse25/ai-video-quality-skills
/plugin install ai-video-quality-skills
```

Or copy the folders inside `skills/` to `~/.claude/skills/`. For any other agent, point it to the
`SKILL.md` you need. Requires Python 3.10 or later and ffmpeg 5.1 or later.

## Test

```bash
pip install pytest
python -m pytest tests
```

The tests build their own clips and include bad input that must turn each gate RED.

## Limits

Each `SKILL.md` ends with what it does not measure. GREEN means these specific defects were not found. It
does not mean the video is good. Watch it.

## Credits and license

MIT. Two skills build on ideas from [latent-spaces/brag](https://github.com/latent-spaces/brag) (MIT). Some
alignment models used by `voice-cut-check` are non-commercial. Details in [NOTICE](NOTICE).
