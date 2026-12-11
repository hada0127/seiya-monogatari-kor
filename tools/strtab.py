"""Non-script string tables: decode original strings and re-encode Korean ones in place.

A table entry in trans/str/<module>.json:
  {"kind": "list", "start": "b097", "end": "b8c6", "kata": true, "bases": [["7129", "712d", 0], ...],
   "items": [{"ja": ..., "ko": ...}, ...]}
  list  = consecutive 0-terminated strings, addressed by base pointer + skip count. Rewritten sequentially;
          every base immediate (lo operand addr, hi operand addr, item index the base points at) is repointed.
  {"kind": "fixed", "kata": false, "items": [{"at": "d91d", "len": 66, "ja": ..., "ko": ...}]}
  fixed = strings referenced by absolute address; rewritten in place, padded with 00 (must fit).
Addresses are CPU addresses in the module image (org $6000).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from jtext import _A, fix_dakuten

ORG = 0x6000
HIRA = [_A[0x75a6 - ORG + 2 * i:0x75a6 - ORG + 2 * i + 2] for i in range(0xde - 0xa1)]
KATA = [_A[0x7620 - ORG + 2 * i:0x7620 - ORG + 2 * i + 2] for i in range(0xde - 0xa1)]
ESC_LEN = {0x69: 3, 0x6A: 2, 0x04: 3, 0x05: 3}


def token(img, i, kata):
    b = img[i]
    if b == 0x20:
        return '　', 1
    if b == 0x5C:
        return '{n}', 1
    if b == 0x40:
        return '{@}', 1
    if 0x2F <= b <= 0x39 or 0x41 <= b <= 0x5A:
        return chr(b), 1
    if 0xA1 <= b <= 0xDD:
        return (KATA if kata else HIRA)[b - 0xA1].decode('cp932'), 1
    if b in (0xDE, 0xDF):
        return '゛゜'[b - 0xDE], 1
    if b == 0x25:
        L = ESC_LEN.get(img[i + 1], 4)
        return '{%' + img[i + 1:i + L].hex() + '}', L
    try:
        return img[i:i + 2].decode('cp932'), 2
    except UnicodeDecodeError:
        return '{%02x%02x}' % (b, img[i + 1]), 2


def decode(img, a, kata, org=ORG):
    """img indexed by CPU address - org. Terminators: 00, %FE, %FF.
    Returns (text, terminator bytes, address after the terminator)."""
    out = []
    i = a - org
    while True:
        if img[i] == 0:
            return fix_dakuten(''.join(out)), b'\0', i + 1 + org
        if img[i] == 0x25 and img[i + 1] in (0xFE, 0xFF):
            return fix_dakuten(''.join(out)), bytes(img[i:i + 2]), i + 2 + org
        t, L = token(img, i, kata)
        out.append(t)
        i += L


def segments(img, a, b, kata, org=ORG):
    out = []
    while a < b:
        s, term, n = decode(img, a, kata, org)
        out.append((a, s, term, n - a))
        a = n
    return out


def list_strings(img, start, end, kata):
    out = []
    a = start
    while a < end:
        s, _, e = decode(img, a, kata)
        out.append((a, s))
        a = e
    return out


# ---- module table definitions -------------------------------------------------------------------
# bank: CPU window the strings are addressed in (org of that bank image); img slice = module bytes.
MODTABS = {
    'B': dict(sec=34, sections=[
        dict(name='names', kind='list', bank=None, start=0xB097, end=0xB8C6, kata=True,
             bases=[(0x712B, 0x712F, 0xB096), (0x7136, 0x713A, 0xB0AD), (0x7141, 0x7145, 0xB71E),
                    (0x1117E, 0x11182, 0xB096), (0xBCA9, 0xBCAD, 0xB0AD), (0xD504, 0xD508, 0xB0AD),
                    (0x117B1, 0x117B5, 0xB0AD),
                    # spells: base = the terminator before サーチ (dialogue escape, magic menu)
                    (0x7265, 0x7269, 0xB67B), (0xD2D9, 0xD2DD, 0xB67B)]),
        dict(name='menu', kind='fixed', bank=None, start=0xD8FC, end=0xD91D, kata=False),
        dict(name='sys1', kind='fixed', bank=None, start=0xD91D, end=0xDB4C, kata=False),
        dict(name='sys2', kind='fixed', bank=None, start=0xDC02, end=0xDE78, kata=False),
        dict(name='desc', kind='ptr', bank=0x86, org=0xC000, table=(0xC004, 0xC138), start=0xC138,
             end=0xCBE8, kata=False),
        dict(name='magic', kind='fixed', bank=0x87, org=0xC000, start=0xD3E3, end=0xD746, kata=False),
    ]),
    # prologue module: byte-identical copies of B's name list (shifted by -$220) and item descriptions;
    # shown by its menu (location box, items). Translations are B's.
    'A': dict(sec=58, ko_from='B', sections=[
        dict(name='names', kind='list', bank=None, start=0xAE77, end=0xB6A6, kata=True,
             bases=[(0x6EC2, 0x6EC6, 0xAE76), (0x6ECD, 0x6ED1, 0xAE8D), (0x6ED8, 0x6EDC, 0xB4FE),
                    (0x6FFC, 0x7000, 0xB45B)]),
        dict(name='desc', kind='ptr', bank=0x86, org=0xC000, table=(0xC004, 0xC138), start=0xC138,
             end=0xCBE8, kata=False),
    ]),
}


def mod_image(t2, mod):
    m = MODTABS[mod]
    return t2[m['sec'] * 2048:m['sec'] * 2048 + 0xC000]


def sect_view(img, sec):
    """(bytes view, org) for a section."""
    if sec.get('bank') is None:
        return img, ORG
    off = (sec['bank'] - 0x82) * 0x2000
    return img[off:off + 0x2000], sec['org']


def extract(t2, mod):
    img = mod_image(t2, mod)
    out = []
    for sec in MODTABS[mod]['sections']:
        v, org = sect_view(img, sec)
        items = []
        for a, s, term, n in segments(v, sec['start'], sec['end'], sec['kata'], org):
            items.append(dict(a=f'{a:04x}', ja=s, budget=n - len(term)))
        out.append(dict(name=sec['name'], kind=sec['kind'], items=items))
    return out


if __name__ == '__main__':
    import json
    ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    t2 = open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read()
    for mod in sys.argv[1:] or MODTABS:
        os.makedirs(os.path.join(ROOT, 'trans/str/ja'), exist_ok=True)
        json.dump(dict(module=mod, sections=extract(t2, mod)),
                  open(os.path.join(ROOT, f'trans/str/ja/{mod}.json'), 'w'), ensure_ascii=False, indent=1)


def load_names():
    p = os.path.join(os.path.dirname(__file__), '..', 'trans/str/names.tsv')
    return dict(l.rstrip('\n').split('\t') for l in open(p, encoding='utf-8') if '\t' in l)


def load_ko(mod):
    """{section name: [ko strings in item order]} with list sections resolved through names.tsv."""
    import json
    src = MODTABS[mod].get('ko_from')
    if src:
        names = {sec['name'] for sec in MODTABS[mod]['sections']}
        return {k: v for k, v in load_ko(src).items() if k in names}
    root = os.path.join(os.path.dirname(__file__), '..')
    ja = json.load(open(os.path.join(root, f'trans/str/ja/{mod}.json')))
    pk = os.path.join(root, f'trans/str/ko/{mod}.json')
    ko = {s['name']: s for s in json.load(open(pk))['sections']} if os.path.exists(pk) else {}
    names = load_names()
    out = {}
    for s in ja['sections']:
        if s['kind'] == 'list':
            out[s['name']] = [names[i['ja']] for i in s['items']]
        elif s['name'] in ko:
            out[s['name']] = [i['ko'] for i in ko[s['name']]['items']]
    return out


def chars(mod):
    return {c for v in load_ko(mod).values() for t in v for c in t if 0xAC00 <= ord(c) <= 0xD7A3}


def apply(t2, mod, enc):
    """Write the Korean strings of module `mod` into track image t2 (bytearray) using Encoder enc."""
    m = MODTABS[mod]
    base = m['sec'] * 2048
    img = bytes(t2[base:base + 0xC000])
    ko = load_ko(mod)

    def w(off, data):
        t2[base + off:base + off + len(data)] = data

    for sec in m['sections']:
        if sec['name'] not in ko:
            continue
        v, org = sect_view(img, sec)
        boff = 0 if sec.get('bank') is None else (sec['bank'] - 0x82) * 0x2000
        segs = segments(v, sec['start'], sec['end'], sec['kata'], org)
        texts = ko[sec['name']]
        assert len(texts) == len(segs), sec['name']
        if sec['kind'] == 'fixed':
            for (a, _, term, n), t in zip(segs, texts):
                data = enc.text(t) + term
                assert len(data) <= n, (mod, sec['name'], hex(a), len(data), n, t)
                w(boff + a - org, data + bytes(n - len(data)))
            continue
        out = bytearray()
        newaddr = {}
        for (a, _, term, n), t in zip(segs, texts):
            newaddr[a] = sec['start'] + len(out)
            out += enc.text(t) + term
        assert len(out) <= sec['end'] - sec['start'], (mod, sec['name'], len(out))
        w(boff + sec['start'] - org, bytes(out) + bytes(sec['end'] - sec['start'] - len(out)))
        if sec['kind'] == 'list':
            for lo, hi, target in sec['bases']:
                if target == sec['start'] - 1:
                    nt = target
                elif target in newaddr:
                    nt = newaddr[target]
                else:   # the terminator just before an entry
                    nt = newaddr[target + 1] - 1
                assert img[lo - ORG] == target & 0xFF and img[hi - ORG] == target >> 8
                w(lo - ORG, bytes([nt & 0xFF]))
                w(hi - ORG, bytes([nt >> 8]))
        else:  # ptr
            t0, t1 = sec['table']
            for p in range(t0, t1, 2):
                old = v[p - org] | v[p - org + 1] << 8
                nw = newaddr[old]
                w(boff + p - org, bytes([nw & 0xFF, nw >> 8]))
