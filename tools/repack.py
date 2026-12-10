"""Rebuild script packs in a track-2 image with Korean text.

repack(img) -> report; img is a bytearray of track02 (2048-byte sectors), modified in place.
Each blob: messages (same spans as extract.py) are replaced by the encoded Korean text, the entry
pointer table is relocated, the blob is LZSS-compressed and the pack is rebuilt in place.
A pack may not grow past its original byte size.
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
import wrap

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


def continues(buf, toks, end, nxt):
    """True when the next message prints on the same line: only wait commands (%14) lie between."""
    gap = [t for t in toks if end <= t[1] < nxt]
    return bool(gap) and all(t[0] == 'cmd' and buf[t[1]] == 0x25 and buf[t[1] + 1] == 0x14 for t in gap)


def rebuild_blob(buf, kd, jd, enc):
    mod, ptrs, first, toks = parse(buf)
    ms = [m for m in messages(buf, toks) if translatable(m[2])]
    out = bytearray()
    remap = []  # (old_start, old_end, new_start, new_len)
    pos = 0
    P = sorted(w - BASE for w in ptrs if w)
    inner = {}  # old pointer inside a message -> new offset
    texts = []
    for a, b, _ in ms:
        k = f'{a:04x}'
        ko = kd[k]
        for p in [p for p in P if a < p < b]:
            ko = insert_mark(ko, buf, toks, a, p)
        texts.append(wrap.wrap(ko, jd[k]))
    conts = [continues(buf, toks, ms[i][1], ms[i + 1][0]) for i in range(len(ms) - 1)] + [False]
    texts = wrap.chain_breaks(texts, conts, [wrap.limit_for(jd[f'{a:04x}']) for a, _, _ in ms])
    for (a, b, _), text in zip(ms, texts):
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
            if p == a:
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


def repack(img, enc_for_sec, verbose=False):
    ko = load_ko()
    done = set()
    report = []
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
                nb, mod = rebuild_blob(dec, kd, jd, enc_for_sec(sec))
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
            raise ValueError(f'pack @sector {sec}: {len(pack)} > {old_end}')
        img[base:base + old_end] = pack + bytes(old_end - len(pack))
        report.append((sec, old_end, len(pack)))
    missing = set(ko) - done
    if missing:
        raise ValueError(f'translated blobs not found in any pack: {[ko[h][0] for h in missing]}')
    return report


if __name__ == '__main__':
    img = bytearray(open(os.path.join(ROOT, 'temp/track02.bin'), 'rb').read())
    pc = pack_chars(img)
    print({k: len(v) for k, v in pc.items()})
