"""Name-entry screen (title → START): kana grid → the 78 Korean name syllables of tools/namegrid.py.

- Grid input table: module A $BD2B, 13 entries per row (cols 1–5, 7–11 are cells), rows 0–5 kana.
  Picked byte is stored into the hero name ($2DEF) and drawn by module A's text renderer,
  which already shows one-byte codes A1–DD as Hangul. No DE/DF (dakuten) cell remains.
- Background: BAT of the right half (name screen) is raw in module A (sector 70 + $7CA, 28 rows × 32
  words); its tiles 0x4A0–0x69F are raw at sectors 300–307. The logo behind the grid is restored
  from the title half (left), whose tiles/BAT are LZSS streams (sectors 180/191/194).
"""
import os
import struct

import numpy as np

import bdf
from lzss import decompress

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
A_SEC = 58
GRID = 0xBD2B
BAT = 70 * SEC + 0x7CA
ROWS = 28
TSEC, TBASE, TCOUNT = 300, 0x4A0, 0x200
L_TILES = ((180 * SEC + 0xAC, 0x80), (191 * SEC + 0x459, 0x1A0))
L_BAT = 194 * SEC + 0x3E1
FILL, SHADOW = 15, 1
SPACE = 5
TITLE = '당신의 이름은?'
LABELS = (('뒤로', 92), ('결정', 138))   # x of the original 戻る / 決定
LOGO_Y = (64, 160)                        # grid rows: restore the (dimmed) logo from the title half


def _stream(t2, p):
    cs, ds = struct.unpack_from('<II', t2, p)
    return decompress(t2, p + 8, ds)[0]


def _tile(vr, t):
    o = t * 32
    a = np.zeros((8, 8), np.uint8)
    for r in range(8):
        p0, p1, p2, p3 = vr[o + 2 * r], vr[o + 2 * r + 1], vr[o + 16 + 2 * r], vr[o + 17 + 2 * r]
        for c in range(8):
            b = 7 - c
            a[r, c] = (p0 >> b & 1) | (p1 >> b & 1) << 1 | (p2 >> b & 1) << 2 | (p3 >> b & 1) << 3
    return a


def _untile(a):
    out = bytearray(32)
    for r in range(8):
        for c in range(8):
            v = int(a[r, c]); b = 7 - c
            out[2 * r] |= (v & 1) << b
            out[2 * r + 1] |= (v >> 1 & 1) << b
            out[16 + 2 * r] |= (v >> 2 & 1) << b
            out[17 + 2 * r] |= (v >> 3 & 1) << b
    return bytes(out)


def _render(vr, words):
    img = np.zeros((ROWS * 8, 256), np.uint8)
    for r in range(ROWS):
        for c in range(32):
            img[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = _tile(vr, words[r][c] & 0x7FF)
    return img


def _glyph(font, ch):
    g = font[ord(ch)]
    bw, bh, bx, by = g['bbx']
    return bdf.cell(g, w=bx + bw, h=bh, baseline=bh + by)


def _draw(img, x, y, bm):
    h, w = bm.shape
    sh = img[y + 1:y + 1 + h, x + 1:x + 1 + w]
    sh[bm] = SHADOW
    img[y:y + h, x:x + w][bm] = FILL


def _text(img, font, s, x, y, gap=1):
    for ch in s:
        if ch == ' ':
            x += SPACE
            continue
        bm = _glyph(font, ch)
        _draw(img, x, y, bm)
        x += bm.shape[1] + gap
    return x


def _width(font, s, gap=1):
    return sum(SPACE if ch == ' ' else _glyph(font, ch).shape[1] + gap for ch in s) - gap


EXT_CELL = 0x60        # grid value $60 + r = extra syllable of rank r (tools/namegrid.py), stored as 2 bytes
ENTRY = 0xBC79         # lda $bd2b,x of the grid-press handler -> jsr ext_entry
EXT_CODE = (0x85, 0xCF20, 0xA0)   # (bank, addr, bytes): taken from the start of module A's R0 glyph region


def grid_cells(onebyte):
    """[(syllable, grid value)] of the 78 grid syllables in display order."""
    import namegrid
    codes, ext = namegrid.plan(onebyte)
    rank = {c: 2 * i + v - 1 for i, v, c in ext}
    return [(c, codes[c][0] if len(codes[c]) == 1 else EXT_CELL + rank[c]) for c in namegrid.GRID]


def cells():
    """(table index, x, y) of the 78 syllable cells (rows 0-5, all 13 columns) in reading order."""
    return [(r * 13 + col, 24 + 16 * col, 64 + 16 * r) for r in range(6) for col in range(13)]


# Grid press on an extra-syllable cell: draw base+DE/DF like a dakuten kana, store both bytes, advance
# one cell (the original handler stores one byte; its backspace already removes a trailing DE/DF pair).
EXT_ENTRY = r'''
ext_entry:
        lda $bd2b,x
        cmp #EXT_CELL
        bcc ee_r
        cmp #$a1
        bcc ee_x
ee_r:   rts
ee_x:   sbc #EXT_CELL-1
        tay
        pla
        pla
        lda $c064
        cmp #8
        bne ee1
ee_err: jmp $bd23
ee1:    tya
        lsr a
        clc
        adc #$a1
        sta $10
        sta $12
        tya
        and #1
        clc
        adc #$de
        sta $11
        lda #$0f
        sta $66
        lda #$10
        sta $40
        lda #$20
        sta $41
        lda #1
        sta $42
        jsr $c1c6
        bcs ee_err
        lda #0
        jsr $4006
        inc $c064
        lda $c064
        cmp #8
        beq ee3
        clc
        lda $c079
        adc #$10
        sta $c079
        cla
        adc $c07a
        sta $c07a
ee3:    ldx $c063
        lda $12
        sta $2def,x
        lda $11
        sta $2df0,x
        inx
        inx
        stx $c063
        jmp $b93a
'''


def patch_entry(t2, orig):
    from hasm import asm
    bank, addr, room = EXT_CODE
    at = A_SEC * SEC + (bank - 0x82) * 0x2000 + addr - 0xC000
    assert not any(t2[at:at + room])
    code, _ = asm(f'EXT_CELL = ${EXT_CELL:02x}\n' + EXT_ENTRY, addr)
    assert len(code) <= room, len(code)
    t2[at:at + len(code)] = code
    e = A_SEC * SEC + ENTRY - 0x6000
    assert t2[e:e + 3] == orig[e:e + 3] == bytes([0xBD, GRID & 0xFF, GRID >> 8])
    t2[e:e + 3] = bytes([0x20, addr & 0xFF, addr >> 8])
    # cursor: the kana rows skipped columns 0/6/12 (blank there) -> move like the letter rows
    for at, old, new in CURSOR_PATCHES:
        o = A_SEC * SEC + at - 0x6000
        assert t2[o:o + 3] == orig[o:o + 3] == old, hex(at)
        t2[o:o + 3] = new
    return len(code)


CURSOR_PATCHES = [
    (0xBEE6, bytes.fromhex('ad61c0'), bytes.fromhex('4c31bf')),   # left in a kana row: letter-row logic
    (0xBF87, bytes.fromhex('ad61c0'), bytes.fromhex('4ccfbf')),   # right in a kana row: letter-row logic
    (0xBE0F, bytes.fromhex('ad61c0'), bytes.fromhex('4cd5bd')),   # up from letter row 6, col 0/6/12: to row 5
    (0xBEB1, bytes.fromhex('a9068d'), bytes.fromhex('4c83be')),   # down from row 7, col 0/6/12: wrap to row 0
]


def build(t2, onebyte, orig):
    f11 = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    f14 = bdf.load(os.path.join(ROOT, 'font/Galmuri14.bdf'))
    hs = grid_cells(onebyte)
    cs = cells()
    assert len(hs) == len(cs)
    # input table (must still be the original bytes: module A packing must not have moved it)
    g0 = A_SEC * SEC + GRID - 0x6000
    assert t2[g0:g0 + 78] == orig[g0:g0 + 78]
    for i, (idx, _, _) in enumerate(cs):
        t2[g0 + idx] = hs[i][1]
    ncode = patch_entry(t2, orig)

    assert t2[BAT:BAT + ROWS * 64] == orig[BAT:BAT + ROWS * 64]
    assert t2[TSEC * SEC:(TSEC + 8) * SEC] == orig[TSEC * SEC:(TSEC + 8) * SEC]
    words = [[orig[BAT + r * 64 + 2 * c] | orig[BAT + r * 64 + 2 * c + 1] << 8 for c in range(32)]
             for r in range(ROWS)]
    vr = bytearray(0x10000)
    vr[TBASE * 32:(TBASE + TCOUNT) * 32] = orig[TSEC * SEC:TSEC * SEC + TCOUNT * 32]
    lvr = bytearray(0x10000)
    for p, base in L_TILES:
        d = _stream(orig, p)
        lvr[base * 32:base * 32 + len(d)] = d
    lb = _stream(orig, L_BAT)
    lwords = [[lb[2 * (r * 64 + c)] | lb[2 * (r * 64 + c) + 1] << 8 for c in range(32)] for r in range(ROWS)]
    old = _render(vr, words)
    logo = _render(lvr, lwords)
    img = old.copy()

    def clear(x0, y0, x1, y1):
        for y in range(y0, y1):
            img[y, x0:x1] = logo[y, x0:x1] if LOGO_Y[0] <= y < LOGO_Y[1] else 0

    clear(56, 16, 200, 32)                       # あなたの名前は？
    for _, x, y in cs:                           # kana cells (16×16 each)
        clear(x, y, x + 16, y + 16)
    clear(88, 208, 120, 224)                     # 戻る
    clear(136, 208, 168, 224)                    # 決定

    w = _width(f14, TITLE)
    _text(img, f14, TITLE, 128 - w // 2, 16)
    for i, (_, x, y) in enumerate(cs[:len(hs)]):
        bm = _glyph(f11, hs[i][0])
        _draw(img, x + (15 - bm.shape[1]) // 2, y + 2, bm)
    for s, x in LABELS:
        _text(img, f11, s, x, 210)

    # re-tile: unique tiles are rewritten in place, shared ones get a free tile + BAT edit
    from collections import Counter
    use = Counter(wd & 0x7FF for row in words for wd in row)
    free = [t for t in range(TBASE, TBASE + TCOUNT) if use[t] == 0 and vr[t * 32:t * 32 + 32] == bytes(32)]
    nt = nb = 0
    for r in range(ROWS):
        for c in range(32):
            a = img[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
            if np.array_equal(a, old[r * 8:r * 8 + 8, c * 8:c * 8 + 8]):
                continue
            t = words[r][c] & 0x7FF
            assert TBASE <= t < TBASE + TCOUNT, (r, c, hex(t))
            if use[t] > 1:
                t = free.pop(0)
                words[r][c] = words[r][c] & 0xF800 | t
                struct.pack_into('<H', t2, BAT + r * 64 + 2 * c, words[r][c])
                nb += 1
            t2[TSEC * SEC + (t - TBASE) * 32:TSEC * SEC + (t - TBASE) * 32 + 32] = _untile(a)
            nt += 1
    return f'name screen: {len(hs)} cells, entry code {ncode} bytes, tiles {nt} (new {nb}, free left {len(free)})', img
