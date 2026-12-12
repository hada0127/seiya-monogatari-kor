"""Field menu 8px font (hero/party name above HP, numbers, INT/STR...): code → BAT word lookup.

Modules A and B draw menu strings with a small printer ($6FC3 in B) that looks each code up in a
1-byte code table and fetches the BAT word from a word table in bank $22E1 (= $87). The kana tiles
it points at ($0DD–$12E of the menu tile set) are the same disc copies that tools/tiny.py redraws
with Hangul for the battle status box, so the old kana mapping shows wrong or blank glyphs.
The lookup is replaced in place (routine + its code table, packed together) with one that maps
one-byte syllables and the party names' 2-byte codes to tiny's tiles (word table entries
after the 1-byte codes), and turns any unknown code into a space
(the original never advances on an unknown code and would hang on a 2-byte name).
"""
import tiny
from encode import is_hangul
from hasm import asm

SEC = 2048
MENU_OFS = 0xB8          # menu tile = tiny (battle) tile low byte + $B8 (battle tile $126 ア = menu $0DE)
SPACE = 0xA0
SITES = {'B': dict(sec=34, start=0xA912, table=0xA976, words=0xDB52),
         'A': dict(sec=58, start=0xA342, table=0xA3A6, words=0xDAC9)}
TABLE_LEN = 127          # original code table incl. its 0 terminator
EXT_ROOM = 117           # direct codes $80– (routine + words) and TAB2 at the end of the freed name list
                         # (strtab; 119 zero bytes left there in A and B, the first ones stay as terminator)

# codes $80..LIMIT-1 -> words W3[code-$80], no table search ($6FC3 passes every code but 00/0D/24 to the
# lookup, and neither the kept table nor the name codes use $80-$A0)
EXT_SRC = r'''
ext:    cmp #DIRECT0
        bcc back
        cmp #LIMIT
        bcs back
        asl a
        tay
        lda W3,y
        sta $52
        lda W3+1,y
        sta $53
        jmp ADV
back:   jmp ONE2
W3:
'''
DIRECT0 = 0x80
WORD_BANK = 0x87

# one-byte name syllables / extra name syllables / party 2-byte codes -> name font tile k (tools/tiny.py
# order), BAT word = menu tile KTILE0 + k; other codes: the kept original table (words in bank $87)
LOOKUP = r'''
lookup: lda ($50)
        cmp #$e0
        bcc one
        cmp #$e4
        bcs one
        phx
        clx
        ldy #1
l2:     lda TAB2,x
        beq m2
        cmp ($50)
        bne n2
        lda TAB2+1,x
        cmp ($50),y
        beq f2
n2:     inx
        inx
        inx
        bra l2
m2:     plx
        jsr adv
        bra m1
f2:     lda TAB2+2,x
        plx
        jsr adv
        bra wordk
one:    jmp EXT
one2:   cmp #$a1
        bcc kp
        cmp #$a1+NONE
        bcs m1
        sbc #$a0
        sta $52
        ldy #1
        lda ($50),y
        sec
        sbc #$de
        cmp #2
        bcs plain
        sta $53
        lda $52
        asl a
        ora $53
        cmp #NRANK
        bcs mp
        adc #NAME1
        jsr adv
        bra wordk
mp:     jsr adv
        bra m1
plain:  lda $52
        cmp #NAME1
        bcs m1
wordk:  clc
        adc #lo(KTILE0)
        sta $52
        cla
        adc #hi(KTILE0)
        sta $53
        bra adv
kp:     cly
l1:     lda TAB1,y
        beq m1
        cmp ($50)
        beq f1
        iny
        bra l1
m1:     lda #SPACE
        sta $52
        stz $53
        bra adv
f1:     tya
        asl a
        tay
        tma #$40
        pha
        lda $22e1
        tam #$40
        lda WORDS,y
        sta $52
        lda WORDS+1,y
        sta $53
        pla
        tam #$40
adv:    inc $50
        bne r
        inc $51
r:      rts
'''


def _off(addr):
    return addr - 0x6000


def _bank(bank, addr):
    return (bank - 0x82) * 0x2000 + addr - 0xC000


def build(t2, orig, onebyte, encs, names, direct=()):
    """encs: {'A': encoder, 'B': encoder} of the module string tables; names: Korean party names;
    direct: menu tiles of codes $80, $81, ... (tools/menulabel.py)."""
    import strtab
    direct = list(direct)
    assert DIRECT0 + len(direct) <= 0xA1 and all(0 < t < 0x800 for t in direct)
    cmap, pool, _, name1, nrank = tiny.layout(orig, onebyte, names)
    hn = len([c for c in onebyte if is_hangul(c)])
    rep = []
    for mod, s in SITES.items():
        base = s['sec'] * SEC
        m = bytes(orig[base:base + 0xC000])
        assert m[_off(s['start']):_off(s['start']) + 4] == bytes([0xA9, s['table'] & 0xFF, 0x85, 0x24]), mod
        codes = m[_off(s['table']):_off(s['table']) + TABLE_LEN]
        assert codes[-1] == 0 and 0 not in codes[:-1], mod
        wo = _bank(WORD_BANK, s['words'])
        words = [m[wo + 2 * i] | m[wo + 2 * i + 1] << 8 for i in range(TABLE_LEN - 1)]
        assert words[codes.index(0xB1)] == MENU_OFS + 0x26, (mod, hex(words[codes.index(0xB1)]))  # ア
        tab1 = [(c, w) for c, w in zip(codes[:-1], words) if not 0xA1 <= c <= 0xDF]
        assert not any(DIRECT0 <= c < 0xA1 for c, _ in tab1), mod
        enc = encs[mod]
        two = sorted({ch for n in names for ch in n if is_hangul(ch) and ch not in onebyte})
        pairs = b''.join(enc.char(ch) + bytes([cmap[ch] - pool[0]]) for ch in two)
        assert len(pairs) == 3 * len(two), mod
        tabs = bytes(c for c, _ in tab1) + b'\0'
        tab2 = pairs + b'\0'
        wl = [w for _, w in tab1]
        assert 2 * len(wl) <= 0xFF, (mod, len(wl))

        # direct-code routine + its words + TAB2 in the zero tail of the (already rewritten) name list
        lend = next(x['end'] for x in strtab.MODTABS[mod]['sections'] if x['name'] == 'names')
        ext = lend - EXT_ROOM

        def ext_at(adv, one2):
            src = f'DIRECT0 = ${DIRECT0:02x}\nLIMIT = ${DIRECT0 + len(direct):02x}\nADV = ${adv:04x}\nONE2 = ${one2:04x}\n' + EXT_SRC
            return asm(src, ext)[0] + b''.join(bytes([t & 0xFF, t >> 8]) for t in direct)
        t2addr = ext + len(ext_at(0x7000, 0x7000))

        def code_at(t1):
            src = (f'SPACE = ${SPACE:02x}\nNONE = {hn}\nNAME1 = {name1}\nNRANK = {nrank}\n'
                   f'KTILE0 = ${MENU_OFS + pool[0]:04x}\nTAB1 = ${t1:04x}\nTAB2 = ${t2addr:04x}\n'
                   f'WORDS = ${s["words"]:04x}\nEXT = ${ext:04x}\n' + LOOKUP)
            return asm(src, s['start'])
        code, labs = code_at(s['start'] + len(code_at(0x100)[0]))
        blob = code + tabs
        room = s['table'] + TABLE_LEN - s['start']
        assert len(blob) <= room, (mod, len(blob), room)
        t2[base + _off(s['start']):base + _off(s['start']) + room] = blob + bytes(room - len(blob))
        nw = b''.join(bytes([w & 0xFF, w >> 8]) for w in wl)
        t2[base + wo:base + wo + len(nw)] = nw
        xcode = ext_at(labs['adv'], labs['one2']) + tab2
        assert ext + len(xcode) - len(tab2) == t2addr and len(xcode) <= EXT_ROOM, (mod, len(xcode))
        xo = base + _off(ext)
        assert not any(t2[xo - 1:xo + EXT_ROOM]), (mod, 'name list tail not free')   # keeps a terminator
        t2[xo:xo + len(xcode)] = xcode
        rep.append(f'{mod} {len(tab1)}+{len(two)}+{len(direct)} codes, {len(blob)}/{room}+{len(xcode)}/{EXT_ROOM} bytes')
    return 'menu 8px font: ' + ', '.join(rep)
