"""Battle text: message pieces (battle data bank $22da+$0B, mapped at $C000) and module 139 name lists.

Piece header (words at $C000): [1] = $C010 message pointer table (accessed via $C002), [5] = enemy name
list ($C00A, 0-terminated, indexed by skip count), [6] = end of the name list (next data).
Battle text bytes: 00 end, 5C newline, 40 wait, 24 op .. escape (length per op from the module table at
$8406), 25 xx two-byte tag (25 FF = speech prefix), 20 space, A1-DD kana (1 byte), others 2-byte SJIS.
"""
import os
import sys
import json
import hashlib

sys.path.insert(0, os.path.dirname(__file__))
from strtab import token as _token, fix_dakuten

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MOD_SEC = 139
ESC24 = bytes.fromhex('03030301020303030303020201')  # bytes after the op, per op
PIECE = 0x2000
# module 139 list: party names / items / spells / commands, 0-terminated, addressed by base + skip
MLIST = dict(start=0x9A82, end=0x9C9A, kata=True,
             bases=[(0x861E, 0x8620, 0x9A82), (0x1C969, 0x1C96D, 0x9A82),
                    (0x8467, 0x846B, 0x9A99), (0x84F6, 0x84FA, 0x9A99), (0x1C859, 0x1C85D, 0x9A99),
                    (0x850D, 0x8511, 0x9B58), (0x1CB9C, 0x1CBA0, 0x9B58),
                    (0x1C4F4, 0x1C4F8, 0x9BFB)])


def tok(b, i, kata):
    c = b[i]
    if c == 0x24:
        n = 1 + ESC24[b[i + 1]]
        return '{$' + b[i + 1:i + n].hex() + '}', n
    if c == 0x25:
        return '{%' + b[i + 1:i + 2].hex() + '}', 2
    if c == 0x0D:
        return '{r}', 1
    return _token(b, i, kata)


def dec(b, i, kata=False):
    """-> (text, index after terminator)."""
    out = []
    while b[i]:
        t, n = tok(b, i, kata)
        out.append(t)
        i += n
    return fix_dakuten(''.join(out)), i + 1


def dec_msg(b, i):
    """A message; a 25 FF message is a list of alternatives (each but the last starts with 24 0C),
    returned joined with '{/}' (= 00 between alternatives)."""
    if b[i] == 0x25 and b[i + 1] == 0xFF:
        alts = []
        j = i + 2
        while True:
            s, k = dec(b, j)
            alts.append(s)
            more = b[j] == 0x24 and b[j + 1] == 0x0C
            j = k
            if not more:
                break
        return '{%ff}' + '{/}'.join(alts), j
    return dec(b, i)


def pieces(t2):
    out = []
    for s in range(len(t2) // 2048):
        d = t2[s * 2048:s * 2048 + 16]
        w = [d[2 * k] | d[2 * k + 1] << 8 for k in range(8)]
        if w[1] == 0xC010 and all(0xC010 <= x < 0xE000 for x in w):
            out.append(s)
    return out


def parse(p):
    W = lambda a: p[a - 0xC000] | p[a - 0xC000 + 1] << 8
    hdr = [W(0xC000 + 2 * k) for k in range(8)]
    ptrs = []
    a = 0xC010
    while True:
        lim = min([x for x in ptrs if x] or [0xE000])
        if a >= lim:
            break
        ptrs.append(W(a))
        a += 2
    msgs = {}
    for x in ptrs:
        if x and x not in msgs:
            s, e = dec_msg(p, x - 0xC000)
            msgs[x] = (s, e + 0xC000 - x)
    names = []
    i = hdr[5] - 0xC000
    while i < hdr[6] - 0xC000:
        s, j = dec(p, i, True)
        names.append(s)
        i = j
    return dict(hdr=hdr, ptrs=ptrs, table_end=a, msgs=msgs, names=names)


def mlist(m):
    out, i = [], MLIST['start'] - 0x6000
    while i < MLIST['end'] - 0x6000:
        s, j = dec(m, i, True)
        out.append((i + 0x6000, s))
        i = j
    return out


def extract(t2):
    seen_m, seen_n = {}, {}
    groups = {}
    for s in pieces(t2):
        h = hashlib.md5(t2[s * 2048:s * 2048 + PIECE]).hexdigest()
        groups.setdefault(h, []).append(s)
    for h, secs in groups.items():
        pr = parse(t2[secs[0] * 2048:secs[0] * 2048 + PIECE])
        for x in sorted(pr['msgs']):
            seen_m.setdefault(pr['msgs'][x][0], len(seen_m))
        for n in pr['names']:
            seen_n.setdefault(n, len(seen_n))
    m = t2[MOD_SEC * 2048:(MOD_SEC + 24) * 2048]
    return dict(messages=list(seen_m), enemies=list(seen_n), module=[s for _, s in mlist(m)])


if __name__ == '__main__':
    t2 = open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read()
    d = extract(t2)
    json.dump(d, open(os.path.join(ROOT, 'trans/battle/ja.json'), 'w'), ensure_ascii=False, indent=1)
    print({k: len(v) for k, v in d.items()})


# ---- build ---------------------------------------------------------------------------------------
GLYPH9E = 0x8F9C
TRAMP, POST, ERR = 0x8BC6, 0x8BF0, 0x8D25
KANA_TABLES = (0x8EA8, 0x8F22)
CODE = (0x86, 0x0C4F, 0x0E80)    # render code + R1 glyphs, bank 86 (mapped at $4000 while rendering)
LBANKOFF, LPTR = 0x0B, 0xDFFE    # per-battle glyph block address stored at the end of the message bank
R0 = (0x80, 0xD000, 256)         # CD RAM 80:1000 = the field module's R0, still resident in battle (shared slots)
EXTRA = [(0x86, 0x09B8, 272), (0x86, 0x0FB9, 135), (0x86, 0x1200, 64),
         (0x87, 0x1180, 128), (0x87, 0x137E, 131), (0x87, 0x15C0, 64), (0x87, 0x17BE, 67),
         (0x87, 0x1C80, 384), (0x87, 0x1E7E, 386)]  # 87:18B0, 87:1AAF are used (taint test)


def load_ko():
    ko = json.load(open(os.path.join(ROOT, 'trans/battle/ko.json')))
    m = {i['ja']: i['ko'] for i in ko['messages']}
    e = {i['ja']: i['ko'] for i in ko['enemies']}
    c = {i['ja']: i['ko'] for i in ko['commands']}
    return m, e, c


def module_ko(t2):
    from strtab import load_names
    names = load_names()
    _, _, cmds = load_ko()
    m = t2[MOD_SEC * 2048:(MOD_SEC + 24) * 2048]
    return [(a, s, '' if not s else names.get(s) or cmds[s]) for a, s in mlist(m)]


def party_names(t2):
    """Korean party names (module list entries before the item names); t2 = original module 139."""
    return [k for a, _, k in module_ko(t2) if MLIST['start'] < a < 0x9A99]


def hchars(texts):
    return {ch for t in texts for ch in t if 0xAC00 <= ord(ch) <= 0xD7A3}


def all_chars(t2):
    """Every Hangul syllable battle can display (used to order the shared field R0 slots)."""
    msgs_ko, en_ko, _ = load_ko()
    return hchars(msgs_ko.values()) | hchars(en_ko.values()) | module_chars(t2)


# result window: party name + this text, replaced in place (the next strings follow directly).
# Six cells at most, padded with the terminator: the tiles after the sixth cell are the digits'
RESULT = (0x87FA, 'の修得経験値', ' 획득경험치')


def module_chars(t2):
    return hchars(k for _, _, k in module_ko(t2)) | hchars([RESULT[2]])


def r0_key(t2):
    """Sort key for the shared field R0 slots: battle syllables that every battle piece needs (module
    lists, enemy names) first, then by the number of piece variants that use them."""
    msgs_ko, en_ko, _ = load_ko()
    allc = all_chars(t2)
    modglobal = module_chars(t2) | hchars(en_ko.values())
    count = {}
    for h, secs in variants(t2).items():
        pr = parse(t2[secs[0] * 2048:secs[0] * 2048 + PIECE])
        for c in hchars(msgs_ko[s] for s, _ in pr['msgs'].values()):
            count[c] = count.get(c, 0) + 1
    return lambda c: (c not in allc, c not in modglobal, -count.get(c, 0))


def variants(t2):
    g = {}
    for s in pieces(t2):
        g.setdefault(hashlib.md5(t2[s * 2048:s * 2048 + PIECE]).hexdigest(), []).append(s)
    return g


def enc_msg(enc, s):
    if s.startswith('{%ff}'):
        return b'\x25\xff' + b''.join(enc.text(a) + b'\0' for a in s[5:].split('{/}'))
    return enc.text(s) + b'\0'


def gregions(nr1):
    out = [(R0[2], R0[0], R0[1]), (nr1, 0, 'r1data')]
    out += [(n // 16, b, 0xC000 + o) for b, o, n in EXTRA]
    return out


def render_code(nr1, ntabs):
    from hasm import asm
    import hangul
    return asm(hangul.battle_render_src(GLYPH9E, gregions(nr1), LBANKOFF, LPTR, ntabs), 0x4000 + CODE[1])


def layout(ntabs):
    code, lab = render_code(1, ntabs)
    nr1 = (0x4000 + CODE[2] - lab['r1data']) // 16
    assert nr1 >= 0, ('battle render code too big', hex(lab['r1data']))
    code, lab = render_code(nr1, ntabs)
    regs = gregions(nr1)
    return code, lab, regs, sum(n for n, _, _ in regs)


def rewrite_piece(p, enc, local_glyphs, msgs_ko, en_ko):
    p = bytearray(p)
    pr = parse(bytes(p))
    lo = min(pr['msgs'])
    hi = max(x + n for x, (s, n) in pr['msgs'].items())
    tail = 0xC000 + len(bytes(p[:LPTR - 0xC000]).rstrip(b'\0'))
    free = [[lo, hi], [pr['hdr'][5], pr['hdr'][6]], [tail, LPTR]]
    for a, b in free:
        p[a - 0xC000:b - 0xC000] = bytes(b - a)

    def alloc(n, last=False):
        cand = sorted(free, key=lambda r: r[1] - r[0]) if not last else sorted(free, key=lambda r: -(r[1] - r[0]))
        for r in cand:
            if r[1] - r[0] >= n:
                if last:
                    r[1] -= n
                    return r[1]
                a = r[0]
                r[0] += n
                return a
        raise ValueError(f'piece full: need {n}, free {[(hex(a), b - a) for a, b in free]}')
    import glyphs
    gdata = glyphs.pack_glyphs(local_glyphs)
    gaddr = alloc(len(gdata), last=True) if gdata else 0xC000
    p[gaddr - 0xC000:gaddr - 0xC000 + len(gdata)] = gdata
    p[LPTR - 0xC000:LPTR - 0xC000 + 2] = bytes([gaddr & 0xFF, gaddr >> 8])
    names = b''.join(enc.text(en_ko[n]) + b'\0' for n in pr['names'])
    na = alloc(len(names))
    p[na - 0xC000:na - 0xC000 + len(names)] = names
    p[10:12] = bytes([na & 0xFF, na >> 8])
    new = {}
    for x in sorted(pr['msgs'], key=lambda x: -len(msgs_ko[pr['msgs'][x][0]])):
        data = enc_msg(enc, msgs_ko[pr['msgs'][x][0]])
        a = alloc(len(data))
        p[a - 0xC000:a - 0xC000 + len(data)] = data
        new[x] = a
    for k, x in enumerate(pr['ptrs']):
        if x:
            o = 0x10 + 2 * k
            p[o:o + 2] = bytes([new[x] & 0xFF, new[x] >> 8])
    return bytes(p), sum(b - a for a, b in free)


def build(t2, onebyte, field_r0):
    """Patch module 139 and every battle message piece in t2 (bytearray). Returns report string."""
    import glyphs
    from encode import Encoder
    from hasm import asm
    import hangul
    msgs_ko, en_ko, _ = load_ko()
    mk = module_ko(t2)
    party = party_names(t2)
    var = variants(t2)
    vchars = {}
    for h, secs in var.items():
        pr = parse(t2[secs[0] * 2048:secs[0] * 2048 + PIECE])
        vchars[h] = hchars(msgs_ko[s] for s, _ in pr['msgs'].values())
    modglobal = module_chars(t2) | hchars(en_ko.values())
    import namegrid
    n_, p_ = namegrid.tables(onebyte, list(field_r0))
    code, lab, regs, gcap = layout((n_, bytes(len(p_))))
    big = sorted(var, key=lambda h: -len(var[h]))
    fixed = [c for c in field_r0[61:]]
    assert len(field_r0) == R0[2] and all(fixed), 'field R0 must be 256 Hangul slots'
    slots, g2, local = glyphs.plan_module(onebyte, fixed, modglobal, vchars, gcap, prefer=big[:2])
    assert slots[:R0[2]] == list(field_r0)
    code, lab, _, _ = layout(namegrid.tables(onebyte, slots))
    rep = [f'battle: global {len(slots)}/{gcap}, g2 {len(g2)}, local ' +
           ', '.join(f'{var[h][0]}x{len(var[h])}:{len(local[h])}' for h in var)]
    # pieces
    for h, secs in var.items():
        enc = Encoder(glyphs.codes_for(slots, g2 + local[h]), onebyte, particles=True)
        for s in secs:
            newp, left = rewrite_piece(t2[s * 2048:s * 2048 + PIECE], enc, g2 + local[h], msgs_ko, en_ko)
            t2[s * 2048:s * 2048 + PIECE] = newp
        rep.append(f'  piece {secs[0]}: free left {left}')
    # module list
    base = MOD_SEC * 2048
    enc = Encoder(glyphs.codes_for(slots, g2), onebyte, particles=True)
    out = bytearray()
    newaddr = {}
    for a, _, k in mk:
        newaddr[a] = MLIST['start'] + len(out)
        out += enc.text(k) + b'\0'
    size = MLIST['end'] - MLIST['start']
    assert len(out) <= size, ('module list', len(out), size)
    at, ja, ko = base + RESULT[0] - 0x6000, RESULT[1].encode('cp932'), enc.text(RESULT[2])
    assert t2[at:at + len(ja)] == ja and len(ko) <= len(ja), (len(ko), len(ja))
    assert len(RESULT[2]) <= len(RESULT[1]), 'result window text is wider than the original'
    t2[at:at + len(ja)] = ko.ljust(len(ja), b'\0')
    m0 = bytes(t2[base:base + 0xC000])
    t2[base + MLIST['start'] - 0x6000:base + MLIST['end'] - 0x6000] = bytes(out) + bytes(size - len(out))
    npatch = 0
    for tgt in {b[2] for b in MLIST['bases']}:
        lo_, hi_ = tgt & 0xFF, tgt >> 8
        nt = newaddr[tgt]
        for pat, lo_off, hi_off in ((bytes([0xA9, lo_, 0x85, 0x20, 0xA9, hi_, 0x85, 0x21]), 1, 5),
                                    (bytes([0xA9, lo_, 0x85, 0x60, 0xA9, hi_, 0x85, 0x61]), 1, 5),
                                    (bytes([0xA9, lo_, 0xA0, hi_]), 1, 3)):
            i = m0.find(pat)
            while i >= 0:
                t2[base + i + lo_off] = nt & 0xFF
                t2[base + i + hi_off] = nt >> 8
                npatch += 1
                i = m0.find(pat, i + 1)
    assert npatch == len(MLIST['bases']), npatch
    import tiny
    rep.append(tiny.build(t2, onebyte, enc, party))
    # glyph regions
    pos = 0
    for n, bank, ad in regs:
        data = glyphs.pack_glyphs(slots[pos:pos + n])
        data += bytes(n * 16 - len(data))
        pos += n
        if bank == R0[0]:
            pass
        elif ad == 'r1data':
            o = (CODE[0] - 0x82) * 0x2000 + lab['r1data'] - 0x4000
            assert not any(t2[base + o:base + o + len(data)])
            t2[base + o:base + o + len(data)] = data
        else:
            o = (bank - 0x82) * 0x2000 + ad - 0xC000
            assert not any(t2[base + o:base + o + len(data)]), hex(o)
            t2[base + o:base + o + len(data)] = data
    o = (CODE[0] - 0x82) * 0x2000 + CODE[1]
    assert not any(t2[base + o:base + o + len(code)])
    t2[base + o:base + o + len(code)] = code
    tr, _ = asm(f'CODEBANK = ${CODE[0]:02x}\nRENDER = ${lab["render"]:04x}\nPOST = ${POST:04x}\nERR = ${ERR:04x}\n'
                + hangul.BATTLE_TRAMPOLINE, TRAMP)
    assert len(tr) <= POST - TRAMP
    t2[base + TRAMP - 0x6000:base + POST - 0x6000] = tr + b'\xea' * (POST - TRAMP - len(tr))
    from encode import onebyte_entry
    from build import kana_tables
    kt = kana_tables(onebyte)
    for tab in KANA_TABLES:
        t2[base + tab - 0x6000:base + tab - 0x6000 + len(kt)] = kt
    return '\n'.join(rep)
