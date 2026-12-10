"""Count original dialogue blobs (LZSS script streams with Japanese lines) left unchanged in the Korean build."""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from extract import parse, messages, translatable
from loose import _streams

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def dialogue_md5s(img):
    out = set()
    for _, _, _, dec in _streams(img):
        try:
            _, _, _, toks = parse(dec)
        except ValueError:
            continue
        if any(translatable(m[2]) for m in messages(dec, toks)):
            out.add(hashlib.md5(dec).hexdigest())
    return out


if __name__ == '__main__':
    orig = open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read()
    kor = open(os.path.join(ROOT, 'temp/track02_kor.bin'), 'rb').read()
    jp = dialogue_md5s(orig)
    left = [(i // 2048, hex(i % 2048)) for i, _, _, dec in _streams(kor) if hashlib.md5(dec).hexdigest() in jp]
    print(f'original dialogue streams {len(jp)}, unchanged in the Korean build {len(left)} {left}')
    sys.exit(1 if left else 0)
