"""Break Korean dialogue into lines for the message box it is really shown in (rules: tools/layout.py).

fit(world, ko, names) -> {(blob md5, key): text}: the translations with final {n} / {w} breaks.
{w} marks a line that is exactly full: the game moves to the next line by itself, so nothing is written there.
Lines are only broken at spaces; the breaks written by the translator are kept while they fit.
"""
import itertools
import re

from encode import TOKEN
from layout import Box, ko_ops, step

HERO_TAG = re.compile(r'\{%00[0-9a-f]{2}00\}', re.I)
LABEL = re.compile(r'(\{%0500\})?\{%0407\}.*\{%05ff\}$|.*\{%05ff\}$', re.I)
DEFAULT_WIN = (3, 17, 26, 10)
MENU = re.compile(r'\{%05ff\}', re.I)
DOTS = ('‥', '…', '・')         # a row of dots may break anywhere
SPACE = [('sp', None, None)]
_ops = {}


def ops(s):
    if s not in _ops:
        _ops[s] = ko_ops(s)
    return _ops[s]


def play(box, seq, names):
    """Step the ops of seq. -> (events, True when the last glyph filled its line)."""
    ev, last = [], None
    for op in seq:
        if op[0] == 'tag':
            continue
        e = step(box, op[0], op[1], names)
        last = e[-1] if e else None
        ev += e
    return ev, last in ('wrap', 'page')


def faults(box, text, names, more=False):
    """Layout faults of text (one message, {n}/{w}/{@} final) from entry state box; box is advanced.
    more: another message goes on printing in the same box."""
    return seq_faults(box, ops(text), names, more)


def seq_faults(box, seq, names, more=False):
    out = set()
    seq = [o for o in seq if o[0] != 'tag']
    full = None                     # event of the previous op when it filled the line
    for i, (op, val, _) in enumerate(seq):
        nxt = seq[i + 1][0] if i + 1 < len(seq) else None
        if full and op in ('g', 'name', 'digits', 'icon') and not (seq[i - 1][1] in DOTS and val in DOTS):
            out.add('mid')          # word cut by the automatic wrap
        if full and op == 'nl':
            out.add('blank')
        if full and op == 'sp':
            out.add('indent')
        if op == 'auto':
            if not full:
                out.add('notfull')
            full = None
            continue
        ev = step(box, op, val, names)
        if 'midname' in ev:
            out.add('mid')
        e = ev[-1] if ev else None
        if e in ('page', 'nlpage') and not (e == 'page' and (nxt == 'wait' or (nxt is None and not more))):
            out.add('page')
        full = e if e in ('wrap', 'page') else (full if op == 'align' and not ev else None)
    return out


def signature(line):
    """A line pushed to the right with spaces: drop spaces until it fits the 16 glyphs of a full line."""
    m = re.match(r'((?:\{[^}]*\})*)( {4,})(\S.*)$', line)
    if not m:
        return line
    n = sum(o[0] in ('g', 'sp') for o in ops(m[3]))
    return m[1] + ' ' * min(len(m[2]), max(1, 15 - n)) + m[3]


def words(line):
    """Split at single spaces; runs of spaces (used to place text) stay inside the word."""
    if re.match(r'(\{[^}]*\})* {4,}', line):
        return [line]
    return re.split(r'(?<! ) (?! )', line)


def greedy(lines, boxes, names, cont=False):
    """Fill lines word by word. boxes: the possible entry states. cont: the box may already hold text on this
    line. -> text of one page (no {@})."""
    boxes = [Box(b) for b in boxes]
    todo = [(li, wi, w) for li, line in enumerate(lines) for wi, w in enumerate(words(line))]
    out, full, hero = '', False, False

    def attempt(w, space):
        tr, fills, ok = [Box(b) for b in boxes], [], True
        for b in tr:
            if space and play(b, SPACE, names)[1]:
                ok = False
            e, f = play(b, ops(w), names)
            ok &= len(e) == (1 if f else 0)
            fills.append(f)
        return tr, fills, ok and (not any(fills) or (all(fills) and not hero and not HERO_TAG.search(w)))

    for n, (li, wi, w) in enumerate(todo):
        brk = False
        if n and wi == 0:
            brk = not full
        elif n or cont:
            if not full:
                brk = not attempt(w, wi > 0)[2] and any(b.open and b.col > b.start() for b in boxes)
        if brk:
            out += '{n}'
            hero = False
            for b in boxes:
                b.enter()
                b.newline()
        space = wi > 0 and not brk and not full
        boxes, fills, _ = attempt(w, space)
        out += ' ' * space + w
        hero |= bool(HERO_TAG.search(w))
        full = bool(fills) and all(fills)
        if full and n + 1 < len(todo):
            out += '{w}'
            hero = False
    return out


def candidates(page):
    """Ways to read the translator's lines, from as written to fully joined."""
    lines = [signature(x) for x in page.split('{n}')]
    n = len(lines) - 1
    yield lines
    keep = {i for i in range(n) if lines[i + 1].startswith(('{%04', '  ')) or not lines[i + 1] or not lines[i]}
    if n < 1 or n > 5 or '{%05' in page.replace('{%0500}', ''):
        return
    for joined in range(1, n + 1):
        for js in itertools.combinations([i for i in range(n) if i not in keep], joined):
            cur = [lines[0]]
            for i in range(n):
                if i in js:
                    cur[-1] = cur[-1].rstrip(' ') + ' ' + lines[i + 1].lstrip(' ')
                else:
                    cur.append(lines[i + 1])
            yield cur


def fit_segment(text, boxes, names_by_len, more, cont):
    """-> (text with final breaks, remaining faults). boxes: entry states (KO); cont: may start mid-line."""
    pages = text.split('{@}')
    out, bad = [], set()
    for pi, page in enumerate(pages):
        if not page:
            out.append(page)
            continue
        best = None
        for names in names_by_len if HERO_TAG.search(page) else names_by_len[:1]:
            for lines in candidates(page):
                t = greedy(lines, boxes, names, cont and pi == 0)
                f = set()
                for b in boxes:
                    f |= faults(Box(b), t + ('{@}' if pi < len(pages) - 1 else ''), names, more)
                if best is None or len(f) < len(best[1]):
                    best = (t, f)
                if not f:
                    break
            if not best[1]:
                break
        out.append(best[0])
        bad |= best[1]
        nb = []
        for b in boxes:
            b = Box(b)
            b.open = 0
            nb.append(b)
        boxes = nb
        if pi == 0:
            cont = False
    return '{@}'.join(out), bad


def segments(blob, key, text):
    """Split a translation where a script entry points into the message ({|}, see repack.insert_mark)."""
    from repack import insert_mark
    from extract import messages, translatable
    from script import BASE, entries
    a = int(key, 16)
    inner = sorted(n[4] for n in blob.nodes if n[0] == 't' and n[1] == key and n[2])
    if inner:
        toks = blob.toks
        for p in inner:
            text = insert_mark(text, blob.buf, toks, a, p)
    return text.split('{|}')


def default_box(ja):
    """Entry state for a message that no known path reaches: a portrait box unless the original has a longer line
    (or the colour codes of narration and books)."""
    longest = max(sum(o[0] in ('g', 'sp') for o in ops(x)) for x in re.split(r'\{n\}|\{@\}', ja))
    b = Box()
    b.win, b.face, b.open = DEFAULT_WIN, int(longest < 12 and '{%04' not in ja), 1
    b.col, b.row = b.start(), 0
    return b


# pieces that finish the word printed by the piece before them (no space between)
JOINED = re.compile(r'(가|다|요|면|에|아|야|지|어|만|네|오|는|고|어라)(?=$|[!?.,‥… {])|나슈|라기보다|오오|끼이|을\(를\)|[!?.,‥…・]')
TAG = re.compile(r'\{%[^}]*\}')


def chained(world, text):
    """Keys of messages that go on printing on the line of the message before them as a new word."""
    from layout import CLOSE, REOPEN
    out = set()
    for p in world.packs.values():
        for b in p.values():
            prev = None
            for n in b.nodes:
                if n[0] == 't':
                    t = text.get((b.md5, n[1], n[2]))
                    if t is None:
                        prev = None
                        continue
                    if prev and prev[-1] not in ' }' and not JOINED.match(TAG.sub('', t)):
                        out.add((b.md5, n[1], n[2]))
                    prev = TAG.sub('', t)
                elif n[0] == 'e' or n[1] in CLOSE or n[1] in REOPEN or n[1] in (0x5B, 9, 10) or \
                        (n[1] == 0x14 and n[2][0]):
                    prev = None
    return out


class Fitter:
    """Runs the scripts with the Korean text and fits every message."""

    def __init__(self, world, ko, jd, t2, hero=8):
        from layout import Names
        self.w, self.jd = world, jd
        self.jp = Names(t2, False, hero)
        self.names = [Names(t2, True, h) for h in (hero, 6, 5, 4, 3)]
        self.blobs = {b.md5: b for p in world.packs.values() for b in p.values()}
        self.seg = {}                       # (md5, key, segment) -> source text
        for (h, k), t in ko.items():
            if h in self.blobs:
                for i, s in enumerate(segments(self.blobs[h], k, t)):
                    self.seg[h, k, i] = s
        for k in self._pages(t2):
            if not MENU.search(self.seg.get(k, '{%05ff}')) and not self.seg[k].endswith('{@}'):
                self.seg[k] += '{@}'
        self.fit = dict(self.seg)
        self.chained = chained(world, self.seg)
        self.bad = {}

    def _pages(self, t2):
        """Messages whose original text always ends by filling the last row: the game then waits for a button and
        clears the box by itself. A shorter translation needs {@} there (the same routine, see $7061 and $72BF)."""
        from layout import Names, walk
        ends = {}
        for hero in (1, 4, 8):
            names = Names(t2, False, hero)

            def on(sec, i, node, box):
                if box.win is None:
                    return box
                box = Box(box)
                play(box, node[3], names)
                if any(o[0] != 'tag' for o in node[3]):
                    ends.setdefault((self.w.packs[sec][i].md5, node[1], node[2]), set()).add(
                        not box.open and node[3][-1][0] != 'wait')
                return box
            walk(self.w, on)
        return [k for k, v in ends.items() if v == {True}]

    def _walk(self, ko=True):
        """{key: {entry state key: box}} with the current Korean text (or the original)."""
        from layout import walk
        ctx = {}
        names = self.names[0] if ko else self.jp

        def on(sec, i, node, box):
            if box.win is None:
                return box
            key = (self.w.packs[sec][i].md5, node[1], node[2])
            ctx.setdefault(key, {})[box.key()] = box
            t = self.fit.get(key) if ko else None
            box = Box(box)
            play(box, ops(t) if t is not None else node[3], names)
            return box
        walk(self.w, on)
        return ctx

    def _overflows(self):
        """Entry states in which the original text itself does not fit its box: they come from paths the game
        never takes (or are the original's own pages), {key: set of state keys}."""
        out = {}
        for (h, k, s), states in self._walk(ko=False).items():
            node = next(n for n in self.blobs[h].nodes if n[0] == 't' and n[1] == k and n[2] == s)
            for sk, box in states.items():
                if 'page' in seq_faults(Box(box), node[3], self.jp):
                    out.setdefault((h, k, s), set()).add(sk)
        return out

    def run(self, passes=5):
        cache = {}
        over = self._overflows()
        for n in range(passes):
            ctx = self._walk()
            new, self.bad = {}, {}
            for key, src in self.seg.items():
                boxes = [b for k, b in ctx.get(key, {}).items() if k not in over.get(key, ())]
                if key in ctx and not boxes:
                    boxes = list(ctx[key].values())
                label = LABEL.match(src)
                if label:       # speaker names and menus start a box (a mid-line state is not a real path)
                    boxes = [b for b in boxes if not b.open or b.col == b.start()] or boxes
                if not boxes:
                    boxes = [default_box(self.jd[key[:2]])]
                cont = not label and any(b.open and b.col > b.start() for b in boxes)
                if cont and key in self.chained and src[0] != ' ':
                    src = ' ' + src
                ck = (src, frozenset(b.key() for b in boxes))
                if ck not in cache:
                    cache[ck] = fit_segment(src, boxes, self.names, False, cont)
                new[key], bad = cache[ck]
                if bad:
                    self.bad[key] = (bad, boxes)
            changed = sum(new[k] != self.fit[k] for k in new)
            self.fit = new
            print(f'fit pass {n}: {changed} changed, {len(self.bad)} do not fit')
            if not changed:
                break
        return self.fit


# Messages that overflow their box in the original too (or only on paths that are never taken), checked by hand.
SAME_AS_ORIGINAL = {('03191_01', '00f5'), ('03191_01', '02ef'), ('03455_03', '011e'), ('03719_01', '02b4'),
                    ('03807_02', '08f2'), ('04775_01', '071a'), ('04335_05', '0179'),
                    ('03279_01', '0545'), ('05127_01', '0545')}


def fit_all(t2, ko):
    """ko: repack.load_ko(). -> ({md5: {key: final text}}, Fitter). Fails when a translation does not fit its box."""
    from layout import World
    f = Fitter(World(t2), {(h, k): t for h, (_, kd, _) in ko.items() for k, t in kd.items()},
               {(h, k): t for h, (_, _, jd) in ko.items() for k, t in jd.items()}, t2)
    f.run()
    bad = [(ko[h][0], k, sorted(v[0]), f.seg[h, k, s]) for (h, k, s), v in f.bad.items()
           if (ko[h][0], k) not in SAME_AS_ORIGINAL]
    if bad:
        raise ValueError('text does not fit its message box:\n' + '\n'.join(map(str, bad)))
    out = {}
    for (h, k, s) in sorted(f.fit):
        t = f.fit[h, k, s]
        d = out.setdefault(h, {})
        d[k] = d[k] + '{|}' + t if s else t
    return out, f


def fit_unplaced(kd, jd, names):
    """Final texts of a blob that no scene is known to use (tools/loose.py)."""
    return {k: fit_segment(t, [default_box(jd[k])], [names], False, False)[0] for k, t in kd.items()}
