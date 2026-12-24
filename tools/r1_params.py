"""Per-scene subtitle parameters from the memory survey (work/survey/s<sector>.npz) -> work/r1_sceneparams.json
  bank : a CD RAM bank ($81-$87) the scene never changes and that holds no part of the program
  slot : first of 14 SAT entries the scene never shows a sprite in (highest such run)
  pal  : a sprite palette the scene never uses (15 preferred)
  pools: two lists of 32x16-sprite VRAM addresses (128-word aligned pairs of 64-word cells that are never
         shown by the BG map or a sprite and never change after the voice track starts)
usage: r1_params.py"""
import os, sys, json, glob
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from r1_patch import SCENES
import rgame
if rgame.SC: SCENES = rgame.SC

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NEED = 14
# scenes with no free CD RAM bank: ADPCM RAM never written by the scene (the scene's own AD_TRANS calls; 512-byte steps)
ADPCM_FREE = {5410: 0xE800}      # 5410 fills $0000-$E7FF (29 sectors)


def adpcm_area(sec, need):
    """start of the largest run of 512-byte ADPCM blocks the scene never writes (tools/adsurvey.py), if >= need bytes"""
    f = rgame.ADS
    if not os.path.exists(f): return ADPCM_FREE.get(sec)
    r = json.load(open(f)).get(str(sec))
    if r is None or not r.get('ended'): return None
    w = set(r['written']); best = (0, None); i = 0
    while i < 128:
        if i in w: i += 1; continue
        j = i
        while j < 128 and j not in w: j += 1
        if j - i > best[0]: best = (j - i, i)
        i = j
    if best[1] is None or best[0] * 512 < need: return None
    return best[1] * 512


def vram_transfers(sec):
    """[(frame, VRAM word address, words)] of the scene's AD_READ/CD_READ calls to VRAM (adsurvey frames ~ survey frames:
    both count from the same jump)"""
    f = rgame.ADS
    if not os.path.exists(f): return []
    r = json.load(open(f)).get(str(sec)) or {}
    out = []
    for c in r.get('calls', []):
        z = bytes.fromhex(c[2])
        if c[1] == 'AD_READ' and z[7] == 0xFF: out.append((c[0], z[2] | z[3] << 8, (z[0] | z[1] << 8) // 2))
        if c[1] == 'CD_READ' and z[7] == 0xFF: out.append((c[0], z[2] | z[3] << 8, z[0] * 1024))
    return out


def vram_reads(sec, splay):
    """[(survey frame, VRAM word address, words)] the scene program reads back from VRAM (tools/vrrsurvey.py);
    times moved onto the VRAM survey's clock by the track start both surveys record"""
    f = rgame.VRR
    if not os.path.exists(f): return []
    r = json.load(open(f)).get(str(sec))
    if not r: return []
    d = splay - r['played'] if r['played'] >= 0 and splay >= 0 else 0
    # MARR is seen one word on (read prefetch); 1-word reads are status polls, not graphics
    return [(t + d, (a - 1) & 0x7FFF, n + 1) for t, a, n, *_ in r['reads'] if n >= 16]


def loaded_banks(sec):
    """CD RAM banks (0-7) the scene loads into with CD_READ (tools/adsurvey.py log); None if not surveyed.
    Address modes (0/1) assume the scene map MPR2-6 = $80-$84 (seen in every scene)."""
    f = rgame.ADS
    if not os.path.exists(f): return None
    r = json.load(open(f)).get(str(sec))
    if r is None or not r.get('ended'): return None
    out = set()
    for c in r['calls']:
        if c[1] != 'CD_READ': continue
        z = bytes.fromhex(c[2]); mode = z[7]
        if mode == 0xFF: continue                                   # to VRAM
        if mode in (0, 1):
            n = (z[0] | z[1] << 8) if mode == 0 else z[0] * 2048
            a = z[2] | z[3] << 8
            if not 0x4000 <= a < 0xE000: continue
            lo = 0x80 + (a >> 13) - 2; hi = 0x80 + ((a + n - 1) >> 13) - 2
        else:
            n = z[0] * 2048; lo = z[2]; hi = z[2] + (n - 1) // 8192
        out |= {b - 0x80 for b in range(lo, hi + 1) if 0x80 <= b <= 0x87}
    return out


def params(sec):
    z = np.load(os.path.join(rgame.SURVEY, 's%d.npz' % sec))
    cnt = SCENES[sec]
    prog_banks = set(range((cnt * 2048 + 8191) // 8192))
    loaded = loaded_banks(sec)
    if loaded is None: loaded = set(range(8))       # no CD_READ log yet: trust no bank
    banks = [b for b in range(7, 0, -1) if b not in prog_banks and b not in loaded and not z['cc'][b * 8192:(b + 1) * 8192].any()]
    slots_used = z['slots'] > 0
    slot = None
    for s0 in range(64 - NEED, -1, -1):
        if not slots_used[s0:s0 + NEED].any(): slot = s0; break
    pal = next((p for p in (15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2) if not z['spal'][p]), None)
    if pal is None:                     # all used: borrow the least-used one if it is up < 5% of the scene
        q = min(range(15, 1, -1), key=lambda p: z['spal'][p])
        if z['spal'][q] < 0.05 * len(z['sfr']): pal = q
    unref = (z['ref'] == 0).repeat(16) & (z['sref'] == 0).repeat(64)
    unref[:0x900] = False                          # BAT and SAT copy
    cells = (unref & ~z['chg']).reshape(512, 64).all(axis=1)
    pairs = [i * 64 for i in range(0, 512, 2) if cells[i] and cells[i + 1]]
    ok = bool(banks) and pal is not None
    return dict(bank=0x80 + banks[0] if banks else None, banks=[0x80 + b for b in banks], slot=slot, pal=pal,
                npairs=len(pairs), pools=[pairs[:NEED], pairs[NEED:2 * NEED]] if len(pairs) >= 2 * NEED else [pairs],
                ok=ok)


if __name__ == '__main__':
    out = {}
    for f in sorted(glob.glob(os.path.join(rgame.SURVEY, 's*.npz'))):
        sec = int(os.path.basename(f)[1:-4])
        r = params(sec); out[sec] = r
        print(sec, 'OK ' if r['ok'] else 'NO ', 'bank', r['banks'], 'slot', r['slot'], 'pal', r['pal'], 'vram pairs', r['npairs'])
    json.dump(out, open(rgame.PARAMS, 'w'))


# ending credits scenes whose scroll r1_credits moves to SAT entries 14-63: cards always take entries 0-13 of the
# game's own table (the original-disc survey there shows the scroll's sprites in every entry)
CREDIT_RING = {10754}
PSNAP = 0x100000    # the private SAT also gets a snapshot of the game's sprites (slot of our entries in bits 24-29)


def sat_snapshots(sec, splay):
    """tools/satsurvey.py: (frames on the VRAM survey's clock, internal SAT [n,64,4], VRAM table at SATB [n,64,4])"""
    f = os.path.join(rgame.SATS, 's%d.npz' % sec)
    if not os.path.exists(f): return None
    q = np.load(f)
    if not len(q['fr']): return None
    d = splay - int(q['played']) if int(q['played']) >= 0 and splay >= 0 else 0
    return q['fr'] + d, q['sat'].reshape(-1, 64, 4), q['vt'].reshape(-1, 64, 4)


def onscreen(e):
    e = e.astype(np.int64)
    y = e[..., 0] & 0x3FF; x = e[..., 1] & 0x3FF; at = e[..., 3]
    hgt = np.choose((at >> 12) & 3, [16, 32, 64, 64]); wid = np.where(at & 0x100, 32, 16)
    # junk entries (leftover bytes in the game's table, e.g. 00FF 00FF 00FF 00F7) set attribute bits the VDC doesn't
    # use (4-6, 9-10, 14); real entries never do. Copied into a private table they draw whatever VRAM their pattern
    # points at (8514: our own table -> a light-blue block), so they don't count as on screen
    return ((e[..., 0] | e[..., 1]) != 0) & (y + hgt > 64) & (y < 64 + 242) & (x + wid > 32) & (x < 32 + 256) & ((at & 0x4670) == 0)


def tall16_refs(sec, z, sfr, shape):
    """cells of 16-pixel-wide sprites 32 or 64 tall. The surveys (tools/vsurvey.py, before 2026-12-22) counted a sprite's
    cells as base..base+n-1, but the VDC lays a sprite's cells out 2 wide: a 16x32 sprite shows cells p and p+2, a 16x64
    one p, p+2, p+4, p+6. So their lower cells were never counted as shown (9250: the card game's pointer is a 16x32
    sprite; our subtitle in its lower cell showed under the hand as "Ho"). Recomputed here from the sprite-table
    snapshots (every 10 frames), marked on the nearest survey samples either side."""
    out = np.zeros(shape, bool)
    SS = sat_snapshots(sec, int(z['played']))
    if SS is None or not len(sfr): return out
    fr2, S, V = SS
    for E in (S, V):
        e = E.astype(np.int64); on = onscreen(E); at = e[..., 3]
        ch = np.choose((at >> 12) & 3, [1, 2, 4, 4])
        sel = on & ((at & 0x100) == 0) & (ch > 1)
        for k, i in zip(*np.nonzero(sel)):
            c = int(ch[k, i]); base = ((int(e[k, i, 2]) >> 1) & 0x3FF) & ~((c - 1) * 2)
            j = int(np.searchsorted(sfr, fr2[k]))
            for y in range(c):
                cell = (base + 2 * y) & 0x1FF
                for jj in (j - 1, j):
                    if 0 <= jj < len(sfr): out[jj, cell * 4:cell * 4 + 4] = True
    return out


def hidden_run(z, sel, n):
    """the game's SAT copy lies inside its BG map in these samples (and it shows sprites): first slot of a run of n
    entries that holds no game sprite and whose SAT words all lie in BAT columns 32-63 (off screen; a 64-wide BAT, as
    in every such scene: the game itself keeps its sprites there).  -1: not that case; None: no such run"""
    if 'geom' not in z.files or not len(z['geom']) or not len(z['smask']): return -1
    G = z['geom'][sel]; sm = z['smask'][sel]
    ins = G[:, 5] < G[:, 4]
    if not ins.any() or not sm.any(): return -1
    used = sm.any(axis=0); sbs = set(int(x) for x in G[ins, 5])
    for s0 in range(0, 64 - n + 1):
        if used[s0:s0 + n].any(): continue
        if all((sb + 4 * s0 + k) % 64 >= 32 for sb in sbs for k in range(4 * n)): return s0
    return None


def slot_chooser(sec, tracks):
    """-> f(track index, start s, end s) = (first slot, note). Uses the survey's per-sample on-screen slots.
    Card time t (track k) -> recording frame (audio_start_k + t) * fps -> survey frame via the CD_PLAY frames."""
    z = np.load(os.path.join(rgame.SURVEY, 's%d.npz' % sec))
    sm, sfr, splay = z['smask'], z['sfr'], int(z['played'])
    idx = json.load(open(rgame.RECIDX))[str(sec)]
    rplay = [e[1] for e in idx['events'] if e[0] == 'play'][0]
    cuts = {}
    for t in tracks:
        f = os.path.join(rgame.CUTS, 's%d_t%d.json' % (sec, t))
        if os.path.exists(f): cuts[t] = json.load(open(f))
    def f(ti, cs, ce, n=NEED, copied=False):
        if sec in CREDIT_RING: return 0, ' (credits: entries 0-13 kept free by r1_credits)'
        t = tracks[ti]; c = cuts[t]
        a = (c['audio_start'] + cs - 0.3) * c['fps'] - rplay + splay
        b = (c['audio_start'] + ce + 0.3) * c['fps'] - rplay + splay
        sel = (sfr >= a - 15) & (sfr <= b + 15)
        h = hidden_run(z, sel, n) if sel.any() and not copied else -1
        if h is not None and h >= 0: return h, ' (in the hidden BAT columns)'
        if h is None or copied: n = NEED       # copied SAT: all 14 entries go into the copy
        used = sm[sel].sum(axis=0) if sel.any() else np.zeros(64)
        for s0 in range(0, 64 - n + 1):
            if not used[s0:s0 + n].any(): return s0, ''
        s0 = int(np.argmin([used[s:s + n].sum() for s in range(64 - n + 1)]))
        return s0, ' (!shares %d slot-samples)' % int(used[s0:s0 + n].sum())
    return f


def _survey_times(sec, tracks):
    z = np.load(os.path.join(rgame.SURVEY, 's%d.npz' % sec))
    idx = json.load(open(rgame.RECIDX))[str(sec)]
    rplay = [e[1] for e in idx['events'] if e[0] == 'play'][0]
    cuts = {t: json.load(open(os.path.join(rgame.CUTS, 's%d_t%d.json' % (sec, t)))) for t in tracks}
    splay = int(z['played'])
    def frame(ti, t): c = cuts[tracks[ti]]; return (c['audio_start'] + t) * c['fps'] - rplay + splay
    return z, frame


SAVE = 0x10000
PSAT = 0x20000
PCOPY = 0x80000     # private SAT filled with a copy of the game's table (the game's copy lies inside its BG map)
PSAVE = 0x40000     # private SAT on VRAM the game needs later: the engine saves it and puts it back a frame later


ROLL_END_S = 10.5     # track 41: the roll is over before "Ah, it fixed" (6.6 s); margin up to "Now we watch" (8.2 s)


def vram_chooser(sec, tracks):
    """-> f(ti, window start s, card start s, end s, n, avoid) = list of n 128-word aligned VRAM addresses (pairs of
    16x16 cells = one 32x16 sprite) whose 8 tiles are, in the original game: not used or written from the window
    start to the card end (+-1 sample), and whose old contents are dead (next event after the card is a rewrite, or
    nothing). Window start = when the engine starts drawing (the previous card's start)."""
    z, frame = _survey_times(sec, tracks)
    sfr, cref, cchg = z['sfr'], z['cref'], z['cchg']
    ns = len(sfr)
    pinned = np.zeros(2048, bool)
    if 'geom' in z.files and len(z['geom']):
        G = z['geom']
        pinned[:int(G[:, 4].max()) // 16] = True                  # the largest BAT the scene uses
        for sa in set(int(x) for x in G[:, 5]): pinned[sa // 16:sa // 16 + 16] = True     # SAT copies (256 words)
    else:
        pinned[:0x90] = True                                     # BAT 64x32 + SAT copy ($0000-$08FF)
    # VRAM transfers the scene makes (tools/adsurvey.py: AD_READ / CD_READ to VRAM): a re-send of the same graphics
    # is invisible to the change survey, but it both overwrites our sprites (busy) and makes old contents dead
    xf = vram_transfers(sec)
    xfer = np.zeros_like(cchg)
    for (t, w0, nw) in xf:
        i = min(ns - 1, int(np.searchsorted(sfr, t - 8)))       # first sample at/after the transfer (+-8 frames)
        j = min(ns - 1, int(np.searchsorted(sfr, t + 8 + nw // 2048 * 2)))  # long transfers span a few frames
        t0 = w0 // 16; t1 = (w0 + nw + 15) // 16
        for k in range(i, j + 1):
            xfer[k, max(0, t0):min(2048, t1)] = True
            if t1 > 2048: xfer[k, :t1 - 2048] = True                # wraps around VRAM
    cchg = cchg | xfer
    # VRAM the game reads back into RAM (tools/vrrsurvey.py: packed graphics kept in VRAM): a use, like being shown
    rref = np.zeros_like(cref)
    for (t, w0, nw) in vram_reads(sec, int(z['played'])):
        i = int(np.searchsorted(sfr, t - 20)); j = min(ns - 1, int(np.searchsorted(sfr, t + 20)))
        t0 = w0 // 16; t1 = (w0 + nw + 15) // 16
        for k in range(min(i, ns - 1), j + 1):
            rref[k, max(0, t0):min(2048, t1)] = True
            if t1 > 2048: rref[k, :t1 - 2048] = True
    cref = cref | rref
    # every-frame pass (tools/vsurvey_dense.py): tiles shown only between the 15-frame samples (mouth flaps, 9122)
    dn = os.path.join(rgame.SURVEY, 's%d_dense.npy' % sec)
    if os.path.exists(dn): cref = cref | np.load(dn)
    if not os.environ.get('NO_TALL16'): cref = cref | tall16_refs(sec, z, sfr, cref.shape)
    # rolling picture (the guard's "broken CD-ROM" gag at the start of track 41, 10082/10914): the game scrolls its
    # whole background map through the screen faster than the survey samples it, showing map rows the samples never
    # saw (the junk band). While it rolls, every tile the map refers to counts as shown (work/allbat: tiles of the
    # whole 64x32 map, from a VRAM dump at the gag). Without this our subtitle glyphs showed up in the band.
    ab = os.path.join(rgame.ALLBAT, 's%d.npy' % sec)
    if os.path.exists(ab) and 41 in tracks:
        ti41 = tracks.index(41)
        k0 = int(np.searchsorted(sfr, frame(ti41, 0) - 60)); k1 = int(np.searchsorted(sfr, frame(ti41, ROLL_END_S), 'right'))
        cref = cref.copy(); tl = np.load(ab)
        for k in range(k0, min(ns, k1 + 1)): cref[k, tl] = True
    import functools
    BUSY = {}
    @functools.lru_cache(None)
    def ok_pairs(a, b):
        i0 = max(0, int(np.searchsorted(sfr, a)) - 1); i1 = min(ns, int(np.searchsorted(sfr, b, 'right')) + 1)
        busy = cref[i0:i1].any(axis=0) | cchg[i0:i1].any(axis=0) | pinned
        BUSY[(a, b)] = busy
        # dead after: first later sample with a ref and no rewrite at or before it
        later_ref = cref[i1:]; later_chg = cchg[i1:]
        if len(later_ref) == 0: later_ref = later_chg = np.zeros((1, cref.shape[1]), bool)
        first_ref = np.where(later_ref.any(axis=0), later_ref.argmax(axis=0), 10 ** 9)
        first_chg = np.where(later_chg.any(axis=0), later_chg.argmax(axis=0), 10 ** 9)
        alive = first_ref < first_chg
        bad = (busy | alive).reshape(256, 8).any(axis=1)          # 8 tiles = 128 words = one sprite pair
        bbad = busy.reshape(256, 8).any(axis=1)
        # restorable: untouched during the card, but shown again later -> the engine saves and restores it
        return [i * 128 for i in range(256) if not bad[i]], [i * 128 for i in range(256) if bad[i] and not bbad[i]]
    zero_words = ~z['nz'] if 'nz' in z.files else np.zeros(32768, bool)
    pinw = np.repeat(pinned, 16)
    satb = sorted(set(int(x) for x in z['geom'][:, 5])) if 'geom' in z.files and len(z['geom']) else [0x800]
    SS = sat_snapshots(sec, int(z['played']))
    def snap_state(a, b, c):
        """(stale: the game's VRAM table does not match the VDC's sprites somewhere in the window, so a SAT DMA from
        it would wreck them; the VDC's on-screen sprites at the card start c: [(slot, 4 words)]; whether they change
        in the window).  None: no survey"""
        if SS is None: return None
        fr2, S, V = SS
        sel = (fr2 >= a - 5) & (fr2 <= b + 5)
        if not sel.any(): return None
        Sx, Vx, fx = S[sel], V[sel], fr2[sel]
        oI, oV = onscreen(Sx), onscreen(Vx)
        stale = bool(((oI | oV) & (Sx != Vx).any(-1)).any())
        k = min(len(fx) - 1, int(np.searchsorted(fx, c)))
        snap, on = Sx[k], oI[k]
        changes = bool(((oI | on[None]) & (Sx != snap[None]).any(-1)).any())
        return stale, [(i, [int(w) for w in snap[i]]) for i in range(64) if on[i]], changes
    @functools.lru_cache(None)
    def foreign_sat(a, b):
        """the game keeps graphics (BG tiles) where its SAT copy is, i.e. it shows no sprites then: our entries must
        go into a private table (a SAT DMA from the game's area would turn its graphics into sprites)"""
        i0 = max(0, int(np.searchsorted(sfr, a)) - 1); i1 = min(ns, int(np.searchsorted(sfr, b, 'right')) + 1)
        if 'smask' in z.files and len(z['smask']) and z['smask'][i0:i1].any(): return False   # game sprites shown: real SAT
        return any(cref[i0:i1, sa // 16:sa // 16 + 16].any() for sa in satb)
    def sat_in_bat(a, b):
        """the game shows sprites from a SAT copy that lies inside its BG map (the BG uses the visible columns, the
        sprites the hidden ones): our entries written there would show as garbage tiles"""
        if 'geom' not in z.files or not len(z['geom']) or not len(z['smask']): return False
        i0 = max(0, int(np.searchsorted(sfr, a)) - 1); i1 = min(ns, int(np.searchsorted(sfr, b, 'right')) + 1)
        G = z['geom'][i0:i1]
        return bool(z['smask'][i0:i1].any() and (G[:, 5] < G[:, 4]).any())
    def f(ti, ws, cs, ce, n, avoid, max_save=0, psave=False):
        """addresses; a restorable pair is returned as address | SAVE (0x10000); if the card needs a private SAT,
        one more entry: the base of 2 adjacent free pairs | PSAT (0x20000)"""
        avoid = {x & 0xFFFF for x in avoid}
        a0, b0 = round(frame(ti, ws - 0.2), 3), round(frame(ti, ce + 0.3), 3)
        fr, rs = ok_pairs(a0, b0)
        for lo, hi in TRACK_BUSY.get((sec, tracks[ti]), []):
            fr = [a for a in fr if not lo - 128 < a < hi]; rs = [a for a in rs if not lo - 128 < a < hi]
        if (sec, tracks[ti]) in STRICT_VRAM:
            never = ~cref.any(axis=0).reshape(256, 8).any(axis=1)
            fr = [a for a in fr if never[a // 128]]; rs = []
        good = [a for a in fr if a not in avoid]
        sn = snap_state(a0, b0, frame(ti, cs))
        sel = (sfr >= a0 - 40) & (sfr <= b0 + 40)          # a superset of the slot chooser's window
        if sec not in CREDIT_RING and ((sn is not None and sn[0]) or foreign_sat(a0, b0) or hidden_run(z, sel, n) is None or f.force):
            # private SAT (256 words at X): zeros, the game's on-screen sprites as the VDC has them (when its VRAM
            # table no longer matches: a DMA from it would wreck them), our 14 entries at slot; data words must go
            # into free VRAM, the zero words also on VRAM that is zero all through the scene
            _, ents, chg = sn if sn is not None else (False, [], False)
            if ents and not psave:                   # ADPCM mode: card + snapshot must fit the 1072-byte window
                nmax = (8 + 76 * 14 - 8 - 1 - 9 * len(ents)) // 76
                if n > nmax: return None, 'only %d free pairs (+0 restorable): ADPCM window with a %d-sprite snapshot' % (max(0, nmax), len(ents))
            # our entries take slots 0-13 (drawn on top); the game's sprites move down 14 slots in the same order (the
            # engine's copy of the game's table does the same); slots 50-63 have no room
            snote = ''
            if any(k >= 64 - NEED for k, _ in ents):
                # some sit in slots 50-63: close up the gaps instead (same order, so the same priorities)
                lost = ents[64 - NEED:]
                ents = [(NEED + i, w) for i, (_, w) in enumerate(ents[:64 - NEED])]
                snote = ' (compacted)'
                if lost: snote += ' (!%d game sprites left out: more than 50)' % len(lost)
            else:
                ents = [(k + NEED, w) for k, w in ents]
            slot = 0
            if chg: snote += ' (!game sprites change during the card)'
            D = np.zeros(256, bool)
            for k, _ in ents: D[4 * k:4 * k + 4] = True
            D[4 * slot:4 * slot + 56] = True
            r, why = f2(good, rs, avoid, n, max_save)
            if not r: return r, why
            tag = PSAT | (slot << 24) | (PSNAP if ents else 0)
            f.snaps[(ti, round(cs, 3), round(ce, 3))] = (ents, len(ents) and ' (snapshot of %d game sprites)' % len(ents) or '', snote)
            mine = {a & 0xFFFF for a in r} | avoid
            fw = np.zeros(32768, bool)
            for a in fr:
                if a not in mine: fw[a:a + 128] = True
            zw = fw | (zero_words & ~pinw)
            for a in mine: zw[a:a + 128] = False
            # entries may also go on zero VRAM the game leaves alone during the card: HIDE writes the zeros back
            ew = fw | (zw & ~np.repeat(BUSY[(a0, b0)], 16))
            for X in range(0, 32768 - 256, 8):
                if ew[X:X + 256][D].all() and zw[X:X + 256][~D].all():
                    return r + [X | tag], why
            if psave:                                    # any 256 words the game leaves alone during the card
                nb = ~np.repeat(BUSY[(a0, b0)], 16)
                for a in mine: nb[a:a + 128] = False
                for X in range(0, 32768 - 256, 16):
                    if nb[X:X + 256].all():
                        return r + [X | tag | PSAVE], why
            # the table takes 2 pairs: report what is left for glyphs, so the caller splits the line finer
            return None, 'only %d free pairs (+%d restorable)' % (max(0, len(good) - 2), len([a for a in rs if a not in avoid]))
        return f2(good, rs, avoid, n, max_save)
    f.snaps = {}
    f.force = False         # set by the blob builder: game sprites in lower slots would cover the card
    def cover(ti, cs, ce, slot, rects):
        """game sprites in slots below `slot` that are on screen over any of our rects (x, y, w, h in SAT
        coordinates) while the card is shown: they hide our text (lower slot = drawn on top among sprites, even
        when that sprite is behind the BG). -> number of such sprites (max over the survey samples)"""
        if SS is None: return 0
        fr2, S, V = SS
        a, b = frame(ti, cs - 0.05), frame(ti, ce + 0.05)
        sel = (fr2 >= a) & (fr2 <= b)
        if not sel.any(): return 0
        best = 0
        for E in S[sel].astype(np.int64):
            on = onscreen(E)
            y = E[:, 0] & 0x3FF; x = E[:, 1] & 0x3FF; at = E[:, 3]
            hgt = np.choose((at >> 12) & 3, [16, 32, 64, 64]); wid = np.where(at & 0x100, 32, 16)
            n = 0
            for k in range(min(slot, 64)):
                if not on[k]: continue
                if any(x[k] < rx + rw and rx < x[k] + wid[k] and y[k] < ry + rh and ry < y[k] + hgt[k] for rx, ry, rw, rh in rects): n += 1
            best = max(best, n)
        return best
    f.cover = cover
    def f2(good, rs, avoid, n, max_save):
        if len(good) >= n: return good[-n:], ''                   # high VRAM first (furthest from BAT/SAT)
        rsv = [a for a in rs if a not in avoid][-max(0, min(max_save, n - len(good))):] if max_save else []
        if len(good) + len(rsv) < n: return None, 'only %d free pairs (+%d restorable)' % (len(good), len([a for a in rs if a not in avoid]))
        return good + [a | SAVE for a in rsv], ' (%d saved+restored)' % len(rsv)
    return f


# (scene, track): the screen at this track varies with how the player got there (9250's result voices: the King's
# face differs with the Old Maid game), so only VRAM never shown anywhere in the scene's surveys (all paths) is used
STRICT_VRAM = {(9250, 63), (9250, 64), (9250, 65)}
# VRAM cards must not take although no survey sees it in use: (scene, track) -> [(from, to) words], for every card of
# the track. 5410 track 23: Akane blinks (~6 frames, between survey samples) by switching the screen map to tiles
# $661-$66F ($6610-$66FF); a card glyph left there showed as a black bar over her eyes (v1.0, under "What did you
# say?! No way!"). Found with work/r3_battrace.py (every map write the game makes, from the emulator's trace).
TRACK_BUSY = {(5410, 23): [(0x6610, 0x6700)]}

PREFER_TOP = {(9250, 65, 0.22)}   # (scene, track, cue start): bottom would sit on the game's cards (9250: the
                                  # player's last card, the Joker, under "You lose.")


def y_chooser(sec, tracks):
    """-> f(ti, window start s, card start s, end s, units per line, win_h, slot, win_w) = (screen y per line, note).
    The PC Engine draws at most 16 sprite cells per scanline, taken in sprite-table order; the rest vanish.
    With the sprite-table survey and our slot known (0 = our entries first): simulate that per line and sample, and
    count the VISIBLE cells lost (ours, or the game's inside the display window). Else: game cells + ours <= 16.
    Tries bottom, then top of the screen; else the least loss. f.scan: any height."""
    z, frame = _survey_times(sec, tracks)
    sfr = z['sfr']; L = z['lines'] if 'lines' in z.files else None
    SS = sat_snapshots(sec, int(z['played']))
    import functools

    @functools.lru_cache(None)
    def cells_at(ti, cs, ce, win_w, win_h):
        """per sample: per screen line, the game's cells there in table order: list of (slot, visible)"""
        if SS is None: return None
        fr2, S, _ = SS
        a, b = frame(ti, cs - 0.05), frame(ti, ce + 0.05)
        sel = np.where((fr2 >= a) & (fr2 <= b))[0]
        if not len(sel): return None
        out = []
        for i in sel:
            E = S[i].astype(np.int64)
            y = (E[:, 0] & 0x3FF) - 64; x = (E[:, 1] & 0x3FF) - 32; at = E[:, 3]
            hgt = np.choose((at >> 12) & 3, [16, 32, 64, 64]); wid = np.where(at & 0x100, 2, 1)
            used = (E[:, 0] | E[:, 1]) != 0
            lines = [[] for _ in range(242)]
            for k in range(64):
                if not used[k]: continue
                for yy in range(max(0, y[k]), min(242, y[k] + hgt[k])):
                    for c in range(wid[k]):
                        cx = x[k] + 16 * c
                        lines[yy].append((k, bool(cx + 16 > (256 - win_w) // 2 and cx < (256 + win_w) // 2 and yy < win_h + 16)))
            out.append(lines)
        return out

    def loss(C, ys, units, slot):
        """max over samples of the visible cells dropped on our lines (ours always visible)"""
        worst = 0
        for lines in C:
            for y0, u in zip(ys, units):
                for yy in range(y0, min(242, y0 + 16)):
                    seq = [v for (k, v) in lines[yy] if k < slot] + [True] * u + [v for (k, v) in lines[yy] if k >= slot + (14 if slot else 0)]
                    if slot == 0: seq = [True] * u + [v for (k, v) in lines[yy]]
                    worst = max(worst, sum(seq[16:]))
        return worst

    def f(ti, ws, cs, ce, units, win_h=224, slot=None, win_w=256):
        n = len(units)
        cands = [[win_h - 26], [8]] if n == 1 else [[win_h - 43, win_h - 26], [8, 25]]
        if (sec, tracks[ti], round(cs, 2)) in PREFER_TOP: cands = cands[::-1]
        C = cells_at(ti, round(cs, 3), round(ce, 3), win_w, win_h) if slot is not None else None
        if C is not None:
            best = None
            for c in cands:
                over = loss(C, c, units, slot)
                if over <= 0: return c, '' if c is cands[0] else ' (moved to top: sprite line limit)'
                if best is None or over < best[0]: best = (over, c)
            return best[1], ' (!%d sprite cells over the line limit)' % best[0]
        if L is None or not len(sfr): return cands[0], ''
        a, b = frame(ti, cs - 0.1), frame(ti, ce + 0.1)      # only while the card is shown
        i0 = max(0, int(np.searchsorted(sfr, a)) - 1); i1 = min(len(sfr), int(np.searchsorted(sfr, b, 'right')) + 1)
        game = L[i0:i1].max(axis=0) if i1 > i0 else np.zeros(240)
        best = None
        for c in cands:
            over = 0
            for y, u in zip(c, units):
                over = max(over, int((game[y:y + 16] + u).max()) - 16)
            if over <= 0: return c, '' if c is cands[0] else ' (moved to top: sprite line limit)'
            if best is None or over < best[0]: best = (over, c)
        return best[1], ' (!%d sprite cells over the line limit)' % best[0]

    def scan(ti, ws, cs, ce, units, win_h=224, slot=None, win_w=256):
        """any height in the window (lines 17 px apart): -> (loss, ys), least loss, then lowest on screen"""
        n = len(units)
        C = cells_at(ti, round(cs, 3), round(ce, 3), win_w, win_h) if slot is not None else None
        if C is None:
            if L is None or not len(sfr): return None
            a, b = frame(ti, cs - 0.1), frame(ti, ce + 0.1)
            i0 = max(0, int(np.searchsorted(sfr, a)) - 1); i1 = min(len(sfr), int(np.searchsorted(sfr, b, 'right')) + 1)
            game = L[i0:i1].max(axis=0) if i1 > i0 else np.zeros(240)
        best = None
        for y0 in range(win_h - 26 - 17 * (n - 1), 7, -1):
            ys = [y0 + 17 * i for i in range(n)]
            if C is not None: over = loss(C, ys, units, slot)
            else: over = max(int((game[y:y + 16] + u).max()) - 16 for y, u in zip(ys, units))
            if best is None or over < best[0]: best = (max(0, over), ys)
            if over <= 0: break
        return best
    f.scan = scan
    return f


def geom_chooser(sec, tracks):
    """-> f(ti, start s, end s) = (display width px, height lines): the smallest display window the game uses
    during that time (survey register samples; HDW/VDW). Text must stay inside it: sprites outside aren't shown."""
    z, frame = _survey_times(sec, tracks)
    sfr = z['sfr']; G = z['geom'] if 'geom' in z.files else None
    def f(ti, a, b):
        if G is None or not len(sfr): return 256, 224
        fa, fb = frame(ti, a), frame(ti, b)
        sel = (sfr >= fa) & (sfr <= fb)
        if not sel.any(): sel = np.abs(sfr - (fa + fb) / 2) == np.abs(sfr - (fa + fb) / 2).min()
        g = G[sel]
        return int(min(256, (g[:, 0] * 8).min())), int(min(224, g[:, 2].min()))
    return f


def uses_engine_ram(sec):
    """True if the scene program uses work RAM $3080-$3EFF (the resident engine's area; e.g. it copies its own code
    library to $2F00-$3EFF when it starts), from the survey's always-zero map of work RAM"""
    z = np.load(os.path.join(rgame.SURVEY, 's%d.npz' % sec))
    if 'wz' not in z.files: return True
    return not bool(z['wz'][0x1080:0x1F00].all())
