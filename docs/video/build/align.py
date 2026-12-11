# Word timings (start, end) for each narration part → build/audio/words.json,
# so animation beats in video.html can be keyed to the words they illustrate.
#   .tools/venv/bin/python -I build/align.py [clip-id ...]
import json, os, sys
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), ".tools")   # set up by setup.sh
# the speech model downloads into .tools/models on the first run; after that it is used offline
MODELS = os.path.join(TOOLS, "models")
HAVE = os.path.isdir(os.path.join(MODELS, "models--Systran--faster-whisper-small.en"))
only = set(sys.argv[1:])
model = WhisperModel("small.en", device="cpu", compute_type="int8",
                     download_root=MODELS, local_files_only=HAVE)


def fix_starts(words, wav):
    """Whisper sometimes gives the first word after a pause no length, and a start that is too late (the next word's).
    Take that word's start from the sound: where it begins again after the pause."""
    a, sr = sf.read(wav)
    h = int(.02 * sr)
    voiced = [float(np.sqrt(np.mean(a[i * h:(i + 1) * h] ** 2))) > .015 for i in range(len(a) // h)]
    for k in range(1, len(words) - 1):
        if words[k][1] < words[k + 1][1]:
            continue
        f, last = int(words[k - 1][1] / .02), int(words[k][1] / .02)
        quiet, start = 0, None
        for j in range(f, min(last, len(voiced))):
            if voiced[j]:
                if quiet >= 10:   # at least 0.2 s of silence before the sound
                    start = j * .02
                quiet = 0
            else:
                quiet += 1
        if start is not None:
            words[k] = [words[k][0], round(start, 2), words[k][2]]
    return words


clips = json.load(open(os.path.join(HERE, "narration.json")))
wpath = os.path.join(HERE, "audio", "words.json")
words = json.load(open(wpath)) if os.path.exists(wpath) else {}
for clip in clips:
    if only and clip["id"] not in only:
        continue
    for i, part in enumerate(clip["parts"]):
        name = f"{clip['id']}-{i}"
        wav = os.path.join(HERE, "audio", f"{name}.wav")
        segs, _ = model.transcribe(wav, word_timestamps=True, initial_prompt=part["text"])
        words[name] = [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in segs for w in s.words]
        # a long prompt can make Whisper repeat the prompt instead of transcribing; if far fewer words come back
        # than the narration has, try again without it
        if len(words[name]) < .85 * len(part["text"].split()):
            segs, _ = model.transcribe(wav, word_timestamps=True)
            words[name] = [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in segs for w in s.words]
        words[name] = fix_starts(words[name], wav)
        print(name, " ".join(f"{w}@{t}" for w, t, _ in words[name]))
json.dump(words, open(wpath, "w"))
