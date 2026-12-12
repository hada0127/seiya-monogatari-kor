"""Hero-name syllables: the 78 Hangul cells of the name-entry grid and how each is stored in the name.

The name ($2DEF) keeps the original byte format: a one-byte code A1–DD, optionally followed by a
dakuten byte DE/DF (the original stored ガ as カ+DE). Every text decoder turns "b DE"/"b DF" into
kana_table[b] + 1 / + 2 (except B3+DE, hard-wired to ヴ). The kana-table entry of a Hangul one-byte
code is an alias code F0 (4i+1) (tools/hangul.py), so the +1/+2 variants reach the glyph hook as
distinct codes and select an extra syllable: a grid syllable that has no one-byte code is stored as
base byte + DE/DF. All decoders (field, prologue, name screen, battle) and the menu/battle 8px
printers, the chapter narration (module 375) read these pairs.
"""
from encode import is_hangul

# Name syllables in the grid (Korean given names + common fantasy names), shown in this (sorted) order.
GRID = sorted(set(
    '가 강 건 경 고 구 기 나 노 니 다 도 동 라 란 레 렌 로 루 르 리 린 마 미 민 베 별 빈 상 서 선 성 세 소 '
    '수 스 슬 승 시 신 아 안 엘 연 영 예 오 올 우 원 유 윤 율 은 이 인 재 정 제 조 주 준 지 진 찬 채 카 크 키 '
    '태 트 하 한 해 현 호 훈 희'.split()))
# (78 = 6 rows x 13 columns; together with the party-name syllables this exactly fills the 81 tiles of
#  the 8px name font, tools/tiny.py)
assert len(GRID) == 78, len(GRID)
LETTERS = [chr(c) for c in range(0x41, 0x5B)]
DAKU = (0xDE, 0xDF)
VU_BASE = 0xB3          # B3 + DE is decoded as ヴ (SJIS 8394), not as table + 1

# particle pairs chosen at run time by the batchim of the last drawn glyph (code F1 p, p = 1..):
# (with batchim, without), and the spellings the translations use for them
PARTICLES = [('은', '는', ('은(는)', '(은)는')),
             ('이', '가', ('이(가)', '(이)가')),
             ('을', '를', ('을(를)', '(을)를')),
             ('과', '와', ('과(와)', '와(과)', '(과)와')),
             ('아', '야', ('아(야)', '(아)야'))]


def batchim(ch):
    """True when the name's last character takes 은/이/을 (final consonant). Letters: L M N R (엘 엠 엔 알)."""
    if is_hangul(ch):
        return (ord(ch) - 0xAC00) % 28 != 0
    return ch in 'LMNR0136783'


EXTBASE = 61            # glyph slot of rank 0 (right after the one-byte syllables, same in A, B, battle)


def _ranks(onebyte):
    """Rank r = 2i + v - 1 of pair (base i, variant v): the extra syllable's slot is EXTBASE + r, so the
    renderer needs no table. The bases are the first one-byte codes, which must all be syllables."""
    n = (len([c for c in GRID if c not in onebyte]) + 2) // 2
    assert all(is_hangul(c) for c in onebyte[:n]), 'trans/onebyte.txt must list the syllables first'
    return n, [(r // 2, r % 2 + 1) for r in range(2 * n)]


def plan(onebyte):
    """-> (codes {syllable: name bytes}, ext [(base index i, variant v 1/2, syllable)]).
    Extra syllables take the pairs in rank order; B3+DE (decoded as ヴ) is skipped."""
    one = {c: i for i, c in enumerate(onebyte)}
    _, pairs = _ranks(onebyte)
    pairs = [(i, v) for i, v in pairs if not (0xA1 + i == VU_BASE and v == 1)]
    extra = [c for c in GRID if c not in one]
    assert len(extra) <= len(pairs)
    ext = [(i, v, c) for (i, v), c in zip(pairs, extra)]
    codes = {c: bytes([0xA1 + one[c]]) for c in GRID if c in one}
    codes.update({c: bytes([0xA1 + i, DAKU[v - 1]]) for i, v, c in ext})
    return codes, ext


def shared_chars(onebyte):
    """Syllables placed right after the one-byte syllables in every text module (A, B, battle), in slot
    order: the extra name syllables by rank (an unreachable rank holds a particle form), then the other
    particle forms without a one-byte code."""
    n, pairs = _ranks(onebyte)
    _, ext = plan(onebyte)
    by = {(i, v): c for i, v, c in ext}
    parts = []
    for a, b, _ in PARTICLES:
        parts += [x for x in (a, b) if x not in onebyte and x not in parts]
    out = []
    for p in pairs:
        out.append(by[p] if p in by else (parts.pop(0) if parts else GRID[0]))
    return out + parts


def tables(onebyte, slots):
    """Renderer tables for a module whose glyph slot list is `slots`: (EXTN = number of bases,
    PTAB[2(p-1)+bat] = slot of particle p without (bat 0) / with (bat 1) batchim)."""
    n, _ = _ranks(onebyte)
    pos = {c: k for k, c in enumerate(slots) if c}
    for i, v, c in plan(onebyte)[1]:
        assert slots[EXTBASE + 2 * i + v - 1] == c, (c, i, v)
    ptab = []
    for a, b, _ in PARTICLES:
        assert pos[a] < 0x100 and pos[b] < 0x100
        ptab += [pos[b], pos[a]]
    return n, bytes(ptab)


def particle_tokens():
    """[(spelling, p)] longest first."""
    out = [(s, p + 1) for p, (_, _, ss) in enumerate(PARTICLES) for s in ss]
    return sorted(out, key=lambda x: -len(x[0]))


if __name__ == '__main__':
    from encode import load_onebyte
    ob = load_onebyte()
    codes, ext = plan(ob)
    print(len(GRID), 'grid syllables;', len(ext), 'extra:', ''.join(c for _, _, c in ext))
    print('one-byte:', ''.join(c for c in GRID if len(codes[c]) == 1))
