"""Check the script packs of the built image against the original.

usage: check_layout.py [hero name length ...]   (default 1 to 8)
1. Every blob keeps the commands and entry points of the original (only text differs).
2. Every built message has the glyph count, inserted names and line breaks planned by tools/fit.py (temp/fitted.json, which also knows
   the {w} marks), and none is cut by the automatic wrap, puts a speaker name behind other text, leaves an empty row or breaks the page unplanned in the
   message box model (tools/layout.py).
3. Shop rows have the width of the original rows.
Exit 1 when anything differs.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(__file__))
import fit
import repack
import track
from layout import Box, Names, World, step, walk

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
T2_OFF, T2_SECS = 9800784, 21016


def built():
    with open(os.path.join(ROOT, 'output/seiya_kor.iso'), 'rb') as f:
        f.seek(T2_OFF)
        raw = f.read(T2_SECS * 2352)
    return b''.join(raw[i * 2352 + 16:i * 2352 + 2064] for i in range(T2_SECS))


def structure(jp, ko):
    bad = []
    if list(jp.packs) != list(ko.packs):
        return ['pack list differs']
    for sec, p in jp.packs.items():
        for i, b in p.items():
            k = ko.packs[sec].get(i)
            cmds = [[n[1:3] for n in x.nodes if n[0] == 'c'] for x in (b, k)] if k else [0, 1]
            if cmds[0] != cmds[1]:
                bad.append(f'{sec}_{i}: commands differ')
            elif [b.entry(e) for e in range(len(b.ptrs))] != [k.entry(e) for e in range(len(k.ptrs))] or \
                    [n[0] for n in b.nodes] != [n[0] for n in k.nodes]:
                bad.append(f'{sec}_{i}: entry points differ')
    return bad


def rows(jp, ko, jn, kn):
    """Glyph count from an item name to its price: as in the original, prices always at the shop column."""
    def widths(b, names):
        out, cur = [], None
        for n in b.nodes:
            for op, val, _ in n[3] if n[0] == 't' else [(None, None, None)]:
                if op == 'name' and val[0] == 1:
                    cur = names.length(*val)
                elif op == 'sp' and cur is not None:
                    cur += 1
                elif op == 'digits' and cur is not None:
                    out.append((cur, bool(val)))
                    cur = None
                else:
                    cur = None
        return out
    bad, n = [], 0
    for sec, p in jp.packs.items():
        for i, b in p.items():
            a, c = widths(b, jn), widths(ko.packs[sec][i], kn)
            n += len(a)
            if [repack.ROW if shop else x for x, shop in a] != [x for x, _ in c]:
                bad.append(f'{sec}_{i}: row widths {a} -> {c}')
    return bad, n


def planned():
    with open(os.path.join(ROOT, 'temp/fitted.json'), encoding='utf-8') as f:
        return {(h, k, s): t for h, k, s, t in json.load(f)}


def kinds(seq):
    return [(o[0], o[1] if o[0] in ('name', 'icon', 'digits') else None) for o in seq if o[0] not in ('tag', 'auto')]


def texts(jp, ko, plan):
    """Built messages whose layout (glyphs, spaces, names, breaks; not the glyphs themselves) is not the planned one."""
    bad, n = [], 0
    for sec, p in jp.packs.items():
        for i, b in p.items():
            for x, y in zip(b.nodes, ko.packs[sec][i].nodes):
                if x[0] == 't' and (b.md5, x[1], x[2]) in plan:
                    n += 1
                    if kinds(fit.ops(plan[b.md5, x[1], x[2]])) != kinds(y[3]):
                        bad.append(f'{sec}_{i} {x[1]}: built text differs from the plan')
    return bad, n


def menu_rows(box, seq, names):
    """Rows that text ops really use when printed from this box state."""
    box, n, fresh = Box(box), 0, True
    for op, val, _ in seq:
        if op not in ('tag', 'auto'):
            n += fresh
            fresh = bool(step(box, op, val, names)) or op == 'nl'
    return n


def menus(jp, t2, plan):
    """Choices of narrow windows: the translation needs one {n} line per row of the original (which often breaks
    its rows with the automatic wrap, so a missing {n} is easy to overlook), and its fitted text the same rows."""
    ko = {(h, k): t for h, (_, kd, _) in repack.load_ko().items() for k, t in kd.items()}
    jn, kn, bad = Names(t2, False), Names(t2, True), {}

    def on(sec, i, node, box):
        if box.win is None:
            return box
        md5 = jp.packs[sec][i].md5
        t = ko.get((md5, node[1]), '')
        if fit.MENU.search(t) and '{%0407}' not in t and box.win[2] <= 16:
            n = menu_rows(box, node[3], jn)
            got = {t.count('{n}') + 1, menu_rows(box, fit.ops(plan[md5, node[1], node[2]]), kn)}
            if got != {n}:
                bad[md5, node[1]] = f'{sec}_{i} {node[1]}: menu of {n} rows, not {sorted(got)}: {t}'
        box = Box(box)
        for op, val, _ in node[3]:
            step(box, op, val, jn)
        return box
    walk(jp, on)
    return list(bad.values())


def boxes(args):
    """Layout faults of the built text for one hero name length: {(pack, blob, key, segment): faults}."""
    hero, korean = args
    t2 = track.load()
    w, names = World(built() if korean else t2), Names(t2, korean, hero)
    jp, plan = World(t2), planned() if korean else {}
    src = {(h, k): t for h, (_, _, jd) in repack.load_ko().items() for k, t in jd.items()}
    # node of the original at the same place as the built node with this offset
    at = {(s, i, y[4]): x for s, p in jp.packs.items() for i, b in p.items()
          for x, y in zip(b.nodes, w.packs[s][i].nodes) if x[0] == 't'}
    index = {(s, i, x[4]): k for s, p in jp.packs.items() for i, b in p.items() for k, x in enumerate(b.nodes) if x[0] == 't'}
    out = {}

    def on(sec, i, node, box):
        if box.win is None:
            return box
        x = at[sec, i, node[4]]
        k = index[sec, i, x[4]]
        text = plan.get((jp.packs[sec][i].md5, x[1], x[2]))
        if fit.LABEL.match(text or src.get((jp.packs[sec][i].md5, x[1]), '')) and box.open and box.col > box.start():
            f = {'label'}       # speaker name printed behind the text before it
        elif text is None:
            f = fit.seq_faults(Box(box), node[3], names) if not korean else ()    # shop rows: see rows()
        else:
            f = fit.seq_faults(Box(box), fit.ops(text), names)
        if f:
            out.setdefault((sec, i, k), set()).update(f)
        box = Box(box)
        for op, val, _ in node[3]:
            step(box, op, val, names)
        return box
    walk(w, on)
    return hero, korean, out


def main():
    heroes = [int(x) for x in sys.argv[1:]] or list(range(1, 9))
    src = track.load()
    jp, ko = World(src), World(built())
    bad = structure(jp, ko)
    r, n = rows(jp, ko, Names(src, False), Names(src, True))
    bad += r
    plan = planned()
    bad += menus(jp, src, plan)
    r, m = texts(jp, ko, plan)
    bad += r
    print(f'{len(jp.packs)} packs, {n} shop rows, {m} messages')
    ids = {h: v[0] for h, v in repack.load_ko().items()}
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(boxes, [(h, k) for h in heroes for k in (True, False)]))
    orig = {h: o for h, k, o in res if not k}
    for hero, korean, out in res:
        if not korean:
            continue
        new = {}
        for k, f in out.items():
            f = f - orig[hero].get(k, set())
            sec, i, node = k
            b = jp.packs[sec][i]
            m = (ids.get(b.md5, f'{sec}_{i}'), b.nodes[node][1])
            if f and m not in fit.SAME_AS_ORIGINAL:
                new.setdefault(m, set()).update(f)
        print(f'hero name {hero}: {len(new)} messages with faults the original does not have')
        bad += [f'hero {hero} {m}: {sorted(f)}' for m, f in sorted(new.items())]
    print('\n'.join(bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
