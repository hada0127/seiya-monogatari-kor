"""Message box layout model: runs the script packs symbolically and places every glyph like the game does.

Rules read from module B ($7044 text loop, $7283 wrap test, $728F newline, $730F window reset; A is the same):
  - `%06 x y w h` defines a window and closes the current one; it opens at the first text (cursor at x+1, or
    x+8 when a portrait (%5B) is up; first row y+1, 2 tiles per row).
  - A glyph is 1.5 tiles (pairs share 3). After each glyph the game starts a new line by itself when fewer than
    3 tiles are left, so a line that is exactly full must NOT be followed by {n}: that would leave an empty row.
  - A new line past the last row waits for a button and clears the box, including the speaker name.
  - {@} waits; the next text starts in a cleared box.
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from extract import parse
from script import BASE

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HERO = 8                                   # longest hero name (glyphs)
CLOSE = {0x06, 0x0E, 0x2F}                 # drop window and portrait
REOPEN = {0x13, 0x29, 0x2A, 0x2D, 0x2E, 0x32, 0x34, 0x3A}   # next text starts in a cleared box
GOTO01 = {0x19, 0x1A, 0x1D, 0x1E, 0x1F, 0x28, 0x5C, 0x56}   # (blob, entry) = first two arguments
GOTOLAST = {0x0B, 0x0D, 0x20, 0x22, 0x24, 0x25, 0x3C, 0x40, 0x54}  # = last two arguments


class Box:
    """Cursor state. col is the tile column relative to the window x."""
    __slots__ = ('win', 'face', 'open', 'col', 'row', 'par', 'page', 'n')

    def __init__(self, src=None):
        for k in self.__slots__:
            setattr(self, k, getattr(src, k) if src else None)
        if src is None:
            self.win, self.face, self.open, self.col, self.row, self.par, self.page, self.n = None, 0, 0, 0, 0, 0, 0, 0

    def key(self):
        # the position of the window on screen does not matter
        return (self.win and self.win[2:], self.face, self.open, self.col if self.open else 0, self.row if self.open else 0,
                self.par if self.open else 0)

    @property
    def rows(self):
        return (self.win[3] - 2) // 2

    def start(self):
        return 8 if self.face else 1

    def enter(self):
        if not self.open:
            self.open, self.col, self.row, self.par, self.n = 1, self.start(), 0, 0, 0

    def newline(self):
        """-> True when the box was full (button wait, box cleared)."""
        self.col, self.par, self.n = self.start(), 0, 0
        self.row += 1
        if self.row >= self.rows:
            self.open = 0
            return True
        return False

    def _check(self, need):
        """-> None, 'wrap' or 'page'."""
        if self.win[2] - self.col < need:
            return 'page' if self.newline() else 'wrap'
        return None

    def glyph(self):
        self.enter()
        self.col += 2 if self.par else 1
        self.par ^= 1
        self.n += 1
        return self._check(3)

    def align(self, need=3):
        if self.par:
            self.col, self.par = self.col + 1, 0
            return self._check(need)
        return None

    def icon(self):
        self.enter()
        ev = self.align()
        self.enter()
        self.col += 2
        return self._check(3) or ev

    def digit(self):
        self.enter()
        self.col += 1
        return self._check(2)


class Names:
    """Lengths of inserted names: %00 = party, %01 = item (id), %02 = place, %68 = spell."""
    BASE = {0: 0xB096, 1: 0xB0AD, 2: 0xB71E, 0x68: 0xB67B}

    def __init__(self, t2, korean, hero=HERO):
        import strtab
        self.m = strtab.mod_image(t2, 'B')
        self.ko = strtab.load_names() if korean else None
        self.hero = hero
        self.len = {}

    def text(self, op, i):
        import strtab
        a = self.BASE[op] - 0x6000
        for _ in range(i):
            while self.m[a]:
                a += 1
            a += 1
        # %01 id 0 starts inside the terminator before the item list
        ja = strtab.decode(self.m, a + 0x6000, True)[0]
        return ja if self.ko is None else self.ko.get(ja, ja)

    def length(self, op, i):
        if op == 0 and i == 0:
            return self.hero
        if (op, i) not in self.len:
            self.len[op, i] = len(self.text(op, i))
        return self.len[op, i]


def glyph_len(buf, p, L):
    """Is this text token a glyph? (DE/DF after a kana/one-byte code belongs to the glyph before it)."""
    return 0 if buf[p] in (0xDE, 0xDF) else 1


def text_ops(buf, toks):
    """[(kind, value, pos)] of consecutive text tokens."""
    out = []
    for _, p, L in toks:
        b = buf[p]
        if b == 0x25:
            op = buf[p + 1]
            if op in (0, 1, 2, 0x68):
                out.append(('name', (op, buf[p + 3]), p))
            elif op == 3:
                out.append(('icon', buf[p + 3], p))
            elif op == 0x69:
                out.append(('digits', bytes(buf[p + 2:p + L - 1]), p))
            elif op == 0x6A:
                out.append(('align', None, p))
            else:
                out.append(('tag', None, p))
        elif b == 0x40:
            out.append(('wait', None, p))
        elif b == 0x5C:
            out.append(('nl', None, p))
        elif b == 0x20 or bytes(buf[p:p + 2]) == b'\x81\x40':
            out.append(('sp', None, p))
        elif glyph_len(buf, p, L):
            out.append(('g', bytes(buf[p:p + L]), p))
    return out


def step(box, op, val, names):
    """Apply one text op. -> list of events ('wrap'/'page', glyph index inside a name or None)."""
    ev = []
    if op in ('g', 'sp'):
        ev.append(box.glyph())
    elif op == 'nl':
        box.enter()
        ev.append('nlpage' if box.newline() else None)
    elif op == 'auto':
        pass
    elif op == 'wait':
        box.open = 0
    elif op == 'icon':
        ev.append(box.icon())
    elif op == 'align':
        ev.append(box.align())
    elif op == 'digits':
        box.enter()
        ev.append(box.align(2))
        for _ in val:
            ev.append(box.digit())
    elif op == 'name':
        box.enter()
        n = names.length(*val)
        for i in range(n):
            e = box.glyph()
            ev.append('midname' if e and i < n - 1 else e)
    return [e for e in ev if e]


def ko_ops(s):
    """text_ops() of a Korean source string."""
    from encode import tokens
    out = []
    for t in tokens(s, True):
        if isinstance(t, int):
            out.append(('g', t, None))
        elif t == ' ':
            out.append(('sp', None, None))
        elif t == '{n}':
            out.append(('nl', None, None))
        elif t == '{@}':
            out.append(('wait', None, None))
        elif t == '{w}':
            out.append(('auto', None, None))
        elif t.startswith('{%'):
            b = bytes.fromhex(t[2:-1])
            op = b[0]
            if op in (0, 1, 2, 0x68):
                out.append(('name', (op, b[2]), None))
            elif op == 3:
                out.append(('icon', b[2], None))
            elif op == 0x69:
                out.append(('digits', b[1:-1], None))
            elif op == 0x6A:
                out.append(('align', None, None))
            else:
                out.append(('tag', None, None))
        elif t.startswith('{'):
            raise ValueError(t)
        else:
            out.append(('g', t, None))
    return out


class Blob:
    """Nodes of one script blob: ('t', key, segment, jp ops) | ('c', op, args) | ('e',).
    key = hex offset of the message (as in trans/), segment = part number when an entry points inside it."""

    def __init__(self, buf):
        self.buf = buf
        self.md5 = hashlib.md5(buf).hexdigest()
        _, self.ptrs, _, toks = parse(buf)
        self.toks = toks
        targets = {w - BASE for w in self.ptrs if w}
        self.nodes, self.at = [], {}
        k, msg, seg = 0, None, 0
        while k < len(toks):
            kind, p, L = toks[k]
            self.at[p] = len(self.nodes)
            if kind == 'text':
                j = k + 1
                while j < len(toks) and toks[j][0] == 'text' and toks[j][1] not in targets:
                    j += 1
                if msg is None:
                    msg, seg = p, 0
                self.nodes.append(('t', f'{msg:04x}', seg, text_ops(buf, toks[k:j]), p))
                seg += 1
                k = j
                continue
            msg = None
            if kind == 'cmd':
                self.nodes.append(('c', buf[p + 1], bytes(buf[p + 2:p + L]), p))
            elif kind == 'end':
                self.nodes.append(('e',))
            k += 1

    def entry(self, e):
        if e >= len(self.ptrs) or not self.ptrs[e]:
            return None
        return self.at.get(self.ptrs[e] - BASE)


SHARED = 1311


class World:
    """Every script pack of the disc. Packs that are loaded over a scene (sector offset 52, and the event
    scenes) refer to the blobs of the scene's main pack."""

    def __init__(self, t2):
        from scan_scripts import scan
        from lzss import decompress
        self.packs = {}
        cache = {}
        for sec, bl in scan(t2):
            p = {}
            for i, b in enumerate(bl):
                if not b:
                    continue
                buf = bytes(decompress(t2, sec * 2048 + b[0] + 8, b[2])[0])
                if buf not in cache:
                    try:
                        cache[buf] = Blob(buf)
                    except (ValueError, IndexError):
                        cache[buf] = None
                if cache[buf]:
                    p[i] = cache[buf]
            if p:
                self.packs[sec] = p
        self.base = {s: self._base(s) for s in self.packs}

    def _base(self, sec):
        refs = {(n[2][0], n[2][1]) for b in self.packs[sec].values() for n in b.nodes
                if n[0] == 'c' and n[1] in (9, 10) and 0 < n[2][0] < 0x80}

        def miss(s):
            p = self.packs[s]
            return sum(1 for b, e in refs if b - 1 not in p or p[b - 1].entry(e) is None)
        return min(self.packs, key=lambda s: (miss(s), s != sec, abs(s - sec)))

    def target(self, sec, i, b, e):
        """Node (sec, blob, node) that `(b, e)` refers to from blob i of pack sec; None = unknown."""
        if b >= 0x80:
            sec, i = SHARED, (b & 0x7F) - 1
        elif b:
            sec, i = self.base[sec], b - 1
        bl = self.packs.get(sec, {}).get(i)
        k = bl.entry(e) if bl else None
        return None if k is None else (sec, i, k)


def advance(box, node):
    """Window effects of a command."""
    op, a = node[1], node[2]
    if op not in CLOSE and op not in REOPEN and op not in (0x14, 0x5B):
        return box
    box = Box(box)
    if op in CLOSE:
        box.open = box.face = 0
        if op == 0x06:
            box.win = tuple(a[:4])
    elif op in REOPEN or (op == 0x14 and a[0]):
        box.open = 0
    elif op == 0x5B:
        box.face = 1
        if box.win:
            box.enter()
    return box


def walk(world, on_text, limit=3000000):
    """Visit every reachable (node, box state). on_text(sec, blob index, node, box) -> the box after it.
    Interprocedural: a `%0a` call is summarized per entry state, so deep call chains stay cheap."""
    seen, work = set(), []
    callers, exits = {}, {}

    def push(proc, at, box):
        key = (proc, at, box.key())
        if key not in seen:
            seen.add(key)
            work.append((proc, at, box))

    def call(at, box):
        proc = (at, box.key())
        push(proc, at, box)
        return proc

    start = Box()
    for sec, p in world.packs.items():
        for i, bl in p.items():
            for e in range(len(bl.ptrs)):
                k = bl.entry(e)
                if k is not None:
                    call((sec, i, k), start)
    while work:
        proc, (sec, i, k), box = work.pop()
        if len(seen) > limit:
            raise RuntimeError('layout: too many states')
        nodes = world.packs[sec][i].nodes
        if k >= len(nodes):
            continue
        node = nodes[k]
        nxt = (sec, i, k + 1)
        if node[0] == 't':
            push(proc, nxt, on_text(sec, i, node, box))
        elif node[0] == 'e':
            key = box.key()
            if key not in exits.setdefault(proc, {}):
                exits[proc][key] = box
                for cproc, cat in list(callers.get(proc, ())):
                    push(cproc, cat, box)
        else:
            op, a = node[1], node[2]
            box = advance(box, node)
            if op == 0x0A:
                t = world.target(sec, i, a[0], a[1])
                if t:
                    sub = (t, box.key())
                    callers.setdefault(sub, set()).add((proc, nxt))
                    call(t, box)
                    for b in list(exits.get(sub, {}).values()):
                        push(proc, nxt, b)
                    continue
            elif op == 0x09:
                t = world.target(sec, i, a[0], a[1])
                if t:
                    push(proc, t, box)
                continue
            elif op == 0x57:
                for c in range(0, len(a) - 1, 2):
                    t = world.target(sec, i, a[c], a[c + 1])
                    if t:
                        push(proc, t, box)
                continue
            elif op in GOTO01 or op in GOTOLAST:
                t = world.target(sec, i, *(a[:2] if op in GOTO01 else a[-2:]))
                if t:
                    push(proc, t, box)
            push(proc, nxt, box)
    return len(seen)
