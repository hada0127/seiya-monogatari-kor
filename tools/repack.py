"""Rebuild script packs in a track-2 image with Korean text.

repack(img) -> report; img is a bytearray of track02 (2048-byte sectors), modified in place.
Each blob: messages (same spans as extract.py) are replaced by the encoded Korean text, the entry
pointer table is relocated, the blob is LZSS-compressed and the pack is rebuilt in place.
A pack may not grow past its original byte size.
Line breaks come from tools/fit.py; shop rows are padded with spaces to the width of the original row.
"""
import glob
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from extract import parse, messages, translatable
from lzss import compress, decompress
from scan_scripts import scan
from script import BASE

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BLOB_MAX = 0x1000


def load_ko():
    ko = {}
    for f in glob.glob(os.path.join(ROOT, 'trans/ko/*.json')):
        d = json.load(open(f))
        ja = json.load(open(f.replace('/ko/', '/ja/')))
        ko[ja['md5']] = (d['id'], {m['k']: m['ko'] for m in d['msgs']}, {m['k']: m['ja'] for m in ja['msgs']})
    return ko


def insert_mark(ko, buf, toks, a, p):
    """Insert '{|}' into ko after the token matching the one that precedes old offset p in the original."""
    from jtext import char
    from encode import TOKEN
    prev = [char(buf, t[1], t[2]) for t in toks if t[0] == 'text' and a <= t[1] < p]
    last = prev[-1]
    if not (last in ('{n}', '{@}') or last.startswith('{%')):
        raise ValueError(f'split after plain text at {p:04x}')
    nth = prev.count(last)
    toks_ko = TOKEN.findall(ko)
    c = 0
    for i, t in enumerate(toks_ko):
        if t == last:
            c += 1
            if c == nth:
                return ''.join(toks_ko[:i + 1]) + '{|}' + ''.join(toks_ko[i + 1:])
    raise ValueError(f'no matching {last} #{nth} in ko')


ROW = 8     # glyphs from the item name to the price in a shop row


def row_pads(buf, toks, ms, item_len):
    """[(start, end, spaces)] of the blanks between an item name and the price or icon after it. Shop rows
    have no line breaks: the original pads every name to 8 glyphs, so that the row is exactly one line."""
    out = []
    for k, (kind, p, L) in enumerate(toks):
        if kind != 'text' or buf[p:p + 2] != b'\x25\x01' or any(a <= p < b for a, b, _ in ms):
            continue
        j = k + 1
        while j < len(toks) and toks[j][0] == 'text' and bytes(buf[toks[j][1]:toks[j][1] + 2]) == b'\x81\x40':
            j += 1
        if j == len(toks) or toks[j][0] != 'text':
            continue
        q = toks[j][1]
        if bytes(buf[q:q + 2]) == b'\x25\x69' or (bytes(buf[q:q + 2]) == b'\x25\x03' and buf[q + 3] != buf[p + 3]):
            ja, ko = item_len(buf[p + 3])
            shop = buf[q + 1] == 0x69 and buf[q + 2] != 0
            # two rows of the original item shop have 13 and 6 glyphs: their prices are out of line
            n = (ROW if shop else ja + j - k - 1) - ko
            if n < 0:
                raise ValueError(f'item {buf[p + 3]:02x}: a name of {ko} glyphs does not fit the row')
            out.append((p + L, q, n))
    return out


def rebuild_blob(buf, texts, enc, item_len):
    """texts: {message key: final text ({n}/{w} placed, {|} where a script entry points into it)}."""
    mod, ptrs, first, toks = parse(buf)
    ms = [m for m in messages(buf, toks) if translatable(m[2])]
    edits = [(a, b, texts[f'{a:04x}'].replace('{w}', '')) for a, b, _ in ms]
    edits += [(a, b, ' ' * n) for a, b, n in row_pads(buf, toks, ms, item_len)]
    out = bytearray()
    remap = []  # (old_start, old_end, new_start, new_len)
    pos = 0
    P = sorted(w - BASE for w in ptrs if w)
    inner = {}  # old pointer inside a message -> new offset
    for a, b, text in sorted(edits):
        k = f'{a:04x}'
        splits = [p for p in P if a < p < b]
        out += buf[pos:a]
        marks = []
        new = enc.text(text, marks)
        assert len(marks) == len(splits), (k, splits, marks)
        for p, m in zip(splits, marks):
            inner[p] = len(out) + m
        remap.append((a, b, len(out), len(new)))
        out += new
        pos = b
    out += buf[pos:]

    def newpos(p):
        d = 0
        for a, b, na, nl in remap:
            if p < a:
                break
            if p == a and b > a:
                return na
            if p < b:
                return inner[p]
            d += nl - (b - a)
        return p + d

    for i, w in enumerate(ptrs):
        if w:
            nw = newpos(w - BASE) + BASE
            out[2 * i:2 * i + 2] = nw.to_bytes(2, 'little')
    return bytes(out), mod


def pack_context(sec):
    """Display context of a script pack: 'A' (prologue module) or scene index of the field package."""
    return 'A' if sec < 1323 else (sec - 1323) // 88


def pack_chars(img):
    """{sec: set of Hangul chars} for every pack that has translated blobs."""
    ko = load_ko()
    out = {}
    for sec, bl in scan(bytes(img)):
        base = sec * 2048
        for b in bl:
            if b is None:
                continue
            p, cs, ds = b
            dec, _ = decompress(img, base + p + 8, ds)
            h = hashlib.md5(dec).hexdigest()
            if h in ko:
                chars = {ch for t in ko[h][1].values() for ch in t if 0xAC00 <= ord(ch) <= 0xD7A3}
                out.setdefault(sec, set()).update(chars)
    return out


def repack(img, enc_for_sec, texts, item_len):
    """texts: {md5: {key: final text}} (fit.fit_all)."""
    ko = load_ko()
    done = set()
    report = []
    over = []
    for sec, bl in scan(bytes(img)):
        base = sec * 2048
        first = img[base] | img[base + 1] << 8
        vals = [b for b in bl if b]
        old_end = vals[-1][0] + 8 + vals[-1][1]
        newblobs = []
        changed = False
        for b in bl:
            if b is None:
                newblobs.append(None)
                continue
            p, cs, ds = b
            raw = bytes(img[base + p:base + p + 8 + cs])
            dec, _ = decompress(img, base + p + 8, ds)
            h = hashlib.md5(dec).hexdigest()
            if h in ko:
                bid, kd, jd = ko[h]
                nb, mod = rebuild_blob(dec, texts[h], enc_for_sec(sec), item_len)
                if len(nb) > BLOB_MAX:
                    raise ValueError(f'{bid}: blob {len(nb)} > {BLOB_MAX}')
                c = compress(nb)
                chk, _ = decompress(c, 0, len(nb))
                assert chk == nb
                newblobs.append(struct.pack('<II', len(c), len(nb)) + c)
                done.add(h)
                changed = True
            else:
                newblobs.append(raw)
        if not changed:
            continue
        table = bytearray(first)
        body = bytearray()
        off = first
        for i, nb in enumerate(newblobs):
            if nb is None:
                continue
            table[2 * i:2 * i + 2] = off.to_bytes(2, 'little')
            body += nb
            off += len(nb)
        pack = bytes(table + body)
        if len(pack) > old_end:
            over.append(f'pack @sector {sec}: {len(pack)} > {old_end}')
            continue
        img[base:base + old_end] = pack + bytes(old_end - len(pack))
        report.append((sec, old_end, len(pack)))
    if over:
        raise ValueError(over)
    missing = set(ko) - done
    if missing:
        raise ValueError(f'translated blobs not found in any pack: {[ko[h][0] for h in missing]}')
    return report


if __name__ == '__main__':
    img = bytearray(open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read())
    pc = pack_chars(img)
    print({k: len(v) for k, v in pc.items()})
