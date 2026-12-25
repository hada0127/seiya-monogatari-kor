"""Extract script messages for translation.

Output: trans/ja/<blobid>.json  = {"id", "refs": [[sec, idx], ...], "mod", "msgs": [{"k": pos, "ja": str}]}
A message is a maximal run of consecutive text tokens. Markers:
  {n} newline, {@} wait-button/page, {%XXYY..} inline control code (hex, keep verbatim).
"""
import json, os, pickle, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from script import entries, tokenize
from jtext import char, fix_dakuten

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def parse(buf):
    ptrs, first = entries(buf)
    # Scripts always follow the field module's syntax; the prologue module's (%69 without a string) also fits most
    # blobs, but ends the script at the zero after a price.
    try:
        toks = tokenize(buf, first, 'B', ptrs)
    except (KeyError, IndexError) as e:
        raise ValueError('unparsable') from e
    bounds = {t[1] for t in toks} | {len(buf)}
    if not all((p - 0xD000) in bounds for p in ptrs if p):
        raise ValueError('unparsable')
    return 'B', ptrs, first, toks


def messages(buf, toks):
    msgs, cur = [], None
    for k, p, L in toks:
        if k == 'text':
            if cur is None:
                cur = [p, '']
            cur[1] += char(buf, p, L)
            cur.append(p + L)
        else:
            if cur:
                msgs.append((cur[0], cur[-1], fix_dakuten(cur[1])))
            cur = None
    if cur:
        msgs.append((cur[0], cur[-1], fix_dakuten(cur[1])))
    return msgs


JP = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff\uff21-\uff3a\uff41-\uff5a！？‥…]')
DATA = re.compile(r'[\x00-\x1f\uf8f0-\uf8ff]|\{(?!%|n\}|@\})[^}]*\}')


def translatable(s):
    """Dialogue text (has Japanese/fullwidth letters) and not mis-parsed binary data."""
    return bool(JP.search(s)) and not DATA.search(s)


def main():
    blobs = pickle.load(open(os.path.join(ROOT, 'temp/blobs.pkl'), 'rb'))
    out = os.path.join(ROOT, 'trans', 'ja')
    os.makedirs(out, exist_ok=True)
    for h, (buf, sec, idx) in sorted(blobs.items(), key=lambda kv: (kv[1][1], kv[1][2])):
        mod, ptrs, first, toks = parse(buf)
        ms = [m for m in messages(buf, toks) if translatable(m[2])]
        if not ms:
            continue
        bid = f'{sec:05d}_{idx:02d}'
        json.dump({'id': bid, 'md5': h, 'mod': mod,
                   'msgs': [{'k': f'{a:04x}', 'ja': s} for a, b, s in ms]},
                  open(os.path.join(out, bid + '.json'), 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
