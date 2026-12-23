"""PART 2 card of game 2 (chapter 2 program, card routine $906D; shown while track 13 plays).
The card's map lies in BG columns 0-31, shown scrolled 64 px right (BXR $1C0): screen x = map x + 64, so only
map x 0-191 is visible (the original's title is cut at the right edge too).
  * game title "とらわれの花嫁" in BG rows 4-9 (white, colours 8-12, red flower 1-2, on black 14)
    -> "The Captive Bride" in rows 4-7, centred on the visible part. The card's band animation later copies
    rows 8-15 from hidden rows 32-43; every lettering tile of rows 8-9 is used only there and in those copies,
    so they are cleaned in place. Rows 3-7 are final at the hook.
  * chapter title "死闘！花嫁修行!!" = 7 sprites (patterns $170-$1A3, one 216x32 row) -> "Deadly Bride Training!!"
Written by a hook at $90F1 (JSR $4E5E just before track 13; tiles, title rows and sprites are final there and
nothing is shown yet: work/r2_hookprobe.py with real breakpoints, tools/ggbreak.py).
build() -> dict(blocks, cells, preview, report)"""
import os
import numpy as np
from PIL import Image
import r2_part
from r2_part import tile_px, tile_bytes, cell_bytes, glyphs, shade

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VRAM = os.path.join(P, 'work', 'r2_part2_vram.bin')        # original card fully shown
VRAM_HOOK = os.path.join(P, 'work', 'r2_part2h_90F1.bin')  # original card at the hook (real breakpoint)
PALF = os.path.join(P, 'work', 'r2_part2_pal.bin')
BATW = 64
BLANK = 0x100                                              # the card's plain black tile
BG = 14
TEXT_BG = [1, 2, 8, 9, 10, 11, 12]
ROWS = (3, 10)                                             # title rows (final screen)
COPIES = range(30, 44)                                     # hidden rows the band animation copies from
VIS_W = 180                                                # visible map width (sprites cover the right edge)
TITLE = 'The Captive Bride'
CHAP = 'Deadly Bride Training!!'
SPR = [(24, 107, 32, 32, 0x170), (56, 107, 32, 32, 0x180), (88, 107, 32, 32, 0x190), (120, 107, 32, 32, 0x1A0),
       (152, 107, 32, 32, 0x174), (184, 107, 32, 32, 0x184), (216, 107, 16, 32, 0x194)]
SPR_FILL, SPR_E1, SPR_E2 = 9, 11, 8


def bat_image(V):
    F = V[:BATW * 64].reshape(64, BATW)
    idx = np.zeros((512, 512), int)
    cache = {}
    for r in range(64):
        for c in range(64):
            t = int(F[r, c]) & 0x7FF
            if t not in cache: cache[t] = tile_px(V, t)
            idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = cache[t]
    return F, idx


def build():
    V = np.frombuffer(open(VRAM, 'rb').read(), '<u2').copy()
    Vh = np.frombuffer(open(VRAM_HOOK, 'rb').read(), '<u2').copy()
    PAL = np.frombuffer(open(PALF, 'rb').read(), '<u2')
    F, idx0 = bat_image(V)
    rep = []
    r0, r1 = ROWS
    assert (F[r0:8, :32] == Vh[:BATW * 64].reshape(64, BATW)[r0:8, :32]).all(), 'title rows not final at the hook'
    idx = idx0.copy()
    reg = np.zeros_like(idx, bool); reg[r0 * 8:r1 * 8, :256] = True
    idx[reg & np.isin(idx0, TEXT_BG)] = BG
    m = glyphs(TITLE, 'georgiab', 12)
    art = shade(m, 8, 10, 12)
    X = VIS_W // 2 - art.shape[1] // 2; Y = 4 * 8 + (32 - art.shape[0]) // 2
    assert X >= 2 and X + art.shape[1] <= VIS_W - 2 and Y + art.shape[0] <= 64, ('title does not fit', art.shape)
    sub = idx[Y:Y + art.shape[0], X:X + art.shape[1]]; sub[art >= 0] = art[art >= 0]
    rep.append('PART 2 title "%s": %dx%d px at map x %d (screen x %d)' % (TITLE, art.shape[1], art.shape[0], X, X + 64))
    # tiles: in place if every use is in the title rows or their hidden copies with the same new pixels
    uses = {}
    for r in range(64):
        for c in range(BATW): uses.setdefault(int(F[r, c]) & 0x7FF, []).append((r, c))
    newpx = {}
    for r in range(r0, r1):
        for c in range(32):
            newpx.setdefault(int(F[r, c]) & 0x7FF, set()).add(tile_bytes(idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8]))
    # no VRAM stays free while the card shows (the game loads the next scene's graphics meanwhile), so English
    # pieces that land on the shared blank tile reuse title tiles that end up blank, whose own map cells
    # (rows 3-7 only: final at the hook) are pointed at the blank tile instead
    blank = tile_bytes(np.full((8, 8), BG))
    assert tile_bytes(tile_px(V, BLANK)) == blank
    pool = [t for t, s in newpx.items() if s == {blank} and t != BLANK and all(r0 <= rr < 8 and cc < 32 for rr, cc in uses[t])]
    inplace, cells, index, used_pool, reused = {}, [], {}, 0, set()
    for r in range(r0, r1):
        for c in range(32):
            t = int(F[r, c]) & 0x7FF
            tb = tile_bytes(idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8])
            if tb == tile_bytes(idx0[r * 8:r * 8 + 8, c * 8:c * 8 + 8]): continue
            ok = len(newpx[t]) == 1 and all((r0 <= rr < r1 and cc < 32) or (rr in COPIES and cc < 32) for rr, cc in uses[t])
            if ok:
                if t not in reused: inplace[t] = tb
                continue
            assert r < 8, ('row %d cell %d needs a new tile but rows 8-9 are rewritten by the animation' % (r, c))
            if tb not in index:
                assert used_pool < len(pool), 'not enough reusable title tiles'
                pt = pool[used_pool]; used_pool += 1; index[tb] = pt; inplace[pt] = tb; reused.add(pt)
                for rr, cc in uses[pt]: cells.append((rr * BATW + cc, (int(F[rr, cc]) & 0xF000) | BLANK))
            cells.append((r * BATW + c, (int(F[r, c]) & 0xF000) | index[tb]))
    # rows 8-9 at the hook hold other tiles (the band animation replaces them later): Japanese letter bottoms
    # there are pointed at the blank tile (temporary map edits; the animation rewrites these rows anyway)
    Fh, ih0 = bat_image(Vh)
    nh = 0
    for r in (8, 9):
        for c in range(32):
            px = ih0[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
            if not np.isin(px, TEXT_BG).any(): continue
            clean = np.where(np.isin(px, TEXT_BG), BG, px)
            assert (clean == BG).all(), ('hook-time row %d col %d is not plain lettering' % (r, c))
            cells.append((r * BATW + c, (int(Fh[r, c]) & 0xF000) | BLANK)); nh += 1
    rep.append('PART 2 hook-time rows 8-9: %d cells blanked' % nh)
    blocks = []
    run = []
    for tl in sorted(inplace):
        if run and tl == run[-1] + 1: run.append(tl)
        else:
            if run: blocks.append((run[0] * 16, b''.join(inplace[x] for x in run)))
            run = [tl]
    if run: blocks.append((run[0] * 16, b''.join(inplace[x] for x in run)))
    rep.append('PART 2 BG: %d tiles rewritten in place (%d reused of %d blank-to-be), %d map cells changed' % (len(inplace), used_pool, len(pool), len(cells)))
    # chapter sprites: one row, 216x32 at screen (24, 107)
    canvas = np.zeros((32, 216), int)
    mm = glyphs(CHAP, 'ariblk', 17)
    if mm.shape[1] > 212:
        mm = np.array(Image.fromarray((mm * 255).astype(np.uint8)).resize((212, mm.shape[0]), Image.LANCZOS)) > 110
    art2 = shade(mm, SPR_FILL, SPR_E1, SPR_E2)
    y = (32 - art2.shape[0]) // 2
    sub = canvas[y:y + art2.shape[0], 1:1 + art2.shape[1]]; sub[art2 >= 0] = art2[art2 >= 0]
    rep.append('PART 2 chapter "%s": %dx%d px' % (CHAP, art2.shape[1], art2.shape[0]))
    for sx, sy, w, h, p in SPR:
        X0 = sx - 24
        for cy in range(h // 16):
            for cx in range(w // 16):
                px = canvas[cy * 16:cy * 16 + 16, X0 + cx * 16:X0 + cx * 16 + 16]
                blocks.append(((p + cy * 2 + cx) * 64, cell_bytes(px)))
    # preview of the visible screen part (map x 0-191 -> screen x 64-255) with the sprites
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    lut = np.array([rgb(int(PAL[i])) for i in range(16)], np.uint8)
    slut = np.array([rgb(int(PAL[256 + i])) for i in range(16)], np.uint8)
    img = np.zeros((240, 256, 3), np.uint8)
    img[:, 64:] = lut[idx[:240, :192]]
    cv = slut[canvas]; m2 = canvas > 0
    img[107:139, 24:240][m2] = cv[m2]
    return dict(blocks=blocks, cells=cells, preview=Image.fromarray(img), report=rep)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((768, 720), Image.NEAREST).save(os.path.join(P, 'work', 'r2_part2_preview.png'))
