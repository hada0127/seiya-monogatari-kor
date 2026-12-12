"""Battle status 8px font (party names above HP): module 139 lookup $B530 (code → tile $01xx).

The original lookup searches a 1-byte code table ($B56D) → tile table ($B5FC), with kana+dakuten pairs,
and never advances on an unknown code. It is replaced (same block $B530–$B689) by a lookup for name
text: one-byte name syllables, extra name syllables (one-byte code + DE/DF, tools/namegrid.py), party-name
2-byte codes, digits/letters; unknown codes advance as a space. The 81 kana tiles ($125–$175) are
redrawn with Galmuri7 Hangul (exactly the name syllables) in every copy of the battle tile set on the disc.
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

# Name font tile k (pool tile POOL0 + k): k = i for the one-byte name syllables (one-byte codes $A1+i,
# i < NAME1: trans/onebyte.txt lists them first), k = NAME1 + r for the extra syllable of rank r
# (code $A1+i followed by DE/DF, r = 2i + (byte - DE); tools/namegrid.py), then the party-name syllables
# that are neither (2-byte codes, tab2). Other codes: digits/letters by formula, the rest by tab1.
LOOKUP = r'''
lookup: lda ($60)
        cmp #$e0
        bcc one
        cmp #$e4
        bcc two
        jmp miss1
two:    clx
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
adv2:   inc $60
        bne st1
        inc $61
st1:    sta $20
        inc $60
        bne d1
        inc $61
d1:     lda #1
        sta $21
        rts
one:    cmp #$a1
        bcc ascii
        cmp #$a1+NONE
        bcs miss1
        sbc #$a0
        tax
        ldy #1
        lda ($60),y
        sec
        sbc #$de
        cmp #2
        bcs plain
        sta $20
        txa
        asl a
        ora $20
        cmp #NRANK
        bcs miss2
        adc #POOL0+NAME1
        bra adv2
plain:  txa
        cmp #NAME1
        bcs miss1
        adc #POOL0
        bra st1
ascii:  cmp #$30
        bcc srch
        cmp #$3a
        bcs a1x
        sbc #$30-DIG0-1
        bra st1
a1x:    cmp #$41
        bcc srch
        cmp #$5b
        bcs srch
        sbc #$41-LET0-1
        bra st1
srch:   clx
l1:     lda tab1,x
        beq miss1
        cmp ($60)
        beq f1
        inx
        bra l1
f1:     lda tiles1,x
        bra st1
miss1:  lda #SPACE
        bra st1
'''


def name_order(onebyte, names):
    '''-> (NAME1, [char of tile k]): the 8px name font (battle status box, field menus).'''
    import namegrid
    from encode import is_hangul as ish
    want = set(namegrid.GRID) | {ch for n in names for ch in n if ish(ch)}
    name1 = 0
    while name1 < len(onebyte) and onebyte[name1] in want:
        name1 += 1
    assert not want & set(onebyte[name1:]), 'trans/onebyte.txt: name syllables must come first'
    n, pairs = namegrid._ranks(onebyte)
    _, ext = namegrid.plan(onebyte)
    by = {(i, v): c for i, v, c in ext}
    rest = sorted(want - set(onebyte) - set(by.values()))
    order = list(onebyte[:name1])
    for p in pairs:
        order.append(by[p] if p in by else (rest.pop(0) if rest else None))
    order += rest
    return name1, len(pairs), order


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
    """Glyph tiles of the Korean 8px name font: ({char: tile low byte}, kana pool, kept (code, tile) pairs,
    NAME1, NRANK). See LOOKUP for the tile order. The same tile set copies are used by the field menus
    (tools/menufont.py). t2 must still hold the original module 139 lookup tables."""
    m = bytes(t2[MOD * SEC:MOD * SEC + 0xC000])
    codes = m[CODES - 0x6000:CODES - 0x6000 + N]
    tiles = m[TILES - 0x6000:TILES - 0x6000 + N]
    kana = [i for i in range(N) if 0xA1 <= codes[i] <= 0xDF or codes[i] == 0xB0]
    pool = sorted({tiles[i] for i in kana} - {0x8F})   # $18F differs between the tile set copies
    assert pool == list(range(pool[0], pool[0] + len(pool)))
    keep = [(codes[i], tiles[i]) for i in range(N) if i not in kana]
    name1, nrank, order = name_order(onebyte, names)
    assert len(order) <= len(pool), (len(order), len(pool))
    return {ch: pool[k] for k, ch in enumerate(order) if ch}, pool, keep, name1, nrank


def lookup_src(keep, pool, name1, nrank, tab2, onebyte):
    """keep: (code, tile) kept from the original table; tab2: [(lead, trail, tile)]."""
    dig = {c: t for c, t in keep if 0x30 <= c <= 0x39}
    let = {c: t for c, t in keep if 0x41 <= c <= 0x5A}
    assert all(dig[c] == dig[0x30] + c - 0x30 for c in range(0x30, 0x3A))
    assert all(let[c] == let[0x41] + c - 0x41 for c in range(0x41, 0x5B))
    t1 = [(c, t) for c, t in keep if not (0x30 <= c <= 0x39 or 0x41 <= c <= 0x5A)]
    hn = len([c for c in onebyte if is_hangul(c)])
    return (f'SPACE = ${SPACE_TILE:02x}\nNONE = {hn}\nNAME1 = {name1}\nNRANK = {nrank}\nPOOL0 = ${pool[0]:02x}\n'
            f'DIG0 = ${dig[0x30]:02x}\nLET0 = ${let[0x41]:02x}\n' + LOOKUP + 'tab1:\n'
            + ''.join(f'        .db ${c:02x}\n' for c, _ in t1) + '        .db 0\ntiles1:\n'
            + ''.join(f'        .db ${t:02x}\n' for _, t in t1)
            + 'tab2:\n' + ''.join(f'        .db ${a:02x}, ${b:02x}, ${t:02x}\n' for a, b, t in tab2) + '        .db 0\n')


def build(t2, onebyte, enc, names):
    """names: Korean party names (shown in the status box). enc: battle module encoder."""
    font = bdf.load(os.path.join(ROOT, 'font/Galmuri7.bdf'))
    base = MOD * SEC
    cmap, pool, keep, name1, nrank = layout(t2, onebyte, names)
    draw = {t: ch for ch, t in cmap.items()}
    two = sorted({ch for n in names for ch in n if is_hangul(ch) and ch not in onebyte})
    tab2 = [(*enc.char(ch), cmap[ch]) for ch in two]
    code, _ = asm(lookup_src(keep, pool, name1, nrank, tab2, onebyte), BLOCK[0])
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
    return f'battle tiny font: {len(cmap)} name glyphs, {len(code)} bytes, {ncopy} tile set copies'
