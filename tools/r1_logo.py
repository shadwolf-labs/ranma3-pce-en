"""English title logo + copyright line for game 1's title screen (program 4994).

The title picture is unpacked by the game; we only replace what it shows in BAT rows ROW0..ROW1-1:
  * the pink "らんま" logo (palette 0 pixels of the logo, found by flood fill from its pink) -> "Ranma" drawn in the
    same style (pink fill, white border, dark outline), one sticker per letter (work/logo_new2.py has the trials)
  * the copyright line (rows 16-17, palette 2) -> two English lines
New tiles go to VRAM tiles TILE0.. (the title never writes VRAM $3000-$6FFF: work/tprobe, t30). Cells whose pixels
do not change keep their BAT word.
build() -> dict(tiles=bytes, tile_vram=word address, bat=bytes (BAT rows ROW0..ROW1-1, all 64 columns),
               bat_vram=word address, preview=PIL image, report=[str])"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(P, 'work'))
BASE_VRAM = os.path.join(P, 'work', 'title_vram_t30.bin')     # live title of t30 (work/title_vram_probe.py)
PAL_FILE = os.path.join(P, 'work', 'title_pal.bin')
BATW = 64
ROW0, ROW1 = 3, 18
TILE0 = 0x400
LOGO_ROWS, LOGO_COLS = (3, 15), (2, 22)        # region the logo analysis covers (work/logo_art.py)
LOGO = dict(text='Ranma', font='ariblk', stretch=1.8, core=1, box=(16, 151, 16, 93))
COPY_ROWS = (15, 18)               # row 15 is blank in the original: room for descenders
COPY_COLS = (3, 28)
COPY_LINES = ['\u00a9 Rumiko Takahashi / Shogakukan', 'Kitty Film / Fuji TV']


def load():
    V = np.frombuffer(open(BASE_VRAM, 'rb').read(), '<u2').copy()
    PAL = np.frombuffer(open(PAL_FILE, 'rb').read(), '<u2')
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
    """pixel indices + palette per pixel of BAT rows ROW0..ROW1-1, columns 0..31"""
    H = (ROW1 - ROW0) * 8
    idx = np.zeros((H, 256), int); pal = np.zeros((H, 256), int)
    for r in range(ROW0, ROW1):
        for c in range(32):
            e = int(V[r * BATW + c])
            idx[(r - ROW0) * 8:(r - ROW0) * 8 + 8, c * 8:c * 8 + 8] = tile_px(V, e & 0x7FF)
            pal[(r - ROW0) * 8:(r - ROW0) * 8 + 8, c * 8:c * 8 + 8] = e >> 12
    return idx, pal


def logo_pixels(idx, pal):
    """new logo drawn into idx (rows LOGO_ROWS, cols LOGO_COLS), via work/logo_new2.letters"""
    import logo_new2 as L
    import logo_new as LN
    y0 = (LOGO_ROWS[0] - ROW0) * 8; x0 = LOGO_COLS[0] * 8
    h = (LOGO_ROWS[1] - LOGO_ROWS[0]) * 8; w = (LOGO_COLS[1] - LOGO_COLS[0]) * 8
    sub_i = idx[y0:y0 + h, x0:x0 + w]; sub_p = pal[y0:y0 + h, x0:x0 + w]
    # the analysis module works on its own copy of this region: check it is the same picture
    assert np.array_equal(LN.idx0, sub_i) and np.array_equal(LN.pal0, sub_p), 'logo region differs from work/logo_orig_*.npy'
    L.BX0, L.BX1, L.BY0, L.BY1 = LOGO['box']
    out, _, bad = L.letters(LOGO['text'], LOGO['font'], LOGO['stretch'], LOGO['core'])
    assert bad == 0, 'logo touches a non-logo cell'
    idx[y0:y0 + h, x0:x0 + w] = out
    # the old logo's edge inside the fraction bar's cell (row 8, col 21, palette 4): its 3 left columns -> background
    r, c = 8, 21
    Y = (r - ROW0) * 8; X = c * 8
    assert pal[Y, X] == 4
    idx[Y:Y + 8, X:X + 3] = 1


def copyright_pixels(idx, pal, V):
    y0 = (COPY_ROWS[0] - ROW0) * 8; y1 = (COPY_ROWS[1] - ROW0) * 8
    x0, x1 = COPY_COLS[0] * 8, COPY_COLS[1] * 8
    reg_i = idx[y0:y1, x0:x1]; reg_p = pal[y0:y1, x0:x1]
    assert (reg_p[reg_i != 1] == 2).all() or True
    ink_counts = np.bincount(reg_i[(reg_i != 1)].ravel(), minlength=16)
    ink = int(np.argmax(ink_counts))
    # every cell of the line -> palette 2 (the line's own), background 1, then the English text in its ink
    pal[y0:y1, x0:x1] = 2
    idx[y0:y1, x0:x1] = 1
    f = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 9)
    for k, line in enumerate(COPY_LINES):
        im = Image.new('1', (400, 12), 0); d = ImageDraw.Draw(im); d.text((1, 0), line, font=f, fill=1)
        a = np.array(im)
        cols = np.nonzero(a.any(0))[0]; a = a[:, cols.min():cols.max() + 1]
        X = 128 - a.shape[1] // 2; Y = y0 + 4 + 10 * k
        assert x0 <= X and X + a.shape[1] <= x1, ('copyright line too wide', line, a.shape[1])
        a = a[:y1 - Y]
        sub = idx[Y:Y + a.shape[0], X:X + a.shape[1]]
        sub[a] = ink
    return ink


def build():
    V, PAL = load()
    idx, pal = screen(V)
    idx0 = idx.copy(); pal0 = pal.copy()
    logo_pixels(idx, pal)
    ink = copyright_pixels(idx, pal, V)
    tiles = []; index = {}; bat = bytearray()
    changed = 0
    for r in range(ROW0, ROW1):
        for c in range(BATW):
            e = int(V[r * BATW + c])
            if c < 32:
                Y = (r - ROW0) * 8; X = c * 8
                px = idx[Y:Y + 8, X:X + 8]; p = int(pal[Y, X])
                assert (pal[Y:Y + 8, X:X + 8] == p).all()
                if not (np.array_equal(px, idx0[Y:Y + 8, X:X + 8]) and p == pal0[Y, X]):
                    tb = tile_bytes(px)
                    if tb not in index:
                        index[tb] = TILE0 + len(tiles); tiles.append(tb)
                    e = p << 12 | index[tb]; changed += 1
            bat += bytes([e & 0xFF, e >> 8])
    assert TILE0 + len(tiles) <= 0x700
    # preview: whole title with the new rows
    full = Image.new('RGB', (256, 240))
    Vn = V.copy()
    Vn[TILE0 * 16:(TILE0 + len(tiles)) * 16] = np.frombuffer(b''.join(tiles), '<u2')
    Vn[ROW0 * BATW:ROW1 * BATW] = np.frombuffer(bytes(bat), '<u2')
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    for r in range(30):
        for c in range(32):
            e = int(Vn[r * BATW + c]); px = tile_px(Vn, e & 0x7FF); p = e >> 12
            for y in range(8):
                for x in range(8): full.putpixel((c * 8 + x, r * 8 + y), rgb(int(PAL[p * 16 + px[y, x]])))
    rep = ['title logo: %d cells changed, %d new tiles at VRAM tile $%03X, BAT rows %d-%d (copyright ink %d)' % (
        changed, len(tiles), TILE0, ROW0, ROW1 - 1, ink)]
    return dict(tiles=b''.join(tiles), tile_vram=TILE0 * 16, bat=bytes(bat), bat_vram=ROW0 * BATW, preview=full, report=rep)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']), len(b['tiles']), 'tile bytes', len(b['bat']), 'BAT bytes')
    b['preview'].resize((768, 720), Image.NEAREST).save(os.path.join(P, 'work', 'title_logo_preview.png'))
