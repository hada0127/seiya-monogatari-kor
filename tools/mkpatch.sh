#!/bin/sh
# Build the Korean image and make the distributable xdelta patch (ISO itself is never committed).
set -e
cd "$(dirname "$0")/.."
.venv/bin/python tools/build.py
.venv/bin/python tools/check_layout.py 1 3 5 8
mkdir -p patch
rm -f patch/seiya_kor.xdelta
xdelta3 -e -9 -S djw -s original/seiya.iso output/seiya_kor.iso patch/seiya_kor.xdelta
cp output/seiya_kor.cue patch/seiya_kor.cue
md5of() { if command -v md5sum >/dev/null; then md5sum < "$1" | cut -d' ' -f1; else md5 -q "$1"; fi; }
md5of original/seiya.iso > patch/original.md5
md5of output/seiya_kor.iso > patch/seiya_kor.md5
xdelta3 -d -f -s original/seiya.iso patch/seiya_kor.xdelta output/check.iso
cmp output/check.iso output/seiya_kor.iso
rm output/check.iso
ls -la patch
