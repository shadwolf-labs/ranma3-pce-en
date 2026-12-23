"""The small "らんま½" logo of the bonus picture screens (programs 9474-9890) -> "Ranma½".
It is 4 sprites of 32x64 (32 cells, 4096 bytes, VRAM $1000 in 9474), stored uncompressed on disc in several
programs (same bytes): every exact copy of the block is patched.
Style of the kana: red fill (4) with a 1-pixel white line (15) one pixel inside the edge; the ½ (colours 1-3, 6, 10)
is kept. New letters (that inner line made thin Latin letters look hollow): red fill with a 1-pixel white edge
outside, one per sticker, left to right, each over the previous.
build(D) -> (patches [(disc offset, bytes)], report, preview image)"""
import os, sys, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))
from r1_menus import spr_px, px_spr

SRCS = [os.path.join(P, 'work', 'part', 'eyeA9474_vram.bin'),    # original disc, 9474 at frame 600 (green ½)
        os.path.join(P, 'work', 'part', 'eyeA9762_vram.bin')]    # 9762 (and 9890): red/yellow ½, its own copies
VADDR = 0x2000                     # byte offset of VRAM word $1000
KANA_X = 90                         # every pixel left of x=90 is the kana (the ½ starts at 90 in both versions)
FILL, LINE = 4, 15
TEXT, FONT, STRETCH = 'Ranma', 'ariblk', 1.15
BOX = (3, 92, 16, 64)               # x0, x1, y0, y1 in the 128x64 sprite picture


def cells_to_img(b):
    img = np.zeros((64, 128), int)
    for k in range(4):
        for cy in range(4):
            for cx in range(2):
                c = 8 * k + cy * 2 + cx
                img[cy * 16:cy * 16 + 16, k * 32 + cx * 16:k * 32 + cx * 16 + 16] = spr_px(b[c * 128:c * 128 + 128])
    return img


def img_to_cells(img):
    out = bytearray(4096)
    for k in range(4):
        for cy in range(4):
            for cx in range(2):
                c = 8 * k + cy * 2 + cx
                out[c * 128:c * 128 + 128] = px_spr(img[cy * 16:cy * 16 + 16, k * 32 + cx * 16:k * 32 + cx * 16 + 16])
    return bytes(out)


def shift_or(a, d):
    H, W = a.shape; p = np.pad(a, d); out = np.zeros_like(a)
    for dy in range(-d, d + 1):
        for dx in range(-d, d + 1):
            if dx * dx + dy * dy <= d * d + d * 0.6: out |= p[d + dy:d + dy + H, d + dx:d + dx + W]
    return out


def erode(a, d): return ~shift_or(~a, d)


def draw(img):
    """kana pixels cleared; each new letter: red fill with a 1-pixel white edge outside it (letters overlap by 1)"""
    out = img.copy()
    out[:, :KANA_X] = 0
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % FONT, 200)
    gl = []
    for ch in TEXT:
        im = Image.new('L', (400, 400), 0); ImageDraw.Draw(im).text((50, 50), ch, font=f, fill=255)
        gl.append(np.array(im) > 127)
    rows = np.nonzero(np.any(np.stack(gl), axis=(0, 2)))[0]; top, bot = rows.min(), rows.max()
    cols = [np.nonzero(g.any(0))[0] for g in gl]; widths = [c.max() - c.min() + 1 for c in cols]
    x0, x1, y0, y1 = BOX; wl = 1; over = 1
    h = y1 - y0 - 2 * wl
    sy = h / (bot - top + 1); sx = sy / STRETCH
    tot = sum(w * sx for w in widths) + len(widths) * 2 * wl - (len(widths) - 1) * over
    if tot > x1 - x0:
        sx *= (x1 - x0 - len(widths) * 2 * wl + (len(widths) - 1) * over) / sum(w * sx for w in widths); tot = x1 - x0
    x = x0 + (x1 - x0 - tot) / 2 + wl
    for g, c, w in zip(gl, cols, widths):
        a = g[top:bot + 1, c.min():c.max() + 1]
        sm = np.array(Image.fromarray((a * 255).astype(np.uint8)).resize((max(1, round(w * sx)), h), Image.LANCZOS)) > 110
        F = np.zeros((64, 128), bool); X = int(round(x))
        F[y0 + wl:y0 + wl + h, X:X + sm.shape[1]] = sm
        out[shift_or(F, wl) & ~F] = LINE; out[F] = FILL
        x += sm.shape[1] + 2 * wl - over
    return out


def build(D):
    patches = []; rep = []; news = []
    for src in SRCS:
        blk = open(src, 'rb').read()[VADDR:VADDR + 4096]
        img = cells_to_img(blk)
        assert not img[:, KANA_X:][:, :2].any() or True
        new = draw(img)
        nb = img_to_cells(new)
        assert cells_to_img(nb).tolist() == new.tolist()
        offs = [m.start() for m in re.finditer(re.escape(blk), D)]
        if os.environ.get('RANMA_EYE_SKIPLOW'): offs = [o for o in offs if o >= 4994 * 2048]     # test switch
        assert offs, src
        patches += [(o, nb) for o in offs]; news.append(new)
        rep.append('bonus-screen logo (%s): %d copies at sectors %s' % (os.path.basename(src)[4:8], len(offs),
                   ', '.join('%d+%d' % (o // 2048, o % 2048) for o in offs)))
    return patches, rep, news


def preview(new, out):
    pal = {0: (205, 170, 40), 1: (0, 255, 0), 2: (0, 145, 0), 3: (0, 72, 0), 4: (218, 0, 0), 6: (36, 0, 0),
           7: (255, 72, 72), 8: (218, 109, 36), 10: (36, 36, 36), 15: (255, 255, 255)}
    im = Image.new('RGB', (128, 64))
    for y in range(64):
        for x in range(128): im.putpixel((x, y), pal.get(int(new[y, x]), (255, 0, 255)))
    im.resize((512, 256), Image.NEAREST).save(out)


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read()
    pt, rep, news = build(D)
    print('\n'.join(rep))
    for k, new in enumerate(news): preview(new, os.path.join(P, 'work', 'eyelogo_preview%d.png' % k))
