"""8px menu labels (STATUS, HIT POINT, MAGIC POWER, ...; English in the original too) → Korean.

The labels are ASCII strings printed by the menu 8px printer (tools/menufont.py). Syllables that are not
one-byte codes or party-name syllables get glyph tiles of their own:
- first the letter tiles of the menu tile set (A–Z except H, P which "HP" still uses): the string uses the
  letter's code and the tile is redrawn — the menu tile set has a single copy on the disc and no tile map
  points at its letter tiles directly;
- then free tiles of tiny's kana pool, reached by extra 1-byte codes ($10–) added to the lookup table.
The "Use" picture of the TREASURE header (tiles $0D1–$0D5) is redrawn as 사용 on its 24 px bottom row.
Strings are rewritten in place (same byte length, zero filled); `pad` keeps the column width of a label
because the numbers are drawn at fixed columns afterwards.
"""
import json
import os

import numpy as np

import bdf
import menufont
import tiny
from encode import is_hangul

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
MODSEC = {'B': 34, 'A': 58}
MENU_TILES = 168 * SEC + 0x600          # menu tile set, tile $000
LETTER0 = 0xB7                          # tile of 'A'
KEEP_LETTERS = 'HP'
# "Use" in the TREASURE header is a picture right after 'Z': tiles D1 D2 over D3 D4 D5 (BAT set by code)
USE_TILES = ((0xD1, 0, 0), (0xD2, 0, 8), (0xD3, 8, 0), (0xD4, 8, 8), (0xD5, 8, 16))
USE_KO = '사용'
EXTRA_CODE = 0x10                       # $6FC3 only treats 00, 0D and 24 specially


def _items():
    return json.load(open(os.path.join(ROOT, 'trans/str/ko/menulabels.json'), encoding='utf-8'))['items']


def plan(orig, onebyte, names):
    """-> ({char: (code byte, menu tile)}, [(code, tile)] extra lookup entries)."""
    have = set(onebyte) | {ch for n in names for ch in n}
    need = sorted({ch for it in _items() for _, ko in it['pairs'] for ch in ko if is_hangul(ch)} - have)
    letters = [c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' if c not in KEEP_LETTERS]
    cmap, pool, _ = tiny.layout(orig, onebyte, names)
    free = [t for t in pool if t not in cmap.values()]
    out, extra = {}, []
    for k, ch in enumerate(need):
        if k < len(letters):
            c = letters[k]
            out[ch] = (ord(c), LETTER0 + ord(c) - ord('A'))
        else:
            j = k - len(letters)
            assert j < len(free), ('menu labels: not enough glyph tiles', len(need))
            out[ch] = (EXTRA_CODE + j, menufont.MENU_OFS + free[j])
            extra.append(out[ch])
    return out, extra


def _encode(s, own, enc):
    out = bytearray()
    for ch in s:
        if ch in own:
            out.append(own[ch][0])
        elif is_hangul(ch):
            out += enc.char(ch)
        else:
            assert ch == ' ' or ch.isascii(), ch
            out += ch.encode('ascii')
    return bytes(out)


def _draw_use(t2, orig, font):
    o = MENU_TILES + 0xD1 * 32
    assert t2[o:o + 5 * 32] == orig[o:o + 5 * 32], 'Use tiles changed before menulabel'
    canvas = np.full((16, 24), tiny.BG, np.uint8)
    x = 0
    for ch in USE_KO:
        bm = tiny._glyph(font, ch)
        h, w = bm.shape
        canvas[15 - h:15, 4 + x:4 + x + w][bm] = tiny.FG
        x += w + 1
    assert 4 + x - 1 <= 24, 'Use: 사용 too wide'
    for tile, y, xo in USE_TILES:
        t2[MENU_TILES + tile * 32:MENU_TILES + tile * 32 + 32] = tiny._pack(canvas[y:y + 8, xo:xo + 8])


def build(t2, orig, onebyte, names, encs):
    own, _ = plan(orig, onebyte, names)
    font = bdf.load(os.path.join(ROOT, 'font/Galmuri7.bdf'))
    # the menu tile set must be the original one ('A' tile) before we redraw letters
    a = MENU_TILES + LETTER0 * 32
    assert t2[a:a + 32] == orig[a:a + 32], 'menu tile set changed before menulabel'
    for ch, (_, tile) in own.items():
        o = MENU_TILES + tile * 32
        t2[o:o + 32] = tiny._tile(tiny._glyph(font, ch))
    _draw_use(t2, orig, font)
    n = 0
    for it in _items():
        if 'sec' in it:
            o = it['sec'] * SEC + int(it['off'], 16)
        else:
            o = MODSEC[it['mod']] * SEC + int(it['at'], 16) - 0x6000
        old = bytes(orig[o:o + it['len'] + 1])
        assert old[-1] == 0, (it, old)
        src = old[:-1]
        spans = []
        for ja, ko in it['pairs']:
            jb = ja.encode('ascii')
            assert src.count(jb) == 1, (it, ja)
            if it.get('pad'):
                assert len(ko) <= len(ja), (it, ko)
                ko = ko + ' ' * (len(ja) - len(ko))
            p = src.index(jb)
            spans.append((p, p + len(jb), _encode(ko, own, encs[it['mod']])))
        new, q = b'', 0
        for p, e, data in sorted(spans):
            assert p >= q, (it, 'overlapping labels')
            new += src[q:p] + data
            q = e
        new += src[q:]
        assert len(new) <= it['len'], (it, len(new), it['len'])
        t2[o:o + it['len'] + 1] = new + bytes(it['len'] + 1 - len(new))
        n += 1
    nl = sum(1 for c, _ in own.values() if c >= 0x41)
    return f'menu labels: {n} strings, {len(own)} glyphs ({nl} letter tiles, {len(own) - nl} pool tiles)'
