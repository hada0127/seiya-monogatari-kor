"""Learn 8x4x4-style johab part sets from a precomposed bitmap font (OR composition)."""
import numpy as np

V_VERT = [0, 1, 2, 3, 4, 5, 6, 7, 20]          # ㅏㅐㅑㅒㅓㅔㅕㅖㅣ
V_HORZ = [8, 12, 13, 17, 18]                    # ㅗㅛㅜㅠㅡ
V_MIX = [9, 10, 11, 14, 15, 16, 19]             # ㅘㅙㅚㅝㅞㅟㅢ


def cho_set(v, t):
    if t == 0:
        if v in V_VERT: return 0
        if v in (8, 12, 18): return 1       # ㅗㅛㅡ
        if v in (13, 17): return 2          # ㅜㅠ
        if v in (9, 10, 11, 19): return 3   # ㅘㅙㅚㅢ
        return 4                            # ㅝㅞㅟ
    if v in V_VERT: return 5
    if v in V_HORZ: return 6
    return 7


def jung_set(c, t, n=4):
    kk = c in (0, 1, 15)  # ㄱ ㄲ ㅋ
    if n == 2:
        return int(t != 0)
    return (0 if kk else 1) + (2 if t else 0)


def jong_set(v, n=4):
    if n == 1:
        return 0
    if v in (0, 2, 9): return 0                 # ㅏㅑㅘ
    if v in (4, 6, 11, 14, 16, 19, 20): return 1  # ㅓㅕㅚㅝㅟㅢㅣ
    if v in (1, 3, 5, 7, 10, 15): return 2     # ㅐㅒㅔㅖㅙㅞ
    return 3                                    # ㅗㅛㅜㅠㅡ


def decompose(s):
    s -= 0xAC00
    return s // 588, (s % 588) // 28, s % 28


def learn(targets, weights, nj=4, nt=4, iters=8):
    """targets: {syllable_code: 12x12 bool}. Returns parts dict and error stats."""
    keys = list(targets)
    usage = []
    for k in keys:
        c, v, t = decompose(k)
        usage.append((('C', cho_set(v, t), c), ('V', jung_set(c, t, nj), v), ('T', jong_set(v, nt), t) if t else None))
    parts = {}
    # init: intersection over targets of the part (rough), then refine
    for (k, u) in zip(keys, usage):
        for p in u:
            if p is None: continue
            parts[p] = parts.get(p, np.ones((12, 12), bool)) & targets[k]
    T = np.array([targets[k] for k in keys])
    W = np.array([weights.get(k, 1.0) for k in keys])
    plist = sorted(parts)
    pidx = {p: i for i, p in enumerate(plist)}
    users = [[] for _ in plist]
    for i, u in enumerate(usage):
        for p in u:
            if p is not None: users[pidx[p]].append(i)
    P = np.array([parts[p] for p in plist])
    U = [[pidx[p] for p in u if p is not None] for u in usage]
    for it in range(iters):
        for j in range(len(plist)):
            idx = users[j]
            others = np.zeros((len(idx), 12, 12), bool)
            for n, i in enumerate(idx):
                for q in U[i]:
                    if q != j: others[n] |= P[q]
            tg = T[idx]; w = W[idx][:, None, None]
            err_on = ((~tg) * w).sum(0)
            err_off = ((tg & ~others) * w).sum(0)
            P[j] = err_on < err_off
        comp = np.array([np.logical_or.reduce([P[q] for q in u]) for u in U])
        err = (comp != T).sum((1, 2))
    return {p: P[pidx[p]] for p in plist}, dict(zip(keys, err))
