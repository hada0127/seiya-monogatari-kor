"""Ending modules 423/523: staff roll text + Hangul hook for their 16x16 printer.

The printer (battle-like: $20/$21 code, BIOS call with buffer $22E6) only takes 0x20 or 2-byte codes, so all
Hangul is encoded as 2-byte slot codes. Its 42-byte BIOS setup+call ($6BA5 in 423) is replaced by the battle
trampoline; the renderer (non-Hangul path = battle setup) and its glyphs live in the zero tail of bank 83,
mapped at $4000 while rendering. Slot 83 is left empty: code $E056 is a custom glyph of the printer.
"""
import json
import os
import re

import glyphs
import hangul
from encode import Encoder, is_hangul
from hasm import asm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
CODEBANK = 0x83
SITE = bytes.fromhex('9ce2229ce3229ce4229ce522a52085f8a52185f9a9e685faa92285fba90185ff2060e029fff0034c')
MODS = (423, 523)
STARTS = [('        ' + w).encode('cp932') for w in ('製作総指揮', '原作／企画')]   # 423 / 523
RESERVED = {83}              # slot whose code ($E056) the printer handles itself
CAST_LEAD, CAST_COL = 0, 10


def _load():
    return json.load(open(os.path.join(ROOT, 'trans/str/ko/credits.json'), encoding='utf-8'))


def _block(m):
    a = min(i for i in (m.find(st) for st in STARTS) if i >= 0)
    b = m.index(b'\x00', a)
    return a, b


def _lines(blk):
    return blk.decode('cp932').split('\r')


def _width(s):
    return len(s)


def translate(blk):
    d = _load()
    out = []
    for ln in _lines(blk):
        s = ln.strip(' ')
        if not s:
            out.append(ln)
            continue
        cm = re.fullmatch(r'(\S+) {2,}(\S+(?: \S+)?)', s)
        if cm and cm.group(1) in d['cast']:
            role, name = d['cast'][cm.group(1)], d['cast'][cm.group(2)]
            pre = ' ' * CAST_LEAD + role
            assert len(pre) < CAST_COL, role
            out.append(pre + ' ' * (CAST_COL - len(pre)) + name)
            continue
        ko = d['lines'][s]
        lead = len(ln) - len(ln.lstrip(' '))
        center = lead + len(s) / 2
        out.append(' ' * max(0, int(center - len(ko) / 2)) + ko)   # floor: the block must not grow
    return out


def chars():
    d = _load()
    s = ''.join(d['lines'].values()) + ''.join(d['cast'].values())
    return sorted({c for c in s if is_hangul(c)})


def build(t2):
    cs = chars()
    slots = []
    it = iter(cs)
    while True:
        if len(slots) in RESERVED:
            slots.append(None)
            continue
        c = next(it, None)
        if c is None:
            break
        slots.append(c)
    enc = Encoder(glyphs.codes_for(slots, []), '')
    rep = []
    for sec in MODS:
        base = sec * SEC
        m = bytes(t2[base:base + 24 * SEC])
        # text
        a, b = _block(m)
        lines = translate(m[a:b])
        assert all(len(x) <= 21 for x in lines), [x for x in lines if len(x) > 21]
        data = b'\r'.join(enc.text(x) for x in lines)
        # still too long: shift the most indented centred lines one cell left until it fits
        over = len(data) - (b - a)
        for i in sorted(range(len(lines)), key=lambda i: -(len(lines[i]) - len(lines[i].lstrip(' ')))):
            if over <= 0:
                break
            if lines[i].startswith('  '):
                lines[i] = lines[i][1:]
                over -= 1
        data = b'\r'.join(enc.text(x) for x in lines)
        assert len(data) <= b - a, (sec, len(data), b - a)
        t2[base + a:base + b] = data + b' ' * 0 + bytes(b - a - len(data))
        # renderer + glyphs in the zero tail of bank 83
        bank = m[0x2000:0x4000]
        tail = len(bank.rstrip(b'\0'))
        off = (tail + 0x20) & ~0xF
        src = hangul.printer_render_src([(len(slots), 0, 'r1data')], not_h=hangul.BATTLE_NOT_H)
        code, lab = asm(src, 0x4000 + off)
        blob = code + glyphs.pack_glyphs(slots)
        assert off + len(blob) <= 0x2000, (sec, hex(off), len(blob))
        t2[base + 0x2000 + off:base + 0x2000 + off + len(blob)] = blob
        # hook
        p = m.index(SITE)
        site = 0x6000 + p
        err = m[p + len(SITE)] | m[p + len(SITE) + 1] << 8
        post = site + len(SITE) + 2
        tr, _ = asm(f'CODEBANK = ${CODEBANK:02x}\nRENDER = ${lab["render"]:04x}\nPOST = ${post:04x}\n'
                    f'ERR = ${err:04x}\n' + hangul.BATTLE_TRAMPOLINE, site)
        assert len(tr) <= post - site
        t2[base + p:base + p + post - site] = tr + b'\xea' * (post - site - len(tr))
        rep.append(f'{sec}: text {len(data)}/{b - a}, code+glyphs {len(blob)} at bank83+{off:#x}')
    return f'ending: {len(cs)} glyphs; ' + '; '.join(rep)
