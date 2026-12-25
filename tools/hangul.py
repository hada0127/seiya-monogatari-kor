"""6280 source for the Hangul glyph hook (assembled with hasm).

render: entry with the glyph code in $21 (lead) / $20 (trail), as left by the game's decode routine.
  Hangul code -> composes a 12x12 glyph into the 32-byte buffer at $22E2, returns A=0.
  9E9E        -> copies the game's custom glyph (GLYPH9E) like the original code, returns A=0.
  otherwise   -> returns A=1 (caller falls back to the BIOS font call).
Runs with our code bank mapped at $4000 (MPR2) and IRQs disabled; maps FONTBANK at $C000 (MPR6)
while reading parts and restores the previous MPR6.
"""

RENDER = r"""
BUF = $22e2
LBASE = $200
render:
        phy
        jsr render0
        ply
        rts
render0:
        lda $21
        cmp #$9e
        bne r_hj
        lda $20
        cmp #$9e
        bne r_hj
        tii GLYPH9E, BUF, $0020
        cla
        rts
r_hj:   jmp r_h
; F1 p: particle pair p, form chosen by the batchim of the last glyph drawn
r_f1:   lda $20
        dec a
        asl a
        ora v_bat
        tax
        lda PTAB,x
        bra slot8
; F0 4i+1+v: one-byte code i (v = 0) or i followed by DE/DF (v = 1/2: extra name syllable)
r_f0:   lda $20
        dec a
        sta v_t
        lsr a
        lsr a
        tax
        lda v_t
        and #3
        beq slot_i
        cpx #EXTN
        bcs slot_i
        sta v_tmp
        txa
        asl a
        clc
        adc v_tmp
        adc #EXTBASE-1
        bra slot8
slot_i: txa
slot8:  sta v_nl
        stz v_nh
        jmp go
; BIOS glyph (punctuation, fullwidth digits/letters): remember whether a digit/letter takes a batchim
nh_flag:
        lda $21
        cmp #$82
        bne not_h
        lda $20
        sec
        sbc #$4f
        cmp #43
        bcs not_h
        tax
        lsr a
        lsr a
        lsr a
        tay
        lda BATM,y
        sta v_tmp
        txa
        and #7
        tax
        lda v_tmp
nb1:    dex
        bmi nb2
        lsr a
        bra nb1
nb2:    and #1
        sta v_bat
not_h:  lda #1
        rts
r_h:    lda $21
        cmp #$f0
        bne rh1
        jmp r_f0
rh1:    cmp #$f1
        bne rh2
        jmp r_f1
rh2:    sec
        sbc #$e0
        bcc nh_flag
        cmp #4
        bcs nh_flag
        sta v_li
        ldx $20
        bne t0
        jmp nh_flag
t0:
        txa
        dec
        cpx #$26
        bcc t1
        dec
t1:     cpx #$41
        bcc t2
        dec
t2:     cpx #$5d
        bcc t3
        dec
t3:     sta v_t
        lda v_li
        asl a
        asl a
        sta v_tmp
        lda v_t
        sec
        sbc v_tmp
        sta v_nl
        lda v_li
        sbc #0
        sta v_nh
go:     lda $fc
        pha
        lda $fd
        pha
        tma #$40
        pha
        lda v_nh
        cmp #hi(LBASE)
        bcs local
; ---- module-global slots: gtab entries [count, bank (0 = already mapped), addr lo, addr hi]
        clx
gl:     lda gtab,x
        beq guse
        lda v_nh
        bne gnext
        lda v_nl
        cmp gtab,x
        bcc guse
gnext:  lda v_nl
        sec
        sbc gtab,x
        sta v_nl
        lda v_nh
        sbc #0
        sta v_nh
        inx
        inx
        inx
        inx
        bra gl
guse:   lda gtab+1,x
        beq gnomap
        tam #$40
gnomap: lda gtab+2,x
        sta v_bl
        lda gtab+3,x
        sta v_bh
        bra mul
; ---- scene-local slots: the scene's first region starts with [count (0 = the rest), bank offset from $22da,
;      addr hi] of all its regions; the glyphs follow the 16-byte header of each region (tools/scenemem.py)
local:  sec
        sbc #hi(LBASE)
        sta v_nh
        SCENE_REGION
        stz $fc
        clc
        adc $22da
        tam #$40
        cly
lfound: lda ($fc),y
        beq luse
        ldx v_nh
        bne lnext
        sta v_tmp
        lda v_nl
        cmp v_tmp
        bcc luse
lnext:  lda v_nl
        sec
        sbc ($fc),y
        sta v_nl
        lda v_nh
        sbc #0
        sta v_nh
        iny
        iny
        iny
        bra lfound
luse:   iny
        lda ($fc),y
        tax
        iny
        lda ($fc),y
        sta v_bh
        lda #16
        sta v_bl
        txa
        clc
        adc $22da
        tam #$40
; ---- glyph address = base + n * 16
mul:    lda v_nl
        sta v_pl
        lda v_nh
        sta v_ph
        ldx #4
ml:     asl v_pl
        rol v_ph
        dex
        bne ml
        lda v_pl
        clc
        adc v_bl
        sta $fc
        lda v_ph
        adc v_bh
        sta $fd
; ---- unpack 16-byte glyph: bytes 0-10 = rows 0-10 cols 0-7; bytes 11-15 = cols 8-10 of rows 2j
;      (bits 7-5) and 2j+1 (bits 4-2); bit 1 of bytes 11/12/13 = row 10 cols 8/9/10
        cly
        clx
cp1:    lda ($fc),y
        sta BUF,x
        inx
        inx
        iny
        cpy #11
        bne cp1
        ldx #1
cp2:    lda ($fc),y
        and #$e0
        sta BUF,x
        inx
        inx
        lda ($fc),y
        asl a
        asl a
        asl a
        and #$e0
        sta BUF,x
        inx
        inx
        iny
        cpy #16
        bne cp2
        stz v_t
        ldy #13
b10:    lda ($fc),y
        lsr a
        lsr a
        ror v_t
        dey
        cpy #10
        bne b10
        lda v_t
        sta BUF+21
        ldx #22
cp3:    stz BUF,x
        inx
        cpx #32
        bne cp3
        ldy #15
        lda ($fc),y
        and #1
        sta v_bat
        pla
        tam #$40
        pla
        sta $fd
        pla
        sta $fc
        cla
        rts

v_li:   .db 0
v_t:    .db 0
v_tmp:  .db 0
v_nl:   .db 0
v_nh:   .db 0
v_bl:   .db 0
v_bh:   .db 0
v_pl:   .db 0
v_ph:   .db 0
v_bat:  .db 0
"""

TRAMPOLINE = r'''
        php
        sei
        tma #$04
        pha
        lda #CODEBANK
        tam #$04
        jsr RENDER
        tax
        pla
        tam #$04
        plp
        txa
        beq POST
        lda #$01
        sta $ff
        jsr $e060
        and #$ff
        beq POST
        jmp ERR
'''

# Module B entry: the original `cla / jsr $4054 / jsr $404e` (7 bytes at $6000) becomes FIELD_ENTRY. The entry
# is reached both from the kernel loader (MPR6 = bank 85) and by the script commands %29/%50 (`jmp $6000`
# with the script buffer bank in MPR6), so bank 85 must be mapped before calling the stub there.
FIELD_ENTRY = r'''
        lda #$85
        tam #$40
        jsr STUB
'''

FONTLOAD = r'''
        lda #lo(desc)
        sta $10
        lda #hi(desc)
        sta $11
        lda #FONTBANK
        sta $fa
        jsr $403c
        cla
        jsr $4054
        jmp $404e
desc:   .db SEC_HI, SEC_LO, NSEC
'''


def batm():
    """Bit t (t = trail - $4F of a fullwidth SJIS $82xx digit/letter): it is read with a batchim."""
    import namegrid
    bits = 0
    for t in range(43):
        c = 0x4F + t
        ch = chr(0x30 + t) if t < 10 else (chr(0x41 + c - 0x60) if 0x60 <= c <= 0x79 else '')
        if ch and namegrid.batchim(ch):
            bits |= 1 << t
    return bytes(bits >> (8 * k) & 0xFF for k in range(6))


def _db(b):
    return ''.join('        .db ' + ', '.join(f'${x:02x}' for x in b[i:i + 16]) + '\n' for i in range(0, len(b), 16))


def name_tables(ntabs):
    """Bytes of the particle/batchim tables placed outside the code (ntabs = (extn, ptab))."""
    return bytes(ntabs[1]) + batm()


def _tabs_src(ntabs, at):
    """ntabs None: module without F0/F1 codes (tables unused). at: address of name_tables() bytes, or None
    to put them right after the code."""
    import namegrid
    head = f'EXTBASE = {namegrid.EXTBASE}\n'
    if ntabs is None:
        return head + 'EXTN = 0\nPTAB = 0\n', ''
    extn, ptab = ntabs
    if at is not None:
        return head + f'EXTN = {extn}\nPTAB = ${at:04x}\nBATM = ${at + len(ptab):04x}\n', ''
    return head + f'EXTN = {extn}\n', 'PTAB:\n' + _db(ptab) + 'BATM:\n' + _db(batm())


# -> A = bank offset, $fd = address high byte of the first glyph region of the scene
SCENE_FIXED = '''lda #$c0
        sta $fd
        lda #1
'''
SCENE_TABLE = '''lda $2e04
        asl a
        tax
        lda scn+1,x
        sta $fd
        lda scn,x
'''


def render_src(glyph9e, gregions, scenes, ntabs=None, tabs_at=None):
    """gregions: [(n_glyphs, bank or 0, cpu_addr)] module-global regions in slot order ('r1data' as cpu_addr
    means right after this code); scenes: [(bank offset from $22da, address high byte)] of the first local glyph
    region of scene 0, 1, ... or None: bank offset 1 at $C000."""
    g = ''
    for n, bank, ad in gregions:
        while n > 0:
            k = min(n, 255)
            lo, hi = ('lo(r1data)', 'hi(r1data)') if ad == 'r1data' else (f'${ad & 0xff:02x}', f'${ad >> 8:02x}')
            g += f'        .db {k}, ${bank:02x}, {lo}, {hi}\n'
            n -= k
            if n and ad == 'r1data':
                raise ValueError('r1data region must be < 256 glyphs')
            if n:
                ad += k * 16
    g += '        .db 0, $00, $00, $00\n'
    tab = 'scn:\n' + _db(b''.join(bytes(x) for x in scenes)) if scenes else ''
    head, tabs = _tabs_src(ntabs, tabs_at)
    render = RENDER.replace('SCENE_REGION\n', SCENE_TABLE if scenes else SCENE_FIXED)
    if ntabs is None:   # no F1 codes and no BATM table here: skip the batchim bookkeeping for BIOS glyphs
        a = render.index('nh_flag:\n')
        render = render[:a] + 'nh_flag:\n' + render[render.index('not_h:  lda #1\n'):]
    return f'GLYPH9E = ${glyph9e:04x}\n' + head + render + tabs + 'gtab:\n' + g + tab + 'r1data:\n'


# ---- battle module (139) -------------------------------------------------------------------------
# Battle: the hook replaces $8BC6-$8BEF (zero $22E2-5, BIOS args, jsr $e060). The non-Hangul path of the
# renderer does that setup itself so the trampoline only needs the BIOS call. Local slots (>= LBASE)
# are per battle: the glyph block lives in the battle message bank ($22da + LBANKOFF, mapped at $C000)
# at the address stored in that bank at LPTR.
BATTLE_NOT_H = r'''not_h:  stz $22e2
        stz $22e3
        stz $22e4
        stz $22e5
        lda $20
        sta $f8
        lda $21
        sta $f9
        lda #$e6
        sta $fa
        lda #$22
        sta $fb
        lda #1
        rts
'''
BATTLE_LOCAL = r'''local:  sec
        sbc #hi(LBASE)
        sta v_nh
        lda $22da
        clc
        adc #LBANKOFF
        tam #$40
        lda LPTR
        sta v_bl
        lda LPTR+1
        sta v_bh
'''
BATTLE_TRAMPOLINE = r'''
        php
        sei
        tma #$04
        pha
        lda #CODEBANK
        tam #$04
        jsr RENDER
        tax
        pla
        tam #$04
        plp
        txa
        beq POST
        lda #$01
        sta $ff
        jsr $e060
        and #$ff
        beq POST
        jmp ERR
'''
BATTLE_FONTLOAD = r'''
        tma #$40
        pha
        lda #FONTBANK
        tam #$40
        lda #lo(desc)
        sta $10
        lda #hi(desc)
        sta $11
        lda #lo(DEST)
        sta $fa
        lda #hi(DEST)
        sta $fb
        jsr $403f
        pla
        tam #$40
        lda $22e0
        rts
desc:   .db SEC_HI, SEC_LO, NSEC
'''


def battle_render_src(glyph9e, gregions, lbankoff, lptr, ntabs=None, tabs_at=None):
    src = render_src(glyph9e, gregions, None, ntabs, tabs_at)
    # no room for the digit/letter batchim table in battle: a BIOS glyph counts as "no batchim"
    a = src.index('nh_flag:\n')
    b = src.index('not_h:  lda #1\n')
    src = src[:a] + 'nh_flag:\n        stz v_bat\n' + src[b:]
    src = src.replace('BATM:\n' + _db(batm()), '')
    a = src.index('not_h:  lda #1\n        rts\n')
    src = src[:a] + BATTLE_NOT_H + src[a + len('not_h:  lda #1\n        rts\n'):]
    a = src.index('local:  sec')
    b = src.index('; ---- glyph address')
    src = src[:a] + BATTLE_LOCAL + src[b:]
    return f'LBANKOFF = ${lbankoff:02x}\nLPTR = ${lptr:04x}\n' + src


# ---- in-place hook for the "name-printer" family (module A name entry, world map 82, BRAM warning 399):
# the 30-byte BIOS setup+call is replaced by a trampoline of exactly 30 bytes; the renderer's non-Hangul
# path sets up the BIOS arguments itself so the trampoline only has to call $e060.
PRINTER_NOT_H = r'''not_h:  lda $20
        sta $f8
        lda $21
        sta $f9
        lda #$e2
        sta $fa
        lda #$22
        sta $fb
        lda #1
        sta $ff
        rts
'''

SITE_TRAMPOLINE = r'''
        php
        sei
        tma #$04
        pha
        lda #CODEBANK
        tam #$04
        jsr RENDER
        tax
        pla
        tam #$04
        plp
        txa
        beq POST
        jsr $e060
        and #$ff
        beq POST
        jmp ERR
POST:
'''


def printer_render_src(gregions, glyph9e=0x22E2, not_h=None, ntabs=None):
    src = render_src(glyph9e, gregions, None, ntabs)
    old = 'not_h:  lda #1\n        rts\n'
    a = src.index(old)
    return src[:a] + (not_h or PRINTER_NOT_H) + src[a + len(old):]
