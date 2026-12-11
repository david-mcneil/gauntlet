# Shows how Kokoro will say words that are spelled one way but said two ways ("lives",
# "use", "read", "used to" …), in the context of each narration part, so wrong ones can
# be added to FIXES in tts.py before recording.
#   .tools/venv/bin/python -I build/phonemes.py [clip-id ...]
import json, os, re, sys
from kokoro_onnx import Kokoro

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), ".tools")   # set up by setup.sh
MODELS = os.path.join(TOOLS, "kokoro")
WATCH = {"metastable", "restart", "restarting", "live", "lives", "lived", "read", "reads", "lead", "leads", "close", "closes", "use", "used", "uses", "present",
         "record", "records", "minute", "wind", "tear", "row", "rows", "does", "object", "content", "separate", "estimate",
         "duplicate", "duplicates", "outbox", "project", "permit", "subject", "contract", "address", "produce", "refuse", "invalid", "desert",
         "wound", "moderate", "resume", "excuse", "abuse", "route", "routing", "progress", "increase", "decrease",
         "conflict", "deliberate", "attribute", "lease", "polish", "bimodal", "geographic", "idempotency", "toil"}
only = set(sys.argv[1:])
k = Kokoro(os.path.join(MODELS, "kokoro-v1.0.onnx"), os.path.join(MODELS, "voices-v1.0.bin"))
for c in json.load(open(os.path.join(HERE, "narration.json"))):
    if only and c["id"] not in only:
        continue
    for i, p in enumerate(c["parts"]):
        words = re.findall(r"[A-Za-z][A-Za-z'’-]*", p["text"])
        for j, w in enumerate(words):
            if w.lower() in WATCH:
                ctx = " ".join(words[max(0, j - 2):j + 3])
                print(f"{c['id']}-{i}  {w:9s} {k.tokenizer.phonemize(ctx, 'en-us'):40s} [{ctx}]")
