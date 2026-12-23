"""Title screen of game 2 (boot program, sectors 2-9 at $4000): English logo, copyright, menu, translation credit.

The title picture is unpacked by the game into VRAM (tiles $100-$39A, BAT 64x64 with the picture in map rows
32-61: the screen is scrolled to Y=256). We hook the title right after the unpack ($5170 INC $2E86 -> JSR stub) and
write our own tiles (VRAM tile TILE0..) and the BAT words of the changed cells (r2_engine.title_code does the
writing, from data kept in Super RAM). Everything uses palette 0, as the original:
  1 pink background, 2 white, 3 dark-red logo fill, 4 text ink, 7 dark outline / shadow, 8 menu bar.
Pieces:
  * logo "らんま" -> "Ranma" in the same style (dark-red fill, white border, dark outline); letter code from game 1
    (work/logo_new2.py idea: one sticker per letter, left to right)
  * copyright line (y 133-149) -> two English lines
  * menu はじめて / つづきから -> NEW GAME / CONTINUE (white with dark shadow, on the magenta bar);
    the cursor sprite stays at x=32 / x=128, so the words start where the Japanese did (x 52 / 146)
  * "Translation by shadwolf-labs" in the empty rows below the menu
build() -> dict(tiles=bytes, tile_vram=word addr, cells=[(bat word addr, word)], preview=PIL image, report=[str])"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VRAM = os.path.join(P, 'work', 'r2_title_vram.bin')     # original title, VRAM at the menu (work/r2_title.state)
PALF = os.path.join(P, 'work', 'r2_title_pal.bin')
BATW, MAPROW0 = 64, 32
TILE0 = 0x400                                           # new tiles: VRAM $4000- (the title shows tiles <= $3A4)
BG, WHITE, FILL, INK, OUTL, BAR = 1, 2, 3, 4, 7, 8
LOGO_BOX = (2, 15, 4, 22)                               # rows, cols searched for the logo
LOGO_X0 = 42                                            # the left bracket ends at x 39
COPY = ['\u00a9 Rumiko Takahashi / Shogakukan', 'Kitty Film / Fuji TV']
MENU = [('NEW GAME', 52), ('CONTINUE', 146)]
CREDIT = 'Translation by shadwolf-labs'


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


def screen(V):
    idx = np.zeros((240, 256), int)
    for r in range(30):
        for c in range(32):
            e = int(V[(MAPROW0 + r) * BATW + c]); assert e >> 12 == 0
            idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = tile_px(V, e & 0x7FF)
    return idx


def dil(a, r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]; k = x * x + y * y <= r * r + r * 0.6
    out = np.zeros_like(a); H, W = a.shape; p = np.pad(a, r)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if k[dy + r, dx + r]: out |= p[r + dy:r + dy + H, r + dx:r + dx + W]
    return out


def logo_mask(idx):
    """pixels of the old logo: the dark-red fill, the white border touching it, the dark outline around both"""
    r0, r1, c0, c1 = LOGO_BOX
    reg = np.zeros_like(idx, bool); reg[r0 * 8:r1 * 8, c0 * 8:c1 * 8] = True
    fill = (idx == FILL) & reg
    body = fill.copy()
    while True:                                          # grow through white
        g = dil(body, 1) & reg & ((idx == WHITE) | (idx == FILL))
        if (g == body).all(): break
        body = g
    outl = dil(body, 1) & ~body & (idx == OUTL)
    hil = dil(body, 2) & (idx == 8)                     # the logo's magenta highlight dots
    return body | outl | hil


def letters(idx, mask, text='Ranma', font='ariblk', stretch=1.8, core=1, wb=2, over=3):
    ys, xs = np.nonzero(mask); BY0, BY1, BX0, BX1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    BX0 = max(BX0, LOGO_X0)
    H, W = idx.shape
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, 200)
    gl = []
    for ch in text:
        im = Image.new('L', (400, 400), 0); ImageDraw.Draw(im).text((50, 50), ch, font=f, fill=255)
        gl.append(np.array(im) > 127)
    rows = np.nonzero(np.any(np.stack(gl), axis=(0, 2)))[0]; top, bot = rows.min(), rows.max()
    cols = [np.nonzero(g.any(0))[0] for g in gl]; widths = [c.max() - c.min() + 1 for c in cols]
    pad = core + wb + 1
    th = BY1 - BY0 - 2 * pad
    sy = th / (bot - top + 1); sx = sy / stretch
    tot = sum(w * sx for w in widths) + (len(text) - 1) * (2 * pad - over) + 2 * pad
    if tot > BX1 - BX0:
        k = (BX1 - BX0 - 2 * pad - (len(text) - 1) * (2 * pad - over)) / sum(w * sx for w in widths); sx *= k
        tot = BX1 - BX0
    x = BX0 + (BX1 - BX0 - tot) / 2 + pad
    out = idx.copy(); out[mask] = BG
    for g, c, w in zip(gl, cols, widths):
        a = g[top:bot + 1, c.min():c.max() + 1]
        sm = np.array(Image.fromarray((a * 255).astype(np.uint8)).resize(
            (max(1, round(w * sx)), round((bot - top + 1) * sy)), Image.LANCZOS)) > 110
        full = np.zeros((H, W), bool); X = int(round(x)); Y = BY0 + pad
        full[Y:Y + sm.shape[0], X:X + sm.shape[1]] = sm
        fl = dil(full, core) if core else full
        wh = dil(fl, wb) & ~fl
        ol = dil(fl | wh, 1) & ~(fl | wh)
        out[ol] = OUTL; out[wh] = WHITE; out[fl] = FILL
        x += sm.shape[1] + 2 * pad - over
    hit = (out != idx) & ~mask & (idx != BG)               # did we paint over something that is not the logo?
    return out, int(hit.sum())


def text_px(s, font, size, thresh=110):
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
    im = Image.new('L', (600, 40), 0); ImageDraw.Draw(im).text((2, 2), s, font=f, fill=255)
    a = np.array(im) > thresh
    ys, xs = np.nonzero(a)
    return a[:ys.max() + 1, xs.min():xs.max() + 1], ys.min()


def top0(line, font='arial', size=11):
    return text_px('A', font, size)[1]                  # common top: the cap height of 'A'


def build():
    V, PAL = load()
    idx0 = screen(V); idx = idx0.copy()
    rep = []
    # logo
    m = logo_mask(idx)
    idx, hit = letters(idx, m)
    assert hit == 0, ('logo paints over other art', hit)
    # copyright: clear y 130..151, x 24..232 of ink, then two lines
    y0, y1 = 130, 152
    reg = idx[y0:y1, 24:232]; reg[reg != BG] = BG
    for k, line in enumerate(COPY):
        a, top = text_px(line, 'arial', 11)
        a = a[top0(line):]
        X = 128 - a.shape[1] // 2; Y = y0 + 1 + 11 * k
        assert X >= 24 and X + a.shape[1] <= 232, ('copyright too wide', line, a.shape[1])
        h = min(a.shape[0], y1 - Y)
        sub = idx[Y:Y + h, X:X + a.shape[1]]; sub[a[:h]] = INK
    # menu: clear the Japanese (white + shadow) on the bar, draw English with a shadow
    bar = idx[200:216, 32:224]; bar[(bar == WHITE) | (bar == OUTL)] = BAR
    for word, X in MENU:
        a, top = text_px(word, 'arialbd', 13, 140)
        a = a[top:]; a = a[:np.nonzero(a.any(1))[0].max() + 1]
        Y = 202 + (12 - a.shape[0]) // 2
        assert X + a.shape[1] + 1 <= 224, (word, a.shape)
        sh = np.zeros((a.shape[0] + 1, a.shape[1] + 1), bool); sh[1:, 1:] = a
        sub = idx[Y:Y + sh.shape[0], X:X + sh.shape[1]]; sub[sh] = OUTL
        sub = idx[Y:Y + a.shape[0], X:X + a.shape[1]]; sub[a] = WHITE
        rep.append('menu %s at x %d-%d' % (word, X, X + a.shape[1]))
    # credit
    a, top = text_px(CREDIT, 'arial', 11)
    a = a[top:]
    X = 128 - a.shape[1] // 2; Y = 222
    sub = idx[Y:Y + a.shape[0], X:X + a.shape[1]]; sub[a] = INK
    # cells
    tiles, index, cells = [], {}, []
    for r in range(30):
        for c in range(32):
            px = idx[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
            if np.array_equal(px, idx0[r * 8:r * 8 + 8, c * 8:c * 8 + 8]): continue
            tb = tile_bytes(px)
            if tb not in index: index[tb] = TILE0 + len(tiles); tiles.append(tb)
            cells.append(((MAPROW0 + r) * BATW + c, index[tb]))
    assert TILE0 + len(tiles) <= 0x740
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    lut = np.array([rgb(int(PAL[i])) for i in range(16)], np.uint8)
    prev = Image.fromarray(lut[idx])
    rep.append('title: %d cells changed, %d new tiles at VRAM tile $%03X' % (len(cells), len(tiles), TILE0))
    return dict(tiles=b''.join(tiles), tile_vram=TILE0 * 16, cells=cells, preview=prev, report=rep)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((768, 720), Image.NEAREST).save(os.path.join(P, 'work', 'r2_title_preview.png'))
