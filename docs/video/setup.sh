#!/usr/bin/env bash
# Sets up the tools the build needs, in .tools/ beside this script (about 1.5 GB). Run it once:
#   ./setup.sh
# It needs python3 (3.11 or later), Node.js (22.12 or later) with npm, and curl. It installs:
#   .tools/venv        a Python environment with Kokoro (the voice), faster-whisper (word timings) and PyAV (video)
#   .tools/kokoro      the Kokoro model and voices
#   .tools/fonts       the fonts the video was drawn with: Inter, JetBrains Mono for code, plus DejaVu Sans and
#                      Noto Color Emoji for the few symbols Inter lacks, unpacked from Debian's packages, and a
#                      fontconfig file that uses only them
#   .tools/puppeteer   headless Chrome, which draws the frames (npm install; see .puppeteerrc.cjs)
#   .tools/models      the faster-whisper model, downloaded on the first run of build/align.py
# Every download is checked against the checksum of the file the video was made with. Anything already
# in place is kept, so it is safe to run again.
set -euo pipefail
cd "$(dirname "$0")"
T="$PWD/.tools"
mkdir -p "$T/kokoro" "$T/fonts/debs" "$T/models"

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
# fetch <url> <file> <sha256>: download unless the file is already there with the right checksum
fetch() {
  if [ -f "$2" ] && [ "$(sha256 "$2")" = "$3" ]; then return; fi
  echo "downloading $(basename "$1")"
  curl -fL --retry 3 --progress-bar -o "$2.part" "$1"
  local got
  got="$(sha256 "$2.part")"
  if [ "$got" != "$3" ]; then
    echo "$1 has checksum $got, expected $3" >&2
    rm -f "$2.part"
    exit 1
  fi
  mv "$2.part" "$2"
}

# Python tools
if [ ! -x "$T/venv/bin/python" ]; then
  python3 -m venv "$T/venv" || { rm -rf "$T/venv"; echo "python3 can't make a virtual environment; on Debian or Ubuntu, install python3-venv" >&2; exit 1; }
fi
"$T/venv/bin/python" -m pip install --quiet --upgrade pip
"$T/venv/bin/python" -m pip install --quiet -r requirements.txt

# the voice: Kokoro v1.0 with its voices (the video uses af_heart)
K=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
fetch "$K/kokoro-v1.0.onnx" "$T/kokoro/kokoro-v1.0.onnx" 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5
fetch "$K/voices-v1.0.bin" "$T/kokoro/voices-v1.0.bin" bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d

# the fonts, from Debian's packages (if the pool ever drops these versions, snapshot.debian.org keeps every one)
D=https://deb.debian.org/debian/pool/main/f
fetch "$D/fonts-inter/fonts-inter_4.0~beta7+ds-1_all.deb" "$T/fonts/debs/fonts-inter.deb" \
  6afd9014550e04b58bccf64b94f92ae1dbfd8018489b92de835408970234c24c
fetch "$D/fonts-dejavu/fonts-dejavu-core_2.37-6_all.deb" "$T/fonts/debs/fonts-dejavu-core.deb" \
  8892669e51aab4dc56682c8e39d8ddb7d70fad83c369344e1e240bf3ca22bb76
fetch "$D/fonts-noto-color-emoji/fonts-noto-color-emoji_2.042-0+deb12u1_all.deb" "$T/fonts/debs/fonts-noto-color-emoji.deb" \
  a5ab0f69c7938423862320d9aca5dd187b3fd879d6a9a57dd52e17c3fa8d2751
fetch "$D/fonts-jetbrains-mono/fonts-jetbrains-mono_2.242+ds-3_all.deb" "$T/fonts/debs/fonts-jetbrains-mono.deb" \
  516b8e3bacc9a30cf615543fa1fdaf0c5312284f2c4459b7838fd008fd9936bc
for d in "$T"/fonts/debs/*.deb; do "$T/venv/bin/python" -I build/unpack_deb.py "$d" "$T/fonts/root"; done
# Chrome on Linux finds fonts through fontconfig: give it only these, so the video looks the same on any machine.
# (Chrome on macOS doesn't use fontconfig; there the few symbols Inter lacks come from the system's fonts.)
# Its paths are relative to the file, so the folder can be moved after setup.
if [ ! -f "$T/fonts/fonts.conf" ]; then
  cat > "$T/fonts/fonts.conf" <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <dir prefix="relative">root/usr/share/fonts</dir>
  <cachedir prefix="relative">cache</cachedir>
  <alias><family>sans-serif</family><prefer><family>DejaVu Sans</family><family>Noto Color Emoji</family></prefer></alias>
  <alias><family>system-ui</family><prefer><family>DejaVu Sans</family><family>Noto Color Emoji</family></prefer></alias>
</fontconfig>
EOF
fi

# headless Chrome, through puppeteer: the package, then its headless shell, which goes in .tools/puppeteer (see
# .puppeteerrc.cjs). The browser is installed by name rather than by the package's install script, which newer
# versions of npm don't run without approval.
npm ci --ignore-scripts --no-audit --no-fund
# Node honours HTTPS_PROXY only when asked to
if [ -n "${HTTPS_PROXY:-${https_proxy:-}}" ]; then export NODE_USE_ENV_PROXY=1; fi
node_modules/.bin/puppeteer browsers install chrome-headless-shell

echo
echo "Set up. See README.md for the build steps."
