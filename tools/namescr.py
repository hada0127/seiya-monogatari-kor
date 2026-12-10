"""Name-entry screen (title → START): kana grid → Korean one-byte syllables.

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
import narr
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


def hangul_codes(onebyte):
    hs = [(c, 0xA1 + i) for i, c in enumerate(onebyte) if '가' <= c <= '힣']
    return sorted(hs)


def cells():
    """(table index, x, y) of the 60 kana cells in reading order."""
    out = []
    for r in range(6):
        for k in range(10):
            col = 1 + k if k < 5 else 2 + k
            x = 40 + 16 * k if k < 5 else 136 + 16 * (k - 5)
            out.append((r * 13 + col, x, 64 + 16 * r))
    return out


def build(t2, onebyte, orig):
    f11 = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    f14 = bdf.load(os.path.join(ROOT, 'font/Galmuri14.bdf'))
    hs = hangul_codes(onebyte)
    cs = cells()
    assert len(hs) <= len(cs)
    # input table (must still be the original bytes: module A packing must not have moved it)
    g0 = A_SEC * SEC + GRID - 0x6000
    assert t2[g0:g0 + 78] == orig[g0:g0 + 78]
    for i, (idx, _, _) in enumerate(cs):
        t2[g0 + idx] = hs[i][1] if i < len(hs) else 0x20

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
    return f'name screen: {len(hs)} cells, tiles {nt} (new {nb}, free left {len(free)})', img


# ---- module 375: shows the hero name with 16x16 sprites (code table $633B → sprite $8000 + idx*128)
M375 = 375
NTAB, NTAB_N, SPR = 0x633B, 82, 0x8000


def _sprite(bm, y0=2):
    h, w = bm.shape
    a = np.zeros((16, 16), np.uint8)
    x0 = (16 - w) // 2
    g = np.zeros((16, 16), bool)
    g[y0:y0 + h, x0:x0 + w] = bm
    o = np.zeros_like(g)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            o |= np.roll(np.roll(g, dy, 0), dx, 1)
    a[o] = SHADOW
    a[g] = FILL
    out = bytearray(128)
    for p in range(4):
        for y in range(16):
            wd = sum(((int(a[y, x]) >> p) & 1) << (15 - x) for x in range(16))
            out[p * 32 + 2 * y] = wd & 0xFF
            out[p * 32 + 2 * y + 1] = wd >> 8
    return bytes(out)


def build375(t2, onebyte, orig):
    f11 = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    hs = hangul_codes(onebyte)
    base = M375 * SEC
    tab = base + NTAB - 0x6000
    assert t2[tab:tab + NTAB_N] == orig[tab:tab + NTAB_N]
    assert len(hs) <= 55
    for i, (ch, code) in enumerate(hs):
        t2[tab + i] = code
        sp = base + SPR - 0x6000 + i * 128
        t2[sp:sp + 128] = _sprite(narr.glyph(f11, ch), y0=3)  # same style as the narration pages
    return f'module 375: {len(hs)} name sprites'
