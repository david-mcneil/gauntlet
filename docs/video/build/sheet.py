# Packs preview frames into 2x2 contact sheets (each frame at half size) for quick review.
#   .tools/venv/bin/python -I build/sheet.py out.png a.png b.png [c.png d.png]
import sys
import av, numpy as np
def load(p):
    c = av.open(p); f = next(c.decode(video=0)).to_ndarray(format="rgb24"); c.close()
    return f.reshape(540, 2, 960, 2, 3).mean(axis=(1, 3)).astype(np.uint8)
out, files = sys.argv[1], sys.argv[2:]
sheet = np.full((1080, 1920, 3), 255, np.uint8)
for i, p in enumerate(files[:4]):
    r, c = divmod(i, 2)
    sheet[r * 540:(r + 1) * 540, c * 960:(c + 1) * 960] = load(p)
    sheet[r * 540:(r + 1) * 540, c * 960] = 120; sheet[r * 540, :] = 120
fr = av.VideoFrame.from_ndarray(sheet, format="rgb24")
enc = av.CodecContext.create("png", "w"); enc.width, enc.height, enc.pix_fmt = 1920, 1080, "rgb24"
with open(out, "wb") as f:
    for pk in enc.encode(fr): f.write(bytes(pk))
    for pk in enc.encode(None): f.write(bytes(pk))
