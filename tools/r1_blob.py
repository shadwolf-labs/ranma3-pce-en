"""Compile subtitle cards for one game-1 scene into the blob the engine reads (mapped at $C000).
blob: PAL SLOT PB1(2) PB2(2) | 4 x [track BCD, table ptr(2)] | cards... | sprite data (128 bytes each)
card: start(2) end(2) nspr(1) 0 | nspr x [vram(2) satx(2) saty(2) data ptr(2)]; table ends with start=$FFFF.
Sprite = 32x16 (2 cells); data = cellL plane0, cellL plane1, cellR plane0, cellR plane1 (16 words each);
plane0 = outline|ink, plane1 = ink -> colour 1 black outline, colour 3 white ink."""
import os, sys, functools
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image
import propfont

FONT = 'verdanab'
MAXW = 222                   # px of ink+outline per line (7 sprites = 224)
FPS = 59.826
Y_LINES = {1: [198], 2: [181, 198]}     # screen y of each line's 16-px sprite row (224-line screen)
MIN_CARD = 0.8
LEAD_S = 1.15                # the engine draws a card from LEAD (64) frames = 1.07 s before its start; margin


NARROW = 'arialbd'           # fallback for cards squeezed by the sprite line limit (narrower than FONT)


@functools.lru_cache(None)
def text_w(t, font=FONT):
    return propfont.render(t, font).width + 2


@functools.lru_cache(None)
def wrap(t, maxw=MAXW):
    """1 line if it fits, else the most balanced 2-line split; None if it can't fit in 2 lines"""
    t = ' '.join(t.split())
    if text_w(t) <= maxw: return [t]
    w = t.split(); best = None
    for i in range(1, len(w)):
        a, b = ' '.join(w[:i]), ' '.join(w[i:])
        wa, wb = text_w(a), text_w(b)
        if wa <= maxw and wb <= maxw:
            sc = max(wa, wb) - (40 if a[-1] in '.!?' else (20 if a[-1] in ',;:' else 0))
            if best is None or sc < best[0]: best = (sc, [a, b])
    return best[1] if best else None


def wrap_n(t, n, maxw=MAXW, font=FONT):
    """the split of t into exactly n lines (at spaces) with the narrowest widest line; None if impossible"""
    import itertools
    w = ' '.join(t.split()).split()
    if len(w) < n: return None
    best = None
    for cut in itertools.combinations(range(1, len(w)), n - 1):
        b = (0,) + cut + (len(w),)
        ls = [' '.join(w[b[i]:b[i + 1]]) for i in range(n)]
        m = max(text_w(x, font) for x in ls)
        cells = max(-(-text_w(x, font) // 32) for x in ls)
        # fewest sprites on the widest line, then text balanced toward the top lines, breaks after punctuation
        # (same sprite count: a break after a sentence end reads best, so it comes before width)
        sc = (cells, -sum(x[-1] in '.!?' for x in ls[:-1]), m, -sum(i * len(x) for i, x in enumerate(ls[::-1])) - 20 * sum(x[-1] in '.,!?' for x in ls[:-1]))
        if m <= maxw and (best is None or sc < best[0]): best = (sc, ls)
    return best[1] if best else None


def nspr(lines):
    return sum(-(-(text_w(ln)) // 32) for ln in lines)


def cards(start, end, en, maxw=MAXW, maxspr=None):
    """split a cue into the fewest cards that each fit 2 lines, choosing split points by preference
    ('|' hint, then sentence end, then comma, then any word) and balance; time shared by text length."""
    toks = []                                   # (word, strength of a break after it)
    for part_i, part in enumerate(en.split('|')):
        ws = part.split()
        for wi, w in enumerate(ws):
            last = wi == len(ws) - 1
            st = 3 if last else (2 if w[-1] in '.!?' else (1 if w[-1] in ',;:' else 0))
            toks.append((w, st))
    n = len(toks)
    txt = lambda a, b: ' '.join(w for w, _ in toks[a:b])
    TOT = len(txt(0, n))
    def fit(t, whole=False):
        if not whole and (end - start) * len(t) / TOT < MIN_CARD: return False      # too short to read
        ls = wrap(t, maxw)
        return ls is not None and (maxspr is None or nspr(ls) <= maxspr)
    if fit(txt(0, n), True): segs = [txt(0, n)]
    else:
        from functools import lru_cache
        @lru_cache(None)
        def best(a, k):
            if k == 1:
                return (0, [txt(a, n)]) if fit(txt(a, n)) else None
            res = None
            for b in range(a + 1, n):
                if not wrap(txt(a, b), maxw): break
                if not fit(txt(a, b)): continue
                r = best(b, k - 1)
                if r is None: continue
                pen = {3: 0, 2: 2, 1: 6, 0: 14}[toks[b - 1][1]]
                c = r[0] + pen + abs(len(txt(a, b)) - len(txt(b, n)) / (k - 1)) / 8
                if res is None or c < res[0]: res = (c, [txt(a, b)] + r[1])
            return res
        for k in range(2, 12):
            r = best(0, k)
            if r: segs = r[1]; break
        else:                                   # nothing fits: allow short cards, then drop the sprite cap
            MIN = MIN_CARD
            if MIN > 0:
                globals()['MIN_CARD'] = 0
                try: return cards(start, end, en, maxw, maxspr)
                finally: globals()['MIN_CARD'] = MIN
            if maxspr is not None: return cards(start, end, en, maxw, None)
            raise ValueError('cannot split into cards: %r' % en)
    tot = sum(len(c) for c in segs); t = start; res = []
    for c in segs:
        d = (end - start) * len(c) / tot; res.append((t, t + d, c)); t += d
    return res


@functools.lru_cache(None)
def line_planes(text, win_w=256, font=FONT):
    """-> (n sprites, list of 68-byte sprite data, x of the first sprite). Sprite data: 16 rows x 4 bytes of ink
    (left to right, MSB = leftmost pixel), then the ink column just left of the sprite and the one just right
    of it as 16-bit words (bit y = row y). The engine draws the black outline from these."""
    m = propfont.render(text, font)
    W = m.width + 2; ink = Image.new('1', (W, 16), 0); ink.paste(m, (1, 0))
    px = ink.load()
    rows = [[1 if px[x, y] else 0 for x in range(W)] for y in range(16)]
    assert not any(rows[0]) and not any(rows[15]), ('glyph touches top/bottom row', text)
    n = (W + 31) // 32
    def pix(x, y): return rows[y][x] if 0 <= x < W else 0
    sprites = []
    for k in range(n):
        d = bytearray()
        for y in range(16):
            for b in range(4):
                v = 0
                for i in range(8): v = (v << 1) | pix(32 * k + 8 * b + i, y)
                d.append(v)
        el = sum(pix(32 * k - 1, y) << y for y in range(16)); er = sum(pix(32 * k + 32, y) << y for y in range(16))
        d += bytes([el & 0xFF, el >> 8, er & 0xFF, er >> 8])
        sprites.append(bytes(d))
    x0 = (win_w - W) // 2
    return n, sprites, x0


def render_sprite(d):
    """engine model: 68-byte sprite -> 32x16 list of colour indexes (0 transparent, 1 outline, 3 ink)"""
    ink = [[(d[4 * y + x // 8] >> (7 - x % 8)) & 1 for x in range(32)] for y in range(16)]
    el = d[64] | d[65] << 8; er = d[66] | d[67] << 8
    def I(x, y):
        if x < 0: return (el >> y) & 1
        if x > 31: return (er >> y) & 1
        return ink[y][x]
    h = [[I(x - 1, y) | I(x, y) | I(x + 1, y) for x in range(32)] for y in range(16)]
    out = []
    for y in range(16):
        out.append([3 if ink[y][x] else (1 if (h[y][x] | (h[y - 1][x] if y else 0) | (h[y + 1][x] if y < 15 else 0)) else 0) for x in range(32)])
    return out


def avail(why):
    """'only N free pairs (+R restorable)' -> N (+R when restorable pairs may be used: the caller passes max_save)"""
    w = why.split()
    n = int(w[1])
    if '(+' in why: n += min(int(why.split('(+')[1].split()[0]), SAVE_CAP[0])
    return n


SAVE_CAP = [0]
MERGE_GAP = 1.5     # s: a card with no VRAM joins the next card if that starts within this


PSAT = 0x20000       # vram_for tag: base of the 2 VRAM pairs (256 words) holding the card's private SAT


def psat_pairs(pool):
    """the VRAM pairs a private SAT (256 words, any word address) overlaps"""
    return [p for a in pool if a & PSAT for p in range((a & 0xFFFF) // 128 * 128, (a & 0xFFFF) + 256, 128)]


def build(tracks, pal, slot, pb1, pb2, pools, slot_for=None, vram_for=None, y_for=None, geom_for=None, adpcm=None, save_slots=0, room=0x2000):
    """tracks: list of (track number, [(start s, end s, text)]) in PLAYn order.
    pools: two lists of 128-word aligned VRAM addresses (A and B), cards alternate between them.
    adpcm: None = blob mapped at $C000 (sprite data shared at the end); else the ADPCM address the blob is put at:
    every card is followed by its own sprite data (pointers into the engine's WIN, where the card is fetched to)
    and the track table points at ADPCM addresses.
    save_slots: VRAM pairs per card the engine may save before drawing and restore at hide (bank mode only): card k
    uses buffer slots (k%2)*save_slots.., buffer slot n at $DF00-256n of the bank; slot+1 is kept in bits 3-7 of the
    sprite's x high byte (the engine masks them off for the SAT).
    Returns (blob bytes, report lines)."""
    import r1_engine
    SAVE_CAP[0] = save_slots
    hdr = bytearray([pal, slot, pb1 & 0xFF, pb1 >> 8, pb2 & 0xFF, pb2 >> 8])
    tabs = []; data = bytearray(); rep = []
    sprdata = []        # (card table byte offset of the data pointer, sprite bytes)
    body = bytearray()
    BASE = 0xC000
    fixed = 6 + 12
    for ti, (trk, cues) in enumerate(tracks):
        tabs.append((trk, fixed + len(body)))
        k = 0; prev_cs = None; prev_ce = -1e9; prev_set = []
        carry = None        # (text, end s) of a card that found no VRAM: shown with the next card instead
        for (s, e, en) in cues:
            if carry and s - carry[1] > MERGE_GAP:
                rep.append('CARD DROPPED (no free VRAM, next line too far to share): %s' % carry[0]); carry = None
            win_w, win_h = geom_for(ti, s, e) if geom_for else (256, 224)
            maxw = min(MAXW, win_w - 16)
            maxspr = None
            if vram_for:                          # free VRAM over the whole cue caps the sprites of one card
                pl, why = vram_for(ti, s - LEAD_S, s, e, 14, prev_set if prev_ce > s - LEAD_S - 0.2 else [], save_slots, adpcm is None)
                if pl is None: maxspr = avail(why)
                if maxspr == 0 and prev_set and prev_ce > s - LEAD_S - 0.2:
                    # nothing free only because the previous card still holds its pairs: size the split without it
                    # (the first part then starts a little later, when that card is gone)
                    pl, why = vram_for(ti, s - LEAD_S, s, e, 14, [], save_slots, adpcm is None)
                    maxspr = avail(why) if pl is None else None
            # dry run: if some card of this split finds too little free VRAM, split finer (fewer sprites per card)
            while vram_for:
                pc, pce, pset, short = prev_cs, prev_ce, prev_set, None
                for (cs, ce, txt) in cards(s, e, en, maxw, maxspr):
                    nd = sum(len(line_planes(ln, win_w)[1]) for ln in wrap(txt, maxw))
                    pool, why = vram_for(ti, max(pc, cs - LEAD_S) if pc is not None else cs - LEAD_S, cs, ce, nd,
                                         pset if pce > cs - LEAD_S - 0.2 else [], save_slots, adpcm is None)
                    if not pool: short = avail(why); break
                    pc, pce, pset = cs, ce, list(pool[:nd]) + psat_pairs(pool)
                if short is None or short < 1 or (maxspr is not None and short >= maxspr): break
                maxspr = short
            for (cs, ce, txt) in cards(s, e, en, maxw, maxspr):
                merged = ''
                if carry:
                    both = carry[0] + ' ' + txt
                    if wrap(both, maxw) and sum(len(line_planes(ln, win_w)[1]) for ln in wrap(both, maxw)) <= 14:
                        txt = both; merged = ' (MERGED: the line before found no VRAM at its own time)'
                    else:
                        rep.append('CARD DROPPED (no free VRAM, too long to share the next card): %s' % carry[0])
                    carry = None
                lines = wrap(txt, maxw)
                lps = [line_planes(ln, win_w) for ln in lines]
                need = sum(len(sps) for (_, sps, _) in lps)
                lay = None                      # (ys, note) when the line limit made us re-wrap / move the card
                vwhy = ''
                force = ''
                if vram_for and hasattr(vram_for, 'cover') and slot_for and y_for:
                    # game sprites in lower slots over the card would hide it (among sprites the lower slot is drawn
                    # on top, even one behind the BG): give it its own table with our entries first (slot 0)
                    ws0 = max(prev_cs, cs - LEAD_S) if prev_cs is not None else cs - LEAD_S
                    ys_p, _ = y_for(ti, ws0, cs, ce, [2 * len(sps) for (_, sps, _) in lps], win_h)
                    rects = [(x0 + 32 * j + 32, ys_p[li] + 64, 32, 16) for li, (n_, sps, x0) in enumerate(lps) for j in range(len(sps))]
                    sl_p = slot_for(ti, cs, ce, need, False)[0]
                    if sl_p > 0 and vram_for.cover(ti, cs, ce, sl_p, rects): force = ' (own table: game sprites in slots below %d would cover it)' % sl_p
                if vram_for:
                    def try_at(c0):
                        vram_for.force = bool(force)
                        try:
                            return vram_for(ti, max(prev_cs, c0 - LEAD_S) if prev_cs is not None else c0 - LEAD_S, c0, ce, need,
                                            prev_set if prev_ce > c0 - LEAD_S - 0.2 else [], save_slots, adpcm is None)
                        finally: vram_for.force = False
                    pool, vwhy = try_at(cs)
                    d = 0.25
                    while not pool and ce - (cs + d) >= 0.7:       # VRAM busy (e.g. the game reloads a shot): start later
                        pool, w2 = try_at(cs + d)
                        if pool: vwhy = ' (DELAYED %.2f s: %s)' % (d, vwhy); cs = cs + d
                        d += 0.25
                    if not pool:
                        # diagnostic: where in time (same length, +-4 s) would this card find room?
                        okat = []
                        for dt in [x * 0.25 for x in range(-16, 17)]:
                            vram_for.force = bool(force)
                            try: p2, w2 = vram_for(ti, cs + dt - LEAD_S, cs + dt, ce + dt, need, [], save_slots, adpcm is None)
                            finally: vram_for.force = False
                            if p2: okat.append(dt)
                        if not merged:
                            rep.append('  (no VRAM for %r at its time [room at shifts %s]: trying it with the next card)'
                                       % (txt, ','.join('%+.2f' % x for x in okat) or 'none'))
                            carry = (txt, ce); continue
                        rep.append('CARD DROPPED (no free VRAM: %s; need %d): %s  [room at shifts %s]' % (vwhy, need, txt,
                                   ','.join('%+.2f' % x for x in okat) or 'none'))
                        continue
                else:
                    pool = pools[k % 2] if len(pools) > 1 else pools[0]
                # our entries in the game's own table come after its sprites: on a line with more than 16 sprite
                # cells ours are the ones dropped (6018: the whole picture is sprites). Try narrower layouts at any
                # height. (In a private table ours come first, so the text stays whole.)
                # our slot: 0 in an own table (our entries first), else the slot chooser's
                slot_k = 0 if next((a for a in pool[need:] if a & PSAT), 0) else (slot_for(ti, cs, ce, need, False)[0] if slot_for else slot)
                if y_for and hasattr(y_for, 'scan'):
                    ws0 = max(prev_cs, cs - LEAD_S) if prev_cs is not None else cs - LEAD_S
                    _, yw0 = y_for(ti, ws0, cs, ce, [2 * len(sps) for (_, sps, _) in lps], win_h, slot_k, win_w)
                    if 'over the line limit' in yw0 and txt not in getattr(y_for, 'keep', ()) and txt in getattr(y_for, 'only', (txt,)):
                        opts = []
                        for fi, font in enumerate((FONT, NARROW)):
                            for nl in range(len(lines), max(2, len(lines)) + 1):   # never more than 2 lines (readability)
                                ls = lines if nl == len(lines) and fi == 0 else wrap_n(txt, nl, maxw, font)
                                if not ls: continue
                                lp = [line_planes(ln, win_w, font) for ln in ls]
                                nd = sum(len(sps) for (_, sps, _) in lp)
                                if nd > 14: continue
                                r = y_for.scan(ti, ws0, cs, ce, [2 * len(sps) for (_, sps, _) in lp], win_h, slot_k, win_w)
                                if r: opts.append((r[0], fi, nl, ls, lp, nd, r[1]))
                        d0 = int(yw0.split('(!')[1].split(' ')[0])
                        opts = [o for o in opts if o[0] < d0]   # move/re-wrap only when it really loses fewer cells
                        if opts:
                            ov, fi, nl, ls, lp, nd, ys0 = min(opts, key=lambda o: (o[0], o[1], o[2]))
                            ok = True
                            if nd > need and vram_for:
                                was_ps = bool(next((a for a in pool[need:] if a & PSAT), 0))
                                old = need; need = nd
                                p2, w2 = try_at(cs)
                                if p2 and bool(next((a for a in p2[need:] if a & PSAT), 0)) == was_ps: pool = p2
                                else: need = old; ok = False
                            if ok:
                                lines, lps, need = ls, lp, nd
                                lay = (ys0, ' (line limit: %d lines at y %d%s%s; default place loses %s)' % (nl, ys0[0], ', narrow font' if fi else '', ', !%d cells over' % ov if ov else '', yw0.split('(!')[1].split(' ')[0]))
                ws = max(prev_cs, cs - LEAD_S) if prev_cs is not None else cs - LEAD_S
                ys, ywhy = y_for(ti, ws, cs, ce, [2 * len(sps) for (_, sps, _) in lps], win_h, slot_k, win_w) if y_for else (
                    [y - 224 + win_h for y in Y_LINES[len(lines)]], '')
                if lay: ys, ywhy = lay
                if (win_w, win_h) != (256, 224): ywhy += ' (display window %dx%d)' % (win_w, win_h)
                # the next card starts drawing (and saving the VRAM it borrows) when this one shows; a card that ended
                # right then is only put back one frame later, so its pairs are still taken too (t41: 8258's third card
                # saved the first card's letters as "game graphics" and put them back for good - a band on Ranma)
                held = [a for a in prev_set if prev_ce > cs - 0.2] if prev_cs is not None else []
                k += 1; prev_cs = cs; prev_ce = ce
                prev_set = list(pool[:need]) + psat_pairs(pool) + [a for a in held if a not in pool[:need]]
                psat = next((a for a in pool[need:] if a & PSAT), 0)
                psave = bool(psat & 0x40000); pcopy = bool(psat & 0x80000); psnap = bool(psat & 0x100000)
                pslot = (psat >> 24) & 63; psat &= 0xFFFF
                snap, snwhy, snote = getattr(vram_for, 'snaps', {}).get((ti, round(cs, 3), round(ce, 3)), ([], '', '')) if psat and not pcopy else ([], '', '')
                assert bool(snap) == psnap, (txt, psnap, len(snap))
                ents = []; used = 0
                for li, ln in enumerate(lines):
                    n, sps, x0 = lps[li]
                    y = ys[li]
                    for j, sp in enumerate(sps):
                        assert used < len(pool), ('VRAM pool too small', txt)
                        ents.append((pool[used], x0 + 32 * j + 32, y + 64, sp)); used += 1
                assert len(ents) <= 14, (txt, len(ents))
                fs, fe = round(cs * FPS), round(ce * FPS)
                sl, why = slot_for(ti, cs, ce, len(ents), bool(psat and pcopy)) if slot_for else (slot, '')
                if psat and pcopy:
                    why += ' (copied SAT at %04X%s: the game\'s SAT copy lies inside its BG map)' % (psat, ', saved+restored' if psave else ''); sl |= 0x80
                elif psat: sl, why = pslot, ' (own SAT at %04X%s%s%s)%s' % (psat, ', saved+restored' if psave else '', snwhy, snote, force)
                body += bytes([fs & 0xFF, fs >> 8, fe & 0xFF, fe >> 8, len(ents), sl, (psat & 0xFF) | (1 if snap else 0), (psat >> 8) | (0x80 if psave else 0)])
                c0 = len(body); nsv = 0
                for j, (va, x, y, sp) in enumerate(ents):
                    xh = x >> 8
                    assert xh < 4
                    if va & 0x10000:
                        assert adpcm is None and nsv < save_slots
                        xh |= ((k % 2) * save_slots + nsv + 1) << 3; nsv += 1
                    va &= 0xFFFF
                    body += bytes([va & 0xFF, va >> 8, x & 0xFF, xh, y & 0xFF, y >> 8])
                    if adpcm is None:
                        sprdata.append((fixed + len(body), sp)); body += bytes(2)
                    else:
                        d = r1_engine.WIN + 8 + 8 * len(ents) + (1 + 9 * len(snap) if snap else 0) + 68 * j; body += bytes([d & 0xFF, d >> 8])
                if snap:                                   # [count, count x (slot, 4 SAT words)]
                    body += bytes([len(snap)])
                    for sk, w in snap: body += bytes([sk]) + b''.join(bytes([x & 0xFF, x >> 8]) for x in w)   # not k: that is the card count (save-buffer half k%2; t41 bug)
                if adpcm is not None:
                    for (_, _, _, sp) in ents: body += sp
                    assert len(body) - c0 + 8 == 8 + 76 * len(ents) + (1 + 9 * len(snap) if snap else 0)
                    assert len(body) - c0 + 8 <= r1_engine.WIN_LEN, ('card too big for the ADPCM window', txt)
                if vram_for and hasattr(vram_for, 'cover') and not psat and (sl & 0x7F) > 0:
                    nc = vram_for.cover(ti, cs, ce, sl & 0x7F, [(x, y, 32, 16) for (_, x, y, _) in ents])
                    if nc: why += ' (!COVERED by %d game sprites in lower slots)' % nc
                rep.append('%5d-%5d  slot %2d%s  vram %04X..%s%s  y %d%s  %s' % (fs, fe, sl & 0x7F, why, min(x & 0xFFFF for x in pool[:need]), vwhy, merged, ys[0], ywhy, ' / '.join(lines)))
        if carry: rep.append('CARD DROPPED (no free VRAM, last line of the track): %s' % carry[0])
        body += bytes([0xFF, 0xFF, 0, 0, 0, 0, 0, 0])
    while len(tabs) < 4: tabs.append((0, fixed + len(body) - 8))
    for trk, off in tabs:
        a = (BASE if adpcm is None else adpcm) + off; hdr += bytes([((trk // 10) << 4) | (trk % 10), a & 0xFF, a >> 8])
    blob = hdr + body
    # sprite data, de-duplicated
    seen = {}
    for (ptr_off, sp) in sprdata:
        if sp not in seen: seen[sp] = len(blob); blob += sp
        a = BASE + seen[sp]; blob[ptr_off] = a & 0xFF; blob[ptr_off + 1] = a >> 8
    if adpcm: assert len(blob) <= 0x10000 - adpcm, len(blob)
    if save_slots: assert len(blob) <= room - 512 * save_slots, ('blob overlaps the save buffers', len(blob), save_slots)
    return bytes(blob), rep


def preview(blob_cards_lines, out):
    pass


if __name__ == '__main__':
    import r1_script, r1_timing, json
    cut = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'work', 'cut_s5154.json')))
    cues, log = r1_timing.fit(r1_script.S[12], r1_timing.blacks_of(cut))
    pools = [[0x0900 + 0x80 * i for i in range(14)], [0x7100 + 0x80 * i for i in range(14)]]
    blob, rep = build([(12, cues)], 15, 50, 0x2A9D, 0x269D, pools)
    print(len(blob), 'bytes'); print('\n'.join(rep))
