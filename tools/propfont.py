"""Proportional 1-bit subtitle text: render a line with a TTF (no antialiasing) -> list of rows (ints, MSB left).
Glyph ink is kept 1px inside the bitmap all round so the runtime outline fits."""
from PIL import Image, ImageDraw, ImageFont
FONTS = {'tahomabd': ('C:/Windows/Fonts/tahomabd.ttf', 12, -1), 'verdanab': ('C:/Windows/Fonts/verdanab.ttf', 11, 0),
         'arialbd': ('C:/Windows/Fonts/arialbd.ttf', 12, 0), 'segoeuib': ('C:/Windows/Fonts/segoeuib.ttf', 12, -1),
         'trebucbd': ('C:/Windows/Fonts/trebucbd.ttf', 12, 0)}
H = 16
def render(text, font='tahomabd', spacing=0):
    path, size, yoff = FONTS[font]
    f = ImageFont.truetype(path, size)
    im = Image.new('1', (8 * len(text) + 16, H), 0); dr = ImageDraw.Draw(im); dr.fontmode = '1'
    x = 1
    for c in text:
        dr.text((x, yoff + 1), c, font=f, fill=1); x += round(dr.textlength(c, font=f)) + spacing
    bb = im.getbbox()
    w = (bb[2] if bb else 1) + 1
    return im.crop((0, 0, w, H))
