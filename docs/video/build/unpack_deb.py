# Unpacks the files in a Debian package into a folder, without dpkg or ar, so setup.sh can install the
# fonts the video was rendered with on any system.
#   python3 -I build/unpack_deb.py <package.deb> <dest>
import io, os, sys, tarfile

deb, dest = sys.argv[1], sys.argv[2]
data = open(deb, "rb").read()
assert data[:8] == b"!<arch>\n", f"{deb} is not a Debian package"
pos = 8
while pos < len(data):
    name = data[pos:pos + 16].decode().strip().rstrip("/")
    size = int(data[pos + 48:pos + 58].decode().strip())
    body = data[pos + 60:pos + 60 + size]
    pos += 60 + size + (size & 1)  # members are padded to an even length
    if name.startswith("data.tar"):
        with tarfile.open(fileobj=io.BytesIO(body)) as t:
            # only the font files, and only inside dest
            fonts = [m for m in t.getmembers() if m.isfile() and m.name.lower().endswith((".otf", ".ttf"))]
            for m in fonts:
                rel = os.path.normpath(m.name.lstrip("./"))
                assert not rel.startswith("..") and not os.path.isabs(rel), f"unsafe path in {deb}: {m.name}"
                out = os.path.join(dest, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as f:
                    f.write(t.extractfile(m).read())
        print(f"{os.path.basename(deb)}: {len(fonts)} font files")
        break
else:
    sys.exit(f"{deb} has no data archive")
