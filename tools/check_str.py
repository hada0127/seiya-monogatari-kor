"""Check trans/str/ko/<mod>.json against trans/str/ja/<mod>.json: tags, allowed chars, byte budget, line width.
Usage: check_str.py B [...]"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from encode import load_onebyte, PUNCT, TOKEN, is_hangul

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OB = set(load_onebyte())


def nbytes(s):
    n = 0
    for t in TOKEN.findall(s):
        if t == '{n}' or t == '{@}':
            n += 1
        elif t.startswith('{%'):
            n += 1 + len(bytes.fromhex(t[2:-1]))
        elif t in OB or t == ' ' or re.fullmatch('[0-9A-Z]', t):
            n += 1
        elif is_hangul(t) or t in PUNCT or t in PUNCT.values():
            n += 2
        else:
            raise ValueError(f'bad char {t!r}')
    return n


def width(line):
    return sum(1 for t in TOKEN.findall(line) if not t.startswith('{'))


def check(mod):
    ja = json.load(open(os.path.join(ROOT, f'trans/str/ja/{mod}.json')))
    ko = json.load(open(os.path.join(ROOT, f'trans/str/ko/{mod}.json')))
    kos = {s['name']: s for s in ko['sections']}
    err = 0
    for s in ja['sections']:
        if s['kind'] == 'list':
            continue
        ks = kos.get(s['name'])
        if not ks or len(ks['items']) != len(s['items']):
            print(mod, s['name'], 'missing/count mismatch'); err += 1; continue
        for a, b in zip(s['items'], ks['items']):
            k = b.get('ko')
            if b['a'] != a['a'] or k is None:
                print(mod, s['name'], a['a'], 'missing'); err += 1; continue
            tj = [t for t in TOKEN.findall(a['ja']) if t.startswith('{%')]
            tk = [t for t in TOKEN.findall(k) if t.startswith('{%')]
            if tj != tk:
                print(mod, a['a'], 'tags differ', tj, tk); err += 1
            try:
                n = nbytes(k)
            except ValueError as e:
                print(mod, a['a'], e); err += 1; continue
            if n > a['budget'] and s['kind'] != 'ptr':
                print(mod, a['a'], f'over budget {n}>{a["budget"]}', k); err += 1
            wj = max(width(x) for x in a['ja'].split('{n}'))
            wk = max(width(x) for x in k.split('{n}'))
            if wk > max(wj, 12) and s['kind'] != 'list':
                print(mod, a['a'], f'line too wide {wk}>{max(wj, 12)}', k); err += 1
        if s['kind'] == 'ptr':
            used = sum(nbytes(b['ko']) for b in ks['items'])
            avail = sum(a['budget'] for a in s['items'])
            if used > avail:
                print(mod, s['name'], f'section over budget {used}>{avail}'); err += 1
    print(mod, 'errors', err)
    return err


if __name__ == '__main__':
    sys.exit(1 if sum(check(m) for m in sys.argv[1:]) else 0)
