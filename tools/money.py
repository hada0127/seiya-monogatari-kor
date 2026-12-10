"""Menu money label ルクソル → 룩소르 (top-right box of the field/prologue menu).

The label is a fixed 4x2 tile map record [04 02 + 8 BAT words] in modules A (sector 65) and B (sector 42),
pointing at tiles $143–$148 of the menu tile set (one copy on the disc, tile $000 at sector 168+$600).
The 4 cells need 8 distinct tiles: $143–$148 plus $153/$154, which are empty in the tile set.
Glyphs: Galmuri11 with the first column cut (it only holds the ends of horizontal bars), 10px each at x 0/11/22,
rows 2–12 like the original 12px kana. Colors as in the set: glyph 15 on background 2.
"""
import os
import re

import numpy as np

import bdf

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TEXT = '룩소르'
OLD = (0x143, 0x144, 0x145, 0x143, 0x146, 0x147, 0x148, 0x146)
NEW = (0x143, 0x144, 0x145, 0x153, 0x146, 0x147, 0x148, 0x154)
FG, BG = 15, 2


def _rec(words):
    return bytes([4, 2]) + b''.join(w.to_bytes(2, 'little') for w in words)


def _tile(a):
    out = bytearray(32)
    for r in range(8):
        for c in range(8):
            v = int(a[r, c]); b = 7 - c
            out[2 * r] |= (v & 1) << b
            out[2 * r + 1] |= (v >> 1 & 1) << b
            out[16 + 2 * r] |= (v >> 2 & 1) << b
            out[17 + 2 * r] |= (v >> 3 & 1) << b
    return bytes(out)


def label():
    font = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    a = np.full((16, 32), BG, np.uint8)
    for i, ch in enumerate(TEXT):
        g = bdf.cell(font[ord(ch)], w=11, h=11, baseline=11)[:, 1:]
        a[2:13, 11 * i:11 * i + 10][g] = FG
    return a


def build(t2, orig):
    hits = [m.start() for m in re.finditer(re.escape(_rec(OLD)), bytes(orig))]
    assert [h // 2048 for h in hits] == [42, 65], hits
    key = bytes(orig[168 * 2048 + 0x600 + 0x143 * 32:168 * 2048 + 0x600 + 0x144 * 32])
    assert bytes(orig).count(key) == 1
    base = 168 * 2048 + 0x600
    for t in (0x153, 0x154):
        assert t2[base + t * 32:base + t * 32 + 32] == bytes(32)
    a = label()
    for k, t in enumerate(NEW):
        r, c = divmod(k, 4)
        t2[base + t * 32:base + t * 32 + 32] = _tile(a[8 * r:8 * r + 8, 8 * c:8 * c + 8])
    for h in hits:
        t2[h:h + 18] = _rec(NEW)
    return f'money label: {TEXT} ({len(hits)} records)'
