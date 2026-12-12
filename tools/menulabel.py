"""8px menu labels (STATUS, HIT POINT, MAGIC POWER, ...; English in the original too) → Korean.

The labels are ASCII strings printed by the menu 8px printer (tools/menufont.py). Syllables that the
name font (tools/tiny.py: one-byte name syllables, extra name syllables as base + DE/DF, party-name
syllables) does not have get glyph tiles of their own, reached by direct codes $80– (menufont maps code c
to word c-$80 of a small list): blank menu tiles $155–$18F (zero on the disc, loaded with the menu tile
set, not shown on the 9 menu screens checked; shop etc. unchecked).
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
import namegrid
import tiny
from encode import is_hangul

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
MODSEC = {'B': 34, 'A': 58}
MENU_TILES = 168 * SEC + 0x600          # menu tile set, tile $000
# blank tiles of the menu tile set (loaded $090-$19F) that no menu screen shows (BAT scan of 9 screens)
SPARE_TILES = list(range(0x155, 0x170)) + list(range(0x176, 0x180)) + list(range(0x181, 0x190))
# "Use" in the TREASURE header is a picture right after 'Z': tiles D1 D2 over D3 D4 D5 (BAT set by code)
USE_TILES = ((0xD1, 0, 0), (0xD2, 0, 8), (0xD3, 8, 0), (0xD4, 8, 8), (0xD5, 8, 16))
USE_KO = '사용'



def _items():
    return json.load(open(os.path.join(ROOT, 'trans/str/ko/menulabels.json'), encoding='utf-8'))['items']


def plan(orig, onebyte, names):
    """-> ({char: (code byte, menu tile)}, [menu tile of code $80, $81, ...])."""
    cmap, pool, _, name1, _ = tiny.layout(orig, onebyte, names)
    # reachable through the name font: one-byte name syllables, extra name syllables (base + DE/DF pair,
    # 2 bytes; a label that then no longer fits its string gets direct codes for them instead) and the
    # party names' 2-byte codes
    ext = {c for c, b in namegrid.plan(onebyte)[0].items() if len(b) == 2}
    party = {ch for n in names for ch in n}
    chars = {ch for it in _items() for _, ko in it['pairs'] for ch in ko if is_hangul(ch)}
    forced = set()
    while True:
        have = set(onebyte[:name1]) | (ext - forced) | party
        need = sorted(chars - have)
        over = [it for it in _items() if _length(orig, it, set(need), ext - forced, onebyte) > it['len']]
        if not over:
            break
        more = {ch for it in over for _, ko in it['pairs'] for ch in ko if ch in ext} - forced
        assert more, ('menu label too long', over[0])
        forced |= more
    tiles = SPARE_TILES
    assert len(need) <= len(tiles), ('menu labels: not enough glyph tiles', len(need), len(tiles))
    out, direct = {}, []
    for ch, tile in zip(need, tiles):
        out[ch] = (menufont.DIRECT0 + len(direct), tile)
        direct.append(tile)
    return out, direct


def _src(orig, it):
    if 'sec' in it:
        o = it['sec'] * SEC + int(it['off'], 16)
    else:
        o = MODSEC[it['mod']] * SEC + int(it['at'], 16) - 0x6000
    return o, bytes(orig[o:o + it['len'] + 1])


def _length(orig, it, direct, ext, onebyte):
    """Encoded byte length of item `it` (same rules as _encode)."""
    n = len(_src(orig, it)[1]) - 1
    for ja, ko in it['pairs']:
        if it.get('pad'):
            ko = ko + ' ' * (len(ja) - len(ko))
        n += sum(1 if ch in direct or not is_hangul(ch) or (ch in onebyte and ch not in ext) else 2
                 for ch in ko) - len(ja)
    return n


def _encode(s, own, enc, ext):
    out = bytearray()
    for ch in s:
        if ch in own:
            out.append(own[ch][0])
        elif ch in ext:
            out += ext[ch]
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
    codes = namegrid.plan(onebyte)[0]
    ext = {c: b for c, b in codes.items() if len(b) == 2}   # extra name syllables: base + DE/DF
    assert all(enc.char(ch) == bytes([0xA1 + onebyte.index(ch)]) for enc in encs.values()
               for ch in onebyte if is_hangul(ch)), 'one-byte syllable codes'   # as _length assumes
    font = bdf.load(os.path.join(ROOT, 'font/Galmuri7.bdf'))
    for ch, (_, tile) in own.items():
        o = MENU_TILES + tile * 32
        assert t2[o:o + 32] == orig[o:o + 32] == bytes(32), ('menu tile not blank', hex(tile))
        t2[o:o + 32] = tiny._tile(tiny._glyph(font, ch))
    _draw_use(t2, orig, font)
    n = 0
    for it in _items():
        o, old = _src(orig, it)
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
            spans.append((p, p + len(jb), _encode(ko, own, encs[it['mod']], ext)))
        new, q = b'', 0
        for p, e, data in sorted(spans):
            assert p >= q, (it, 'overlapping labels')
            new += src[q:p] + data
            q = e
        new += src[q:]
        assert len(new) <= it['len'], (it, len(new), it['len'])
        t2[o:o + it['len'] + 1] = new + bytes(it['len'] + 1 - len(new))
        n += 1
    return f'menu labels: {n} strings, {len(own)} glyphs (blank menu tiles {len(own)}/{len(SPARE_TILES)})'
