"""Find non-script Japanese strings in module images (same byte encoding as scripts).

Candidate = maximal run of renderable tokens ending in a terminator (00, %FE, %FF) with enough kana.
Usage: strscan.py <first_sector> <n_sectors> [org=0x6000]
"""
import re
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))
from jtext import HIRA

KANA = re.compile(r'[ぁ-んァ-ヶー]')


def token(img, i):
    b = img[i]
    if b == 0x20:
        return '　', 1
    if b == 0x5C:
        return '{n}', 1
    if 0x2F <= b <= 0x39 or 0x41 <= b <= 0x5A:
        return chr(b), 1
    if 0xA1 <= b <= 0xDD:
        return HIRA[b - 0xA1].decode('cp932'), 1
    if b in (0xDE, 0xDF):
        return '゛゜'[b - 0xDE], 1
    if (0x81 <= b <= 0x84 or 0x88 <= b <= 0x9F or 0xE0 <= b <= 0xEA) and i + 1 < len(img):
        try:
            c = img[i:i + 2].decode('cp932')
        except UnicodeDecodeError:
            return None, 0
        return c, 2
    if b == 0x25 and i + 2 < len(img) and img[i + 1] in (0x69, 0x6A, 0x04, 0x05, 0x00, 0x01, 0x02, 0x03):
        L = {0x69: 3, 0x6A: 2, 0x04: 3, 0x05: 3}.get(img[i + 1], 4)
        return '{%' + img[i + 1:i + L].hex() + '}', L
    return None, 0


def scan(img, org, minkana=2):
    out = []
    i = 0
    n = len(img)
    while i < n:
        j = i
        toks = []
        while j < n:
            t, L = token(img, j)
            if not t:
                break
            toks.append(t)
            j += L
        term = None
        if j < n and img[j] == 0:
            term = '00'
        elif j + 1 < n and img[j] == 0x25 and img[j + 1] in (0xFE, 0xFF):
            term = '%' + format(img[j + 1], '02x')
        s = ''.join(toks)
        nk = len(KANA.findall(s))
        if term and nk >= minkana and nk >= 0.4 * len(toks):
            out.append((org + i, org + j, s, term))
            i = j + 1
        else:
            i += 1
    return out


if __name__ == '__main__':
    d = open(os.path.join(os.path.dirname(__file__), '..', 'temp', 'track02.bin'), 'rb').read()
    sec, ns = int(sys.argv[1]), int(sys.argv[2])
    org = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0x6000
    img = d[sec * 2048:(sec + ns) * 2048]
    r = scan(img, org)
    print(f'{len(r)} strings, {sum(len(s) for _, _, s, _ in r)} chars')
    for a, b, s, t in r:
        print(f'{a:05x} {t} {s}')
