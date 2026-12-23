"""Game 2: the command icons (見る 話す 触る 考える 格闘 移動, セーブ/ロード) and the small "らんま½" logo of the
game frame -> English.

All of them are sprite cells of one file the game copies into VRAM (cells $180-$1CB, file cell k -> VRAM cell
$15F+k, work/r2_game_vram.bin = original VRAM in play). It sits uncompressed on the disc in several places with
different alignments, so every exact copy of each changed 128-byte cell is patched (like game 1's r1_eyelogo).
Icon = 48x32: a 32x32 block (cells p..p+3) + a 16x32 strip (cells s, s+2) on its right or left.
Lettering: gold 6 with dark 2 shadow on the panel colour (red 7, blue D on Save/Load); 5x7 capitals of r2_font.
Logo: the kana -> "Ranma" (red 7 fill, white F outline on navy E, as the kana); the ½ is kept.
build(D) -> (patches [(offset in D, bytes)], report, preview image)"""
import os, sys, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))
import r2_font

VRAM = os.path.join(P, 'work', 'r2_game_vram.bin')
PALF = os.path.join(P, 'work', 'r2_game_pal.bin')
SPAL = 14
# (word(s), block, strip, strip on the left?)
ICONS = [(['LOOK'], 0x190, 0x1A0, 0), (['TALK'], 0x194, 0x1A4, 0), (['TOUCH'], 0x198, 0x1A8, 0),
         (['THINK'], 0x19C, 0x1AC, 0), (['FIGHT'], 0x1B0, 0x1A1, 1), (['MOVE'], 0x1B4, 0x1A5, 1),
         (['SAVE', 'LOAD'], 0x1B8, 0x1A9, 1)]
PANEL = (12, 43, 3, 28)            # interior x0, x1, y0, y1 of an icon
TEXT_ROWS = (3, 15)                # kanji band of the one-word icons (the picture starts at row 15)
TEXT_ROWS_OF = {'TOUCH': (3, 16)}  # 触る reaches row 15 (no picture there)
INK, SHADE = 6, 2
LOGO = (0x184, 0x1BC)              # two 32x32 blocks side by side (screen x 0..63, y 3..34)
LOGO_BOX = (24, 55, 16, 32)        # the kana; the ½ is at x >= 55
LOGO_BG, LOGO_FILL, LOGO_EDGE = 0xE, 7, 0xF


def load():
    return open(VRAM, 'rb').read()


def cell_px(V, c):
    w = np.frombuffer(V[c * 128:c * 128 + 128], '<u2'); out = np.zeros((16, 16), int)
    for y in range(16):
        for p in range(4):
            row = int(w[p * 16 + y])
            for x in range(16): out[y, x] |= ((row >> (15 - x)) & 1) << p
    return out


def px_cell(px):
    w = np.zeros(64, np.uint16)
    for y in range(16):
        for x in range(16):
            v = int(px[y, x])
            for p in range(4):
                if v >> p & 1: w[p * 16 + y] |= 1 << (15 - x)
    return w.astype('<u2').tobytes()


def block_cells(p): return [(p, 0, 0), (p + 1, 16, 0), (p + 2, 0, 16), (p + 3, 16, 16)]


def icon_layout(block, strip, left):
    bx, sx = (16, 0) if left else (0, 32)
    return [(c, bx + dx, dy) for c, dx, dy in block_cells(block)] + [(strip, sx, 0), (strip + 2, sx, 16)]


def compose(V, layout, w, h):
    a = np.zeros((h, w), int)
    for c, x, y in layout: a[y:y + 16, x:x + 16] = cell_px(V, c)
    return a


def text_mask(word):
    rows = [r2_font.G[ch] for ch in word]
    m = np.zeros((7, 6 * len(word) - 1), bool)
    for i, g in enumerate(rows):
        for y in range(7):
            for x in range(5): m[y, 6 * i + x] = g[y][x] == '#'
    return m


def put_text(a, word, cx, y, bg):
    m = text_mask(word)
    x = cx - m.shape[1] // 2
    sh = np.zeros_like(a, bool); ink = np.zeros_like(a, bool)
    ink[y:y + 7, x:x + m.shape[1]] = m
    sh[y + 1:y + 8, x + 1:x + 1 + m.shape[1]] = m
    a[sh & ~ink] = SHADE; a[ink] = INK
    return x, x + m.shape[1]


def new_icon(a, words, left):
    x0, x1, y0, y1 = PANEL
    bg = a[y0, x0 + 1]                        # top row of the panel: always plain
    b = a.copy()
    cx = (x0 + x1) // 2
    if len(words) == 1:
        ty0, ty1 = TEXT_ROWS_OF.get(words[0], TEXT_ROWS)
        reg = b[ty0:ty1, x0:x1]; reg[np.isin(reg, (2, 4, 6))] = bg
        xa, xb = put_text(b, words[0], cx, 5, bg)
    else:
        reg = b[y0:y1, x0:x1]; reg[np.isin(reg, (2, 4, 6))] = bg
        put_text(b, words[0], cx, 6, bg); xa, xb = put_text(b, words[1], cx, 17, bg)
    assert x0 <= xa and xb + 1 <= x1, (words, xa, xb)
    return b


def logo_mask():
    f = ImageFont.truetype('C:/Windows/Fonts/ariblk.ttf', 40)
    im = Image.new('L', (220, 70), 0); ImageDraw.Draw(im).text((5, 0), 'Ranma', font=f, fill=255)
    a = np.array(im); ys, xs = np.nonzero(a > 100)
    im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    x0, x1, y0, y1 = LOGO_BOX
    W, H = x1 - x0 - 2, y1 - y0 - 3            # room for the 1-px outline
    return np.array(im.resize((W, H), Image.LANCZOS)) > 110


def new_logo(a):
    b = a.copy()
    x0, x1, y0, y1 = LOGO_BOX
    b[y0:y1, x0:x1] = LOGO_BG
    m = logo_mask()
    full = np.zeros_like(b, bool); full[y0 + 1:y0 + 1 + m.shape[0], x0 + 1:x0 + 1 + m.shape[1]] = m
    edge = np.zeros_like(full)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1): edge |= np.roll(np.roll(full, dy, 0), dx, 1)
    b[edge] = LOGO_EDGE; b[full] = LOGO_FILL
    return b


def changes():
    """{original cell bytes: new cell bytes}, pictures for the preview"""
    V = load()
    new = {}; pics = []
    jobs = [(icon_layout(bl, st, l), 48, 32, lambda a, w=w, l=l: new_icon(a, w, l)) for w, bl, st, l in ICONS]
    jobs.append(([(c, x, y) for c, x, y in block_cells(LOGO[0])] + [(c, x + 32, y) for c, x, y in block_cells(LOGO[1])],
                 64, 32, new_logo))
    for layout, w, h, fn in jobs:
        a = compose(V, layout, w, h); b = fn(a); pics.append((a, b))
        for c, x, y in layout:
            o = V[c * 128:c * 128 + 128]; n = px_cell(b[y:y + 16, x:x + 16])
            if o == n: continue
            assert new.get(o, n) == n, ('cell used twice with different new contents', hex(c))
            new[o] = n
    # a changed cell's original bytes must not also be a cell we leave alone (patching by search would hit it)
    mine = {c for layout, _, _, _ in jobs for c, _, _ in layout}
    for c in range(0x180, 0x1CC):
        assert c in mine or V[c * 128:c * 128 + 128] not in new, ('shared cell', hex(c))
    return new, pics


def build(D):
    new, pics = changes()
    patches = []; rep = []
    counts = []
    for o, n in new.items():
        assert len(set(o)) >= 3, 'too plain a cell to patch by search'
        offs = [m.start() for m in re.finditer(re.escape(o), D)]
        assert offs, 'cell not found on disc'
        counts.append(len(offs)); patches += [(k, n) for k in offs]
    rep.append('icons/logo: %d cells changed, %d disc copies patched (copies per cell %d-%d)'
               % (len(new), len(patches), min(counts), max(counts)))
    return patches, rep, preview(pics)


def preview(pics):
    pal = np.frombuffer(open(PALF, 'rb').read(), '<u2')[256 + 16 * SPAL:256 + 16 * SPAL + 16]
    rgb = lambda c: (((c >> 3) & 7) * 36, ((c >> 6) & 7) * 36, (c & 7) * 36)
    W = sum(a.shape[1] + 4 for a, _ in pics)
    im = Image.new('RGB', (W, 68), (60, 60, 60)); x = 0
    for a, b in pics:
        for row, pic in ((0, a), (34, b)):
            for yy in range(pic.shape[0]):
                for xx in range(pic.shape[1]): im.putpixel((x + xx, row + yy), rgb(int(pal[pic[yy, xx]])))
        x += a.shape[1] + 4
    return im


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    patches, rep, im = build(D)
    print('\n'.join(rep))
    im.resize((im.width * 3, im.height * 3), Image.NEAREST).save(os.path.join(P, 'work', 'r2_icons_preview.png'))
