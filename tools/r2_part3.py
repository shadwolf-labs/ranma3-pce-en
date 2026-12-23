"""PART 3 card of game 2 (chapter 3 program, card routine $93D0; track 18). Everything Japanese is in the BG:
  * game title "とらわれの花嫁" (rows 4-9) -> "The Captive Bride"
  * chapter title "愛氷花を / あなたに" (rows 16-24, left half: Ranma's picture slides in over the right
    half as sprites) -> "An Ice Blossom / of Love for You"
The "PART 3" band is already English. Lettering = colours 1 (red mark) and 8-12 (white + shading) in large
connected shapes; the sparkles (colours 3-8, small) stay. The card's VRAM does not change from the fade-in
($940D, JSR $4C31: the map and tiles are final there, the palette still black) to the fade-out, so the patch is
written by a hook at $9408 (before the fade's A/X/Y set-up). No spare VRAM is used (what looks unused holds data of other scenes): a cell whose
new pixels equal a tile shown elsewhere (the plain background) points at it, which frees lettering tiles; the
English pieces go into lettering tiles used nowhere else.
build() -> dict(blocks, cells, preview, report)"""
import os
import numpy as np
from PIL import Image
from r2_part import tile_px, tile_bytes, glyphs, shade

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VRAM = os.path.join(P, 'work', 'r2_part3h_9465.bin')       # card fully shown (work/r2_p3probe.py)
VRAM_HOOK = os.path.join(P, 'work', 'r2_part3h_940D.bin')  # at the hook
PALF = os.path.join(P, 'work', 'r2_part3h_9465_pal.bin')
BATW = 64
BG = 2
LET = [1, 8, 9, 10, 11, 12]
MINPIX = 20                                                # smaller shapes are sparkles
TITLE = 'The Captive Bride'
CHAP = ['An Ice Blossom', 'of Love for You']
CH_FONT, CH_H, CH_TRACK = 'impact', 14, 0
CH_Y = (134, 160)                                          # top of each chapter line
REG_T = (24, 82, 16, 244)                                  # y0, y1, x0, x1 (BAT pixels)
REG_C = (120, 200, 4, 140)
CH_X1 = 126                                                # chapter text must end left of Ranma's picture (x 128)


def components(mask):
    H, W = mask.shape; lab = np.zeros((H, W), int); n = 0; sizes = {}
    for y0 in range(H):
        for x0 in range(W):
            if not mask[y0, x0] or lab[y0, x0]: continue
            n += 1; st = [(y0, x0)]; lab[y0, x0] = n; k = 0
            while st:
                y, x = st.pop(); k += 1
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < H and 0 <= xx < W and mask[yy, xx] and not lab[yy, xx]:
                            lab[yy, xx] = n; st.append((yy, xx))
            sizes[n] = k
    return lab, sizes


def build():
    V = np.frombuffer(open(VRAM, 'rb').read(), '<u2').copy()
    Vh = np.frombuffer(open(VRAM_HOOK, 'rb').read(), '<u2')
    PAL = np.frombuffer(open(PALF, 'rb').read(), '<u2')
    assert (V[:0x7F00] == Vh[:0x7F00]).all(), 'card VRAM differs between the hook and the shown card'
    F = V[:BATW * 64].reshape(64, BATW)
    rep = []
    idx0 = np.zeros((256, 256), int)
    for r in range(32):
        for c in range(32): idx0[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = tile_px(V, int(F[r, c]) & 0x7FF)
    idx = idx0.copy()
    # remove the lettering
    for y0, y1, x0, x1 in (REG_T, REG_C):
        sub = idx[y0:y1, x0:x1]
        lab, sizes = components(np.isin(sub, LET))
        big = np.isin(lab, [k for k, s in sizes.items() if s >= MINPIX])
        sub[big] = BG
    # English
    m = glyphs(TITLE, 'georgiab', 15)
    art = shade(m, 8, 10, 12)
    cy = (REG_T[0] + REG_T[1]) // 2 + 2; cx = 131
    Y = cy - art.shape[0] // 2; X = cx - art.shape[1] // 2
    assert REG_T[2] <= X and X + art.shape[1] <= REG_T[3] and REG_T[0] <= Y and Y + art.shape[0] <= REG_T[1], art.shape
    sub = idx[Y:Y + art.shape[0], X:X + art.shape[1]]; sub[art >= 0] = art[art >= 0]
    rep.append('PART 3 title "%s": %dx%d px at (%d, %d)' % (TITLE, art.shape[1], art.shape[0], X, Y))
    ys = CH_Y
    for line, y in zip(CHAP, ys):
        mm = glyphs(line, CH_FONT, CH_H, track=CH_TRACK)
        a2 = shade(mm, 8, 10, 12)
        x = 12
        assert x + a2.shape[1] <= CH_X1, ('chapter line too wide', line, a2.shape)
        sub = idx[y:y + a2.shape[0], x:x + a2.shape[1]]; sub[a2 >= 0] = a2[a2 >= 0]
        rep.append('PART 3 chapter "%s": %dx%d px at (%d, %d)' % (line, a2.shape[1], a2.shape[0], x, y))
    # tiles
    uses = {}
    for r in range(64):
        for c in range(BATW): uses.setdefault(int(F[r, c]) & 0x7FF, []).append((r, c))
    changed = {}
    for r in range(30):
        for c in range(32):
            tb = tile_bytes(idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8])
            if tb != tile_bytes(idx0[r * 8:r * 8 + 8, c * 8:c * 8 + 8]): changed[(r, c)] = tb
    # tiles whose every use is a changed cell can be rewritten; tiles used elsewhere keep their pixels
    free = sorted(t for t, us in uses.items() if all(u in changed for u in us))
    keep = {}                                                # pixels of tiles that stay -> tile
    for t, us in uses.items():
        if t not in free: keep.setdefault(tile_bytes(tile_px(V, t)), t)
    need = {}                                                # new pixels -> cells
    for rc, tb in changed.items(): need.setdefault(tb, []).append(rc)
    assignment = {}; cells = []; inplace = {}
    pool = list(free)
    # in place first: a free tile keeps serving its own cells when all of them want the same new pixels
    for t in free:
        wants = {changed[u] for u in uses[t]}
        if len(wants) == 1:
            tb = wants.pop()
            if tb not in keep and tb not in assignment: assignment[tb] = t; inplace[t] = tb; pool.remove(t)
    for tb, rcs in need.items():
        if tb in keep: tgt = keep[tb]
        elif tb in assignment: tgt = assignment[tb]
        else:
            assert pool, 'not enough lettering tiles to reuse'
            tgt = pool.pop(0); assignment[tb] = tgt; inplace[tgt] = tb
        for r, c in rcs:
            if (int(F[r, c]) & 0x7FF) != tgt: cells.append((r * BATW + c, (int(F[r, c]) & 0xF000) | tgt))
    blocks = []; run = []
    for tl in sorted(inplace):
        if run and tl == run[-1] + 1: run.append(tl)
        else:
            if run: blocks.append((run[0] * 16, b''.join(inplace[x] for x in run)))
            run = [tl]
    if run: blocks.append((run[0] * 16, b''.join(inplace[x] for x in run)))
    rep.append('PART 3 BG: %d cells changed, %d tiles rewritten, %d map cells repointed, %d reusable tiles left'
               % (len(changed), len(inplace), len(cells), len(pool)))
    # check: the patched VRAM shows exactly idx
    W = V.copy()
    for ad, b in blocks: W[ad:ad + len(b) // 2] = np.frombuffer(b, '<u2')
    for ad, w in cells: W[ad] = w
    G = W[:BATW * 64].reshape(64, BATW)
    for r in range(30):
        for c in range(32):
            assert (tile_px(W, int(G[r, c]) & 0x7FF) == idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8]).all(), (r, c)
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    lut = np.array([rgb(int(PAL[i])) for i in range(16)], np.uint8)
    img = lut[idx[:240]]
    return dict(blocks=blocks, cells=cells, preview=Image.fromarray(img), report=rep)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((768, 720), Image.NEAREST).save(os.path.join(P, 'work', 'r2_part3_preview.png'))
