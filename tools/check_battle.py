"""Check trans/battle/ko.json: tags kept, allowed chars, line width, length ratio."""
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(__file__))
from encode import PUNCT, TOKEN, is_hangul

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OK = set(PUNCT) | set(PUNCT.values()) | {' '}


def width(line):
    return sum(1 for t in TOKEN.findall(line) if not t.startswith('{'))


def main():
    ko = json.load(open(os.path.join(ROOT, 'trans/battle/ko.json')))
    err = warn = 0
    for sec, items in ko.items():
        for i, it in enumerate(items):
            ja, k = it['ja'], it['ko']
            where = f'{sec}[{i}]'
            if ja and not k:
                print('EMPTY', where, ja); err += 1; continue
            tj = [t for t in TOKEN.findall(ja) if t.startswith('{') and t != '{n}']  # incl. {/} alternatives
            tk = [t for t in TOKEN.findall(k) if t.startswith('{') and t != '{n}']
            if Counter(tj) != Counter(tk) or [t for t in tj if t != '{@}'] != [t for t in tk if t != '{@}']:
                print('TAGS', where, tj, tk); err += 1
            for t in TOKEN.findall(k):
                if t.startswith('{'):
                    continue
                if not (is_hangul(t) or t in OK or re.fullmatch('[0-9A-Z]', t)):
                    print('CHAR', where, repr(t), k); err += 1
            lim = max([width(l) for l in re.split(r'\{n\}|\{/\}', ja)] + [16 if sec == 'messages' else 8])
            for l in re.split(r'\{n\}|\{/\}', k):
                if width(l) > lim:
                    print('WIDTH', where, width(l), lim, l); err += 1
            if sec == 'messages' and len(ja) > 4 and width(k) > 1.3 * width(ja) + 2:
                print('LONG', where, ja, '=>', k); warn += 1
    print('errors', err, 'warnings', warn)
    return err


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
