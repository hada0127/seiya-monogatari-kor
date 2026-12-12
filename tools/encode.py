"""Korean text -> game script bytes.

Byte encoding understood by the (unmodified) decode routine + our glyph hook:
  0x20 space, 0x2F-0x39 '/', digits, 0x41-0x5A A-Z  (1 byte, rendered fullwidth by BIOS)
  0xA1-0xDD  1-byte codes; the module's kana tables are rewritten to map them to frequent syllables/punctuation
  Hangul     2 bytes for glyph slot n (per display context): li = n // 252, t = n % 252,
             lead = 0xE0+li (li < 4), trail = t+1 skipping 0x25, 0x40, 0x5C
  punctuation  Shift-JIS fullwidth (rendered by BIOS)
  {n} 0x5C, {@} 0x40, {%hex} raw bytes.
"""
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ONEBYTE_FILE = os.path.join(ROOT, 'trans', 'onebyte.txt')
PUNCT = {'!': '！', '?': '？', '.': '．', ',': '，', '…': '…', '‥': '‥', '~': '～', '(': '（', ')': '）',
         '-': '－', "'": '’', '"': '”', ':': '：', '・': '・', '「': '「', '」': '」', '『': '『', '』': '』',
         '♪': '♪', '♥': '♥'}
TOKEN = re.compile(r'\{[^}]*\}|.', re.S)


def slot_code(n):
    li, t = divmod(n, 252)
    assert 0 <= li < 4, n
    trail = t + 1
    for skip in (0x25, 0x40, 0x5C):
        if trail >= skip:
            trail += 1
    return bytes([0xE0 + li, trail])


def decode_slot(lead, trail):
    if not 0xE0 <= lead < 0xE4:
        return None
    t = trail - 1 - (trail > 0x25) - (trail > 0x40) - (trail > 0x5C)
    return (lead - 0xE0) * 252 + t


def sjis(ch):
    return PUNCT.get(ch, ch).encode('cp932')


def load_onebyte():
    return open(ONEBYTE_FILE, encoding='utf-8').read().strip('\n')


def is_hangul(ch):
    return 0xAC00 <= ord(ch) <= 0xD7A3


def onebyte_entry(i, ch):
    """2-byte code stored in the kana table for 1-byte code 0xA1+i (glyph slot i for Hangul)."""
    return slot_code(i) if is_hangul(ch) else sjis(ch)


class Encoder:
    """codes: {hangul char: glyph slot} for one display context (1-byte syllables excluded)."""

    def __init__(self, codes, onebyte=None, particles=False):
        """particles: the display context's renderer knows code F1 p (tools/hangul.py): spellings like
        을(를) become one particle code whose form follows the batchim of the glyph drawn before it."""
        ob = onebyte if onebyte is not None else load_onebyte()
        assert len(ob) <= 61, len(ob)
        self.one = {c: 0xA1 + i for i, c in enumerate(ob)}
        self.codes = codes
        self.particles = particles

    def char(self, ch):
        if ch == ' ':
            return b'\x20'
        if re.fullmatch(r'[0-9A-Z/]', ch):
            return ch.encode()
        if ch in self.one:
            return bytes([self.one[ch]])
        if is_hangul(ch):
            if ch not in self.codes:
                raise KeyError(f'no glyph slot for {ch}')
            return slot_code(self.codes[ch])
        return sjis(ch)

    def text(self, s, marks=None):
        """Encode; '{|}' records the current byte offset into marks (list) and emits nothing."""
        out = bytearray()
        for t in tokens(s, self.particles):
            if isinstance(t, int):
                out += bytes([0xF1, t])
                continue
            if t == '{|}':
                if marks is None:
                    raise ValueError('unexpected {|}')
                marks.append(len(out))
            elif t == '{n}':
                out.append(0x5C)
            elif t == '{@}':
                out.append(0x40)
            elif t.startswith('{%'):
                out += b'\x25' + bytes.fromhex(t[2:-1])
            elif t.startswith('{$'):  # battle escape
                out += b'\x24' + bytes.fromhex(t[2:-1])
            elif t == '{r}':
                out.append(0x0D)
            elif t.startswith('{') and len(t) > 1:
                raise ValueError(f'unknown tag {t}')
            else:
                out += self.char(t)
        return bytes(out)


def _particle_re():
    import namegrid
    toks = namegrid.particle_tokens()
    return re.compile('|'.join(re.escape(t) for t, _ in toks)), dict(toks)


def tokens(s, particles=False):
    """TOKEN split; with particles, particle spellings (을(를), (이)가 ...) become their number p."""
    if not particles:
        return TOKEN.findall(s)
    pre, num = _particle_re()
    out = []
    pos = 0
    for m in pre.finditer(s):
        out += TOKEN.findall(s[pos:m.start()])
        out.append(num[m.group(0)])
        pos = m.end()
    return out + TOKEN.findall(s[pos:])


def make_onebyte(texts, n=61):
    from collections import Counter
    c = Counter()
    for s in texts:
        for t in TOKEN.findall(s):
            if len(t) == 1 and t != ' ' and not re.fullmatch(r'[0-9A-Z/]', t):
                c[t] += 1
    return ''.join(ch for ch, _ in c.most_common(n))


if __name__ == '__main__':
    for n in range(1008):
        b = slot_code(n)
        assert b[1] not in (0, 0x25, 0x40, 0x5C) and decode_slot(*b) == n
    print('ok', load_onebyte())
