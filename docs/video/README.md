# Gauntlet explainer video

[out/gauntlet.mp4](out/gauntlet.mp4) is a narrated video of about three minutes that explains the ideas behind
gauntlet to developers who might run it, with subtitles in [out/gauntlet.srt](out/gauntlet.srt).

It covers:

- why a loop with reviewer agents gets more done than one where a person reviews every round;
- how developers keep writing code as they do now and send their branch through the loop before opening a pull
  request (`bb review`): the worker fixes what the reviewers reject, on a new branch;
- how one set of team rules replaces each developer's private prompts;
- how a reviewer differs from a skill: an agent decides whether to load a skill, but every change passes every
  reviewer;
- how the record of every run, verdict and finding lets an agent suggest changes to the rules;
- where gauntlet fits in the process, and that it is a small program on your own machine with no service to set
  up;
- how people's time moves to the architecture and the qualities the code needs, because a pull request reaches
  a person only after it has passed the gauntlet.

The figures in it (seven rounds in 51 minutes) come from one test run against a small project. The commit IDs,
rule versions and record rows on screen are examples.

## How it is made

- `build/narration.json`: the voice-over, one part per scene, with the pauses between them.
- `build/video.html`: every frame of the animation. `window.render(t)` draws time `t`. Animation beats are keyed
  to narration words with `cue("phrase")`, so editing the narration re-times them.
- The voice is Kokoro (`af_heart`). faster-whisper gives the word timings, headless Chrome draws the frames, and
  PyAV encodes the video.

## Building

`./setup.sh` installs the tools into `.tools/` (about 1.5 GB). It needs python3 (3.11 or later), Node.js (22.12 or
later) with npm, and curl. Then, from this folder:

```
.tools/venv/bin/python -I build/phonemes.py gauntlet   # check pronunciations; fix wrong ones with FIXES in build/tts.py
.tools/venv/bin/python -I build/tts.py gauntlet        # the voice
.tools/venv/bin/python -I build/align.py gauntlet      # word timings
node build/render.cjs gauntlet --preview 20,40,60      # stills in build/preview/gauntlet/
node build/render.cjs gauntlet                         # every frame
.tools/venv/bin/python -I build/encode.py gauntlet     # out/gauntlet.mp4 and out/gauntlet.srt
rm -rf build/frames/gauntlet
```
