"""Opening of game 2: the panda's signs "アドベンチャーゲーム らんま½が" / "はじまるよ〜ん!!" -> an English subtitle.

The panda animation (main program $8EF7) decodes a picture per pose, so the signs themselves are not patched.
While the last pose (both signs facing us) is held ($8F67: a 256-frame wait) two English lines are drawn into
the plain tan bottom of the background (rows 27-29 of both map pages: the animation flips between them) with new tiles at
VRAM $7500 (unused here); the original map words are saved and put back afterwards.
(The game's sprites can't be used: its vsync handler rebuilds the sprite table from its own object list.)
build() -> dict(tiles=(VRAM word address, bytes), cells=[(BAT address, word)], preview, report)"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VRAM = os.path.join(P, 'work', 'r2_pandasign_vram.bin')     # original, last pose held (work/r2_pandasign.state)
PALF = os.path.join(P, 'work', 'r2_pandasign_pal.bin')
LINES = ['The adventure game Ranma \u00bd', 'is about to begiiin!!']
ROW0, NROWS, BATW = 27, 3, 64                  # screen rows 27-29 (y 216-239)
PAGES = (0, 32)                                # the animation flips between map rows 0-29 and 32-61
TILE0 = 0x750
BG, INK, EDGE = 1, 15, 14                      # palette 0: 1 tan, 15 white, 14 black


def line_px(s):
    f = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 11)
    im = Image.new('L', (400, 30), 0); ImageDraw.Draw(im).text((4, 4), s, font=f, fill=255)
    a = np.array(im) > 110
    ys, xs = np.nonzero(a)
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def tile_bytes(px):
    w = [0] * 16
    for y in range(8):
        for x in range(8):
            v = int(px[y, x]); b = 7 - x
            w[y] |= ((v & 1) << b) | ((v >> 1 & 1) << (8 + b)); w[8 + y] |= ((v >> 2 & 1) << b) | ((v >> 3 & 1) << (8 + b))
    return b''.join(bytes([x & 255, x >> 8]) for x in w)


def build():
    V = np.frombuffer(open(VRAM, 'rb').read(), '<u2')
    for page in PAGES:                                  # both pages plain there (tile $100 or $300, all tan)
        for r in range(ROW0, ROW0 + NROWS):
            for c in range(32):
                w = int(V[(page + r) * BATW + c]); assert w in (0x0100, 0x0300), (page, r, c, hex(w))
    for tl in (0x100, 0x300): assert list(V[tl * 16:tl * 16 + 16]) == [255] * 8 + [0] * 8
    H = NROWS * 8
    canvas = np.full((H, 256), BG, int)
    rep = []
    tops = [1, 12]
    for k, s in enumerate(LINES):
        a = line_px(s)
        assert a.shape[0] <= 10 and a.shape[1] <= 250, (s, a.shape)
        X = 128 - a.shape[1] // 2; Y = tops[k]
        m = np.zeros(canvas.shape, bool); m[Y:Y + a.shape[0], X:X + a.shape[1]] = a
        edge = np.zeros_like(m)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1): edge |= np.roll(np.roll(m, dy, 0), dx, 1)
        canvas[edge & (canvas == BG)] = EDGE; canvas[m] = INK
        rep.append('panda subtitle line %d: %r, %dx%d px' % (k + 1, s, a.shape[1], a.shape[0]))
    tiles, index, cells = [], {}, []
    for r in range(NROWS):
        for c in range(32):
            px = canvas[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
            if (px == BG).all(): continue
            tb = tile_bytes(px)
            if tb not in index: index[tb] = TILE0 + len(tiles); tiles.append(tb)
            for page in PAGES:
                ad = (page + ROW0 + r) * BATW + c
                cells.append((ad, index[tb]))
    rep.append('panda subtitle: %d cells, %d tiles at $%03X' % (len(cells), len(tiles), TILE0))
    pal = np.frombuffer(open(PALF, 'rb').read(), '<u2')
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    prev = Image.new('RGB', (256, H))
    for y in range(H):
        for x in range(256): prev.putpixel((x, y), rgb(int(pal[canvas[y, x]])))
    return dict(tiles=(TILE0 * 16, b''.join(tiles)), cells=cells, preview=prev, report=rep)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((768, 72), Image.NEAREST).save(os.path.join(P, 'work', 'r2_panda_preview.png'))
