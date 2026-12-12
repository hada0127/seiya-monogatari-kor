"""Chapter-end narration (module 375): the hero name, its particle and the rest of the row, composed.

The original overlays the 8-cell block of fullwidth '0' on the pre-rendered page (tools/narr.py) with one
16x16 sprite cell per name character (table $633B → sprite $8000 + idx*128, DE/DF variants at
$A900/$B380), then shifts the N cells after the block left by the unused cells. One Hangul syllable per
16 px cell left wide gaps ("세 리 아 의"). Here the name loop at $6160 jumps to COMPOSE, which draws the
name (1bpp Galmuri11 bold glyphs, proportional, same look as tools/narr.py), the page's suffix (with 은/는
picked by the batchim of the last name glyph) into a pixel buffer, adds the 1 px outline and writes the
whole 8 + N cells; the page image keeps nothing after the block (narr.build).
The old kana sprite area $8000–$B2FF is used only by that loop and now holds the code, glyphs and buffers.
"""
import json
import os

import numpy as np

import bdf
import namegrid
import narr
from encode import is_hangul
from hasm import asm

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048
M375 = 375
HOOK = 0x6160            # name loop start (after $42/$43 = block VRAM address, $14 = cell toggle)
HOOK_ORIG = bytes.fromhex('82bdef2dd003')
ORG, END = 0x8000, 0xB300  # old sprite area (82 kana + 20 dakuten sprites)
PAGE_TAB = 0x63B2        # 4 bytes per page ($2BD1): suffix VRAM address, N suffix cells, toggle
W = 32                   # buffer bytes per row (256 px)
TOP = 3                  # glyph row offset in the 16 px band (as narr.draw)
NONE = 0xFF
PART = 0xFE              # suffix: particle, followed by (with batchim, without) glyph ids
STOP = 0xFF

SRC = r'''
compose:
        stz guard0
        tii guard0, guard0+1, BUFLEN-1
        lda #1
        sta xpos
        stz bat
        clx
nl:     lda $2def,x
        beq nd
        tay
        lda $2df0,x
        cmp #$de
        beq vde
        cmp #$df
        beq vdf
        lda G0,y
        inx
        bra got
vde:    lda GDE,y
        inx
        inx
        bra got
vdf:    lda GDF,y
        inx
        inx
got:    phx
        cmp #NONE
        beq skip
        jsr glyph
skip:   plx
        cpx #16
        bcc nl
nd:     ldx $2bd1
        lda SUFO,x
        tax
sl:     lda SUFS,x
        cmp #STOP
        beq emit
        cmp #PART
        bne sg
        lda bat
        beq nob
        lda SUFS+1,x
        bra sp1
nob:    lda SUFS+2,x
sp1:    inx
        inx
sg:     phx
        jsr glyph
        plx
        inx
        bra sl

emit:   lda #lo(fbuf-1)
        sta $40
        lda #hi(fbuf-1)
        sta $41
        lda #lo(hbuf+W)
        sta $10
        lda #hi(hbuf+W)
        sta $11
hl:     ldy #1
        lda ($40),y
        sta t
        lsr a
        ora t
        sta u
        lda t
        asl a
        ora u
        sta u
        dey
        lda ($40),y
        lsr a
        cla
        ror a
        ora u
        sta u
        ldy #2
        lda ($40),y
        asl a
        cla
        rol a
        ora u
        sta ($10)
        inc $10
        bne h1
        inc $11
h1:     inc $40
        bne h2
        inc $41
h2:     lda $40
        cmp #lo(fbuf-1+16*W)
        bne hl
        lda $41
        cmp #hi(fbuf-1+16*W)
        bne hl

        lda $2bd1
        asl a
        asl a
        tax
        lda PAGE_TAB+2,x
        clc
        adc #8
        sta nc
        lda $42
        sta $22
        lda $43
        sta $23
        stz cidx
cl:     lda cidx
        asl a
        sta $40
        sta $10
        lda #hi(fbuf)
        sta $41
        lda #hi(hbuf)
        sta $11
        clc
        lda $40
        adc #lo(fbuf)
        sta $40
        bcc c1
        inc $41
c1:     clc
        lda $10
        adc #lo(hbuf)
        sta $10
        bcc c2
        inc $11
c2:     clx
cy:     ldy #0
        lda ($10),y
        ldy #W
        ora ($10),y
        ldy #2*W
        ora ($10),y
        sta cell+1,x
        ldy #1
        lda ($10),y
        ldy #W+1
        ora ($10),y
        ldy #2*W+1
        ora ($10),y
        sta cell,x
        lda ($40)
        sta cell+33,x
        sta cell+65,x
        sta cell+97,x
        ldy #1
        lda ($40),y
        sta cell+32,x
        sta cell+64,x
        sta cell+96,x
        clc
        lda $40
        adc #W
        sta $40
        bcc c3
        inc $41
c3:     clc
        lda $10
        adc #W
        sta $10
        bcc c4
        inc $11
c4:     inx
        inx
        cpx #32
        bne cy
        lda #$00
        sta $f7
        st0 #$00
        lda $22
        sta !$0002
        lda $23
        sta !$0003
        lda #$02
        sta $f7
        st0 #$02
        tia cell, $0002, $0080
        jsr $6313
        inc cidx
        lda cidx
        cmp nc
        beq cdone
        jmp cl
cdone:  rts

glyph:  tay
        lda PL,y
        sta $10
        lda PH,y
        sta $11
        lda ($10)
        sta t
        and #$7f
        sta gw
        lda t
        and #$80
        sta bat
        lda xpos
        lsr a
        lsr a
        lsr a
        clc
        adc #lo(fbuf+TOP*W)
        sta $40
        lda #hi(fbuf+TOP*W)
        adc #0
        sta $41
        lda xpos
        and #7
        sta sh
        ldy #1
gr:     lda ($10),y
        sta b0
        iny
        lda ($10),y
        sta b1
        iny
        stz b2
        ldx sh
        beq g0
gs:     lsr b0
        ror b1
        ror b2
        dex
        bne gs
g0:     phy
        ldy #0
        lda b0
        ora ($40),y
        sta ($40),y
        iny
        lda b1
        ora ($40),y
        sta ($40),y
        iny
        lda b2
        ora ($40),y
        sta ($40),y
        ply
        clc
        lda $40
        adc #W
        sta $40
        bcc g1
        inc $41
g1:     cpy #1+2*ROWS
        bne gr
        lda xpos
        sec
        adc gw
        sta xpos
        rts

xpos:   .db 0
bat:    .db 0
gw:     .db 0
sh:     .db 0
b0:     .db 0
b1:     .db 0
b2:     .db 0
t:      .db 0
u:      .db 0
nc:     .db 0
cidx:   .db 0
'''
ROWS = 13


def _suffixes():
    """Suffix after {N} of the 4 narration pages ($2BD1 = 0..3), from trans/str/ko/narr.json."""
    pages = json.load(open(os.path.join(ROOT, 'trans/str/ko/narr.json'), encoding='utf-8'))['pages']
    out = []
    for p in pages:
        for ko in p['ko']:
            if ko and '{N}' in ko:
                out.append((p['sec'], ko.split('{N}')[1]))
    assert len(out) == 4, out
    return out


def _parse(suf):
    """-> list of chars and (with, without) particle tuples."""
    toks, i = [], 0
    while i < len(suf):
        for a, b, spells in namegrid.PARTICLES:
            sp = next((s for s in spells if suf.startswith(s, i)), None)
            if sp:
                toks.append((a, b))
                i += len(sp)
                break
        else:
            toks.append(suf[i])
            i += 1
    return toks


def _record(font, ch):
    if ch == ' ':
        return bytes([narr.SPACE - 1]) + bytes(2 * ROWS)       # byte 0 = advance - 1 (| $80 batchim)
    m = narr.glyph(font, ch)
    h, w = m.shape
    assert h == ROWS and w <= 16, (ch, m.shape)
    bat = namegrid.batchim(ch) if (is_hangul(ch) or ch.isascii()) else False
    out = bytearray([(w + narr.GAP - 1) | (0x80 if bat else 0)])
    for r in range(ROWS):
        v = sum(1 << (15 - x) for x in range(w) if m[r, x])
        out += bytes([v >> 8, v & 0xFF])
    return bytes(out)


def _advance(font, ch):
    return narr.SPACE if ch == ' ' else narr.glyph(font, ch).shape[1] + narr.GAP


def build(t2, onebyte, orig):
    font = bdf.load(os.path.join(ROOT, 'font/Galmuri11.bdf'))
    base = M375 * SEC
    m = bytes(orig[base:base + 24 * SEC])
    assert m[HOOK - 0x6000:HOOK - 0x6000 + len(HOOK_ORIG)] == HOOK_ORIG
    ptab = [m[PAGE_TAB - 0x6000 + 4 * k:PAGE_TAB - 0x6000 + 4 * k + 4] for k in range(4)]

    codes, ext = namegrid.plan(onebyte)
    chars = []

    def gid(ch):
        if ch not in chars:
            chars.append(ch)
        return chars.index(ch)
    g0, gde, gdf = bytearray([NONE] * 256), bytearray([NONE] * 256), bytearray([NONE] * 256)
    for i, ch in enumerate(onebyte):
        if is_hangul(ch):
            g0[0xA1 + i] = gid(ch)
    for i, v, ch in ext:
        (gde if v == 1 else gdf)[0xA1 + i] = gid(ch)
    for ch in namegrid.LETTERS + [' ']:
        g0[ord(ch)] = gid(ch)
    name_chars = list(chars)

    sufo, sufs = [], bytearray()
    for k, (sec, suf) in enumerate(_suffixes()):
        sufo.append(len(sufs))
        width = 0
        for tk in _parse(suf):
            if isinstance(tk, tuple):
                sufs += bytes([PART, gid(tk[0]), gid(tk[1])])
                width += max(_advance(font, c) for c in tk)
            else:
                sufs.append(gid(tk))
                width += _advance(font, tk)
        sufs.append(STOP)
        # worst case: 8 widest name glyphs + the suffix, plus the 1 px outline, inside the 8 + N cells
        n = ptab[k][2]
        worst = 1 + 8 * max(_advance(font, c) for c in name_chars) + width + 1
        assert worst <= 16 * (8 + n) and worst + 16 <= 8 * W, (sec, suf, worst, n)
    assert len(chars) < NONE and len(sufs) < 256

    recs = [_record(font, ch) for ch in chars]
    # data after the code: G0/GDE/GDF, pointers, suffixes, glyphs, then the buffers (zeroed at run time)

    def src_at(code_len):
        a = ORG + code_len
        d = {'G0': a, 'GDE': a + 256, 'GDF': a + 512}
        a += 768
        d['PL'] = a
        d['PH'] = a + len(recs)
        a += 2 * len(recs)
        d['SUFO'] = a
        a += 4
        d['SUFS'] = a
        a += len(sufs)
        d['GLY'] = a
        offs = []
        for r in recs:
            offs.append(a)
            a += len(r)
        d['cell'] = a
        a += 128
        d['guard0'] = a
        d['fbuf'] = a + 1
        d['hbuf'] = a + 2 + 16 * W
        a = d['hbuf'] + 18 * W
        d['BUFLEN'] = a - d['guard0']
        return d, offs, a
    d, offs, end = src_at(0x400)
    consts = (f'NONE = ${NONE:02x}\nPART = ${PART:02x}\nSTOP = ${STOP:02x}\nW = {W}\nTOP = {TOP}\n'
              f'ROWS = {ROWS}\nPAGE_TAB = ${PAGE_TAB:04x}\n')

    def assemble(d):
        s = consts + ''.join(f'{k} = ${v:04x}\n' for k, v in d.items())
        return asm(s + SRC, ORG)[0]
    code = assemble(d)
    d, offs, end = src_at(len(code))
    code = assemble(d)
    assert ORG + len(code) == d["G0"]
    data = (bytes(g0) + bytes(gde) + bytes(gdf) + bytes(o & 0xFF for o in offs) + bytes(o >> 8 for o in offs)
            + bytes(sufo) + bytes(sufs) + b''.join(recs))
    blob = code + data
    assert ORG + len(blob) == d['cell'] and end <= END, (hex(end), hex(END))
    o = base + ORG - 0x6000
    t2[o:o + END - ORG] = blob + bytes(END - ORG - len(blob))
    hook = asm(f'jmp ${ORG:04x}', HOOK)[0]
    t2[base + HOOK - 0x6000:base + HOOK - 0x6000 + len(hook)] = hook
    return (f'module 375: name composer {len(code)} bytes code, {len(chars)} glyphs, '
            f'{end - ORG}/{END - ORG} bytes')
