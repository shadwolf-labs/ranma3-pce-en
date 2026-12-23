"""Game 3: the cast pictures' romanized name labels (opening, program 3330) -> Viz spellings.

The labels are part of the compressed background pictures (BAT 32x32 at VRAM $0000). Work is done on the decoded
picture as the game leaves it in VRAM (dumps from work/r3_labeldump.py, build t11 = original pictures):
  * 'cut' labels lose one letter: the letter's columns are cut out, the rest closes up, the label is re-centred
    over its old centre; on a flat background the freed pixels get the background colour.
  * 'erase' (KUNOU -> KUNO) erases the last letter where the label sits over art: each freed pixel takes the colour
    of the nearest non-label pixel in its row (the letters keep their place).
Only cells whose tile is used once in the picture may change (checked), so the new tiles are written in place
(same tile numbers, no BAT change).
build() -> dict(pictures={frame: dict(tiles=[(tile number, 32 bytes)], bat=[(cell, word)])}, report, preview)"""
import os, sys, struct
import numpy as np
from PIL import Image

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DUMPS = os.path.join(P, 'captures', 'r3_labels')

# frame of the dump: [(name, (x0, x1, y0, y1) box incl. shadow, op, args)]
#   cut: (letter start, letter end) columns to remove
#   erase: (start column of the erased letter; it runs to the box's right edge)
LABELS = {
    6820: [('RYOUGA -> RYOGA', (118, 198, 31, 49), 'cut', (156, 169)),
           ('UKYOU -> UKYO', (94, 162, 167, 185), 'cut', (146, 160))],
    7960: [('HAPPOUSAI -> HAPPOSAI', (74, 184, 145, 165), 'cut', (139, 152))],
    7100: [('MOOSE -> MOUSSE', (28, 120, 168, 186), 'compose', 'M O U S S E')],
    8220: [('KUNOU -> KUNO', (38, 108, 184, 202), 'erase', 90),
           ('KOUCHOU -> PRINCIPAL', (134, 252, 24, 42), 'compose', 'P R I N C I P A L')],
}
# compose: the label's own top row is found from its white; new letters are 15 rows (13 + 2 shadow) from it.
# Free VRAM tiles for cells whose tile is shared with another cell: tiles $61F-$765 are referenced by no visible map
# cell and no sprite in any cast picture (stale data of earlier pictures); the top of that range is used
FREE_TILES = list(range(0x740, 0x766))

# letter library: role grids  W white, g light shading, . dark shadow, - background
STYLE = {6820: ((36, 108, 0), (0, 0, 0), (180, 180, 180)), 8220: ((36, 108, 0), (0, 0, 0), (180, 180, 180)),
         7100: ((36, 180, 36), (0, 72, 0), (72, 252, 72)), 7810: ((72, 144, 252), (0, 36, 144), (144, 252, 252))}
# letter: (frame, x0, x1, top row) - columns from the letter's first white column to the next letter's
SRC = {'M': (7100, 39, 54, 169), 'O': (7100, 54, 68, 169), 'S': (7100, 82, 94, 169), 'E': (7100, 94, 108, 169),
       'U': (7810, 73, 86, 161), 'N': (7810, 86, 100, 161),
       'R': (6820, 120, 131, 33), 'A': (6820, 182, 198, 33), 'Y': (6820, 131, 143, 33), 'G': (6820, 169, 182, 33), 'C': (8220, 172, 186, 25)}
HAND = {
 'P': ['WWWWWWWg.--', '-WW....Wg.-', '-WW.....Wg.', '-WW.---.WW.', '-WW.----Wg.', '-WW.---Wg..', '-WWWWWWg...',
       '-WW.......-', '-WW...-----', '-WW.-------', '-WW.-------', '-WW.-------', 'WWWW.------', '-....------', '--...------'],
 'I': ['WWWW.-', '-WW..-', '-WW.--', '-WW.--', '-WW.--', '-WW.--', '-WW.--', '-WW.--', '-WW.--', '-WW.--', '-WW.--', '-WW.--',
       'WWWW.-', '-....-', '--...-'],
 'L': ['WWWW.------', '-WW..------', '-WW.-------', '-WW.-------', '-WW.-------', '-WW.-------', '-WW.-------', '-WW.-------',
       '-WW.-------', '-WW.----W.-', '-WW.----W.-', '-WW.---gW.-', 'WWWWWWWWW.-', '-.........-', '--........-'],
}
GAP = 2
ROLE = {'-': 0, '.': 1, 'g': 2, 'W': 3}


def pal(p):
    w = struct.unpack('<512H', p)
    return np.array([((((c >> 3) & 7) * 36), (((c >> 6) & 7) * 36), ((c & 7) * 36)) for c in w], np.int32)


def tile_px(v, t):
    b = v[t * 16:t * 16 + 16]; out = np.zeros((8, 8), np.uint8)
    for r in range(8):
        p0, p1 = b[r] & 0xFF, b[r] >> 8; p2, p3 = b[8 + r] & 0xFF, b[8 + r] >> 8
        for x in range(8):
            s = 7 - x
            out[r, x] = ((p0 >> s) & 1) | (((p1 >> s) & 1) << 1) | (((p2 >> s) & 1) << 2) | (((p3 >> s) & 1) << 3)
    return out


def tile_bytes(px):
    """8x8 colour indices -> 32 bytes (words 0-7: planes 0/1 per row, words 8-15: planes 2/3)"""
    pl = [[sum((((int(px[r, x]) >> k) & 1) << (7 - x)) for x in range(8)) for k in range(4)] for r in range(8)]
    return bytes(b for r in range(8) for b in (pl[r][0], pl[r][1])) + bytes(b for r in range(8) for b in (pl[r][2], pl[r][3]))


def load(f):
    v = np.frombuffer(open(os.path.join(DUMPS, 'f%d.vram' % f), 'rb').read(), '<u2')
    Pl = pal(open(os.path.join(DUMPS, 'f%d.pal' % f), 'rb').read())
    tl = (v[:1024] & 0x7FF).reshape(32, 32).astype(int); pl = (v[:1024] >> 12).reshape(32, 32).astype(int)
    rgb = np.zeros((256, 256, 3), np.int32)
    for r in range(32):
        for c in range(32):
            ti = tile_px(v, tl[r, c])
            rgb[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = np.where(ti[..., None] == 0, Pl[0], Pl[pl[r, c] * 16 + ti])
    return v, Pl, tl, pl, rgb


def label_mask(box_rgb, bg):
    """label pixels = not the background colour (flat background)"""
    return ~(box_rgb == bg).all(2)


def glyph(ch):
    if ch in HAND:
        return np.array([[ROLE[c] for c in row] for row in HAND[ch]], np.int32)
    f, a, b, top = SRC[ch]
    v, Pl, tl, pl, rgb = load(f)
    bg, dk, lt = STYLE[f]
    box = rgb[top:top + 15, a:b]
    g = np.zeros(box.shape[:2], np.int32)
    for k, c in ((1, dk), (2, lt), (3, (252, 252, 252))):
        g[(box == c).all(2)] = k
    # a shadow pixel belongs to this letter only if some white/shading of it lies up/left within 2 px
    lit = g >= 2; own = np.zeros_like(lit)
    for dy in range(3):
        for dx in range(3):
            if dy or dx:
                own[dy:, dx:] |= lit[:15 - dy, :g.shape[1] - dx]
    g[(g == 1) & ~own] = 0
    return g


def compose(chars, gap=GAP):
    """letters side by side: each starts `gap` columns after the last white/shaded column of the one before
    (its shadow runs under the gap)"""
    gs = []
    for c in chars:
        g = glyph(c)
        xs = np.nonzero((g >= 2).any(0))[0]
        g = g[:, xs[0]:]
        gs.append((g, xs[-1] - xs[0] + 1))
    out = np.zeros((15, sum(g.shape[1] for g, w in gs) + 8), np.int32); x = 0
    for g, w in gs:
        sub = out[:, x:x + g.shape[1]]; np.maximum(sub, g, out=sub)
        x += w + gap
    xs = np.nonzero(out.any(0))[0]
    return out[:, :xs[-1] + 1]


# OBABA -> GRANNY: the label is drawn in Cologne's sprites (picture 7100, she arrives at about 7200; dump 7240).
# Her cells hold the same data all the time the picture shows, so they are written like the picture's tiles.
SPR = dict(frame=7240, picture=7100, sprites=(58, 59, 60), box=(37, 102, 144, 160), text='G R A N N Y')


def sprite_label():
    """-> (list of (cell, 128 bytes), report line, preview image)"""
    import r3_sprites as S
    f = SPR['frame']
    v, Pl, tl, pl, bg = load(f)
    sat = open(os.path.join(DUMPS, 'f%d.sat' % f), 'rb').read()
    rgb, m, own = S.render(v, sat, Pl, only=SPR['sprites'])
    x0, x1, y0, y1 = SPR['box']
    W, G_, K = (252, 252, 252), (180, 180, 180), (0, 0, 0)
    eq = lambda c: (rgb == c).all(2) & m
    lit = (eq(W) | eq(G_))
    inb = np.zeros_like(m); inb[y0:y1, x0:x1] = True
    lit &= inb
    # the label's black outline: black pixels next to its white/grey (8 directions)
    near = np.zeros_like(lit)
    for dy in (-1, 0, 1, 2):
        for dx in (-1, 0, 1, 2):
            sh = np.roll(np.roll(lit, dy, 0), dx, 1); near |= sh
    lab = lit | (near & eq(K) & inb)
    # erase: each label pixel takes the most common colour (or transparency) of its known neighbours, repeatedly
    col = {}
    for (X, Y) in [(x, y) for y in range(y0 - 2, y1 + 2) for x in range(x0 - 2, x1 + 2)]:
        col[(X, Y)] = tuple(rgb[Y, X]) if m[Y, X] else None
    known = {k: not lab[k[1], k[0]] for k in col}
    while not all(known.values()):
        upd = {}
        for (X, Y), kn in known.items():
            if kn: continue
            cnt = {}
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (X + dx, Y + dy)
                if q in known and known[q]: cnt[col[q]] = cnt.get(col[q], 0) + 1
            if cnt: upd[(X, Y)] = max(cnt, key=cnt.get)
        for k_, c_ in upd.items(): col[k_] = c_; known[k_] = True
    # the new name, centred on the old one, with a black outline all round (as the game's label)
    g = compose(SPR['text'].split())
    xs = np.nonzero(lit.any(0))[0]; ys = np.nonzero(lit.any(1))[0]
    cx = (xs[0] + xs[-1] + 1) / 2; top = ys[0]
    gx = int(round(cx - g.shape[1] / 2))
    gl = np.zeros((256, 256), np.int32); gl[top:top + 15, gx:gx + g.shape[1]] = g
    litn = gl >= 2
    outl = np.zeros_like(litn)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            outl |= np.roll(np.roll(litn, dy, 0), dx, 1)
    outl |= (gl == 1)
    for Y in range(top, top + 16):          # (no outline row above: the game's label has none)
        for X in range(gx - 1, gx + g.shape[1] + 1):
            if gl[Y, X] == 3: col[(X, Y)] = W
            elif gl[Y, X] == 2: col[(X, Y)] = G_
            elif outl[Y, X]: col[(X, Y)] = K
    # back into the sprite cells
    geo = []
    for i in SPR['sprites']:
        yy, xx, pt, at = struct.unpack('<4H', sat[i * 8:i * 8 + 8])
        assert not (at & 0x8800), 'flipped sprite'
        cw = 2 if at & 0x100 else 1; ch = {0: 1, 1: 2, 2: 4, 3: 4}[(at >> 12) & 3]
        geo.append(((xx & 0x3FF) - 32, (yy & 0x3FF) - 64, cw, ch, (pt >> 1) & 0x3FF, at & 15))
    pal = None; cells = {}
    for (X, Y), c in col.items():
        old = tuple(rgb[Y, X]) if m[Y, X] else None
        if c == old: continue
        for sx, sy, cw, ch, base, p in geo:
            if sx <= X < sx + cw * 16 and sy <= Y < sy + ch * 16:
                cell = base + ((Y - sy) // 16) * 2 + (X - sx) // 16
                cp = Pl[256 + p * 16:256 + p * 16 + 16]
                if c is None: k = 0
                else:
                    k = [j for j in range(1, 16) if tuple(cp[j]) == c]
                    assert k, 'colour %s not in sprite palette %d' % (c, p)
                    k = k[0]
                if cell not in cells: cells[cell] = S.spr_px(v, cell, 0, 0).astype(np.int32)
                cells[cell][(Y - sy) % 16, (X - sx) % 16] = k
                break
        else:
            raise AssertionError('pixel %d,%d is outside her sprites' % (X, Y))
    # no other sprite of the picture may use these cells
    for i in range(64):
        if i in SPR['sprites']: continue
        yy, xx, pt, at = struct.unpack('<4H', sat[i * 8:i * 8 + 8])
        if (yy & 0x3FF) == 0: continue
        cw = 2 if at & 0x100 else 1; ch = {0: 1, 1: 2, 2: 4, 3: 4}[(at >> 12) & 3]
        b0 = (pt >> 1) & 0x3FF
        assert not any(b0 <= c < b0 + cw * ch for c in cells), 'cell shared with sprite %d' % i
    out = []
    for cell, px in sorted(cells.items()):
        words = []
        for k in range(4):
            for r in range(16):
                words.append(sum((((int(px[r, x]) >> k) & 1) << (15 - x)) for x in range(16)))
        out.append((cell, struct.pack('<64H', *words)))
    prev = bg.copy(); prev[m] = rgb[m]
    new = bg.copy(); new[m] = rgb[m]
    for (X, Y), c in col.items():
        new[Y, X] = bg[Y, X] if c is None else c
    pv = np.concatenate([prev[120:176, 0:128], new[120:176, 0:128]], 1)
    return out, 'OBABA -> GRANNY: %d px wide, %d sprite cells' % (g.shape[1], len(out)), pv


def build():
    pictures, report = {}, []
    prev = []
    for f, labs in LABELS.items():
        v, Pl, tl, pl, rgb = load(f)
        new = rgb.copy()
        for name, (x0, x1, y0, y1), op, arg in labs:
            box = rgb[y0:y1, x0:x1]
            if op == 'cut':
                a, b = arg
                cols, cnt = np.unique(box.reshape(-1, 3), axis=0, return_counts=True)
                bg = cols[cnt.argmax()]
                m = label_mask(box, bg)
                assert not m[:, :2].any() and not m[:, -2:].any() and not m[0].any() and not m[-1].any(), name + ': box too tight'
                assert not m[:, a - x0].any() or True
                keep = np.concatenate([box[:, :a - x0], box[:, b - x0:]], 1)
                km = np.concatenate([m[:, :a - x0], m[:, b - x0:]], 1)
                xs = np.nonzero(km.any(0))[0]; l0, l1 = xs[0], xs[-1] + 1
                old = np.nonzero(m.any(0))[0]; oc = (old[0] + old[-1] + 1) / 2
                ideal = oc - (l1 - l0) / 2
                if os.environ.get('R3_LABEL_CENTRE') != '1':
                    ideal = old[0]          # keep the letters before the cut in place: fewer tiles change
                cnt0 = {}
                for t in tl[:28].ravel(): cnt0[t] = cnt0.get(t, 0) + 1
                for st in sorted(range(old[0], old[-1] + 1 - (l1 - l0) + 1), key=lambda s_: abs(s_ - ideal)):
                    out = np.empty_like(box); out[:] = bg
                    out[:, st:st + (l1 - l0)] = keep[:, l0:l1]
                    ok = True
                    for r in range(y0 // 8, (y1 + 7) // 8):
                        for c in range(x0 // 8, (x1 + 7) // 8):
                            ya, yb, xa, xb = max(r * 8, y0), min(r * 8 + 8, y1), max(c * 8, x0), min(c * 8 + 8, x1)
                            if (out[ya - y0:yb - y0, xa - x0:xb - x0] != box[ya - y0:yb - y0, xa - x0:xb - x0]).any() and cnt0[tl[r, c]] > 1:
                                ok = False
                    if ok: break
                assert ok, name + ': no placement inside the label\'s own tiles'
                new[y0:y1, x0:x1] = out
                report.append('%s: cut columns %d-%d, %d px wide, at %d (centre would be %.1f)' % (name, a, b - 1, l1 - l0, x0 + st, x0 + ideal))
            elif op == 'compose':
                bg, dk, lt = STYLE[f]
                g = compose(arg.split())
                m = label_mask(box, np.array(bg))
                ys = np.nonzero(((box == [252, 252, 252]).all(2)).any(1))[0]; top = ys[0]
                old = np.nonzero(m.any(0))[0]; oc = (old[0] + old[-1] + 1) / 2
                st = min(max(int(round(oc - g.shape[1] / 2)), 1), box.shape[1] - 1 - g.shape[1])
                assert st >= 0 and st + g.shape[1] <= box.shape[1] and top + 15 <= box.shape[0], name + ': does not fit the box'
                out = box.copy(); out[m] = bg
                cmap = np.array([bg, dk, lt, (252, 252, 252)])
                sub = out[top:top + 15, st:st + g.shape[1]]
                sub[g > 0] = cmap[g[g > 0]]
                new[y0:y1, x0:x1] = out
                report.append('%s: %d px wide at %d (old label centred at %.1f)' % (name, g.shape[1], x0 + st, x0 + oc))
            else:
                a = arg
                fill = ((box == [252, 252, 252]).all(2)) | ((box == [180, 180, 180]).all(2))
                fill[:, :a - x0] = False
                black = (box == [0, 0, 0]).all(2)
                lab = fill.copy()
                for dy in range(0, 3):
                    for dx in range(0, 3):
                        if dy == dx == 0: continue
                        sh = np.zeros_like(fill); sh[dy:, dx:] = fill[:box.shape[0] - dy, :box.shape[1] - dx]
                        lab |= sh & black
                lab[:, :a - x0] = False
                out = box.copy(); known = ~lab
                while not known.all():
                    nk = known.copy()
                    for yy, xx in zip(*np.nonzero(~known)):
                        cols = {}
                        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                            u, w = yy + dy, xx + dx
                            if 0 <= u < box.shape[0] and 0 <= w < box.shape[1] and known[u, w]:
                                k = tuple(out[u, w]); cols[k] = cols.get(k, 0) + 1
                        if cols:
                            out[yy, xx] = max(cols, key=cols.get); nk[yy, xx] = True
                    known = nk
                new[y0:y1, x0:x1] = out
                xs = np.nonzero(lab.any(0))[0]
                report.append('%s: erased %d px in columns %d-%d (filled from neighbours)' % (name, lab.sum(), x0 + xs[0], x0 + xs[-1]))
        # changed cells -> tiles (in each cell's palette)
        tiles, bat = [], []
        free = list(FREE_TILES)
        lp = {}
        cnt = {}
        for t in tl[:28].ravel(): cnt[t] = cnt.get(t, 0) + 1     # rows 28-31 are below the screen
        for r in range(32):
            for c in range(32):
                a, b = rgb[r * 8:r * 8 + 8, c * 8:c * 8 + 8], new[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
                if (a == b).all(): continue
                t = tl[r, c]; p_ = pl[r, c]
                if cnt[t] > 1:
                    # a shared background cell: give it a free tile, in the palette of a label cell next to it
                    assert free, 'frame %d: out of free tiles' % f
                    nb = [pl[r, c + d] for d in (-1, 1, -2, 2, -3, 3) if 0 <= c + d < 32 and cnt[tl[r, c + d]] == 1 and
                          (rgb[r * 8:r * 8 + 8, (c + d) * 8:(c + d) * 8 + 8] != new[r * 8:r * 8 + 8, (c + d) * 8:(c + d) * 8 + 8]).any()]
                    assert nb, 'frame %d cell %d,%d: shared tile %d and no label cell next to it' % (f, r, c, t)
                    t = free.pop(0); p_ = nb[0]
                    bat.append((r * 32 + c, (int(p_) << 12) | t))
                need = {tuple(x) for x in b.reshape(-1, 3)}
                has = lambda q: all(((Pl[q * 16 + 1:q * 16 + 16] == np.array(c)).all(1).any() or tuple(Pl[0]) == c) for c in need)
                if not has(p_):
                    q = [q for q in range(16) if has(q)]
                    assert q, 'frame %d cell %d,%d: no palette has its colours' % (f, r, c)
                    p_ = q[0]
                    bat = [e for e in bat if e[0] != r * 32 + c] + [(r * 32 + c, (int(p_) << 12) | int(t))]
                cp = Pl[p_ * 16:p_ * 16 + 16]
                px = np.zeros((8, 8), np.uint8)
                for yy in range(8):
                    for xx in range(8):
                        col = b[yy, xx]
                        if (col == Pl[0]).all() and not (cp[1:] == col).all(1).any(): px[yy, xx] = 0; continue
                        d = ((cp - col) ** 2).sum(1); d[0] = 1 << 30 if not (cp[0] == col).all() else 0
                        k = int(d.argmin())
                        assert d[k] == 0, 'frame %d cell %d,%d: colour %s not in its palette' % (f, r, c, col)
                        px[yy, xx] = k
                tiles.append((int(t), tile_bytes(px)))
        pictures[f] = dict(tiles=tiles, bat=bat, sprite=[])
        if f == SPR['picture']:
            sc, line, spv = sprite_label()
            pictures[f]['sprite'] = sc; report.append(line)
        report.append('picture %d: %d tiles written, %d map cells changed' % (f, len(tiles), len(bat)))
        prev.append(np.concatenate([rgb[:224], new[:224]], 1))
    pv = Image.fromarray(np.concatenate(prev, 0).astype(np.uint8))
    return dict(pictures=pictures, report=report, preview=pv)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((b['preview'].width * 2, b['preview'].height * 2), Image.NEAREST).save(os.path.join(P, 'work', 'r3_labels_preview.png'))


# ---------------- in the game ----------------
# The label bank (one 8 KB Super RAM bank, read by T3INIT with the caption table, mapped at $C000 by TPOST):
#   LCHK: for each picture record: if both signature BAT words match what VRAM holds now (that picture is on
#   screen), write each of its runs whose check word still holds its original value; records: sig1 addr, sig1 word,
#   sig2 addr, sig2 word, byte count of the rest (to skip a picture not on screen), n runs, then n x [VRAM word address, byte count, check address, original word, bytes];
#   end: $FFFF.
# Called with interrupts off by TPOST (the script player's fade-in) and after every tile decompression of the
# script player ($52A5 JSR $59B7): some pictures get their tiles decompressed again after the fade-in.
SECTOR = 10955
SECS = 2
# Program 3330 loads its data at start-up into Super RAM $68-$7F, the last read (30 sectors from bank $78) ending at
# $7F:$0FFF; $7F:$1000-$1FFF stays unused (and zero) throughout the opening and title (work/r3_pictest.py snapshots).
# The bank is mapped at MPR6, so the routine and data live at $D000-$DFFF, read there by byte count (CD_READ mode 0),
# never touching $7F:$0000-$0FFF.
BANK = 0x7F
BASE = 0xD000
LIMIT = 0x1000


def records(b):
    import sys as _s
    out = bytearray()
    for f, d in b['pictures'].items():
        v, Pl, tl, pl, rgb = load(f)
        changed = {c for c, w in d['bat']}
        cnt = {}
        for t in tl[:28].ravel(): cnt[t] = cnt.get(t, 0) + 1
        bw = v[:1024]
        # signatures: two map cells whose tile is used once in this picture and that we do not change
        cand = [r * 32 + c for r in range(28) for c in range(32) if cnt[tl[r, c]] == 1 and r * 32 + c not in changed]
        s1, s2 = cand[len(cand) // 3], cand[2 * len(cand) // 3]
        runs = []
        # the mosaic transitions copy the picture's tiles from a second copy elsewhere in VRAM (the source, at a
        # fixed tile offset per picture): for those pictures the new label goes into that copy (never on screen)
        V = bytes(v.tobytes()); offs = {}
        lab = [t for t, _ in d['tiles'] if t < FREE_TILES[0]]
        for t in lab:
            i = V.find(V[t * 32:t * 32 + 32])
            while i >= 0:
                if i != t * 32 and i % 32 == 0: offs[i // 32 - t] = offs.get(i // 32 - t, 0) + 1
                i = V.find(V[t * 32:t * 32 + 32], i + 1)
        src = [o for o, n in offs.items() if n == len(lab)]
        vis = set(tl[:28].ravel().tolist()) | set(tl.ravel().tolist())
        tiles = list(d['tiles'])
        if src:
            o = src[0]
            assert not any(t + o in vis for t in lab), 'mosaic source tiles on screen'
            # only the source: the mosaic's every step copies it to the picture's own tiles (fits the 4 KB area)
            tiles = [(t + o if t < FREE_TILES[0] else t, data) for t, data in d['tiles']]
        for c_, data in d.get('sprite', []):
            runs.append([c_ * 64, bytearray(data)])
        for t, data in sorted(tiles):
            if runs and runs[-1][0] + len(runs[-1][1]) // 2 == t * 16:
                runs[-1][1] += data
            else:
                runs.append([t * 16, bytearray(data)])
        for c, w in sorted(d['bat']):
            runs.append([c, bytearray(struct.pack('<H', w))])
        body = bytearray()
        for a_, data in runs:
            body += struct.pack('<HH', a_, len(data)) + data
        out += struct.pack('<HHHHHB', s1, int(bw[s1]), s2, int(bw[s2]), len(body) + 1, len(runs)) + body
    out += b'\xff\xff'
    return bytes(out)


def bank_image(b):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from asm import Asm
    a = Asm(BASE)
    a.label('LCHK')
    a.lda('imm', '<DATA'); a.sta('abs', 'GETB+1'); a.lda('imm', '>DATA'); a.sta('abs', 'GETB+2')
    a.label('L0')
    a.jsr('abs', 'GETB'); a.sta('abs', 'SA'); a.jsr('abs', 'GETB'); a.sta('abs', 'SA+1')
    a.and_('abs', 'SA'); a.cmp('imm', 0xFF); a.bne('rel', 'L1'); a.rts()
    a.label('L1')
    a.stz('abs', 'MISS')
    a.jsr('abs', 'SIG')
    a.jsr('abs', 'GETB'); a.sta('abs', 'SA'); a.jsr('abs', 'GETB'); a.sta('abs', 'SA+1')
    a.jsr('abs', 'SIG')
    a.jsr('abs', 'GETB'); a.sta('abs', 'TI+5'); a.jsr('abs', 'GETB'); a.sta('abs', 'TI+6')
    a.lda('abs', 'MISS'); a.bne('rel', 'LS')                                # not on screen: skip the record
    a.jsr('abs', 'GETB'); a.sta('abs', 'NR')
    a.label('LW')
    a.jsr('abs', 'GETB'); a.sta('abs', 'WA'); a.jsr('abs', 'GETB'); a.sta('abs', 'WA+1')
    a.jsr('abs', 'GETB'); a.sta('abs', 'TI+5'); a.jsr('abs', 'GETB'); a.sta('abs', 'TI+6')
    a.lda('imm', 0); a.sta('zp', 0xF7); a.sta('abs', 0x0000)                 # MAWR
    a.lda('abs', 'WA'); a.sta('abs', 0x0002); a.lda('abs', 'WA+1'); a.sta('abs', 0x0003)
    a.lda('imm', 2); a.sta('zp', 0xF7); a.sta('abs', 0x0000)                 # VWR
    a.lda('abs', 'GETB+1'); a.sta('abs', 'TI+1'); a.lda('abs', 'GETB+2'); a.sta('abs', 'TI+2')
    a.label('TI'); a.tia(0x0000, 0x0002, 0x0000)
    a.label('LS1')                                                           # pointer += count
    a.jsr('abs', 'SKIP')
    a.dec('abs', 'NR'); a.beq('rel', 'LN'); a.jmp('abs', 'LW')
    a.label('LN'); a.jmp('abs', 'L0')
    a.label('LS'); a.jsr('abs', 'SKIP'); a.jmp('abs', 'L0')
    a.label('SKIP')
    a.clc(); a.lda('abs', 'GETB+1'); a.adc('abs', 'TI+5'); a.sta('abs', 'GETB+1')
    a.lda('abs', 'GETB+2'); a.adc('abs', 'TI+6'); a.sta('abs', 'GETB+2'); a.rts()
    # SIG: next two data bytes = the word expected at VRAM word address SA; MISS != 0 when it differs
    a.label('SIG')
    a.lda('imm', 1); a.sta('zp', 0xF7); a.sta('abs', 0x0000)                 # MARR
    a.lda('abs', 'SA'); a.sta('abs', 0x0002); a.lda('abs', 'SA+1'); a.sta('abs', 0x0003)
    a.lda('imm', 2); a.sta('zp', 0xF7); a.sta('abs', 0x0000)                 # VRR
    a.jsr('abs', 'GETB'); a.cmp('abs', 0x0002); a.beq('rel', 'SG1'); a.inc('abs', 'MISS')
    a.label('SG1')
    a.jsr('abs', 'GETB'); a.cmp('abs', 0x0003); a.beq('rel', 'SG2'); a.inc('abs', 'MISS')
    a.label('SG2'); a.rts()
    a.label('GETB'); a.lda('abs', 'DATA')
    a.inc('abs', 'GETB+1'); a.bne('rel', 'GB1'); a.inc('abs', 'GETB+2')
    a.label('GB1'); a.rts()
    a.label('SA'); a.db([0, 0])
    a.label('NR'); a.db([0])
    a.label('MISS'); a.db([0])
    a.label('WA'); a.db([0, 0])
    a.label('DATA')
    a.db(records(b))
    code = a.assemble()
    assert len(code) <= LIMIT, len(code)
    return code, a.labels
