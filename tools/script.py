"""Seiya Monogatari field script parser.

Blob = [entry table: u16 absolute ($D000-based) pointers][code+text]. Commands are '%'(0x25) op args.
Text-mode inline codes: %00 %01 %02 %03 a b (4 bytes), %04 x / %05 x (3 bytes), %68 a b (4 bytes).
"""
BASE = 0xD000
INLINE = {0x00: 2, 0x01: 2, 0x02: 2, 0x03: 2, 0x04: 1, 0x05: 1, 0x68: 2}
FIXED = {0x06: 6, 0x07: 0, 0x08: 0, 0x09: 2, 0x0a: 2, 0x0b: 3, 0x0c: 3, 0x0d: 3, 0x0e: 0, 0x0f: 0, 0x10: 0,
         0x11: 0, 0x12: 0, 0x13: 4, 0x14: 3, 0x15: 2, 0x16: 0, 0x20: 3, 0x21: 1, 0x22: 5, 0x23: 3, 0x24: 4,
         0x25: 4, 0x26: 1, 0x27: 1, 0x29: 4, 0x2a: 3, 0x2b: 6, 0x2c: 6, 0x2f: 1, 0x30: 1, 0x31: 0, 0x32: 2,
         0x33: 2, 0x35: 3, 0x37: 2, 0x39: 2, 0x3a: 2, 0x3b: 1, 0x3c: 3, 0x3d: 1, 0x3e: 1, 0x3f: 2, 0x40: 4,
         0x41: 1, 0x42: 2, 0x43: 4, 0x44: 1, 0x45: 0, 0x46: 2, 0x47: 2, 0x48: 0, 0x49: 1, 0x4a: 0, 0x4b: 1,
         0x4c: 5, 0x4d: 0, 0x4e: 0, 0x4f: 1, 0x50: 3, 0x51: 0, 0x53: 2, 0x54: 4, 0x55: 3, 0x57: 0, 0x58: 2,
         0x59: 2, 0x5a: 0, 0x5b: 6, 0x5d: 3, 0x5e: 1, 0x60: 0, 0x63: 0, 0x65: 1, 0x66: 1, 0x67: 1, 0x69: 1,
         0x6a: 1}


def until(buf, p, term, step=1):
    """Return length from p through the terminator (inclusive)."""
    q = p
    while True:
        if step == 2:
            if buf[q] == 0 and buf[q + 1] == 0:
                return q + 2 - p
            q += 2
        else:
            if buf[q] == term:
                return q + 1 - p
            q += 1


# Module B (main game) differences from module A.
FIXED_B = {k: v for k, v in FIXED.items() if k != 0x57} | { 0x3b: 1, 0x3d: 1, 0x66: 0, 0x67: 0, 0x6b: 2, 0x6c: 4, 0x6d: 1}


def cmd_len(buf, p, mod='A', last56=0):
    """p points at '%'. Return total command length including '%op'."""
    op = buf[p + 1]
    a = p + 2
    fx = FIXED_B if mod == 'B' else FIXED
    if op in fx:
        return 2 + fx[op]
    if op in (0x17, 0x18):
        return 2 + until(buf, a, 0, 2)
    if op in (0x19, 0x1a):
        return 2 + 2 + until(buf, a + 2, 0, 2)
    if op in (0x1b, 0x1c):
        return 2 + until(buf, a, 0)
    if op in (0x1d, 0x1e):
        return 2 + 2 + until(buf, a + 2, 0)
    if op in (0x1f, 0x28, 0x5c):
        return 2 + 2 + until(buf, a + 2, 0xff)
    if op == 0x34:
        return 2 + 2 + until(buf, a + 2, 0xff)
    if op == 0x36:
        return 2 + until(buf, a, 0xff)
    if op in (0x2e, 0x38, 0x61, 0x62):
        q = a + 1
        while buf[q] != 0xff:
            q += 2
        return q + 1 - p
    if mod == 'B' and op == 0x57:
        # goto table indexed by the last %56 menu choice: count (s,e) pairs (unconditional jump; padding may follow)
        return 2 + 2 * last56
    if op == 0x56:
        return 2 + 6 + 4 * (buf[a + 4] + 1) * (buf[a + 5] + 1)
    if op == 0x2d:
        return 2 + 4 + 2 * buf[a + 3]
    if op == 0x5f:
        return 2 + 4 + (buf[a + 2] | buf[a + 3] << 8)
    raise KeyError(f'unknown op {op:02x} at {p:04x}')


def char_len(b0):
    if b0 in (0x20, 0x40, 0x5c) or 0xa0 <= b0 <= 0xdf or 0x2f <= b0 <= 0x39 or 0x41 <= b0 <= 0x5a:
        return 1
    return 2


def entries(buf):
    ptrs = []
    i = 0
    first = None
    while first is None or i < first:
        w = buf[i] | buf[i + 1] << 8
        ptrs.append(w)
        if w and (first is None or w - BASE < first):
            first = w - BASE
        i += 2
    return ptrs, first


def inline_len(buf, p, mod, in_text=False):
    op = buf[p + 1]
    if op in INLINE:
        return 2 + INLINE[op]
    if mod == 'B' and op == 0x69:
        return 2 + until(buf, p + 2, 0)
    # %6a: in B always the no-argument end marker after an inserted name/word. In A the same marker
    # inside a message (right after text, e.g. {%000700}{%6a}と); between commands it is the 1-arg
    # script command ($9A55, reads the argument and loads data).
    if op == 0x6a and (mod == 'B' or in_text):
        return 2
    return None


def tokenize(buf, start, mod='A', ptrs=()):
    """Linear sweep from start. Yields (kind, pos, length). kind: 'cmd','text','end'."""
    p = start
    last56 = 0
    out = []
    n = len(buf)
    while p < n:
        b = buf[p]
        if b == 0:
            out.append(('end', p, 1)); p += 1; continue
        if b == 0x25:
            op = buf[p + 1]
            if op in (0xff, 0xfe):
                out.append(('end', p, 2)); p += 2; continue
            L = inline_len(buf, p, mod, bool(out) and out[-1][0] == 'text')
            if L:
                out.append(('text', p, L)); p += L; continue
            L = cmd_len(buf, p, mod, last56)
            if op == 0x56:
                last56 = (buf[p + 6] + 1) * (buf[p + 7] + 1)
            if mod == 'B' and op == 0x57:
                out.append(('cmd', p, L)); p += L
                nxt = [q - BASE for q in ptrs if q and q - BASE >= p]
                if nxt and min(nxt) > p:
                    out.append(('pad', p, min(nxt) - p)); p = min(nxt)
                continue
            out.append(('cmd', p, L)); p += L; continue
        L = char_len(b)
        out.append(('text', p, L)); p += L
    return out
