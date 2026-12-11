# Synthesises every narration part in build/narration.json with Kokoro into
# build/audio/<clip>-<part>.wav, trims edge silence, and records durations in
# build/audio/durations.json.
#   .tools/venv/bin/python -I build/tts.py [clip-id ...]   (from the project root)
import json, os, sys
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE = os.environ.get("VOICE", "af_heart")
SPEED = float(os.environ.get("SPEED", "1.0"))
TOOLS = os.path.join(os.path.dirname(HERE), ".tools")   # set up by setup.sh
MODELS = os.path.join(TOOLS, "kokoro")
only = set(sys.argv[1:])
# Phonemes Kokoro's phonemizer gets wrong, replaced before synthesis. Each pair is
# (as phonemized, as it should be), with enough neighbouring words to hit only the
# intended use. The narration keeps the normal spelling, so subtitles and cues are
# unaffected.
FIXES = [
    ("baɪmˈɑːdəl", "baɪmˈoʊdəl"),                   # bimodal: long o, as in "mode", not "bye-MAH-dul"
    ("dˈeɪɾə lˈaɪvz", "dˈeɪɾə lˈɪvz"),              # "where their data lives": the verb, not the plural of "life"
    ("dᵻplˈɔɪz jˈuːs", "dᵻplˈɔɪz jˈuːz"),          # "Deploys use the graceful path": the verb, "yooz"
    ("jˈuːzd tʊ ɐbsˈɔːɹb", "jˈuːst tʊ ɐbsˈɔːɹb"),  # "the cache used to absorb": "yoost to"
    ("ˈaɪdmpoʊtənt", "ˌaɪdəmpˈoʊtənt"),             # idempotent: "eye-dem-POH-tent"
    ("ˈaɪdmpoʊtənsi", "ˌaɪdəmpˈoʊtənsi"),           # idempotency: "eye-dem-POH-ten-see"
    ("ɪt ɹˈiːd,", "ɪt ɹˈɛd,"),                      # "the one it read, and": past tense, "red"
    ("ɪt ɹˈiːd: ɹˈaɪt", "ɪt ɹˈɛd: ɹˈaɪt"),          # "the version it read: write four": past tense
    ("sˈɜːvɚ ɹˈɛkɚdz", "sˈɜːvɚ ɹᵻkˈɔːɹdz"),          # "The server records the token": the verb
    ("aʊtbˈɑːks", "ˈaʊtbɑːks"),                     # outbox: stress on "out", as in "inbox"
    ("dˈuːplᵻkˌeɪts", "dˈuːplᵻkəts"),               # "handle duplicates": the noun, "DOO-pli-kuts"
    ("kˈʌstəmɚz ɐ tʊ", "kˈʌstəmɚz ˈeɪ tʊ"),         # "customers A to F": the letter A, not "uh"
    ("dʒˌɪəɡɹˈæfɪk", "dʒˌiːəɡɹˈæfɪk"),               # geographic: "jee-uh-GRAF-ik"
    ("ɐ ɹᵻstˈɑːɹt", "ɐ ɹˈiːstˌɑːɹt"),                # "a restart": the noun, "REE-start"
    ("ɹᵻstˈɑːɹɾɪŋ", "ɹiːstˈɑːɹɾɪŋ"),                # "restarting": "ree-STAR-ting"
    ("ɡˈɔːntlɪt ɹˈɛkɚdz", "ɡˈɔːntlɪt ɹᵻkˈɔːɹdz"),    # "Gauntlet records every run": the verb
]

k = Kokoro(f"{MODELS}/kokoro-v1.0.onnx", f"{MODELS}/voices-v1.0.bin")
clips = json.load(open(os.path.join(HERE, "narration.json")))
out = os.path.join(HERE, "audio")
os.makedirs(out, exist_ok=True)
dpath = os.path.join(out, "durations.json")
durations = json.load(open(dpath))["durations"] if os.path.exists(dpath) else {}
sr = 24000
for clip in clips:
    if only and clip["id"] not in only:
        continue
    for i, part in enumerate(clip["parts"]):
        ph = fixed = k.tokenizer.phonemize(part["text"], "en-us")
        for bad, good in FIXES:
            fixed = fixed.replace(bad, good)
        if fixed == ph:
            samples, sr = k.create(part["text"], voice=VOICE, speed=SPEED, lang="en-us")
        else:
            samples, sr = k.create(fixed, voice=VOICE, speed=SPEED, lang="en-us", is_phonemes=True)
        loud = np.nonzero(np.abs(samples) > 0.01)[0]
        a, b = max(0, loud[0] - int(0.02 * sr)), min(len(samples), loud[-1] + int(0.08 * sr))
        samples = samples[a:b]
        name = f"{clip['id']}-{i}"
        sf.write(os.path.join(out, f"{name}.wav"), samples, sr)
        durations[name] = round(len(samples) / sr, 3)
        print(name, durations[name], file=sys.stderr)
json.dump({"sample_rate": sr, "durations": durations}, open(dpath, "w"), indent=2)
