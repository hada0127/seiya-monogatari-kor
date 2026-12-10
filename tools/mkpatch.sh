#!/bin/sh
# Build the Korean image and make the distributable xdelta patch (ISO itself is never committed).
set -e
cd "$(dirname "$0")/.."
.venv/bin/python tools/build.py
mkdir -p patch
rm -f patch/seiya_kor.xdelta
xdelta3 -e -9 -S djw -s original/seiya.iso output/seiya_kor.iso patch/seiya_kor.xdelta
cp output/seiya_kor.cue patch/seiya_kor.cue
md5 -q original/seiya.iso > patch/original.md5
md5 -q output/seiya_kor.iso > patch/seiya_kor.md5
ls -la patch
