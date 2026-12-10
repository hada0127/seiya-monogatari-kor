"""Decode original Japanese script text tokens to readable strings."""
import os
_d = open(os.path.join(os.path.dirname(__file__), '..', 'temp', 'track02.bin'), 'rb').read()
_A = _d[58 * 2048:70 * 2048]  # module A at $6000
HIRA = [_A[0x75a6 - 0x6000 + 2 * i:0x75a6 - 0x6000 + 2 * i + 2] for i in range(0xde - 0xa1)]


def sj(b):
    try:
        return b.decode('cp932')
    except UnicodeDecodeError:
        return '{%s}' % b.hex()


def char(buf, p, L):
    b = buf[p]
    if L == 1:
        if b == 0x20:
            return '　'
        if b == 0x40:
            return '{@}'
        if b == 0x5c:
            return '{n}'
        if 0xa1 <= b <= 0xdd:
            s = sj(HIRA[b - 0xa1])
            return s
        if b in (0xde, 0xdf):
            return {0xde: '゛', 0xdf: '゜'}[b]
        if 0x2f <= b <= 0x39 or 0x41 <= b <= 0x5a:
            return chr(b)
        return '{%02x}' % b
    if b == 0x25:
        return '{%' + buf[p + 1:p + L].hex() + '}'
    return sj(bytes(buf[p:p + 2]))


def fix_dakuten(s):
    import unicodedata
    out = []
    for ch in s:
        if ch in '゛゜' and out:
            comb = {'゛': '゙', '゜': '゚'}[ch]
            out[-1] = unicodedata.normalize('NFC', out[-1] + comb)
        else:
            out.append(ch)
    return ''.join(out)
