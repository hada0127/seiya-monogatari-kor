"""Word-wrap Korean dialogue for the 12px-glyph message box.

The game auto-wraps mid-word when a line overflows, so we insert {n} at spaces first.
Line limit per message: 16 glyphs when the original had a line of 12+ glyphs, else 11 (portrait box).
"""
import re

TOK = re.compile(r'\{[^}]*\}|.', re.S)
BREAK = re.compile(r'(\{n\}|\{@\})')


def vis_len(s):
    """Glyph count; a particle spelling like 을(를) is one glyph (one code, form picked at run time)."""
    from encode import tokens
    return sum(1 for t in tokens(s, True) if isinstance(t, int) or not t.startswith('{'))


def limit_for(ja):
    lines = BREAK.split(re.sub(r'\{%[^}]*\}', '', ja))
    m = max(len(x) for x in lines[::2])
    return 16 if m >= 12 else 11


def wrap_line(line, L):
    if vis_len(line) <= L:
        return line
    words = line.split(' ')
    out, cur = [], ''
    for w in words:
        cand = w if not cur else cur + ' ' + w
        if vis_len(cand) <= L or not cur:
            cur = cand
        else:
            out.append(cur)
            cur = w
    out.append(cur)
    return '{n}'.join(out)


def wrap(ko, ja):
    L = limit_for(ja)
    parts = BREAK.split(ko)
    for i in range(0, len(parts), 2):
        parts[i] = wrap_line(parts[i], L)
    return ''.join(parts)



def chain_breaks(texts, conts, limits):
    """texts[i] continues on the same line as texts[i+1] when conts[i]. Track the running length of the
    shared line across the whole chain and end a piece with {n} when the next piece would overflow it,
    so the game does not break the next word in the middle. limits[i] = line limit of piece i."""
    out = list(texts)
    carry = 0
    for i, t in enumerate(out):
        parts = BREAK.split(t)
        segs = parts[::2]
        end = (carry if len(segs) == 1 else 0) + vis_len(segs[-1])
        end %= limits[i]  # the game wraps by itself once a line is full: keep only the current line
        if i + 1 < len(out) and conts[i] and not (t.endswith('{n}') or t.endswith('{@}')):
            nxt = vis_len(BREAK.split(out[i + 1])[0])
            if end and end + nxt > limits[i]:
                out[i] = t + '{n}'
                carry = 0
            else:
                carry = end
        else:
            carry = 0
    return out
