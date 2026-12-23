"""Fit the script's cue times to a scene's black-screen list (THE rule: no cue is prepared, shown or cleared
during a black; a cue never runs across one).
  A cue's show time [start, end] must not touch [black.start - MARGIN, black.end + MARGIN].
  The engine draws the next cue into VRAM the scene never uses, as soon as the previous cue is up, and never
  while the display is off; so a cue needs PREP s of non-black time between the previous cue's start and its
  own start (it may be drawn BEFORE a black and shown just after it).
  A cue crossing a black is split at its '|' into a piece before and one after; with no '|', it keeps the
  side holding most of its time. Pieces shorter than MIN_SHOW are dropped (reported).
usage: r1_timing.py <track> <cutlist json>   (prints the fitted cues and every change)"""
import json, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import r1_script

PREP = 0.60      # s the engine needs to draw a cue before it shows (must not overlap a black)
MARGIN = 0.12    # s kept clear on both sides of a black
MIN_SHOW = 0.70  # s shortest cue we keep
GAP = 0.10       # s between consecutive cues


def blacks_of(cut):
    return [(e['start'], e['end']) for e in cut['events'] if e['kind'] == 'black' and e['end'] > -1]


def clear(a, b, bl):
    """True if [a, b] touches no black (with margins)."""
    return all(b <= s - MARGIN + 1e-6 or a >= e + MARGIN - 1e-6 for s, e in bl)


MIN_PIECE = 0.45  # s shortest clear stretch between blacks that may carry part of a line


def spread(en, ivs):
    """share the words of en over the clear intervals ivs (in order), breaking at '|', then sentence ends,
    then commas; each piece gets text in proportion to its time. -> [(a, b, text)]"""
    toks = []
    for part in en.split('|'):
        ws = part.split()
        for wi, w in enumerate(ws):
            st = 3 if wi == len(ws) - 1 else (2 if w[-1] in '.!?' else (1 if w[-1] in ',;:' else 0))
            toks.append((w, st))
    n = len(toks); k = len(ivs)
    if n < k:                                   # not enough words: keep the longest stretches only
        keep = sorted(sorted(range(k), key=lambda i: ivs[i][1] - ivs[i][0], reverse=True)[:n])
        ivs = [ivs[i] for i in keep]; k = n
    tot_t = sum(b - a for a, b in ivs); L = [len(w) + 1 for w, _ in toks]; tot_c = sum(L)
    from functools import lru_cache
    @lru_cache(None)
    def best(i, j):                             # words i.. over intervals j..
        if j == k - 1: return (0.0, [n])
        res = None; c = 0; t_share = (ivs[j][1] - ivs[j][0]) / tot_t
        for m in range(i + 1, n - (k - 1 - j) + 1):
            c += L[m - 1]
            r = best(m, j + 1)
            if r is None: continue
            pen = {3: 0, 2: 1, 1: 3, 0: 8}[toks[m - 1][1]] + 20 * abs(c / tot_c - t_share)
            if res is None or pen + r[0] < res[0]: res = (pen + r[0], [m] + r[1])
        return res
    cuts = best(0, 0)[1]; out = []; i = 0
    for (a, b), m in zip(ivs, cuts):
        out.append((a, b, ' '.join(w for w, _ in toks[i:m]))); i = m
    return out


def fit(cues, bl):
    out, log = [], []
    for (s, e, ja, en, note) in cues:
        pieces = [(s, e, en)]
        hit = sorted((bs, be) for bs, be in bl if not (e < bs - MARGIN or s > be + MARGIN))
        if hit:
            ivs = []; a = s
            for bs, be in hit:
                if bs - MARGIN - a >= MIN_PIECE: ivs.append((a, bs - MARGIN))
                a = max(a, be + MARGIN + 0.01)
            if e - a >= MIN_PIECE: ivs.append((a, e))
            if not ivs:
                log.append('DROPPED (no clear stretch between blacks %s): %r' % (hit, en)); pieces = []
            elif len(ivs) == 1:
                pieces = [(ivs[0][0], ivs[0][1], en)]
                log.append('moved clear of black(s) %s: %r -> %.2f-%.2f' % (
                    ' '.join('%.2f' % x for x, _ in hit), en, ivs[0][0], ivs[0][1]))
            else:
                pieces = spread(en, ivs)
                log.append('spread over %d stretches between blacks: %s' % (len(pieces), ' / '.join(
                    '%.2f-%.2f %r' % p for p in pieces)))
        for a, b, t in pieces:
            t = ' '.join(t.split())              # '|' kept: preferred card split for the compiler
            if out and a < out[-1][1] + GAP:
                pa, pb, pt = out[-1]
                if a - GAP - pa >= MIN_SHOW: out[-1] = (pa, a - GAP, pt)
                else: a = pb + GAP
            if b - a < MIN_SHOW:
                b2 = a + MIN_SHOW
                if clear(a, b2, bl): b = b2
                elif b - a < MIN_PIECE: log.append('DROPPED (too short): %r' % t); continue
            if not clear(a, b, bl):
                log.append('DROPPED (still touches a black): %r %.2f-%.2f' % (t, a, b)); continue
            p0 = out[-1][0] if out else -10.0          # drawing may start when the previous cue is up
            free = (a - p0) - sum(max(0, min(a, be + MARGIN) - max(p0, bs - MARGIN)) for bs, be in bl)
            if free < PREP:
                log.append('LATE: only %.2f s to draw %r before %.2f' % (free, t, a))
            out.append((round(a, 2), round(b, 2), t))
    return out, log


if __name__ == '__main__':
    tr = int(sys.argv[1]); cut = json.load(open(sys.argv[2]))
    bl = blacks_of(cut)
    print('blacks:', ' '.join('%.2f-%.2f' % x for x in bl))
    cues, log = fit(r1_script.S[tr], bl)
    for l in log: print('  *', l)
    for a, b, t in cues: print('  %6.2f-%6.2f %s' % (a, b, t))
