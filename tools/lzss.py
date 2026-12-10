"""LZSS used by Seiya Monogatari (Okumura-style, 4KB ring, custom initial fill)."""


def init_ring():
    r = bytearray()
    for x in range(256):
        r += bytes([x]) * 13
    r += bytes(range(256))
    r += bytes(range(255, -1, -1))
    r += bytes(0x80) + b'\x20' * 0x80
    assert len(r) == 0x1000
    return r


def decompress(src, pos, outlen):
    ring = init_ring()
    r = 0xFEE
    out = bytearray()
    while len(out) < outlen:
        flags = src[pos]; pos += 1
        for bit in range(8):
            if len(out) >= outlen:
                break
            if flags & 1:
                c = src[pos]; pos += 1
                out.append(c); ring[r] = c; r = (r + 1) & 0xFFF
            else:
                lo = src[pos]; hi = src[pos + 1]; pos += 2
                off = lo | (hi & 0xF0) << 4
                ln = (hi & 0x0F) + 3
                for k in range(ln):
                    c = ring[(off + k) & 0xFFF]
                    out.append(c); ring[r] = c; r = (r + 1) & 0xFFF
                    if len(out) >= outlen:
                        break
            flags >>= 1
    return bytes(out), pos


def compress(data):
    """Greedy LZSS matching the decoder above (ring pre-filled)."""
    ring = init_ring()
    N, F = 0x1000, 18
    # Work on a virtual buffer: ring prefix + data, positions mapped mod N.
    buf = bytes(ring) + bytes(data)
    base = 0x1000  # data index 0 at buf position base; ring position r = (0xFEE + i) & 0xFFF
    out = bytearray()
    i = 0
    n = len(data)
    # index of 3-byte sequences -> positions (in buf coordinates)
    from collections import defaultdict
    table = defaultdict(list)
    # The pre-filled ring occupies ring positions; buf position p (p<0x1000) is ring position p.
    # Data byte i is written to ring position (0xFEE+i)&0xFFF. A match at ring offset o copies ring[o..].
    # Represent everything as "history" list of (ring_pos) with linear time t: prefill ring cell o has time o-0x1000.
    hist = bytearray(buf)
    def ring_pos_of(t):  # t = buf index
        return t if t < base else (0xFEE + (t - base)) & 0xFFF
    # initial ring: cell content at time before data. buf[0:0x1000] corresponds to ring cells 0..FFF.
    # But cells FEE..FFF are overwritten by data first; matching against them is fine while not yet overwritten.
    for t in range(0, base - 2):
        table[bytes(hist[t:t + 3])].append(t)
    flags_pos = None
    bitn = 8
    def ensure_flag():
        nonlocal flags_pos, bitn
        if bitn == 8:
            flags_pos = len(out); out.append(0); bitn = 0
    while i < n:
        t = base + i
        best_len, best_t = 0, None
        key = bytes(hist[t:t + 3])
        if len(key) == 3:
            cands = table.get(key, [])
            for c in reversed(cands[-256:]):
                # candidate must still be in ring: ring cell of c not overwritten before reading, and
                # distance constraint: data written so far i; cell is valid if t - c <= N - F roughly
                if c >= base:
                    if t - c > N - F:
                        continue
                L = 0
                while L < F and i + L < n:
                    if c < base:
                        # prefill cell must not have been overwritten by data written before this read
                        x = c + L
                        if x >= 0x1000 or ((x - 0xFEE) & 0xFFF) < i + L:
                            break
                    # source cell content at copy time: copying may overlap with newly written bytes
                    src = c + L
                    if c >= base and src >= t:
                        v = hist[src]
                    else:
                        v = hist[src] if src < len(hist) else None
                    if v != hist[t + L]:
                        break
                    L += 1
                if c < base and c + L > 0x1000:
                    L = 0x1000 - c
                if L > best_len:
                    best_len, best_t = L, c
                    if L == F:
                        break
        ensure_flag()
        if best_len >= 3:
            o = ring_pos_of(best_t)
            out += bytes([o & 0xFF, (o >> 4) & 0xF0 | (best_len - 3)])
            adv = best_len
        else:
            out[flags_pos] |= 1 << bitn
            out.append(data[i])
            adv = 1
        bitn += 1
        for k in range(adv):
            tt = base + i + k
            if tt >= 2:
                kk = bytes(hist[tt - 2:tt + 1])
                if tt - 2 >= base - 2:
                    table[kk].append(tt - 2)
        i += adv
    return bytes(out)
