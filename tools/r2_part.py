"""PART 1 card of game 2 (shown at the start of a new game; main program $913C, graphics = one CD read of
sectors 147-170 into VRAM $1000-$6FFF). Two pieces of Japanese:
  * the game title "とらわれの花嫁" drawn in the background (rows 3-7) over the blue swirl -> "The Captive Bride"
  * the chapter title "おれは、100点を取るぜっ！" = 12 sprites (patterns $5C00-$6BFF) -> "I'm gonna get / 100 points!"
Both are written into VRAM by a hook after the card's map is set up (r2_engine.apply_card): new BG tiles at
TILE0.. (VRAM $7500-$7EFF is unused on the card) with their BAT words, and the sprite cells rewritten in place.

Background: the old lettering (colours 1,2,8-12 in rows 3-7) is removed by copying the swirl from the same
place one pattern repeat away (the swirl repeats every 128 pixels across and down), else from the nearest
clean pixel in the row; the English is drawn in the same white with grey-blue shading.
build() -> dict(blocks=[(VRAM word addr, bytes)], cells=[(BAT word addr, word)], preview=PIL image, report)"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VRAM = os.path.join(P, 'work', 'r2_part1_vram.bin')      # original card, fully shown (work/r2_part1.state)
VRAM_HOOK = os.path.join(P, 'work', 'r2_part1h_vram.bin') # original card at the hook ($91CF), before the band
PALF = os.path.join(P, 'work', 'r2_part1_pal.bin')
BATW = 64
TILE0 = 0x750
TEXT_BG = [1, 2, 8, 9, 10, 11, 12]                        # colours of the BG lettering (and its red stamp)
TROWS = (3, 10)                                           # rows holding the BG lettering
TITLE = 'The Captive Bride'
CHAP = ["I'm gonna get", '100 points!']
# chapter sprites: (screen x, screen y, w, h, first cell)
SPR = [(32, 131, 32, 32, 0x170), (64, 131, 32, 32, 0x180), (96, 131, 32, 32, 0x190), (128, 131, 32, 32, 0x1A0),
       (160, 131, 32, 32, 0x174), (192, 131, 32, 32, 0x184), (224, 131, 16, 32, 0x194),
       (32, 171, 16, 32, 0x195), (48, 171, 32, 32, 0x1A4), (80, 171, 32, 32, 0x178), (112, 171, 32, 32, 0x188),
       (144, 171, 16, 32, 0x198)]


def load():
    V = np.frombuffer(open(VRAM, 'rb').read(), '<u2').copy()
    PAL = np.frombuffer(open(PALF, 'rb').read(), '<u2')
    return V, PAL


def tile_px(V, t):
    w = V[t * 16:t * 16 + 16]; out = np.zeros((8, 8), int)
    for y in range(8):
        p0 = w[y] & 255; p1 = w[y] >> 8; p2 = w[8 + y] & 255; p3 = w[8 + y] >> 8
        for x in range(8):
            b = 7 - x
            out[y, x] = ((p0 >> b) & 1) | ((p1 >> b) & 1) << 1 | ((p2 >> b) & 1) << 2 | ((p3 >> b) & 1) << 3
    return out


def tile_bytes(px):
    b = bytearray(32)
    for y in range(8):
        for x in range(8):
            v = int(px[y, x]); bit = 0x80 >> x
            if v & 1: b[2 * y] |= bit
            if v & 2: b[2 * y + 1] |= bit
            if v & 4: b[16 + 2 * y] |= bit
            if v & 8: b[16 + 2 * y + 1] |= bit
    return bytes(b)


def cell_bytes(px):
    """16x16 sprite cell -> 128 bytes (4 planes x 16 words, bit 15 = left)"""
    w = np.zeros(64, np.uint16)
    for y in range(16):
        for x in range(16):
            v = int(px[y, x]); bit = 1 << (15 - x)
            for p in range(4):
                if v >> p & 1: w[p * 16 + y] |= bit
    return w.astype('<u2').tobytes()


def screen(V):
    idx = np.zeros((240, 256), int); pal = np.zeros((30, 32), int)
    for r in range(30):
        for c in range(32):
            e = int(V[r * BATW + c]); pal[r, c] = e >> 12
            idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = tile_px(V, e & 0x7FF)
    return idx, pal


def glyphs(s, font, h, track=1):
    """text mask with cap+descender height about h"""
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, 100)
    im = Image.new('L', (100 * len(s) + 50, 160), 0); d = ImageDraw.Draw(im); x = 10
    for ch in s:
        d.text((x, 20), ch, font=f, fill=255); x += f.getlength(ch) + track * 4
    a = np.array(im) > 127
    top = np.nonzero(np.array(Image.new('L', (1, 1))))  # placeholder
    ref = Image.new('L', (200, 160), 0); ImageDraw.Draw(ref).text((10, 20), 'H', font=f, fill=255)
    rr = np.nonzero(np.array(ref).any(1))[0]
    ys, xs = np.nonzero(a)
    a = a[rr.min():ys.max() + 1, xs.min():xs.max() + 1]
    cap = rr.max() - rr.min() + 1
    k = h / cap
    sm = Image.fromarray((a * 255).astype(np.uint8)).resize((max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), Image.LANCZOS)
    return np.array(sm) > 110


def shade(mask, fill, edge1, edge2):
    """white letters with a 2-pixel shading below/right, as the original lettering"""
    H, W = mask.shape
    out = np.full((H + 2, W + 2), -1, int)
    s1 = np.zeros_like(out, bool); s1[1:H + 1, 1:W + 1] = mask
    s2 = np.zeros_like(out, bool); s2[2:H + 2, 2:W + 2] = mask
    m0 = np.zeros_like(out, bool); m0[:H, :W] = mask
    out[s2] = edge2; out[s1] = edge1; out[m0] = fill
    return out


def inpaint(idx, bad):
    out = idx.copy(); H, W = idx.shape
    todo = bad.copy()
    for dy, dx in ((0, 128), (0, -128), (128, 0), (-128, 0), (128, 128), (-128, 128), (128, -128), (-128, -128)):
        ys, xs = np.nonzero(todo)
        for y, x in zip(ys, xs):
            yy, xx = y + dy, x + dx
            if 0 <= yy < H and 0 <= xx < W and not bad[yy, xx]:
                out[y, x] = idx[yy, xx]; todo[y, x] = False
    while todo.any():                                       # rest: from the nearest done pixel left/right/up/down
        ys, xs = np.nonzero(todo)
        for y, x in zip(ys, xs):
            for yy, xx in ((y, x - 1), (y, x + 1), (y - 1, x), (y + 1, x)):
                if 0 <= yy < H and 0 <= xx < W and not todo[yy, xx]:
                    out[y, x] = out[yy, xx]; todo[y, x] = False; break
    return out


def assign(V, idx, idx0, pal, rows, tiles, index, cells, inplace):
    """changed cells of rows `rows`: a tile shown nowhere else on screen is rewritten in place (the card's
    animation rewrites some map rows later, e.g. row 8 from a hidden copy in row 32); others get a new tile"""
    bat = [int(V[i]) & 0x7FF for i in range(BATW * 64)]
    shown = {}
    for i, tl in enumerate(bat):
        if i // BATW < 30 and i % BATW < 32: shown.setdefault(tl, []).append(i)
    for r in rows:
        for c in range(32):
            px = idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
            if np.array_equal(px, idx0[r * 8:r * 8 + 8, c * 8:c * 8 + 8]): continue
            tb = tile_bytes(px); old = bat[r * BATW + c]
            if shown[old] == [r * BATW + c]:
                assert inplace.get(old, tb) == tb; inplace[old] = tb; continue
            if tb not in index: index[tb] = TILE0 + len(tiles); tiles.append(tb)
            cells.append((r * BATW + c, pal[r, c] << 12 | index[tb]))


def build():
    V, PAL = load()
    idx0, pal = screen(V)
    rep = []
    # ---- background title ----
    r0, r1 = TROWS
    reg = np.zeros_like(idx0, bool); reg[r0 * 8:r1 * 8, :] = True
    bad = reg & np.isin(idx0, TEXT_BG)
    near = np.zeros_like(bad)                                 # the lettering's dark edge pixels
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1): near |= np.roll(np.roll(bad, dy, 0), dx, 1)
    bad |= near & reg & np.isin(idx0, [0, 6, 14])
    # the lettering's colours elsewhere on screen (band, cat) are not lettering: only rows 3-7
    idx = inpaint(idx0, bad)
    m = glyphs(TITLE, 'georgiab', 15)
    art = shade(m, 8, 10, 12)
    X = 128 - art.shape[1] // 2; Y = 30
    assert X >= 8 and X + art.shape[1] <= 248, ('title too wide', art.shape)
    sub = idx[Y:Y + art.shape[0], X:X + art.shape[1]]; sub[art >= 0] = art[art >= 0]
    rep.append('card title "%s": %dx%d px at x %d' % (TITLE, art.shape[1], art.shape[0], X))
    tiles, index, cells, inplace = [], {}, [], {}
    assign(V, idx, idx0, pal, range(30), tiles, index, cells, inplace)
    # the same screen at the hook (before the band slides in): rows 8-9 show the plain swirl tiles $1BF..,
    # which are shared with the swirl lower down -> their own cleaned copies (the band later replaces them)
    Vh = np.frombuffer(open(VRAM_HOOK, 'rb').read(), '<u2').copy()
    ih0, ph = screen(Vh)
    regh = np.zeros_like(ih0, bool); regh[64:80, :] = True
    badh = regh & np.isin(ih0, TEXT_BG)
    nearh = np.zeros_like(badh)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1): nearh |= np.roll(np.roll(badh, dy, 0), dx, 1)
    badh |= nearh & regh & np.isin(ih0, [0, 6, 14])
    ih = inpaint(ih0, badh)
    assign(Vh, ih, ih0, ph, range(8, 10), tiles, index, cells, inplace)
    assert TILE0 + len(tiles) <= 0x7F0, ('too many new tiles', len(tiles))
    blocks = [(TILE0 * 16, b''.join(tiles))]
    run = []                                                   # in-place tiles, consecutive ones in one block
    for tl in sorted(inplace):
        if run and tl == run[-1] + 1: run.append(tl)
        else:
            if run: blocks.append((run[0] * 16, b''.join(inplace[x] for x in run)))
            run = [tl]
    if run: blocks.append((run[0] * 16, b''.join(inplace[x] for x in run)))
    rep.append('card BG: %d tiles rewritten in place, %d cells with new tiles' % (len(inplace), len(cells)))
    # ---- chapter sprites ----
    canvas = np.zeros((80, 224), int)                       # screen x 32..255, y 131..210
    for k, line in enumerate(CHAP):
        mm = glyphs(line, 'ariblk', [19, 17][k])
        art = shade(mm, 8, 10, 12)
        w = [208, 128][k]
        if art.shape[1] > w:                                 # squeeze to the sprite row width
            mm = np.array(Image.fromarray((mm * 255).astype(np.uint8)).resize((w - 2, mm.shape[0]), Image.LANCZOS)) > 110
            art = shade(mm, 8, 10, 12)
        y = 1 + 40 * k; x = 0
        sub = canvas[y:y + art.shape[0], x:x + art.shape[1]]; sub[art >= 0] = art[art >= 0]
        rep.append('chapter line "%s": %dx%d px' % (line, art.shape[1], art.shape[0]))
    used = np.zeros_like(canvas, bool)
    for sx, sy, w, h, p in SPR:
        X, Y = sx - 32, sy - 131
        used[Y:Y + h, X:X + w] = True
        for cy in range(h // 16):
            for cx in range(w // 16):
                n = p + cy * 2 + cx
                px = canvas[Y + cy * 16:Y + cy * 16 + 16, X + cx * 16:X + cx * 16 + 16]
                blocks.append((n * 64, cell_bytes(px)))
    lost = int(((canvas > 0) & ~used).sum())
    assert lost == 0, ('chapter text outside the sprites', lost)
    # preview: BG + sprites
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    lut = np.array([rgb(int(PAL[i])) for i in range(16)], np.uint8)
    slut = np.array([rgb(int(PAL[256 + i])) for i in range(16)], np.uint8)
    img = lut[idx].copy()
    cv = slut[canvas]; m2 = canvas > 0
    img[131:211, 32:256][m2] = cv[m2]
    rep.append('card: %d new tiles at $%03X; %d VRAM blocks' % (len(tiles), TILE0, len(blocks)))
    return dict(blocks=blocks, cells=cells, preview=Image.fromarray(img), report=rep)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((768, 720), Image.NEAREST).save(os.path.join(P, 'work', 'r2_part_preview.png'))
