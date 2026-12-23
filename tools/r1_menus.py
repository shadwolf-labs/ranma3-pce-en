"""Ranma 1/2 (game 1): English for the battle-mode and password ("KAO PASS") screens' Japanese art.

Fighter name plates: each name is 2 sprite cells (16x16, 4bpp planar) in the battle-mode sprite sheet, which is on
the disc twice (sectors 4738- and 6210-, 16 cells per sector from cell $40). Ink colour 0 (or 1) on colour 15.
English names are drawn with a small hand-made pixel font (the plate is only 32 x 16 pixels)."""
import os
import numpy as np

P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

F = {  # 3-5 wide x 7 tall caps
 'R': ['110', '101', '101', '110', '101', '101', '101'], 'A': ['010', '101', '101', '111', '101', '101', '101'],
 'N': ['1001', '1101', '1101', '1011', '1011', '1001', '1001'], 'M': ['10001', '11011', '10101', '10101', '10001', '10001', '10001'],
 'G': ['011', '100', '100', '101', '101', '101', '011'], 'E': ['111', '100', '100', '110', '100', '100', '111'],
 'K': ['101', '101', '110', '110', '101', '101', '101'], 'U': ['101', '101', '101', '101', '101', '101', '111'],
 'O': ['010', '101', '101', '101', '101', '101', '010'], 'Y': ['101', '101', '101', '010', '010', '010', '010'],
 'S': ['011', '100', '100', '010', '001', '001', '110'], 'H': ['101', '101', '101', '111', '101', '101', '101'],
 'P': ['110', '101', '101', '110', '100', '100', '100'],
}
STRETCH = [0, 1, 1, 2, 3, 3, 4, 5, 5, 6]          # 7 rows drawn 10 tall (rows 1, 3, 5 doubled)

# (first cell, second cell, English) per name plate; sheet copies at sector bases (cell $40 = byte 0)
NAMES = [(0x44, 0x45, 'RANMA'), (0x4C, 0x4D, 'RANMA'), (0x54, 0x55, 'GENMA'), (0x5C, 0x5D, 'KUNO'),
         (0x64, 0x65, 'RYOGA'), (0x6C, 0x6D, 'SHAMPOO'), (0x85, 0x8C, 'RYOGA')]
SHEETS = [4738, 6210]


def spr_px(b):
    w = np.frombuffer(bytes(b), dtype='<u2').reshape(4, 16)
    a = np.zeros((16, 16), int)
    for p in range(4):
        a |= (((w[p][:, None].astype(int) >> (15 - np.arange(16))[None, :]) & 1) << p)
    return a


def px_spr(a):
    out = np.zeros((4, 16), '<u2')
    for p in range(4):
        out[p] = (((a >> p) & 1) << (15 - np.arange(16))[None, :]).sum(axis=1)
    return out.tobytes()


def name_img(txt):
    cols = []
    for i, ch in enumerate(txt):
        g = np.array([[c == '1' for c in row] for row in F[ch]])
        if i: cols.append(np.zeros((7, 1), bool))
        cols.append(g)
    g = np.concatenate(cols, axis=1)[STRETCH]
    assert g.shape[1] <= 30, txt
    m = np.zeros((16, 32), bool)
    x = (32 - g.shape[1]) // 2; y = (16 - g.shape[0]) // 2
    m[y:y + g.shape[0], x:x + g.shape[1]] = g
    return m


def cell_off(base, c): return base * 2048 + (c - 0x40) * 128


def build_names(D):
    patches, rep = [], []
    for c1, c2, txt in NAMES:
        m = name_img(txt)
        for base in SHEETS:
            for c, half in ((c1, m[:, :16]), (c2, m[:, 16:])):
                o = cell_off(base, c); a = spr_px(D[o:o + 128])
                u = set(np.unique(a).tolist())
                if not (u <= {0, 1, 15} and 15 in u): continue        # (copy A has other art in cells $40-$4F)
                ink = min(u - {15}) if u - {15} else 0
                if c == 0x85 or c == 0x8C: ink = 1
                b = np.where(half, ink, 15)
                patches.append((o, px_spr(b)))
        rep.append('name plate %02X/%02X -> %s' % (c1, c2, txt))
    return patches, rep


if __name__ == '__main__' and False:
    D = bytearray(open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read())
    p, r = build_names(D)
    print('\n'.join(r), len(p), 'patches')
    ims = [np.concatenate([np.ones((16, 2), bool)] + [~name_img(t), np.ones((16, 2), bool)], axis=1) for _, _, t in NAMES]
    im = Image.fromarray((np.concatenate(ims, axis=1) * 255).astype(np.uint8))
    im.resize((im.width * 4, im.height * 4), Image.NEAREST).save(os.path.join(P, 'work', 'part', 'names_preview.png'))


# ---- text inside background art (battle-mode banner, password banner) ----
from PIL import Image, ImageDraw, ImageFont


def tile_px(b):
    a = np.zeros((8, 8), int)
    for y in range(8):
        for p in range(4):
            byte = b[y * 2 + (p & 1) + (p >> 1) * 16]
            a[y] |= ((byte >> (7 - np.arange(8))) & 1) << p
    return a


def px_tile(a):
    out = bytearray(32)
    for y in range(8):
        for p in range(4):
            out[y * 2 + (p & 1) + (p >> 1) * 16] = int((((a[y] >> p) & 1) << (7 - np.arange(8))).sum())
    return bytes(out)


def art_text(D, vram, area, text_cols, lines, ink, edge=None, font='ariblk', sizes=range(16, 8, -1), shade_near=0, box=None, gap=2, move=12):
    """Replace the text in a BG art area. vram: VRAM dump at the screen; area: (r0, r1, c0, c1) cells; text_cols:
    colour indices of the old text (its pixels are filled from the nearest art pixel in the row); lines: English;
    ink: colour for the new text (edge: optional 1-px outline colour). Only tiles used once on screen are changed.
    -> (patches, report, preview index image, tiles-used-by-text mask)"""
    v = np.frombuffer(vram, dtype='<u2'); bat = v[:64 * 32].reshape(32, 64)
    r0, r1, c0, c1 = area
    cnt = {}
    for t in (bat[:32, :32] & 0x7FF).flatten().tolist(): cnt[t] = cnt.get(t, 0) + 1
    H, W = (r1 - r0) * 8, (c1 - c0) * 8
    img = np.zeros((H, W), int); own = np.zeros((H, W), bool)
    for r in range(r0, r1):
        for c in range(c0, c1):
            t = int(bat[r, c] & 0x7FF)
            img[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8] = tile_px(vram[t * 32:t * 32 + 32])
            own[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8] = cnt[t] == 1
    core = np.isin(img, text_cols[:shade_near and 2]) if shade_near else np.isin(img, text_cols)
    if box is not None:
        bm = np.zeros((H, W), bool); bm[box[0]:box[1], box[2]:box[3]] = True; core = core & bm
    else: bm = np.ones((H, W), bool)
    old = core
    if shade_near:              # edge shades count as text only next to the text's main colour
        near = core.copy()
        for _ in range(shade_near):
            near = near | np.pad(near, 1)[2:, 1:-1] | np.pad(near, 1)[:-2, 1:-1] | np.pad(near, 1)[1:-1, 2:] | np.pad(near, 1)[1:-1, :-2]
        old = core | (near & np.isin(img, text_cols[1:]))
    old = old & bm
    # tiles used more than once, but only inside the area: they may hold old text (repeated strokes); they get
    # cleared (plain fill), never new ink
    where = {}
    for r in range(32):
        for c in range(32): where.setdefault(int(bat[r, c] & 0x7FF), []).append((r, c))
    clr = np.zeros((H, W), bool)
    for r in range(r0, r1):
        for c in range(c0, c1):
            ps = where[int(bat[r, c] & 0x7FF)]
            if len(ps) > 1 and all(r0 <= rr < r1 and c0 <= cc < c1 for rr, cc in ps):
                clr[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8] = True
    assert not (old & ~own & ~clr).any(), 'old text in a shared tile'
    ys, xs = np.nonzero(old); cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
    new = img.copy()
    todo = old.copy()                                    # fill from the outside in: most common art neighbour
    while todo.any():
        nxt = todo.copy()
        for y, x in zip(*np.nonzero(todo)):
            nb = [new[yy, xx] for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1), (y - 1, x - 1), (y - 1, x + 1),
                  (y + 1, x - 1), (y + 1, x + 1)) if 0 <= yy < H and 0 <= xx < W and not todo[yy, xx]]
            if len(nb) >= 2 or (nb and not nxt.sum() < todo.sum()):
                vals, ns = np.unique(nb, return_counts=True); new[y, x] = vals[ns.argmax()]; nxt[y, x] = False
        if nxt.sum() == todo.sum():                      # stuck: take any single neighbour
            for y, x in zip(*np.nonzero(todo)):
                nb = [new[yy, xx] for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)) if 0 <= yy < H and 0 <= xx < W and not todo[yy, xx]]
                if nb: new[y, x] = nb[0]; nxt[y, x] = False
        todo = nxt
    best = None
    for size in sizes:
        f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
        gl = []
        for ln in lines:
            im = Image.new('L', (W + 60, 60), 0); ImageDraw.Draw(im).text((4, 4), ln, font=f, fill=255)
            g = np.array(im) >= 128; yy, xx = np.nonzero(g); gl.append(g[yy.min():yy.max() + 1, xx.min():xx.max() + 1])
        th = sum(g.shape[0] for g in gl) + gap * (len(gl) - 1)
        for dy, dx in sorted(((a, b) for a in range(-move, move + 1) for b in range(-6, 7)), key=lambda t: abs(t[0]) + abs(t[1])):
            m = np.zeros((H, W), bool); y = int(round(cy - th / 2)) + dy
            if y < 1 or y + th > H - 1: continue
            fits = True
            for g in gl:
                x = int(round(cx - g.shape[1] / 2)) + dx
                if x < 1 or x + g.shape[1] > W - 1: fits = False; break
                m[y:y + g.shape[0], x:x + g.shape[1]] |= g; y += g.shape[0] + gap
            if not fits: continue
            o = m.copy()
            if edge is not None:
                o = m | np.pad(m, 1)[2:, 1:-1] | np.pad(m, 1)[:-2, 1:-1] | np.pad(m, 1)[1:-1, 2:] | np.pad(m, 1)[1:-1, :-2]
            if (o & ~(own & bm)).any(): continue
            best = (size, m, o); break
        if best: break
    if best is None: raise SystemExit('art text %r does not fit' % (lines,))
    size, m, o = best
    if edge is not None: new[o & ~m] = edge
    new[m] = ink
    # cleared shared tiles: every use must end up the same (first use wins; checked)
    for r in range(r0, r1):
        for c in range(c0, c1):
            t = int(bat[r, c] & 0x7FF); ps = [(rr, cc) for rr, cc in where[t] if r0 <= rr < r1 and c0 <= cc < c1]
            if len(ps) > 1 and (r, c) == ps[0] and any(old[(rr - r0) * 8:(rr - r0) * 8 + 8, (cc - c0) * 8:(cc - c0) * 8 + 8].any() for rr, cc in ps):
                a = new[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8].copy()
                if not (a == a[0, 0]).all():                       # not plain: use the area's main colour
                    vals, ns = np.unique(new[bm & ~old], return_counts=True); a[:] = vals[ns.argmax()]
                for rr, cc in ps: new[(rr - r0) * 8:(rr - r0) * 8 + 8, (cc - c0) * 8:(cc - c0) * 8 + 8] = a
    return new, img, own, size


def tile_writes(D, vram, area, new, base):
    """patches for the area's own (once-used) tiles whose pixels changed; base = disc byte offset of VRAM tile 0"""
    v = np.frombuffer(vram, dtype='<u2'); bat = v[:64 * 32].reshape(32, 64)
    r0, r1, c0, c1 = area; out = []
    for r in range(r0, r1):
        for c in range(c0, c1):
            t = int(bat[r, c] & 0x7FF); a = new[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8]
            old = vram[t * 32:t * 32 + 32]
            if (tile_px(old) == a).all(): continue
            o = base + t * 32
            assert bytes(D[o:o + 32]) == old, ('tile not at the expected disc place', t)
            out.append((o, px_tile(a)))
    return out


def find_base(D, vram, tiles):
    """disc offset of VRAM tile 0 for a raw-loaded tile block (most tiles agree)"""
    votes = {}
    Db = bytes(D)
    for t in tiles:
        b = vram[t * 32:t * 32 + 32]
        if b.count(b[0]) == 32: continue
        i = -1
        while True:
            i = Db.find(b, i + 1)
            if i < 0: break
            votes[i - t * 32] = votes.get(i - t * 32, 0) + 1
    return sorted(votes.items(), key=lambda kv: -kv[1])


def map_text(D, vram, area, map_off, map_base, lines, ink, bg, blank, font='ariblk', sizes=range(18, 8, -1), gap=3):
    """Re-lay a flat-background text area through the screen's word map (32 wide, tile = map_base + word): the
    English is centred in the area; ink cells take the area's own tiles (used nowhere else). -> (patches, size)"""
    v = np.frombuffer(vram, dtype='<u2'); bat = (v[:64 * 32].reshape(32, 64) & 0x7FF).astype(int)
    r0, r1, c0, c1 = area
    where = {}
    for r in range(28):
        for c in range(32): where.setdefault(int(bat[r, c]), []).append((r, c))
    pool = sorted({int(bat[r, c]) for r in range(r0, r1) for c in range(c0, c1)
                   if int(bat[r, c]) != blank and all(r0 <= rr < r1 and c0 <= cc < c1 for rr, cc in where[int(bat[r, c])])})
    for r in range(r0, r1):
        for c in range(c0, c1):
            o = map_off + (r * 32 + c) * 2
            assert map_base + (D[o] | D[o + 1] << 8) == bat[r, c], ('map does not match the screen', r, c)
    H, W = (r1 - r0) * 8, (c1 - c0) * 8
    for size in sizes:
        f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
        gl = []
        for ln in lines:
            im = Image.new('L', (W + 80, 60), 0); ImageDraw.Draw(im).text((4, 4), ln, font=f, fill=255)
            g = np.array(im) >= 128; yy, xx = np.nonzero(g); gl.append(g[yy.min():yy.max() + 1, xx.min():xx.max() + 1])
        th = sum(g.shape[0] for g in gl) + gap * (len(gl) - 1)
        if th > H - 2 or max(g.shape[1] for g in gl) > W - 4: continue
        m = np.zeros((H, W), bool); y = (H - th + 1) // 2
        for g in gl:
            x = (W - g.shape[1]) // 2; m[y:y + g.shape[0], x:x + g.shape[1]] = g; y += g.shape[0] + gap
        cells = [(r, c) for r in range(r0, r1) for c in range(c0, c1)
                 if m[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8].any()]
        if len(cells) <= len(pool): break
    else: raise SystemExit('map text %r does not fit' % (lines,))
    patches = []; avail = list(pool); newt = {}
    for r in range(r0, r1):
        for c in range(c0, c1):
            if (r, c) in cells:
                t = avail.pop(0); a = np.where(m[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8], ink, bg)
                newt[t] = a
            else: t = blank
            o = map_off + (r * 32 + c) * 2; patches.append((o, bytes([(t - map_base) & 0xFF, (t - map_base) >> 8])))
    return patches, newt, size, (m, cells)


def copies(D, vram, tiles, base, min_votes=8):
    """other disc places holding the same tile block (same layout): [base, ...]"""
    return [b for b, n in find_base(D, vram, tiles) if n >= min_votes]


def build(D):
    """all menu art -> (patches, report)"""
    patches, rep = build_names(D)
    # battle mode banner: tile-only (BG block read raw to VRAM; sector 6206 = VRAM tile 0)
    vb = open(os.path.join(P, 'work', 'part', 'menu_battle_vram.bin'), 'rb').read()
    area = (17, 24, 5, 28)
    new, img, own, size = art_text(D, vb, area, [5, 15, 6, 7, 8, 14], ['BATTLE MODE'], ink=5, shade_near=2, sizes=range(20, 8, -1))
    v = np.frombuffer(vb, dtype='<u2'); bat = v[:64 * 32].reshape(32, 64)
    ts = sorted({int(bat[r, c] & 0x7FF) for r in range(area[0], area[1]) for c in range(area[2], area[3])})
    bases = copies(D, vb, ts, None)
    assert bases[0] == 6206 * 2048, bases
    for b in bases: patches += tile_writes(D, vb, area, new, b)
    rep.append('battle mode banner -> BATTLE MODE (Arial Black %d; tiles at %s)' % (size, ', '.join('%d+%d' % (b // 2048, b % 2048) for b in bases)))
    # password ("KAO PASS") screen: banner through the screen's word map; panda sign tile-only
    vb = open(os.path.join(P, 'work', 'part', 'menu_pass_vram.bin'), 'rb').read()
    v = np.frombuffer(vb, dtype='<u2'); bat = v[:64 * 32].reshape(32, 64)
    maps = [9958 * 2048 + 259, 10018 * 2048 + 3]
    assert D[maps[0]:maps[0] + 28 * 64] == D[maps[1]:maps[1] + 28 * 64]
    area = (21, 24, 5, 27)
    mp, newt, size, _ = map_text(D, vb, area, maps[0], 0x690, ["Ranma's Picture"], ink=1, bg=7, blank=0x690)
    for o, data in mp:
        for mo in maps: patches.append((o - maps[0] + mo, data))
    # (the same tiles also sit in the Game Over screen's blocks, 9365/9425, but numbered differently there: that
    # screen is done on its own below, so only the password screen's own block is written here)
    bases = [9983 * 2048 + 1536]
    for b in bases:
        for t, a in newt.items():
            o = b + t * 32
            if bytes(D[o:o + 32]) == vb[t * 32:t * 32 + 32]: patches.append((o, px_tile(a)))
    rep.append("password screen banner -> Ranma's Picture (Arial Black %d, map at 9958+259 and 10018+3; tiles at %s)" % (
        size, ', '.join('%d+%d' % (b // 2048, b % 2048) for b in bases)))
    area = (5, 10, 20, 28)
    new, img, own, size = art_text(D, vb, area, [1, 3, 4, 5], ['NOPE!'], ink=1, sizes=range(16, 7, -1), box=(7, 39, 7, 54), move=5)
    ts = sorted({int(bat[r, c] & 0x7FF) for r in range(area[0], area[1]) for c in range(area[2], area[3])})
    n = 0
    for o, data in tile_writes(D, vb, area, new, 9983 * 2048 + 1536): patches.append((o, data)); n += 1
    rep.append('panda sign (ちがうョーン) -> NOPE! (Arial Black %d, %d tile writes)' % (size, n))
    # Game Over screen (cutscene program 9378): the password screen again, with the password shown; its own map
    # (words, base $6A0) at 9382+1400 (copy 9442+1400) and its own tile block 9425+801 (copy 9365+801)
    vb = open(os.path.join(P, 'work', 'part', 'menu_gameover_vram.bin'), 'rb').read()
    maps = [9382 * 2048 + 1400, 9442 * 2048 + 1400]
    blocks = [9425 * 2048 + 801, 9365 * 2048 + 801]
    assert D[maps[0]:maps[0] + 28 * 64] == D[maps[1]:maps[1] + 28 * 64]
    area = (21, 24, 5, 27)
    mp, newt, size, _ = map_text(D, vb, area, maps[0], 0x6A0, ["Ranma's Picture"], ink=1, bg=7, blank=0x6A0)
    for o, data in mp:
        for mo in maps: patches.append((o - maps[0] + mo, data))
    for b in blocks:
        for t, a in newt.items():
            o = b + t * 32
            assert bytes(D[o:o + 32]) == vb[t * 32:t * 32 + 32], ('game over tile not in block', b, t)
            patches.append((o, px_tile(a)))
    rep.append("game over screen banner -> Ranma's Picture (Arial Black %d, maps 9382+1400, 9442+1400; tiles 9425+801, 9365+801)" % size)
    area = (5, 10, 20, 28)
    new, img, own, size = art_text(D, vb, area, [1, 3, 4, 5], ['PASS', 'WORD!'], ink=1, sizes=range(16, 6, -1), box=(7, 39, 7, 54), move=5)
    for b in blocks: patches += tile_writes(D, vb, area, new, b)
    rep.append('game over panda sign (パスワードだョーン) -> PASS / WORD! (Arial Black %d)' % size)
    return patches, rep


def tile_writes_lenient(D, vram, area, new, base):
    """like tile_writes, but tiles whose original is not at this base are skipped (copies hold part of the block)"""
    v = np.frombuffer(vram, dtype='<u2'); bat = v[:64 * 32].reshape(32, 64)
    r0, r1, c0, c1 = area; out = []
    for r in range(r0, r1):
        for c in range(c0, c1):
            t = int(bat[r, c] & 0x7FF); a = new[(r - r0) * 8:(r - r0) * 8 + 8, (c - c0) * 8:(c - c0) * 8 + 8]
            old = vram[t * 32:t * 32 + 32]
            if (tile_px(old) == a).all(): continue
            o = base + t * 32
            if bytes(D[o:o + 32]) == old: out.append((o, px_tile(a)))
            else: assert base != 9983 * 2048 + 1536, ('tile not at the main place', t)
    return out


if __name__ == '__main__':
    D = bytearray(open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read())
    p, r = build(D)
    print('\n'.join(r)); print(len(p), 'patches')
