"""Build the compact johab font blob used by the in-game Hangul renderer.

Composition model (learned from Galmuri11 by OR-optimisation, see johab.learn):
  cho part set  = vg8(jung) * 3 + jc(jong)      (24 sets, 19 letters each)
  jung part set = 1 if jong else 0              (2 sets, 21 letters)
  jong part set = jong_set(jung) (4 classes)    (4 sets, 27 letters)
Blob layout (all offsets relative to blob start):
  [0x00] 30 x u16 LE  offset of each set (C0..C23, V0, V1, T0..T3)
  [0x3c] vg8 table (21 bytes), jc table (28 bytes), jong class table (21 bytes)
  parts: per set, per letter in order: header byte (r0<<4 | h, 0 = empty), then h big-endian row words
Rows are 16-bit with bit15 = column 0, matching the 32-byte glyph buffer at $22E2.
"""
import collections
import glob
import json
import os
import pickle
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bdf
import johab

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TALL = {8, 9, 10, 11, 12, 13, 14, 15, 25, 27}  # ㄹ ㄺ ㄻ ㄼ ㄽ ㄾ ㄿ ㅀ ㅌ ㅎ
VG8 = [0, 1, 0, 1, 0, 1, 0, 1, 2, 4, 5, 4, 2, 3, 6, 7, 6, 3, 2, 4, 0]
JC = [0] + [2 if t in TALL else 1 for t in range(1, 28)]
JONG_CLS = [johab.jong_set(v) for v in range(21)]
NSETS = 24 + 2 + 4


def cho_set(v, t): return VG8[v] * 3 + JC[t]
def jung_set(c, t, n=4): return int(t != 0)


def parts_of(s):
    c, v, t = johab.decompose(s)
    r = [('C', cho_set(v, t), c), ('V', jung_set(c, t), v)]
    if t:
        r.append(('T', JONG_CLS[v], t))
    return r


def used_freq():
    freq = collections.Counter()
    for f in glob.glob(os.path.join(ROOT, 'trans/ko/*.json')):
        for m in json.load(open(f))['msgs']:
            for ch in re.sub(r'\{[^}]*\}', '', m['ko']):
                if 0xAC00 <= ord(ch) <= 0xD7A3:
                    freq[ord(ch)] += 1
    return freq


def learn_parts(cache=os.path.join(ROOT, 'temp/font_parts.pkl')):
    freq = used_freq()
    key = tuple(sorted(freq))
    if os.path.exists(cache):
        k, parts = pickle.load(open(cache, 'rb'))
        if k == key:
            return parts
    g = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    ks = sorted(set(c for c in range(0xAC00, 0xD7A4) if len(chr(c).encode('euc-kr')) == 2) | set(freq))
    tg = {k: bdf.cell(g[k]) for k in ks}
    w = {k: freq.get(k, 0) + 0.2 for k in ks}
    johab.cho_set, johab.jung_set = cho_set, jung_set
    jset = johab.jong_set
    johab.jong_set = lambda v, n=4: JONG_CLS[v]
    parts, _ = johab.learn(tg, w, 4, 4)
    johab.jong_set = jset
    pickle.dump((key, parts), open(cache, 'wb'))
    return parts


def compose(parts, s):
    a = np.zeros((12, 12), bool)
    for p in parts_of(s):
        if p in parts:
            a |= parts[p]
    return a


def set_index(kind, n):
    return {'C': 0, 'V': 24, 'T': 26}[kind] + n


def letters(kind):
    return {'C': range(19), 'V': range(21), 'T': range(1, 28)}[kind]


SETS = [('C', i) for i in range(24)] + [('V', i) for i in range(2)] + [('T', i) for i in range(4)]
CONSTS = bytes(VG8) + bytes(JC) + bytes(JONG_CLS)


def encode_part(bm):
    """[r0<<4|h][c0<<4|w] + bitmap bits MSB-first row-major; empty part = b'\\x00'."""
    if bm is None or not bm.any():
        return b'\x00'
    ys = np.nonzero(bm.any(1))[0]
    xs = np.nonzero(bm.any(0))[0]
    r0, h = ys.min(), ys.max() - ys.min() + 1
    c0, w = xs.min(), xs.max() - xs.min() + 1
    bits = bm[r0:r0 + h, c0:c0 + w].flatten()
    out = bytearray([r0 << 4 | h, c0 << 4 | w])
    for i in range(0, len(bits), 8):
        chunk = list(bits[i:i + 8]) + [False] * (8 - len(bits[i:i + 8]))
        out.append(sum(1 << (7 - j) for j, v in enumerate(chunk) if v))
    return bytes(out)


def decode_part(data, p):
    """Inverse of encode_part (for tests). Returns (12x12 bool, next offset)."""
    a = np.zeros((12, 12), bool)
    if data[p] == 0:
        return a, p + 1
    r0, h, c0, w = data[p] >> 4, data[p] & 15, data[p + 1] >> 4, data[p + 1] & 15
    n = w * h
    bits = [(data[p + 2 + i // 8] >> (7 - i % 8)) & 1 for i in range(n)]
    a[r0:r0 + h, c0:c0 + w] = np.array(bits, bool).reshape(h, w)
    return a, p + 2 + (n + 7) // 8


def build(parts, syllables, regions):
    """regions: [(cpu_addr, size), ...]. Sets are placed whole, in order, spilling to the next region.
    Returns (settab: 60 bytes of absolute u16 addresses, [bytes per region])."""
    need = set()
    for s in syllables:
        need.update(parts_of(s))
    blobs = []
    for kind, n in SETS:
        blobs.append(b''.join(encode_part(parts.get((kind, n, l)) if (kind, n, l) in need else None)
                              for l in letters(kind)))
    out = [bytearray() for _ in regions]
    settab = bytearray()
    r = 0
    for b in blobs:
        while len(out[r]) + len(b) > regions[r][1]:
            r += 1
            if r >= len(regions):
                raise ValueError('font does not fit')
        settab += (regions[r][0] + len(out[r])).to_bytes(2, 'little')
        out[r] += b
    return bytes(settab), [bytes(o) for o in out]


def render(settab, mem, s):
    """Reference renderer mirroring the 6280 code. mem: function(addr) -> byte."""
    c, v, t = johab.decompose(s)
    a = np.zeros((12, 12), bool)
    sets = [(cho_set(v, t), c), (24 + int(t != 0), v)] + ([(26 + JONG_CLS[v], t - 1)] if t else [])
    for si, li in sets:
        p = settab[2 * si] | settab[2 * si + 1] << 8
        for _ in range(li):
            _, p2 = decode_part(bytes(mem(p + k) for k in range(40)), 0)
            p += p2
        bm, _ = decode_part(bytes(mem(p + k) for k in range(40)), 0)
        a |= bm
    return a


if __name__ == '__main__':
    parts = learn_parts()
    freq = used_freq()
    st, rg = build(parts, freq, [(0xD000, 0x1000), (0x5800, 0x800)])
    print('syllables', len(freq), 'region bytes', [len(x) for x in rg])
