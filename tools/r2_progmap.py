"""Map addresses of the chapter 1 program (sector 378 at $4000) to the chapter 2 / 3 programs (16399, 30343):
the three are built from the same code with different layouts. For an address A, find the longest window of
ch1 bytes around A (from A-pre to A+post) that occurs exactly once in the other program; A' = match + pre.
Windows that contain program addresses may not match exactly, so several windows are tried and must agree."""
import os, sys
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SECS = {'ch1': 378, 'ch2': 16399, 'ch3': 30343}
SIZE = 20 * 2048


def progs(D):
    return {k: bytes(D[s * 2048:s * 2048 + SIZE]) for k, s in SECS.items()}


def find(src, dst, a, base=0x4000):
    o = a - base; votes = {}
    for pre in (0, 4, 8, 12, 16, 24):
        for post in (8, 12, 16, 24, 32):
            w = src[o - pre:o + post]
            if len(w) < 10: continue
            i = dst.find(w)
            if i >= 0 and dst.find(w, i + 1) < 0:
                votes.setdefault(i + pre + base, []).append(pre + post)
    if not votes: return None, 0
    best = max(votes, key=lambda k: (len(votes[k]), max(votes[k])))
    assert len(votes) == 1 or len(votes[best]) > 2 * max(len(v) for k, v in votes.items() if k != best), (hex(a), votes)
    return best, max(votes[best])


def free_runs(b, base=0x4000, minlen=256):
    runs = []; i = 0
    while i < len(b):
        if b[i] == 0xFF:
            j = i
            while j < len(b) and b[j] == 0xFF: j += 1
            if j - i >= minlen: runs.append((base + i, j - i))
            i = j
        else: i += 1
    return runs


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    pr = progs(D)
    sys.path.insert(0, os.path.dirname(__file__))
    import r2_engine
    sites = [0x59CB, 0x5A03, 0x5A27, 0x5A59, 0x755B, 0x56A2, 0x6158, 0x4C24, 0x4E13, 0x7FF6, 0x7FFA, 0x6038, 0x5F8E,
             0x434E, 0x4334, 0x51FD] + sorted(r2_engine.SYS_TII)
    for nm in ('ch2', 'ch3'):
        print(nm, 'free:', [(hex(a), n) for a, n in free_runs(pr[nm])])
        for s in sites:
            r, n = find(pr['ch1'], pr[nm], s)
            print('  %04X -> %s (%d)' % (s, hex(r) if r else None, n), 'delta', (r - s) if r else '')
    print('ch1 free:', [(hex(a), n) for a, n in free_runs(pr['ch1'])])


def fuzzy(src, dst, a, pre=12, post=20, maxmis=4, base=0x4000):
    """best position of the window with <= maxmis differing bytes (must be unique best)"""
    w = src[a - base - pre:a - base + post]; best = []
    import numpy as np
    s = np.frombuffer(w, np.uint8); d = np.frombuffer(dst, np.uint8)
    n = len(s)
    mis = np.zeros(len(d) - n + 1, int)
    for k in range(n): mis += (d[k:len(d) - n + 1 + k] != s[k])
    m = mis.min()
    hits = np.nonzero(mis == m)[0]
    if m > maxmis or len(hits) != 1: return None, int(m)
    return int(hits[0]) + pre + base, int(m)


def masked_score(src, dst, a, b, pre=24, post=24, base=0x4000):
    """mismatches between src around a and dst around b, ignoring 16-bit operands that are program addresses
    in both ($4000-$DFFF); returns (hard mismatches, soft)"""
    s = src[a - base - pre:a - base + post]; d = dst[b - base - pre:b - base + post]
    if len(s) != len(d): return 99, 0
    hard = soft = 0; i = 0
    while i < len(s):
        if s[i] == d[i]: i += 1; continue
        # part of a word that is an address in both?
        ok = False
        for j in (i - 1, i):
            if 0 <= j and j + 1 < len(s):
                ws = s[j] | s[j + 1] << 8; wd = d[j] | d[j + 1] << 8
                if 0x4000 <= ws < 0xE000 and 0x4000 <= wd < 0xE000 and abs(ws - wd) < 0x1000: ok = True
        if ok: soft += 1
        else: hard += 1
        i += 1
    return hard, soft


def locate(src, dst, a, deltas):
    cands = []
    for d0 in deltas:
        for d in range(d0 - 24, d0 + 25):
            h, s = masked_score(src, dst, a, a + d)
            cands.append((h, s, d))
    cands.sort()
    (h, s, d) = cands[0]
    unique = len(cands) < 2 or cands[1][0] > h or cands[1][2] == d
    return a + d, h, s, unique
