"""Render an 8x16 1-bit font from a TTF (no antialiasing)."""
from PIL import Image, ImageDraw, ImageFont
def render(path, size, yoff, chars, bold_x=False):
    f = ImageFont.truetype(path, size)
    glyphs = {}
    for c in chars:
        im = Image.new('1', (8, 16), 0); dr = ImageDraw.Draw(im)
        dr.fontmode = '1'
        w = dr.textlength(c, font=f)
        dr.text(((8 - w) / 2, yoff), c, font=f, fill=1)
        if bold_x:   # thicken: OR with 1px shift right
            im2 = im.copy(); px = im.load(); p2 = im2.load()
            for y in range(16):
                for x in range(7, 0, -1):
                    if p2[x-1, y]: px[x, y] = 1
        rows = []
        for y in range(16):
            v = 0
            for x in range(8): v = (v << 1) | (1 if im.getpixel((x, y)) else 0)
            rows.append(v)
        glyphs[c] = rows
    return glyphs
def sheet(glyphs, scale=4, cols=16):
    cs = list(glyphs); rows = (len(cs) + cols - 1) // cols
    im = Image.new('RGB', (cols * 9 * scale, rows * 17 * scale), (40, 40, 60))
    for i, c in enumerate(cs):
        gx, gy = (i % cols) * 9 * scale, (i // cols) * 17 * scale
        for y, v in enumerate(glyphs[c]):
            for x in range(8):
                col = (255, 255, 255) if v & (0x80 >> x) else (0, 0, 0)
                for a in range(scale):
                    for b in range(scale): im.putpixel((gx + x * scale + a, gy + y * scale + b), col)
    return im
