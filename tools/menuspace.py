"""Menu list printer (B $741A, A copy): a space after an odd number of 12px cells.

The list printer (equipment/item names in the status, equip and tool menus) skips 0x20 by only
moving the BAT column ($67) one tile; the 12px cell parity ($65) and the glyph tile address ($62)
stay, so after an odd cell the next glyph is composed into the half-cell of the space and drawn twice
(Japanese names have no spaces, Korean names often do: "아이언 실드").
Patch (same 10 bytes in place): at an odd cell draw the space as a blank glyph through the normal
character path ($7499 → SJIS 8140), at an even cell keep the original one-tile skip.
"""
SEC = 2048
LOOP = bytes.fromhex('b240f044c920f036c95cf00dc921f00520')   # $744D: lda ($40) / beq / cmp #$20 / beq skip ...
SKIP = bytes.fromhex('e667e640d002e64180b8')                 # $748B: inc $67 / inc $40 ... / bra loop
MODS = {'B': 34, 'A': 58}


def build(t2):
    rep = []
    for mod, sec in MODS.items():
        base = sec * SEC
        m = bytes(t2[base:base + 0xC000])
        i = m.find(LOOP)
        assert i >= 0 and m.find(LOOP, i + 1) < 0, mod
        skip, draw, adv = i + 0x3E, i + 0x10, i + 0x25          # $748B, $745D (jsr $7499 / bra loop), $7472
        assert m[skip:skip + len(SKIP)] == SKIP and m[draw] == 0x20 and m[adv:adv + 2] == b'\xe6\x40', mod
        new = bytes([0x8F, 0x65, (draw - (skip + 3)) & 0xFF,      # bbs0 $65,draw
                     0xE6, 0x67,                                  # inc $67
                     0x80, (adv - (skip + 7)) & 0xFF])            # bra adv (inc $40; parity even → loop)
        t2[base + skip:base + skip + len(SKIP)] = new + b'\xea' * (len(SKIP) - len(new))
        rep.append(f'{mod} ${0x6000 + skip:04X}')
    return 'menu list space fix: ' + ', '.join(rep)
