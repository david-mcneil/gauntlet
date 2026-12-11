# Prints clip-local times of cue phrases, using the same timeline as render.cjs.
#   python3 -I build/cuetimes.py <clip-id> "phrase" ...
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
cid, phrases = sys.argv[1], sys.argv[2:]
clip = {c["id"]: c for c in json.load(open(os.path.join(HERE, "narration.json")))}[cid]
dur = json.load(open(os.path.join(HERE, "audio", "durations.json")))["durations"]
words = json.load(open(os.path.join(HERE, "audio", "words.json")))
norm = lambda w: re.sub(r"[^a-z0-9]", "", w.lower())
t, W = clip["lead"], []
for i, p in enumerate(clip["parts"]):
    t += p.get("gap", 0)
    W += [(w, t + a) for w, a, b in words[f"{cid}-{i}"]]
    t += dur[f"{cid}-{i}"]
print(f"{cid}: voice ends {t:.2f}, total {t + clip['tail']:.2f}")
for ph in phrases:
    want = [norm(x) for x in ph.split()]
    hit = next((W[i][1] for i in range(len(W) - len(want) + 1) if all(norm(W[i + j][0]) == x for j, x in enumerate(want))), None)
    print(f"  {hit if hit is None else round(hit, 2)}  {ph}")
