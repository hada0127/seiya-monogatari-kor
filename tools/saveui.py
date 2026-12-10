"""Save/load UI overlay (BRAM file screen) strings.

The overlay is one 2048-byte sector copied to $D800 (CD RAM bank 6C) and printed by the resident field
text engine of the module that loaded it: sector 5283 by module B ($7044), 5284 by module A ($6DE9).
Strings are referenced by absolute address (tables at $DD58/$DD5C and $DDC3/$DDCA, each entry = start
of its string), so each Korean string is written in place and padded with 00 after its terminator.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from strtab import decode

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
ORG = 0xD800
OVL = {5283: 'B', 5284: 'A'}


def load():
    return json.load(open(os.path.join(ROOT, 'trans/str/ko/saveui.json'), encoding='utf-8'))['items']


def chars():
    return {c for i in load() for c in i['ko'] if 0xAC00 <= ord(c) <= 0xD7A3}


def build(t2, encs):
    """encs: {'A': Encoder, 'B': Encoder}."""
    items = load()
    for sec, mod in OVL.items():
        img = bytes(t2[sec * SEC:(sec + 1) * SEC])
        for it in items:
            a = int(it['at'], 16)
            ja, term, end = decode(img, a, True, ORG)
            n = end - a
            data = encs[mod].text(it['ko']) + term
            assert len(data) <= n, (sec, it['at'], len(data), n)
            o = sec * SEC + a - ORG
            t2[o:o + n] = data + bytes(n - len(data))
    return f'save UI: {len(items)} strings x {len(OVL)} overlays'
