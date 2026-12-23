"""PART title cards of game 1 (8 cards, shown at the start of some cutscene programs): English titles.

Each card is a background picture whose graphics the scene program reads straight from the disc into VRAM
(one CD read, mode $FF, at the program start). The title text sits in tiles used once each in the card's map
(BAT); everything else (red field, frame, "PART.n") uses shared tiles. The map itself is built by the program,
so we keep it: English ink may only go into those once-used text cells. For each card the text cells are found
from a VRAM dump of the original disc at the card (work/part/p<sec>_vram.bin, made by work/part_dump.py), the
title is rendered (bold font, the card's own ink colour) and fitted into the cells, and the changed tiles are
written back into the disc data at the same place (and into identical copies elsewhere on the disc).

build(D) -> (patches [(byte offset in track 2 user data, bytes)], report lines, preview image)"""
import os, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BLANK = 0x090                                   # shared background tile of the red field (all cards)
# scene program -> English title lines (Viz names; see docs/DECISIONS.md "PART title cards")
CARDS = {
    5154: ["Ranma's Secret"],
    5570: ['Class 2-E:', 'Tatewaki Kuno'],
    6018: ['The Man Who', 'Followed Ranma'],
    10178: ['The Law of', 'the Amazons'],
    6754: ['The Martial Arts', 'Takeout Race'],
    7298: ['Terror! The', 'Sign Snatcher'],
    8514: ['Invitation to', 'the Cat Café'],
    10530: ['Breaking Point', 'Showdown'],
}
FONTS = [('ariblk', s) for s in (22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12)] + [('arialbd', s) for s in (16, 15, 14, 13, 12, 11)]
# the card's map (BAT source) in the scene program, found by decoding (work/part/maps.json, notes in DECISIONS):
# (disc byte offset of the map data after its 3-byte header, format). 'rle': [hi][count] then count bytes, tile =
# base + (hi << 8 | byte); 'words': raw words, tile = base + word. 32 x 28 cells. Base = the card's VRAM tile base.
# (10530's tile base is $5F3, not a multiple of 16: found by tracing its map routine, work/part_overlay.py)
MAPS = {5154: [(5250 * 2048 + 3, 'rle')], 5570: [(5666 * 2048 + 3, 'rle')],
        6018: [(6021 * 2048 + 411, 'rle'), (6022 * 2048 + 3, 'rle')], 6754: [(6888 * 2048 + 1936, 'rle')],
        7298: [(7330 * 2048 + 3, 'words')], 8514: [(8650 * 2048 + 1882, 'rle')], 10178: [(10283 * 2048 + 1152, 'rle')],
        10530: [(10672 * 2048 + 1955, 'rle')]}


def map_cells(D, off, fmt, base):
    """-> per cell (32 x 28, row-major): (byte offset of its value, hi of its segment or None), and the tiles"""
    pos, tiles = [], []
    if fmt == 'words':
        for k in range(32 * 28):
            o = off + 2 * k; pos.append((o, None)); tiles.append(base + (D[o] | D[o + 1] << 8))
        return pos, tiles
    p = off
    while len(pos) < 32 * 28:
        hi = D[p]; n = D[p + 1] or 256; p += 2
        for _ in range(n):
            pos.append((p, hi)); tiles.append(base + (hi << 8 | D[p])); p += 1
            if len(pos) >= 32 * 28: break
    return pos, tiles


def fit_free(lines, pool_n, box_h, W, allowed_hi=None):
    """lines centred in a W x box_h pixel box (biggest font whose ink cells <= pool_n) -> (font, size, mask) or None"""
    best = None
    for font, size in FONTS:
        f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
        gl = []
        for ln in lines:
            im = Image.new('L', (W + 40, 40), 0); ImageDraw.Draw(im).text((2, 2), ln, font=f, fill=255)
            g = np.array(im) >= 128; ys, xs = np.nonzero(g)
            gl.append(g[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
        if any(g.shape[1] > W - 8 for g in gl): continue
        gap = 4
        tot = sum(g.shape[0] for g in gl) + gap * (len(gl) - 1)
        if tot > box_h - 4: continue
        m = np.zeros((box_h, W), bool); y = (box_h - tot) // 2
        for g in gl:
            x = (W - g.shape[1]) // 2; m[y:y + g.shape[0], x:x + g.shape[1]] = g; y += g.shape[0] + gap
        ncell = int(m.reshape(box_h // 8, 8, W // 8, 8).any(axis=(1, 3)).sum())
        if ncell <= pool_n: return font, size, m
    return None


def tile_px(t):
    """32-byte PCE tile -> 8x8 colour indices"""
    a = np.zeros((8, 8), int)
    for y in range(8):
        p0, p1, p2, p3 = t[2 * y], t[2 * y + 1], t[16 + 2 * y], t[17 + 2 * y]
        for x in range(8):
            b = 7 - x
            a[y, x] = (p0 >> b & 1) | (p1 >> b & 1) << 1 | (p2 >> b & 1) << 2 | (p3 >> b & 1) << 3
    return a


def px_tile(a):
    t = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = int(a[y, x]); b = 7 - x
            t[2 * y] |= (c & 1) << b; t[2 * y + 1] |= (c >> 1 & 1) << b
            t[16 + 2 * y] |= (c >> 2 & 1) << b; t[17 + 2 * y] |= (c >> 3 & 1) << b
    return bytes(t)


def card_read(sec):
    idx = json.load(open(os.path.join(P, 'captures', 'rec', 'index.json')))[str(sec)]
    e = [e for e in idx['events'] if e[0] == 'read' and e[2].endswith('ff')][0][2]
    z = bytes.fromhex(e)
    return z[3] << 8 | z[2], z[4] << 16 | z[5] << 8 | z[6], z[0]       # VRAM word address, disc sector, sectors


def render(lines, font, size, W, H, dy):
    """lines centred in a W x H box (pixels), mask of ink; line pitch = size + dy"""
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
    asc, desc = f.getmetrics()
    pitch = size + dy
    tot = pitch * (len(lines) - 1) + asc
    y0 = (H - tot) // 2 - (asc - size) // 2
    for i, ln in enumerate(lines):
        w = f.getlength(ln)
        d.text(((W - w) / 2, y0 + i * pitch), ln, font=f, fill=255)
    return np.array(im) >= 128


def tile_locs(D, cells_t, vb, base):
    """the card's own tile block, plus identical copies of these tiles elsewhere on the disc"""
    locs = [base]
    t0 = min(cells_t); probe = vb[t0 * 32:t0 * 32 + 64]
    i = -1; Db = bytes(D)
    while True:
        i = Db.find(probe, i + 1)
        if i < 0: break
        b2 = i - t0 * 32
        if b2 != base and all(D[b2 + t * 32:b2 + t * 32 + 32] == vb[t * 32:t * 32 + 32] for t in cells_t): locs.append(b2)
    return locs


def build_mapped(D, sec, lines, bat, cells, clear, BLANK, va, dsec, ns, vb, bg, ink, patches):
    """new map + tiles: the English is centred in the text box; ink cells get the card's text tiles (pool)"""
    maps = MAPS[sec]
    tb = int(bat[0, 0]) - map_cells(D, maps[0][0], maps[0][1], 0)[1][0]     # the program's tile base (5570: $220)
    pos, tiles = map_cells(D, maps[0][0], maps[0][1], tb)
    assert tiles == bat[:28, :32].flatten().tolist(), 'PART card %d: map does not decode to the screen' % sec
    for off, fmt in maps[1:]:
        assert map_cells(D, off, fmt, tb)[1] == tiles
    # exact copies of the map elsewhere on the disc (5154's at 319 goes with its tile copy at 223; 6018's at 6146):
    # any screen drawn from such a copy uses these same tiles, so it gets the same new map
    o0, f0 = maps[0]; ln = max(p for p, _ in map_cells(D, o0, f0, tb)[0]) + 1 - o0
    blk = bytes(D[o0 - 3:o0 + ln]); Db = bytes(D); i = -1; maps = list(maps)
    while True:
        i = Db.find(blk, i + 1)
        if i < 0: break
        if all(i + 3 != o for o, _ in maps): maps.append((i + 3, f0))
    pool = sorted(set(cells.values()) | clear)
    r0 = min(r for r, _ in cells); r1 = max(r for r, _ in cells) + 1
    # text box: the text rows, widened by blank rows (inside the frame, below the label row 8)
    def blank_row(r): return all(bat[r, c] == BLANK for c in range(3, 29))
    R0, R1 = r0, r1
    while R0 - 1 >= 10 and blank_row(R0 - 1) and R1 - R0 < 8: R0 -= 1
    while R1 < 24 and blank_row(R1) and R1 - R0 < 8: R1 += 1
    W = 26 * 8; Hh = (R1 - R0) * 8
    segok = lambda k, t: pos[k][1] is None or ((t - tb) >> 8) == pos[k][1] and 0 <= t - tb
    got = None
    for nfree in range(len(pool), 0, -1):
        fr = fit_free(lines, nfree, Hh, W)
        if not fr: break
        font, size, m = fr
        ink_cells = [(r, c) for r in range(R0, R1) for c in range(3, 29)
                     if m[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8].any()]
        # give each ink cell a pool tile its map segment can name; blanks: the card's plain tile
        avail = list(pool); assign = {}
        for (r, c) in ink_cells:
            k = r * 32 + c
            t = next((t for t in avail if segok(k, t)), None)
            if t is None: break
            assign[(r, c)] = t; avail.remove(t)
        else:
            if all(segok(r * 32 + c, BLANK) for r in range(R0, R1) for c in range(3, 29) if (r, c) not in assign):
                got = (font, size, m, assign); break
        # (a segment could not name a tile: try a smaller layout)
    if not got: raise SystemExit('PART card %d: %r does not fit its map' % (sec, lines))
    font, size, m, assign = got
    newmap = {}
    for r in range(R0, R1):
        for c in range(3, 29):
            newmap[(r, c)] = assign.get((r, c), BLANK)
    # any text tile left outside the box (shouldn't be) -> blank too
    for (r, c), t in cells.items():
        if not (R0 <= r < R1): newmap[(r, c)] = BLANK
    for (r, c), t in newmap.items():
        k = r * 32 + c
        for off, fmt in maps:
            pp, _ = map_cells(D, off, fmt, tb)
            o, hi = pp[k]; rel = t - tb
            if fmt == 'words': patches.append((o, bytes([rel & 0xFF, rel >> 8])))
            else: patches.append((o, bytes([rel & 0xFF])))
    newt = {}
    for (r, c), t in assign.items():
        a = np.full((8, 8), bg, int)
        a[m[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8]] = ink
        newt[t] = px_tile(a)
    locs = tile_locs(D, pool, vb, dsec * 2048 - va * 2)
    for b2 in locs:
        for t, data in newt.items(): patches.append((b2 + t * 32, data))
    # preview
    pv = np.zeros(((R1 - R0) * 8, 26 * 8), int)
    for (r, c), t in newmap.items():
        if R0 <= r < R1:
            pv[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8] = tile_px(newt.get(t, vb[t * 32:t * 32 + 32]))
    note = 'PART card %d: %s  (%s %d, map rewritten: rows %d-%d, %d of %d text tiles, maps at %s, tiles at sectors %s)' % (
        sec, ' / '.join(lines), font, size, R0, R1 - 1, len(assign), len(pool),
        ', '.join('%d+%d %s' % (o // 2048, o % 2048, f) for o, f in maps), ', '.join(str((b2 + pool[0] * 32) // 2048) for b2 in locs))
    return note, pv


def build(D):
    patches, rep, prev = [], [], []
    for sec, lines in CARDS.items():
        v = np.frombuffer(open(os.path.join(P, 'work', 'part', 'p%d_vram.bin' % sec), 'rb').read(), dtype='<u2')
        vb = v.astype('<u2').tobytes()
        bat = (v[:64 * 32].reshape(32, 64) & 0x7FF).astype(int)
        cnt = {}
        for t in bat[:28, :32].flatten().tolist(): cnt[t] = cnt.get(t, 0) + 1
        va, dsec, ns = card_read(sec)
        BLANK = max(cnt, key=cnt.get)                # the card's plain red tile (the most used one)
        # text cells: once-used tiles below the "PART.n" label (rows 10-23, inside the frame: columns 3-28)
        cells = {(r, c): int(bat[r, c]) for r in range(10, 24) for c in range(3, 29)
                 if cnt[bat[r, c]] == 1 and bat[r, c] != BLANK}
        if not cells: raise SystemExit('PART card %d: no text cells' % sec)
        # tiles used more than once but only inside the text area (repeated strokes, e.g. 二 on PART.2): cleared to
        # the background (they can't take English ink: it would show at every place they're used)
        where = {}
        for r in range(28):
            for c in range(32): where.setdefault(int(bat[r, c]), []).append((r, c))
        clear = {t for t, ps in where.items() if t != BLANK and t not in cells.values() and len(ps) > 1
                 and all(10 <= r < 24 and 3 <= c < 29 for r, c in ps)}
        r0 = min(r for r, _ in cells); r1 = max(r for r, _ in cells) + 1
        for t in list(cells.values()) + sorted(clear):
            o = (t * 16 - va) * 2
            assert 0 <= o and o + 32 <= ns * 2048 and D[dsec * 2048 + o:dsec * 2048 + o + 32] == vb[t * 32:t * 32 + 32], (sec, t)
        bg = int(tile_px(vb[BLANK * 32:BLANK * 32 + 32])[0, 0])
        inks = np.concatenate([tile_px(vb[t * 32:t * 32 + 32]).flatten() for t in cells.values()])
        vals, ns_ = np.unique(inks[inks != bg], return_counts=True)
        ink = int(vals[ns_.argmax()])
        if sec in MAPS:
            r = build_mapped(D, sec, lines, bat, cells, clear, BLANK, va, dsec, ns, vb, bg, ink, patches)
            rep.append(r[0]); prev.append(r[1]); continue
        # fit: each line on its own (cards place their lines differently, e.g. PART.2's second line sits lower and
        # to the right); lines top to bottom, 2+ pixels apart; prefer the biggest size, then lines near the card's
        # middle (x) and evenly placed. Box = frame inside (columns 3-28) over the text rows (+1 row each side).
        allowed = np.zeros((32, 32), bool)
        for (r, c) in cells: allowed[r, c] = True
        R0, R1 = max(9, r0 - 1), min(24, r1 + 1)
        W, H = 26 * 8, (R1 - R0) * 8
        A = np.repeat(np.repeat(allowed[R0:R1, 3:29], 8, 0), 8, 1)          # pixel mask of allowed cells
        best = None
        for font, size in FONTS:
            f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
            glyphs = []
            for ln in lines:
                im = Image.new('L', (W, 40), 0); ImageDraw.Draw(im).text((2, 2), ln, font=f, fill=255)
                g = np.array(im) >= 128; ys, xs = np.nonzero(g)
                glyphs.append(g[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
            if any(g.shape[1] > W - 4 for g in glyphs): continue
            def spots(g, ymin):
                out = []
                h, w = g.shape
                for y in range(max(ymin, 2), H - h - 1):
                    for x in range(2, W - w - 1):
                        if not A[y:y + h, x:x + w][g].all(): continue
                        out.append((y, x))
                return out
            # line positions (greedy over combinations, few lines)
            def place(i, ymin):
                if i == len(glyphs): yield []; return
                for (y, x) in spots(glyphs[i], ymin):
                    for rest in place(i + 1, y + glyphs[i].shape[0] + 2): yield [(y, x)] + rest
            for pos in place(0, 0):
                cx = sum(abs(x + g.shape[1] / 2 - W / 2) for (y, x), g in zip(pos, glyphs))
                gaps = [pos[i + 1][0] - pos[i][0] - glyphs[i].shape[0] for i in range(len(pos) - 1)]
                top, bot = pos[0][0], pos[-1][0] + glyphs[-1].shape[0]
                cy = abs((top + bot) / 2 - H / 2)
                # centred (x and y), even line gaps, and big: each pixel of size counts like 6 pixels off centre
                sc = cx + cy + 2 * sum(abs(gp - 3) for gp in gaps) + 6 * (16 - size) + (0 if font == 'ariblk' else 4)
                if best is None or sc < best[0]:
                    m = np.zeros((H, W), bool)
                    for (y, x), g in zip(pos, glyphs): m[y:y + g.shape[0], x:x + g.shape[1]] |= g
                    best = (sc, font, size, 0, 0, 0, m)
        if best is None: raise SystemExit('PART card %d: %r does not fit its text cells' % (sec, lines))
        _, font, size, dy, oy, ox, m = best
        # redraw every text cell: background + ink
        newt = {}
        for (r, c), t in cells.items():
            a = np.full((8, 8), bg, int)
            sub = m[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8]
            a[sub] = ink
            newt[t] = px_tile(a)
        for t in clear: newt[t] = px_tile(np.full((8, 8), bg, int))
        # where to write: the card's own read, plus identical copies of its text tiles elsewhere on the disc
        base = dsec * 2048 - va * 2
        locs = [base]
        t0 = min(cells.values()); probe = vb[t0 * 32:t0 * 32 + 64]
        i = -1
        while True:
            i = bytes(D).find(probe, i + 1)
            if i < 0: break
            b2 = i - t0 * 32
            if b2 != base and all(D[b2 + t * 32:b2 + t * 32 + 32] == vb[t * 32:t * 32 + 32] for t in list(cells.values()) + sorted(clear)):
                locs.append(b2)
        for b2 in locs:
            for t, data in newt.items(): patches.append((b2 + t * 32, data))
        rep.append('PART card %d: %s  (%s %d, %d text cells rows %d-%d, ink %d on %d, written at sectors %s)' % (
            sec, ' / '.join(lines), font, size, len(cells) + len(clear), r0, r1 - 1, ink, bg,
            ', '.join(str((b2 + t0 * 32) // 2048) for b2 in locs)))
        # preview: the card's text area as it will look
        pv = np.zeros(((R1 - R0) * 8, 26 * 8), int)
        for r in range(R0, R1):
            for c in range(3, 29):
                t = int(bat[r, c]); a = tile_px(newt.get(t, vb[t * 32:t * 32 + 32]))
                pv[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8] = a
        prev.append(pv)
    # preview image (index -> grey for ink, red for background)
    H = sum(p.shape[0] + 4 for p in prev)
    im = Image.new('RGB', (26 * 8, H), (0, 0, 0)); y = 0
    for p in prev:
        rgb = np.zeros(p.shape + (3,), np.uint8); rgb[...] = (230, 40, 40)
        bgv = np.bincount(p.flatten()).argmax(); rgb[p != bgv] = (0, 0, 0)
        im.paste(Image.fromarray(rgb), (0, y)); y += p.shape[0] + 4
    return patches, rep, im.resize((im.width * 3, im.height * 3), Image.NEAREST)


if __name__ == '__main__':
    D = bytearray(open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read())
    p, r, im = build(D)
    print('\n'.join(r)); im.save(os.path.join(P, 'work', 'part', 'preview.png'))
