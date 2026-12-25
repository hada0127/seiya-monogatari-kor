"""Script blobs that repack does not cover: 8 LZSS streams that follow other data near the end of scene
packages 15 and 23 (not in pack format) and one pack blob without a trans/ko file. They are near-copies of
translated blobs (a few lines are marked （仮）, so probably unused), translated line by line from the
translated blob that shares the most lines (else any translation of the same line); trans/str/ko/loose.json
gives lines that exist only here and shorter wordings. If a blob does not fit, the shortest translation of each line. Each is rewritten in place: header kept, recompressed stream padded with 00 to the
original compressed size, so whatever container holds it keeps its layout.
"""
import glob
import hashlib
import json
import os
import re
import struct

import fit
from extract import parse, messages, translatable
from lzss import compress, decompress
from repack import load_ko, pack_context, rebuild_blob

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SIG = re.compile(rb'(?s)..\x00\x00..\x00\x00\xff\x00\x00.[\xd0-\xdf]')


def _streams(img):
    """[(offset, csize, dsize, decompressed)] of every script-blob LZSS stream in the image."""
    out = []
    for m in SIG.finditer(bytes(img)):
        i = m.start()
        cs, ds = struct.unpack_from('<II', img, i)
        if not (16 < cs < 0x8000 and 64 <= ds <= 0x1000):
            continue
        try:
            dec, pos = decompress(img, i + 8, ds)
        except IndexError:
            continue
        if pos - (i + 8) == cs:
            out.append((i, cs, ds, dec))
    return out


def _tables():
    blobs = []   # per translated blob: {ja: ko}
    for f in sorted(glob.glob(os.path.join(ROOT, 'trans/ko/*.json'))):
        d = json.load(open(f))
        jm = {x['k']: x['ja'] for x in json.load(open(f.replace('/ko/', '/ja/')))['msgs']}
        blobs.append({jm[x['k']]: x['ko'] for x in d['msgs']})
    extra = json.load(open(os.path.join(ROOT, 'trans/str/ko/loose.json'), encoding='utf-8'))
    return blobs, extra


def targets(orig):
    """{md5: (kd, jd)} for every untranslated blob with dialogue, keyed by message offset like trans/ko."""
    ko = load_ko()
    blobs, extra = _tables()
    res = {}
    for i, cs, ds, dec in _streams(orig):
        h = hashlib.md5(dec).hexdigest()
        if h in ko or h in res:
            continue
        mod, ptrs, first, toks = parse(dec)
        ms = [m for m in messages(dec, toks) if translatable(m[2])]
        if not ms:
            continue
        best = max(blobs, key=lambda b: sum(t in b for _, _, t in ms))
        kd, short, jd = {}, {}, {}
        for a, _, t in ms:
            k = f'{a:04x}'
            jd[k] = t
            if t in extra:   # lines that exist only here, or a shorter wording that fits
                kd[k] = short[k] = extra[t]
                continue
            cands = sorted({b[t] for b in blobs if t in b})
            kd[k] = best.get(t) or cands[0]
            short[k] = min(cands, key=len)
        res[h] = (i // 2048, kd, jd, short)
    return res


def chars(orig):
    """{display context: Hangul chars} the loose blobs need."""
    out = {}
    for sec, kd, _, short in targets(orig).values():
        out.setdefault(pack_context(sec), set()).update(
            c for d in (kd, short) for v in d.values() for c in v if 0xAC00 <= ord(c) <= 0xD7A3)
    return out


def build(t2, orig, enc_for_sec, names, item_len):
    tg = targets(orig)
    done = 0
    for i, cs, ds, dec in _streams(t2):
        h = hashlib.md5(dec).hexdigest()
        if h not in tg:
            continue
        sec, kd, jd, short = tg[h]
        for d in (kd, short):   # the shortest candidate lines when the preferred ones do not fit
            nb, _ = rebuild_blob(dec, fit.fit_unplaced(d, jd, names), enc_for_sec(sec), item_len)
            c = compress(nb)
            if len(c) <= cs and len(nb) <= 0x1000:
                break
        assert len(c) <= cs and len(nb) <= 0x1000, (hex(i), len(c), cs, len(nb))
        assert decompress(c, 0, len(nb))[0] == nb
        t2[i:i + 8] = struct.pack('<II', cs, len(nb))
        t2[i + 8:i + 8 + cs] = c + bytes(cs - len(c))
        done += 1
    assert done == len(tg), (done, len(tg))
    return f'loose blobs: {done} rewritten in place'
