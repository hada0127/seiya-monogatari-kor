"""Build the Korean disc image: output/seiya_kor.iso + .cue.

Track 2 (data) user sectors are patched in memory, then written into both data tracks
(track 32 is a mirror of track 2 and is extended to the full track-2 length).
See docs/DESIGN.md for the memory layout.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
import cdimg
import glyphs
import hangul
import strtab
import battle
import namescr
import narrname
import saveui
import menufont
import menulabel
import menuspace
import money
import cfgmenu
import loose
import narr
import minimods
import ending
from encode import Encoder, is_hangul, load_onebyte, onebyte_entry
import namegrid
from hasm import asm
from repack import pack_chars, pack_context, repack

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ORIG = os.path.join(ROOT, 'original/seiya.iso')
OUT = os.path.join(ROOT, 'output/seiya_kor.iso')
T2_OFF, T2_LBA, T2_SECS = 9800784, 4392, 21016
T32_OFF, T32_LBA, T32_SECS = 653411472, 278411, 20867
SEC = 2048
FONT_SEC = 20866           # 4 sectors in the zero tail of track 2 (track 32 is extended to match)
CODE_ORG = 0x4000 + 0x11E8  # free tail of bank 86 in modules A and B (mapped at $4000 while rendering)
SCENE0, SCENE_STRIDE, NSCENES = 1323, 88, 45
PROLOGUE_PKG = 1239
SHARED_PACK = 1311

MODULES = {
    # field. Global glyph regions (slot order): R0 = CD RAM bank 80:1000 (zero/unused in the field), loaded
    # from FONT_SEC by a stub run at module entry (stub in the free tail of bank 85; NOT at $778B-$780A,
    # that is a zero table the text renderer ORs into the glyph planes); R1 = bank 86 after our code;
    # then the free tails of banks 85 and 87 (zero in the image and at run time).
    'B': dict(sec=34, tramp=0x7591, post=0x75B4, err=0x76F9, glyph9e=0x774C, tables=(0x780B, 0x7885),
              fontload=(0x80, 0xD000, 0x1000), stub=0xDE80,
              gregions=[(256, 0x80, 0xD000), 'r1', (22, 0x85, 0xDEA0), (16, 0x87, 0xDF00)],
              # scenes 19/21 (1-based 20/22) keep data in bank 69: their local glyphs go into the free
              # tail of the main script pack's bank (6D) after the original pack end
              exc=[(20, 5, 0xC440, 0xE000 - 0xC440), (22, 5, 0xD330, 0xE000 - 0xD330)]),
              # (scene 1-based, bank offset from $22da, cpu addr, bytes)
    # prologue: R0 = bank 85 tail inside the module image, R1 = bank 86 after our code
    # name-entry screen has its own 16x16 printer in bank 85 (kana tables $C499/$C513, BIOS call at
    # $C286-$C2A3), hooked in place (hangul.SITE_TRAMPOLINE; A's renderer sets up the BIOS args itself).
    'A': dict(sec=58, tramp=0x7328, post=0x734B, err=0x7494, glyph9e=0x74E7, tables=(0x75A6, 0x7620, 0xC499, 0xC513),
              gregions=[((0x2000 - 0x0FC0) // 16, 0x85, 0xCFC0), 'r1'], exc=[], hooks=[0xC286]),  # $CF20-: namescr.EXT_CODE
}


def mod_off(addr=None, bank=None, off=None):
    if bank is not None:
        return (bank - 0x82) * 0x2000 + off
    return addr - 0x6000


def put(img, at, data, expect_zero=False):
    if expect_zero and any(img[at:at + len(data)]):
        raise ValueError(f'target not free at {at:x}')
    img[at:at + len(data)] = data


def exc_entries(m):
    """Split byte regions into renderer table entries of at most 255 glyphs."""
    out = []
    for sc, bo, ad, nb in m['exc']:
        n = nb // glyphs.GSIZE
        while n:
            k = min(n, 255)
            out.append((sc, bo, ad, k))
            ad += k * glyphs.GSIZE
            n -= k
    return out


def gregions(m, nr1):
    return [(nr1, 0, 'r1data') if g == 'r1' else g for g in m['gregions']]


def render_code(m, nr1=0, ntabs=None):
    if m.get('hooks'):
        src = hangul.printer_render_src(gregions(m, nr1), m['glyph9e'], exc_entries(m), ntabs=ntabs)
    else:
        src = hangul.render_src(m['glyph9e'], gregions(m, nr1), exc_entries(m), ntabs)
    return asm(src, CODE_ORG)


def dummy_ntabs(onebyte):
    """Name tables of the right size (for sizing the code before the glyph slots are planned)."""
    n, ptab = namegrid.tables(onebyte, list(onebyte) + namegrid.shared_chars(onebyte))
    return n, bytes(len(ptab))


def layout(m, ntabs):
    """-> (code, labels, global regions with R1 resolved, gcap)."""
    code, labels = render_code(m, 1, ntabs)
    nr1 = min(255, (0x6000 - labels['r1data']) // glyphs.GSIZE)
    code, labels = render_code(m, nr1, ntabs)
    regs = gregions(m, nr1)
    gcap = sum(n for n, _, _ in regs)
    assert gcap <= glyphs.LBASE, gcap
    return code, labels, regs, gcap


def name_chars():
    """Syllables of the speaker-name messages of pack 1311 (the part of it module A displays)."""
    import json
    d = json.load(open(os.path.join(ROOT, 'trans/ko/01311_00.json')))
    return sorted({c for m in d['msgs'] if '{%0407}' in m['ko'] for c in m['ko'] if 0xAC00 <= ord(c) <= 0xD7A3})


def kana_tables(onebyte):
    """Kana-table entries of the one-byte codes: alias F0 (4i+1) for syllables (F0 4i+2/4i+3 = the code
    followed by DE/DF, the extra name syllables of tools/namegrid.py), SJIS for punctuation."""
    t = b''.join(bytes([0xF0, 4 * i + 1]) if is_hangul(c) else onebyte_entry(i, c) for i, c in enumerate(onebyte))
    assert len(t) <= 61 * 2
    return t


def scene_pkg(k):
    return PROLOGUE_PKG if k == 'A' else SCENE0 + SCENE_STRIDE * k


def build_image(t2):
    onebyte = load_onebyte()
    pc = pack_chars(t2)
    # A (prologue) shows its own packs plus the speaker names of the resident pack 1311; B (field) shows
    # everything else, including all of 1311 and the module string tables.
    names1311 = namegrid.shared_chars(onebyte)
    names1311 += [c for c in name_chars() if c not in names1311]
    dn = dummy_ntabs(onebyte)
    a_chars = set().union(*(c for sec, c in pc.items() if pack_context(sec) == 'A' and sec != SHARED_PACK)) | saveui.chars() | strtab.chars('A')
    b_scene = {}
    for sec, c in pc.items():
        k = pack_context(sec)
        if k != 'A':
            b_scene.setdefault(k, set()).update(c)
    for k, c in loose.chars(t2).items():
        (a_chars if k == 'A' else b_scene.setdefault(k, set())).update(c)
    for k in range(NSCENES):  # every scene needs the module-global overflow glyphs
        b_scene.setdefault(k, set())
    b_global = set(pc[SHARED_PACK]) | strtab.chars('B') | saveui.chars() | cfgmenu.chars()
    small = [sc - 1 for sc, _, _, nb in MODULES['B']['exc'] if nb // glyphs.GSIZE < 300]
    plans = {}
    for name, m in MODULES.items():
        code, labels, regs, gcap = layout(m, dn)
        if name == 'A':
            plan = glyphs.plan_module(onebyte, names1311, set(), {'A': a_chars}, gcap)
        else:
            plan = glyphs.plan_module(onebyte, names1311, b_global, b_scene, gcap, prefer=small)
        slots, g2, local = plan
        plans[name] = (slots, g2, local, regs)
        print(f'{name}: global {len(slots)}/{gcap}, g2 {len(g2)}, max local+g2 '
              f'{max((len(g2) + len(v) for v in local.values()), default=0)}')
    n = 61 + len([c for c in names1311 if c not in plans['A'][0][:61]])
    assert plans['A'][0][:n] == plans['B'][0][:n]
    # battle shares B's R0 (slots < 256, resident at 80:1000): put battle syllables first among B's other
    # global slots (B's capacity is unchanged, only the order within its global set)
    sl = plans['B'][0]
    sl[n:] = sorted(sl[n:], key=battle.r0_key(t2))

    def enc(name, k=None):
        slots, g2, local, _ = plans[name]
        return Encoder(glyphs.codes_for(slots, g2 + local.get(k, [])), onebyte, particles=True)

    def enc_for_sec(sec):
        k = pack_context(sec)
        if sec == SHARED_PACK:
            return enc('B')
        return enc('A', 'A') if k == 'A' else enc('B', k)

    orig0 = bytes(t2)
    report = repack(t2, enc_for_sec)
    print(loose.build(t2, orig0, enc_for_sec))
    strtab.apply(t2, 'B', enc('B'))
    strtab.apply(t2, 'A', enc('A', 'A'))
    print(saveui.build(t2, {'A': enc('A', 'A'), 'B': enc('B')}))
    print(cfgmenu.build(t2, enc('B')))
    kt = kana_tables(onebyte)
    for name, m in MODULES.items():
        slots, g2, local, regs = plans[name]
        base = m['sec'] * SEC
        code, labels, _, _ = layout(m, namegrid.tables(onebyte, slots))
        put(t2, base + mod_off(bank=0x86, off=CODE_ORG - 0x4000), code, expect_zero=True)
        pos = 0
        for n, bank, ad in regs:
            data = glyphs.pack_glyphs(slots[pos:pos + n])
            pos += n
            if ad == 'r1data':
                at = base + mod_off(bank=0x86, off=labels['r1data'] - 0x4000)
                put(t2, at, data, expect_zero=True)
            elif name == 'B' and bank == m['fontload'][0]:
                fb, faddr, fsize = m['fontload']
                assert ad == faddr and len(data) <= fsize
                put(t2, FONT_SEC * SEC, bytes(faddr - 0xC000) + data + bytes(fsize - len(data)), expect_zero=True)
            else:
                put(t2, base + mod_off(bank=bank, off=ad - 0xC000), data, expect_zero=True)
        src = (f'CODEBANK = $86\nRENDER = ${labels["render"]:04x}\nPOST = ${m["post"]:04x}\n'
               f'ERR = ${m["err"]:04x}\n' + hangul.TRAMPOLINE)
        t, _ = asm(src, m['tramp'])
        assert len(t) <= m['post'] - m['tramp']
        put(t2, base + mod_off(m['tramp']), t + b'\xea' * (m['post'] - m['tramp'] - len(t)))
        for tab in m['tables']:
            put(t2, base + mod_off(tab), kt)
        for h in m.get('hooks', []):
            put(t2, base + mod_off(h), minimods.site_hook(t2[base + mod_off(h):base + mod_off(h) + 30], h,
                                                          labels['render']))
        # scene-local glyph blocks: g2 (module-global overflow) first, then the scene's own glyphs
        regions = {}
        for sc, bo, ad, nb in m['exc']:
            regions.setdefault(sc - 1, []).append((bo, ad, nb))
        for k, chars in local.items():
            data = glyphs.pack_glyphs(g2 + chars)
            pos = 0
            for bo, ad, nb in regions.get(k, [(1, 0xC000, 0x2000)]):
                part = data[pos:pos + nb // glyphs.GSIZE * glyphs.GSIZE]
                put(t2, scene_pkg(k) * SEC + bo * 0x2000 + (ad - 0xC000), part, expect_zero=True)
                pos += len(part)
            assert pos == len(data), (name, k, len(data), pos)
    # field module: load R0 into bank 80:1000 at module entry
    bsec = MODULES['B']['sec'] * SEC
    src = f'FONTBANK = ${MODULES["B"]["fontload"][0]:02x}\nNSEC = 4\nSEC_HI = ${FONT_SEC >> 8:02x}\nSEC_LO = ${FONT_SEC & 0xff:02x}\n' + hangul.FONTLOAD
    stub = MODULES['B']['stub']
    fl, _ = asm(src, stub)
    assert stub + len(fl) <= 0xE000
    put(t2, bsec + mod_off(stub), fl, expect_zero=True)
    assert t2[bsec:bsec + 4] == bytes.fromhex('62205440')
    put(t2, bsec, bytes([0x20, stub & 0xFF, stub >> 8, 0xEA]))
    print(battle.build(t2, onebyte, plans['B'][0][:256]))
    orig = open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read()
    print(namescr.build(t2, onebyte, orig)[0])
    print(narrname.build(t2, onebyte, orig))
    print(narr.build(t2, orig))
    print(money.build(t2, orig))
    party = battle.party_names(orig)
    mencs = {'A': enc('A', 'A'), 'B': enc('B')}
    print(menufont.build(t2, orig, onebyte, mencs, party, menulabel.plan(orig, onebyte, party)[1]))
    print(menulabel.build(t2, orig, onebyte, party, mencs))
    print(menuspace.build(t2))
    print(minimods.build(t2, onebyte))
    print(ending.build(t2))
    return report


def write_bin(t2_new):
    orig = open(ORIG, 'rb')
    t2_old = bytearray()
    for i in range(T2_SECS):
        orig.seek(T2_OFF + i * 2352 + 16)
        t2_old += orig.read(SEC)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    if os.path.exists(OUT):
        os.remove(OUT)
    subprocess.run(['cp', '-c', ORIG, OUT], check=True)
    out = open(OUT, 'r+b')
    changed = [i for i in range(T2_SECS) if t2_new[i * SEC:(i + 1) * SEC] != t2_old[i * SEC:(i + 1) * SEC]]
    for i in changed:
        user = bytes(t2_new[i * SEC:(i + 1) * SEC])
        out.seek(T2_OFF + i * 2352)
        out.write(cdimg.make_sector(T2_LBA + i, user))
        if i < T32_SECS:
            out.seek(T32_OFF + i * 2352)
            out.write(cdimg.make_sector(T32_LBA + i, user))
    out.seek(T32_OFF + T32_SECS * 2352)
    for i in range(T32_SECS, T2_SECS):
        out.write(cdimg.make_sector(T32_LBA + i, bytes(t2_new[i * SEC:(i + 1) * SEC])))
    out.close()
    cue = open(os.path.join(ROOT, 'original/seiya.cue')).read().replace('"seiya.iso"', '"seiya_kor.iso"')
    open(OUT[:-4] + '.cue', 'w').write(cue)
    return changed


def extract_t2():
    """temp/track02.bin = user data of track 2 of the original image (input of every tool)."""
    p = os.path.join(ROOT, 'temp/track02.bin')
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        f = open(ORIG, 'rb')
        data = bytearray()
        for i in range(T2_SECS):
            f.seek(T2_OFF + i * 2352 + 16)
            data += f.read(SEC)
        open(p, 'wb').write(data)


if __name__ == '__main__':
    extract_t2()
    t2 = bytearray(open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read())
    assert len(t2) == T2_SECS * SEC
    rep = build_image(t2)
    open(os.path.join(ROOT, 'temp/track02_kor.bin'), 'wb').write(t2)
    ch = write_bin(t2)
    print('packs', len(rep), 'changed sectors', len(ch), '->', OUT)
