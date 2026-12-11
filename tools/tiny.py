"""Battle status 8px font (party names above HP): module 139 lookup $B530 (code → tile $01xx).

The original lookup searches a 1-byte code table ($B56D) → tile table ($B5FC), with kana+dakuten pairs,
and never advances on an unknown code. It is replaced (same block $B530–$B689) by a lookup that also
knows 2-byte Hangul slot codes and skips unknown codes as a space. The kana tiles ($125–$175) are
redrawn with Galmuri7 Hangul in every copy of the battle tile set on the disc.
"""
import os
import re

import numpy as np

import bdf
from encode import is_hangul
from hasm import asm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
MOD = 139
BLOCK = (0xB530, 0xB68A)
CODES, TILES, N = 0xB56D, 0xB5FC, 142
TILE_A = 0x26                      # ア, used to find the tile set copies
SPACE_TILE = 0x8A
FG, BG = 0xF, 0x2

LOOKUP = r'''
lookup: lda ($60)
        cmp #$e0
        bcc one
        cmp #$e4
        bcs one
        clx
l2:     lda tab2,x
        beq miss2
        cmp ($60)
        bne n2
        ldy #1
        lda tab2+1,x
        cmp ($60),y
        beq f2
n2:     inx
        inx
        inx
        bra l2
f2:     lda tab2+2,x
        bra adv2
miss2:  lda #SPACE
adv2:   sta $20
        inc $60
        bne a2
        inc $61
a2:     bra adv1
one:    clx
l1:     lda tab1,x
        beq miss1
        cmp ($60)
        beq f1
        inx
        bra l1
f1:     lda tiles1,x
        bra st1
miss1:  lda #SPACE
st1:    sta $20
adv1:   inc $60
        bne d1
        inc $61
d1:     lda #1
        sta $21
        rts
'''


def _tile(bm):
    a = np.full((8, 8), BG, np.uint8)
    h, w = bm.shape
    y0 = 8 - h
    a[y0:y0 + h, 0:w][bm] = FG
    return _pack(a)


def _pack(a):
    """8x8 colour indices -> 32-byte PCE tile."""
    out = bytearray(32)
    for r in range(8):
        for c in range(8):
            v = int(a[r, c]); b = 7 - c
            out[2 * r] |= (v & 1) << b
            out[2 * r + 1] |= (v >> 1 & 1) << b
            out[16 + 2 * r] |= (v >> 2 & 1) << b
            out[17 + 2 * r] |= (v >> 3 & 1) << b
    return bytes(out)


def _glyph(font, ch):
    g = font[ord(ch)]
    bw, bh, bx, by = g['bbx']
    return bdf.cell(g, w=bx + bw, h=7, baseline=7)


def layout(t2, onebyte, names):
    """Glyph tiles of the Korean 8px font: ({char: tile low byte}, kana pool, kept (code, tile) pairs).

    One-byte syllables first, then the other syllables of the party names (sorted). The same tile set
    copies are used by the field menus (tools/menufont.py), so the order is shared from here.
    t2 must still hold the original module 139 lookup tables."""
    m = bytes(t2[MOD * SEC:MOD * SEC + 0xC000])
    codes = m[CODES - 0x6000:CODES - 0x6000 + N]
    tiles = m[TILES - 0x6000:TILES - 0x6000 + N]
    kana = [i for i in range(N) if 0xA1 <= codes[i] <= 0xDF or codes[i] == 0xB0]
    pool = sorted({tiles[i] for i in kana} - {0x8F})   # $18F differs between the tile set copies
    keep = [(codes[i], tiles[i]) for i in range(N) if i not in kana]
    one = [c for c in onebyte if is_hangul(c)]
    two = sorted({ch for s in names for ch in s if is_hangul(ch) and ch not in onebyte})
    assert len(one) + len(two) <= len(pool), (len(one), len(two), len(pool))
    return {ch: pool[k] for k, ch in enumerate(one + two)}, pool, keep


def build(t2, onebyte, enc, names):
    """names: Korean party names (shown in the status box). enc: battle module encoder."""
    font = bdf.load(os.path.join(ROOT, 'font/Galmuri7.bdf'))
    base = MOD * SEC
    cmap, pool, keep = layout(t2, onebyte, names)
    draw = {t: ch for ch, t in cmap.items()}
    t1 = list(keep) + [(0xA1 + i, cmap[c]) for i, c in enumerate(onebyte) if is_hangul(c)]
    t2b = [(*enc.char(ch), t) for ch, t in cmap.items() if ch not in onebyte]
    one, two = t1[len(keep):], t2b
    src = (f'SPACE = ${SPACE_TILE:02x}\n' + LOOKUP + 'tab1:\n'
           + ''.join(f'        .db ${c:02x}\n' for c, _ in t1) + '        .db 0\ntiles1:\n'
           + ''.join(f'        .db ${t:02x}\n' for _, t in t1)
           + 'tab2:\n' + ''.join(f'        .db ${a:02x}, ${b:02x}, ${t:02x}\n' for a, b, t in t2b) + '        .db 0\n')
    code, _ = asm(src, BLOCK[0])
    assert len(code) <= BLOCK[1] - BLOCK[0], len(code)
    t2[base + BLOCK[0] - 0x6000:base + BLOCK[1] - 0x6000] = code + bytes(BLOCK[1] - BLOCK[0] - len(code))
    # tile set copies: tile $100 at the copy base
    key = bytes(t2[172 * SEC + 448:172 * SEC + 448 + 32])
    ref = None
    ncopy = 0
    for mm in re.finditer(re.escape(key), bytes(t2)):
        cb = mm.start() - TILE_A * 32
        blk = b''.join(bytes(t2[cb + t * 32:cb + t * 32 + 32]) for t in pool)
        if ref is None:
            ref = blk
        assert blk == ref, hex(cb)
        for t, ch in draw.items():
            t2[cb + t * 32:cb + t * 32 + 32] = _tile(_glyph(font, ch))
        for t in pool:
            if t not in draw:
                t2[cb + t * 32:cb + t * 32 + 32] = _tile(np.zeros((7, 1), bool))
        ncopy += 1
    return f'battle tiny font: {len(one)} + {len(two)} glyphs, {len(code)} bytes, {ncopy} tile set copies'
