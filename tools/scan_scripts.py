"""Scan track02 for script packs: u16 ptr table + [u32 csize][u32 dsize][lzss]."""
import struct
import sys
sys.path.insert(0, __import__('os').path.dirname(__file__))
from lzss import decompress


def parse_pack(d, base):
    first = d[base] | d[base + 1] << 8
    if first < 2 or first > 0x200 or first & 1:
        return None
    cnt = first // 2
    ptrs = [d[base + 2 * i] | d[base + 2 * i + 1] << 8 for i in range(cnt)]
    blobs = []
    for i, p in enumerate(ptrs):
        if p == 0:
            blobs.append(None); continue
        if p < first or base + p + 8 > len(d):
            return None
        cs, ds = struct.unpack_from('<II', d, base + p)
        if not (4 < cs < 0x8000 and 8 <= ds < 0x10000 and cs <= ds * 1.2 + 16):
            return None
        blobs.append((p, cs, ds))
    # consecutive check
    vals = [b for b in blobs if b]
    if not vals:
        return None
    for a, b in zip(vals, vals[1:]):
        if a[0] + 8 + a[1] != b[0]:
            return None
    return blobs


def scan(d):
    res = []
    for sec in range(len(d) // 2048):
        base = sec * 2048
        bl = parse_pack(d, base)
        if bl:
            # validate by decompressing first blob fully
            p, cs, ds = [b for b in bl if b][0]
            try:
                out, pos = decompress(d, base + p + 8, ds)
            except IndexError:
                continue
            if pos - (base + p + 8) != cs:
                continue
            res.append((sec, bl))
    return res


if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    r = scan(d)
    tot = 0
    for sec, bl in r:
        ds = sum(b[2] for b in bl if b)
        tot += ds
        print(sec, len(bl), 'dsize', ds, 'max', max(b[2] for b in bl if b))
    print('packs', len(r), 'total dsize', tot)
