"""Pick VRAM for each subtitle card (32 sprite cells, even start), from time-resolved surveys of the original
scenes (work/r2_tsurvey/<scene>.npz, work/r2_tsurvey.py). The engine saves the cells when a card is drawn and
puts them back when it goes (or when the next card needs other cells), so the cells only have to be idle while
the card is up: not in the BG map (64x64 here: cells $00-$3F), not in a shown sprite, not written by the game,
from MARGIN_IN before the card's start to MARGIN_OUT after its end. One base per track where possible."""
import os, glob
import numpy as np
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NEED = 32
RESERVED = set(range(0x40)) | set(range(0x1FC, 0x200))
MARGIN_IN, MARGIN_OUT = 30, 24          # frames


def load():
    S = {}
    for f in glob.glob(os.path.join(P, 'work', 'r2_tsurvey', '*.npz')):
        z = np.load(f); S[os.path.basename(f)[:-4]] = {k: z[k] for k in z.files}
    return S


def ext_clock(z):
    """(track, clock) per sample, the clock continuing after the game stops its own (wait for the track's end)"""
    trk = np.full(len(z['trk']), -1); clk = np.zeros(len(z['trk']), int); last = None
    for i in range(len(z['trk'])):
        if z['play'][i]: last = (int(z['trk'][i]), int(z['clk'][i]), i); trk[i], clk[i] = last[0], last[1]
        elif last and z['trk'][i] == last[0]: trk[i], clk[i] = last[0], last[1] + 4 * (i - last[2])
    return trk, clk


def busy_for(S, track, s, e):
    """cells busy during [s - in, e + out] frames of track; None if the survey does not cover all of it"""
    busy = np.zeros(512, bool); seen = False
    for z in S.values():
        trk, clk = ext_clock(z)
        on = trk == track
        if not on.any(): continue
        m = on & (clk >= s - MARGIN_IN) & (clk <= e + MARGIN_OUT)
        if clk[on].max() < e: continue                                    # survey ended before the card did
        if m.any(): seen = True; busy |= z['used'][m].any(0)
    return busy if seen else None


def first_free(busy, need=NEED):
    for b in range(0x40, 0x200 - need + 1, 2):
        if not any(busy[c] or c in RESERVED for c in range(b, b + need)): return b
    return None


def pick(cards):
    """cards: {track: [(start frame, end frame, cells needed), ...]} -> ({track: [base per card]}, report)"""
    S = load(); out = {}; rep = []
    for t, cs in sorted(cards.items()):
        bs = [busy_for(S, t, s, e) for s, e, n in cs]
        if any(b is None for b in bs):
            rep.append('track %d: NOT SURVEYED (%d of %d cards)' % (t, sum(b is None for b in bs), len(cs))); out[t] = None; continue
        allb = np.any(bs, 0); b = first_free(allb, max(n for _, _, n in cs))
        if b is not None:
            out[t] = [b] * len(cs); rep.append('track %d: cells $%03X for all %d cards' % (t, b, len(cs))); continue
        per = [first_free(x, n) for x, (_, _, n) in zip(bs, cs)]
        if None in per:
            for (s, e, n), p in zip(cs, per):
                if p is None:
                    ee = e
                    while ee > s + 30 and first_free(busy_for(S, t, s, ee), n) is None: ee -= 6
                    rep.append('  track %d card %.1f-%.1f: NO FREE VRAM; latest safe end %.1f' % (t, s / 60, e / 60, ee / 60))
            raise AssertionError('\n'.join(rep))
        out[t] = per; rep.append('track %d: per card %s' % (t, ' '.join('$%03X' % p for p in per)))
    return out, rep
