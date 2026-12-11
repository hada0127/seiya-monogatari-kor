"""8px menu labels (STATUS, HIT POINT, MAGIC POWER, ...; English in the original too) → Korean.

The labels are ASCII strings printed by the menu 8px printer (tools/menufont.py). Syllables that are not
one-byte codes or party-name syllables get glyph tiles of their own, reached by direct codes $01– (the
printer only treats 00, 0D and 24 specially; menufont maps code c to word c-1 of a small list):
- free tiles of tiny's kana pool (the menu tile set has a single copy on the disc),
- then menu tiles $130–$13F not shown on the 9 menu screens checked ($12F/$139 are used; shop etc. unchecked).
The letter tiles A–Z stay: the hero name may contain letters (name entry grid) and is drawn by the same printer.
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
SPARE_TILES = [t for t in range(0x130, 0x140) if t != 0x139]
# "Use" in the TREASURE header is a picture right after 'Z': tiles D1 D2 over D3 D4 D5 (BAT set by code)
USE_TILES = ((0xD1, 0, 0), (0xD2, 0, 8), (0xD3, 8, 0), (0xD4, 8, 8), (0xD5, 8, 16))
USE_KO = '사용'
NEWLINE = 0x0D                          # $6FC3 treats 00, 0D and 24 specially


def _items():
    return json.load(open(os.path.join(ROOT, 'trans/str/ko/menulabels.json'), encoding='utf-8'))['items']


def plan(orig, onebyte, names):
    """-> ({char: (code byte, menu tile)}, [menu tile of code $01, $02, ...])."""
    have = set(onebyte) | {ch for n in names for ch in n}
    need = sorted({ch for it in _items() for _, ko in it['pairs'] for ch in ko if is_hangul(ch)} - have)
    cmap, pool, _ = tiny.layout(orig, onebyte, names)
    tiles = [menufont.MENU_OFS + t for t in pool if t not in cmap.values()] + SPARE_TILES
    assert len(need) <= len(tiles), ('menu labels: not enough glyph tiles', len(need), len(tiles))
    out, direct = {}, []
    for ch, tile in zip(need, tiles):
        if len(direct) + 1 == NEWLINE:
            direct.append(0)                    # code $0D is a newline, never looked up
        direct.append(tile)
        out[ch] = (len(direct), tile)
    return out, direct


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
    for ch, (_, tile) in own.items():
        o = MENU_TILES + tile * 32
        if tile >= SPARE_TILES[0]:
            assert t2[o:o + 32] == orig[o:o + 32], ('menu tile changed before menulabel', hex(tile))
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
    ns = sum(1 for _, t in own.values() if t >= SPARE_TILES[0])
    return f'menu labels: {n} strings, {len(own)} glyphs ({len(own) - ns} pool tiles, {ns} spare menu tiles)'
