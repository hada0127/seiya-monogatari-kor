"""Precomposed Galmuri11 glyphs and per-context glyph slot planning.

Glyph = 16 bytes (see glyph16). Galmuri11 Hangul fits rows 0-10 / columns 0-10.

Slots (per display context): 0..60 = the 1-byte syllables (same index as the kana table), then other
module-global syllables, all < LBASE. Slots >= LBASE are scene-local (bank 69 of the loaded package).
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bdf
from encode import is_hangul

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
LBASE = 0x200
GSIZE = 16
_font = None


def glyph16(ch):
    """bytes 0-10: rows 0-10 cols 0-7; bytes 11+j (j<5): cols 8-10 of row 2j in bits 7-5, of row 2j+1 in
    bits 4-2; bit 1 of bytes 11/12/13: row 10 cols 8/9/10; bit 0 of byte 15: the syllable has a batchim."""
    global _font
    if _font is None:
        _font = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    a = bdf.cell(_font[ord(ch)])
    assert not a[11].any() and not a[:, 11].any(), ch
    out = bytearray(GSIZE)
    for r in range(11):
        out[r] = sum(1 << (7 - c) for c in range(8) if a[r, c])
    for r in range(10):
        v = sum(1 << (2 - c) for c in range(3) if a[r, 8 + c])
        out[11 + r // 2] |= v << 5 if r % 2 == 0 else v << 2
    for c in range(3):
        if a[10, 8 + c]:
            out[11 + c] |= 2
    if is_hangul(ch) and (ord(ch) - 0xAC00) % 28:
        out[15] |= 1        # batchim flag (not a pixel): picks the particle form after this glyph
    return bytes(out)


def unpack16(g):
    """Reference decoder (mirrors the 6280 code) -> 12x12 bool array."""
    a = np.zeros((12, 12), bool)
    for r in range(11):
        for c in range(8):
            a[r, c] = g[r] >> (7 - c) & 1
    for r in range(10):
        v = g[11 + r // 2] >> 5 if r % 2 == 0 else g[11 + r // 2] >> 2
        for c in range(3):
            a[r, 8 + c] = v >> (2 - c) & 1
    for c in range(3):
        a[10, 8 + c] = g[11 + c] >> 1 & 1
    return a


def plan_module(onebyte, fixed, modglobal, scene_sets, gcap, prefer=()):
    """Slot plan for one module.
    onebyte: 61-char string (slots 0..60); fixed: chars placed next, in this order (identical in every
    module that uses the same list); modglobal: chars that must be renderable in every scene of the
    module; scene_sets: {scene_key: set(chars)}; prefer: scene keys whose local store is small — their
    chars are preferred for the global slots.
    Returns (global_slots, g2, local): global_slots: list (index = slot < LBASE); g2: list of modglobal
    chars that did not fit (slots LBASE.. in every scene); local: {scene_key: list} (slots after g2)."""
    slots = [c if is_hangul(c) else None for c in onebyte]
    slots += [None] * (61 - len(slots))
    have = {c for c in slots if c}
    slots += [c for c in fixed if c not in have]
    have |= set(fixed)
    if len(slots) > gcap:
        raise ValueError(f'fixed glyphs {len(slots)} > {gcap}')
    count = {}
    for k, s in scene_sets.items():
        for c in s:
            count[c] = count.get(c, 0) + 1
    pref = set().union(*(scene_sets.get(k, set()) for k in prefer)) if prefer else set()
    # global slot priority: chars of the small-store scenes, then module-global chars (they would cost
    # space in every scene otherwise), then by number of scenes using them
    allc = set(modglobal).union(*scene_sets.values()) if scene_sets else set(modglobal)
    cand = sorted(allc - have, key=lambda c: (c not in pref, c not in modglobal, -count.get(c, 0), c))
    room = gcap - len(slots)
    slots += cand[:room]
    have |= set(cand[:room])
    g2 = sorted(set(modglobal) - have)
    have |= set(g2)
    local = {k: sorted(s - have) for k, s in scene_sets.items()}
    return slots, g2, local


def codes_for(slots, local_list):
    codes = {c: i for i, c in enumerate(slots) if c}
    codes.update({c: LBASE + j for j, c in enumerate(local_list)})
    return codes


def pack_glyphs(chars):
    return b''.join(glyph16(c) if c else bytes(GSIZE) for c in chars)


if __name__ == '__main__':
    f = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    for cp in range(0xAC00, 0xD7A4):
        assert (unpack16(glyph16(chr(cp))) == bdf.cell(f[cp])).all(), chr(cp)
    print('glyph16 roundtrip ok (all 11172)')
