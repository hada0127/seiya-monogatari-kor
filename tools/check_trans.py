"""Validate trans/ko/<id>.json against trans/ja/<id>.json.

usage: check_trans.py [id ...]   (no args = every file in trans/ko)
Exit 1 when any error. Warnings are printed but do not fail.
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
# letters whose translation needs more pages than the original
MORE_PAGES = {('01607_03', '076a'), ('04599_00', '04a0')}
TAG = re.compile(r'\{[^}]*\}')
PUNCT = set("!?.,…‥~()-'\":♪♥「」『』・ ")
ALLOWED_RE = re.compile(r'^[가-힣0-9A-Z' + re.escape(''.join(PUNCT)) + r']*$')


def plain(s):
    return TAG.sub('', s)


def codes(s):
    return [t for t in TAG.findall(s) if t.startswith('{%')]


def check(bid):
    errs, warns = [], []
    ja = json.load(open(os.path.join(ROOT, 'trans/ja', bid + '.json')))
    p = os.path.join(ROOT, 'trans/ko', bid + '.json')
    if not os.path.exists(p):
        return ['missing ko file'], []
    try:
        ko = json.load(open(p))
    except Exception as e:  # noqa: BLE001
        return [f'bad json: {e}'], []
    jm, km = ja['msgs'], ko.get('msgs', [])
    if [m['k'] for m in jm] != [m.get('k') for m in km]:
        return [f'msg keys/order differ (ja {len(jm)} / ko {len(km)})'], []
    for a, b in zip(jm, km):
        k, j, t = a['k'], a['ja'], b.get('ko', '')
        if not isinstance(t, str) or (plain(j).strip() and not plain(t).strip() and not codes(t)):
            errs.append(f'{k}: empty translation')
            continue
        if codes(j) != codes(t):
            errs.append(f'{k}: control codes differ {codes(j)} -> {codes(t)}')
        if j.count('{@}') != t.count('{@}') and (bid, k) not in MORE_PAGES:
            errs.append(f'{k}: {{@}} count {j.count("{@}")} -> {t.count("{@}")}')
        bad = [tg for tg in TAG.findall(t) if tg not in ('{n}', '{@}') and not re.fullmatch(r'\{%[0-9a-f]+\}', tg)]
        if bad:
            errs.append(f'{k}: unknown tag {bad}')
        body = plain(t)
        if not ALLOWED_RE.match(body):
            badc = sorted({c for c in body if not ALLOWED_RE.match(c)})
            errs.append(f'{k}: forbidden chars {badc}')
        lj, lk = len(plain(j)), len(body)
        if lj >= 4 and lk > lj * 1.35 + 2:
            errs.append(f'{k}: too long {lk}/{lj}')
        elif lj >= 4 and lk > lj * 1.2 + 1:
            warns.append(f'{k}: long {lk}/{lj}')
    return errs, warns


def main():
    ids = sys.argv[1:] or sorted(f[:-5] for f in os.listdir(os.path.join(ROOT, 'trans/ko')) if f.endswith('.json'))
    nerr = 0
    for bid in ids:
        e, w = check(bid)
        nerr += len(e)
        for x in e:
            print(f'ERROR {bid} {x}')
        for x in w:
            print(f'warn  {bid} {x}')
    print(f'{len(ids)} files, {nerr} errors')
    sys.exit(1 if nerr else 0)


if __name__ == '__main__':
    main()
