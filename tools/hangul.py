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
        bne r_h
        lda $20
        cmp #$9e
        bne r_h
        tii GLYPH9E, BUF, $0020
        cla
        rts
not_h:  lda #1
        rts
r_h:    lda $21
        sec
        sbc #$e0
        bcc not_h
        cmp #4
        bcs not_h
        sta v_li
        ldx $20
        beq not_h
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
        lda $fc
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
; ---- scene-local slots: exc entries [scene, bank offset from $22da, addr lo, addr hi, count (0 = no limit)]
local:  sec
        sbc #hi(LBASE)
        sta v_nh
        clx
lsrch:  lda exc,x
        beq lfound
        cmp $2e04
        beq lfound
        inx
        inx
        inx
        inx
        inx
        bra lsrch
lfound: lda exc+4,x
        beq luse
        lda v_nh
        bne lnext
        lda v_nl
        cmp exc+4,x
        bcc luse
lnext:  lda v_nl
        sec
        sbc exc+4,x
        sta v_nl
        lda v_nh
        sbc #0
        sta v_nh
        inx
        inx
        inx
        inx
        inx
        bra lfound
luse:   lda exc+1,x
        clc
        adc $22da
        tam #$40
        lda exc+2,x
        sta v_bl
        lda exc+3,x
        sta v_bh
; ---- glyph address = base + n * 16
mul:    lda v_nl
        sta v_pl
        lda v_nh
        sta v_ph
        asl v_pl
        rol v_ph
        asl v_pl
        rol v_ph
        asl v_pl
        rol v_ph
        asl v_pl
        rol v_ph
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
        ldy #11
        lda ($fc),y
        and #2
        asl a
        asl a
        asl a
        asl a
        asl a
        asl a
        sta v_t
        iny
        lda ($fc),y
        and #2
        asl a
        asl a
        asl a
        asl a
        asl a
        ora v_t
        sta v_t
        iny
        lda ($fc),y
        and #2
        asl a
        asl a
        asl a
        asl a
        ora v_t
        sta BUF+21
        ldx #22
cp3:    stz BUF,x
        inx
        cpx #32
        bne cp3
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

FONTLOAD = r'''
        lda #lo(desc)
        sta $10
        lda #hi(desc)
        sta $11
        lda #FONTBANK
        sta $fa
        jsr $403c
        cla
        jmp $4054
desc:   .db SEC_HI, SEC_LO, NSEC
'''


def render_src(glyph9e, gregions, exc):
    """gregions: [(n_glyphs, bank or 0, cpu_addr)] module-global regions in slot order ('r1data' as cpu_addr
    means right after this code); exc: [(scene_1based, bank_offset_from_$22da, cpu_addr, n_glyphs)] local
    regions for scenes whose bank 69 is taken (a scene's regions consecutive, filled in order); the
    terminator entry is the default: bank 69 at $C000, unlimited."""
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
    tab = ''.join(f'        .db ${sc:02x}, ${bo:02x}, ${ad & 0xff:02x}, ${ad >> 8:02x}, ${n:02x}\n'
                  for sc, bo, ad, n in exc)
    tab += '        .db $00, $01, $00, $c0, $00\n'
    return f'GLYPH9E = ${glyph9e:04x}\n' + RENDER + 'gtab:\n' + g + 'exc:\n' + tab + 'r1data:\n'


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


def battle_render_src(glyph9e, gregions, lbankoff, lptr):
    src = render_src(glyph9e, gregions, [])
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


def printer_render_src(gregions, glyph9e=0x22E2, exc=(), not_h=None):
    src = render_src(glyph9e, gregions, list(exc))
    old = 'not_h:  lda #1\n        rts\n'
    a = src.index(old)
    return src[:a] + (not_h or PRINTER_NOT_H) + src[a + len(old):]
