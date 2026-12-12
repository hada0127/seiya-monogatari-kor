"""Chapter-end narration pages (module 375): pre-rendered sprite bitmaps on disc.

A page is 8 consecutive sectors, each a 32x128 column strip of 16 sprite cells (cell c at x=(c%2)*16,
y=(c//2)*16; cell = 4 planes x 16 words). Rows are 16px; colour 15 fill, colour 1 outline. The hero
name is a block of 8 cells of fullwidth '0' that the module overlays; that block is kept pixel-for-pixel.
The text after the block is not drawn here: tools/narrname.py composes name + suffix at run time.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bdf

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
FILL, EDGE = 15, 1
VISIBLE = 240  # the last 16px column is off screen


def load_page(t2, sec):
    img = np.zeros((128, 256), np.uint8)
    for s in range(8):
        b = t2[(sec + s) * SEC:(sec + s + 1) * SEC]
        for c in range(16):
            cb = b[c * 128:(c + 1) * 128]
            for y in range(16):
                p = [cb[k * 32 + 2 * y] | cb[k * 32 + 2 * y + 1] << 8 for k in range(4)]
                for x in range(16):
                    img[(c // 2) * 16 + y, s * 32 + (c % 2) * 16 + x] = sum(((p[k] >> (15 - x)) & 1) << k for k in range(4))
    return img


def store_page(t2, sec, img):
    for s in range(8):
        out = bytearray()
        for c in range(16):
            a = img[(c // 2) * 16:(c // 2) * 16 + 16, s * 32 + (c % 2) * 16:s * 32 + (c % 2) * 16 + 16]
            cb = bytearray(128)
            for k in range(4):
                for y in range(16):
                    w = sum(((int(a[y, x]) >> k) & 1) << (15 - x) for x in range(16))
                    cb[k * 32 + 2 * y] = w & 0xFF
                    cb[k * 32 + 2 * y + 1] = w >> 8
            out += cb
        t2[(sec + s) * SEC:(sec + s + 1) * SEC] = out


def glyph(font, ch):
    """Bold glyph mask (1px horizontal smear), height-centred later."""
    g = font[ord(ch)]
    bw, bh, bx, by = g['bbx']
    m = bdf.cell(g, w=bx + bw, h=13, baseline=11).astype(bool)
    b = np.zeros((m.shape[0], m.shape[1] + 1), bool)
    b[:, :-1] |= m
    b[:, 1:] |= m
    return b


SPACE = 6
GAP = 1


def width(font, s):
    return sum(SPACE if ch == ' ' else glyph(font, ch).shape[1] + GAP for ch in s) - GAP if s else 0


def draw(img, font, s, x, y, top=3):
    """Text with outline into img (row band starting at y); returns end x."""
    for ch in s:
        if ch == ' ':
            x += SPACE
            continue
        m = glyph(font, ch)
        h, w = m.shape
        g = np.zeros((16, w + 2), bool)
        g[top:top + h, 1:1 + w] = m
        o = np.zeros_like(g)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                o |= np.roll(np.roll(g, dy, 0), dx, 1)
        band = img[y:y + 16, x - 1:x + w + 1]
        assert band.shape == g.shape, (s, x)
        band[o & ~g] = np.where(band[o & ~g] == FILL, FILL, EDGE)
        band[g] = FILL
        x += w + GAP
    return x


def build(t2, orig):
    f = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    pages = json.load(open(os.path.join(ROOT, 'trans/str/ko/narr.json'), encoding='utf-8'))['pages']
    zero = load_page(orig, 12735)[32:48, 0:16].copy()  # the fullwidth 0 cell
    n = 0
    for p in pages:
        src = load_page(orig, p['sec'])
        img = np.zeros_like(src)
        for r, (ja, ko) in enumerate(zip(p['ja'], p['ko'])):
            band = src[r * 16:r * 16 + 16]
            if ja is None:  # keep other data sharing the sectors; cells 0-1 only hold the previous
                img[r * 16:r * 16 + 16, 32:] = band[:, 32:]  # page's off-screen overflow
                continue
            # cells with colours other than the text's (page 12831 rows 0-1, cells 0-1) are picture
            # pieces that a fixed sprite shows at the bottom right: keep them, text starts after them
            art = [c for c in range(16) if np.isin(band[:, c * 16:c * 16 + 16], (0, EDGE, FILL), invert=True).any()]
            a1 = max(art) + 1 if art else 0
            img[r * 16:r * 16 + 16, :a1 * 16] = band[:, :a1 * 16]
            cols = [c for c in range(a1, 16) if band[:, c * 16:c * 16 + 16].any()]
            c0 = cols[0]
            y = r * 16
            if '{N}' in ko:
                zc = [c for c in range(16) if (band[:, c * 16:c * 16 + 16] == zero).all()]
                assert len(zc) == 8 and zc == list(range(zc[0], zc[0] + 8)), (p['sec'], r, zc)
                z0 = zc[0]
                pre, suf = ko.split('{N}')
                img[y:y + 16, z0 * 16:(z0 + 8) * 16] = band[:, z0 * 16:(z0 + 8) * 16]
                if pre:
                    draw(img, f, pre, z0 * 16 - width(f, pre) - 1, y)
                end = (z0 + 8) * 16   # the suffix is drawn with the name at run time (tools/narrname.py)
            else:
                x0 = c0 * 16 + 1
                end = draw(img, f, ko, x0, y)
            assert end <= VISIBLE, (p['sec'], r, ko, end)
            n += 1
        store_page(t2, p['sec'], img)
    return f'narration: {len(pages)} pages, {n} rows'
