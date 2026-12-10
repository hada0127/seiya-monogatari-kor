"""Small modules whose 16x16 text printer calls the BIOS font ($e060) the same way as the name-entry
printer of module A: world map (82, place names) and the BRAM-full warning (399).

Per module: the Hangul render code + its glyphs (one-byte syllables first, then the module's own
syllables) go into the module's empty bank 86 (mapped at $4000 by the trampoline); the 30-byte BIOS setup+call at each hook site is
replaced in place by a 30-byte trampoline (hangul.SITE_TRAMPOLINE). Both kana tables get the one-byte → slot code table.
"""
import json
import os

import glyphs
import hangul
from encode import Encoder, is_hangul, onebyte_entry
from hasm import asm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
CODEBANK = 0x86
SITE = bytes.fromhex('a52085f8a52185f9a9e285faa92285fba90185ff2060e029fff0034c')  # + err lo/hi

MODS = {
    'map': dict(sec=82, hooks=[0x7332], tables=(0x757C, 0x75F6)),
    'bram': dict(sec=399, hooks=[0x6614, 0x6E14], tables=(0x685E, 0x68D8)),
}
MAP_TAB, MAP_N, MAP_STR = 0xA55B, 17, (0xA57D, 0xA662)
BRAM_STR = (0x69E9, 0x6A79)
BRAM_SEP = b'\x21'   # printer control between the message lines (kept as is)


def _off(addr):
    return addr - 0x6000


def _texts():
    d = json.load(open(os.path.join(ROOT, 'trans/str/ko/mini.json'), encoding='utf-8'))
    return d['map_places'], d['bram_full']


def _encode_all(enc):
    places, bram = _texts()
    pl = [enc.text(ko) + b'\x00' for _, ko in places]
    br = BRAM_SEP.join(enc.text(bram[i + 1]) for i in range(0, len(bram), 2)) + b'\x00'
    return pl, br


def _chars(onebyte):
    places, bram = _texts()
    s = ''.join(ko for _, ko in places) + ''.join(bram[1::2])
    return sorted({c for c in s if is_hangul(c) and c not in onebyte})


def site_hook(orig, at, render):
    """30-byte in-place trampoline replacing the BIOS setup+call at `at` (orig = the original bytes)."""
    assert orig[:len(SITE)] == SITE, hex(at)
    err = orig[28] | orig[29] << 8
    src = f'CODEBANK = ${CODEBANK:02x}\nRENDER = ${render:04x}\nERR = ${err:04x}\n' + hangul.SITE_TRAMPOLINE
    t, lab = asm(src, at)
    assert len(t) == 30 and lab['POST'] == at + 30, (len(t), lab)
    return t


def _install(t2, m, slots):
    base = m['sec'] * SEC
    src = hangul.printer_render_src([(len(slots), 0, 'r1data')])
    code, labels = asm(src, 0x4000)
    blob = code + glyphs.pack_glyphs(slots)
    at = base + (CODEBANK - 0x82) * 0x2000
    assert len(blob) <= 0x2000 and not any(t2[at:at + len(blob)]), m
    t2[at:at + len(blob)] = blob
    kt = b''.join(onebyte_entry(i, c) for i, c in enumerate(slots[:61]))
    for tab in m['tables']:
        t2[base + _off(tab):base + _off(tab) + len(kt)] = kt
    for h in m['hooks']:
        p = base + _off(h)
        t2[p:p + 30] = site_hook(t2[p:p + 30], h, labels['render'])


def build(t2, onebyte):
    chars = _chars(onebyte)
    slots = list(onebyte) + chars
    enc = Encoder(glyphs.codes_for(slots, []), onebyte)
    pl, br = _encode_all(enc)
    for m in MODS.values():
        _install(t2, m, slots)
    # world map place names: rewrite the string block and its pointer table
    base = MODS['map']['sec'] * SEC
    a, b = MAP_STR
    tab = base + _off(MAP_TAB)
    assert t2[tab:tab + 2] == a.to_bytes(2, 'little') and t2[base + _off(b) - 1] == 0
    blk = b''.join(pl)
    assert len(blk) <= b - a, (len(blk), b - a)
    t2[base + _off(a):base + _off(b)] = blk + bytes(b - a - len(blk))
    p = a
    for i, s in enumerate(pl):
        t2[base + _off(MAP_TAB) + 2 * i:base + _off(MAP_TAB) + 2 * i + 2] = p.to_bytes(2, 'little')
        p += len(s)
    # BRAM-full warning (fixed address)
    base = MODS['bram']['sec'] * SEC
    a, b = BRAM_STR
    assert len(br) <= b - a, (len(br), b - a)
    t2[base + _off(a):base + _off(b)] = br + bytes(b - a - len(br))
    return f'mini modules: {len(slots)} glyphs, map names {len(blk)}/{MAP_STR[1] - MAP_STR[0]}, bram {len(br)}/{b - a}'
