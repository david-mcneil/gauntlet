# Lays one clip's narration on its timeline, encodes build/frames/<clip>/*.jpg
# into out/<clip>.mp4 (H.264/AAC), and writes out/<clip>.srt from the word timings.
#   .tools/venv/bin/python -I build/encode.py <clip-id> [--srt-only]   (from the project root)
import json, os, sys
from fractions import Fraction
import av
import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
CLIP = sys.argv[1]
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "out")
OUTDIR = OUT
os.makedirs(OUTDIR, exist_ok=True)
tl = json.load(open(os.path.join(HERE, "timeline", f"{CLIP}.json")))
fps, total = tl["fps"], tl["total"]
fdir = os.path.join(HERE, "frames", CLIP)
frames = sorted(f for f in os.listdir(fdir) if f.endswith(".jpg"))

# --- audio: each part placed at its start, 48 kHz stereo ---
SR = 48000
mix = np.zeros(int(round(total * SR)) + SR, dtype=np.float32)
for p in tl["parts"]:
    voice, sr = sf.read(os.path.join(HERE, "audio", f"{p['name']}.wav"), dtype="float32")
    if sr != SR:  # Kokoro speaks at 24 kHz; linear resampling is fine for speech
        n = int(round(len(voice) * SR / sr))
        voice = np.interp(np.linspace(0, len(voice) - 1, n), np.arange(len(voice)), voice).astype(np.float32)
    at = int(round(p["start"] * SR))
    mix[at:at + len(voice)] += voice
mix = mix[: int(round(len(frames) / fps * SR))]
mix *= 10 ** (-1.0 / 20) / (np.max(np.abs(mix)) or 1.0)  # -1 dBFS peak
stereo = np.stack([mix, mix])

out_path = os.path.join(OUTDIR, f"{CLIP}.mp4")


def encode_video():
    out = av.open(out_path, "w", options={"movflags": "+faststart"})
    vs = out.add_stream("libx264", rate=fps)
    vs.width, vs.height, vs.pix_fmt = 1920, 1080, "yuv420p"
    vs.options = {"crf": os.environ.get("CRF", "20"), "preset": "veryslow", "tune": "animation",
                  "x264-params": "colorprim=bt709:transfer=bt709:colormatrix=bt709:range=tv"}
    as_ = out.add_stream("aac", rate=SR, layout="mono")  # one voice: mono at 96 kbps loses nothing audible
    as_.bit_rate = 96000
    for i, name in enumerate(frames):
        with av.open(os.path.join(fdir, name)) as img:
            rgb = next(img.decode(video=0)).to_ndarray(format="rgb24")
        frame = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(
            format="yuv420p", dst_colorspace="ITU709", dst_color_range="MPEG")
        frame.pts, frame.time_base = i, Fraction(1, fps)
        for pk in vs.encode(frame):
            out.mux(pk)
    for pk in vs.encode():
        out.mux(pk)
    CH = 1024
    for i in range(0, stereo.shape[1], CH):
        af = av.AudioFrame.from_ndarray(np.ascontiguousarray(stereo[:1, i:i + CH]), format="fltp", layout="mono")
        af.sample_rate, af.pts, af.time_base = SR, i, Fraction(1, SR)
        for pk in as_.encode(af):
            out.mux(pk)
    for pk in as_.encode():
        out.mux(pk)
    out.close()


if "--srt-only" not in sys.argv:
    encode_video()

# --- subtitles: see subtitles.py ---
sys.path.insert(0, HERE)
from subtitles import make_cues, write_srt

narr = {c["id"]: c for c in json.load(open(os.path.join(HERE, "narration.json")))}[CLIP]
spoken = " ".join(p["text"] for p in narr["parts"]).split()
words = []
for w in tl["words"]:
    if w[0].startswith(("-", "+")) and words:   # the aligner splits "low-latency" and "TLA+"
        words[-1] = [words[-1][0] + w[0], words[-1][1], w[2]]
    else:
        words.append(list(w))
# use the script's spelling and punctuation, the aligner's timing
if len(spoken) == len(words):
    words = [[s, w[1], w[2]] for s, w in zip(spoken, words)]
else:
    print(f"warning: {CLIP}: the transcript has {len(words)} words and the script {len(spoken)}; subtitles use the transcript's spelling", file=sys.stderr)
cues = make_cues(words)
write_srt(os.path.join(OUTDIR, f"{CLIP}.srt"), cues)
print("srt only:" if "--srt-only" in sys.argv else "wrote", os.path.abspath(out_path), f"{len(frames) / fps:.2f}s;", len(cues), "subtitle cues")
