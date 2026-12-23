"""Preview a subtitle font: white ink, 1px black outline (8-neighbour), over a picture strip. usage: fontprev.py out.png"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image
import mkfont
S = ["Sirs, we arrive soon. Legendary", "training ground, Jusenkyo!",
     "What do you mean? That's a girl!", "Wo ai ni! (I love you!) gjpqy 0123"]
def line_img(f, text):
    W = 8 * len(text) + 2; im = Image.new('RGBA', (W, 18), (0, 0, 0, 0)); ink = set()
    for i, c in enumerate(text):
        for y, v in enumerate(f.get(c, [0] * 16)):
            for x in range(8):
                if v & (0x80 >> x): ink.add((1 + 8 * i + x, 1 + y))
    for (x, y) in ink:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1): im.putpixel((x + dx, y + dy), (0, 0, 0, 255))
    for p in ink: im.putpixel(p, (255, 255, 255, 255))
    return im
bg = Image.open(sys.argv[2]).convert('RGBA').crop((0, 150, 256, 242)) if len(sys.argv) > 2 else Image.new('RGBA', (256, 92), (150, 120, 90, 255))
cands = [('C:/Windows/Fonts/consolab.ttf', 13, -1), ('C:/Windows/Fonts/consolab.ttf', 14, -2), ('C:/Windows/Fonts/lucon.ttf', 13, 0), ('C:/Windows/Fonts/courbd.ttf', 13, 0)]
out = Image.new('RGBA', (256 * 2, 92 * len(cands)), (0, 0, 0, 255))
chars = sorted(set(''.join(S)))
for k, (p, sz, yo) in enumerate(cands):
    f = mkfont.render(p, sz, yo, chars)
    panel = bg.copy()
    for j, t in enumerate(S[:4]):
        li = line_img(f, t); panel.alpha_composite(li, ((256 - li.width) // 2, 4 + 22 * j))
    panel = panel.resize((512, 184), Image.NEAREST); out.paste(panel, (0, 92 * k)) if False else None
    big = Image.new('RGBA', (512, 92), (0, 0, 0, 255)); out.alpha_composite(panel.crop((0, 0, 512, 92 * 2)).resize((512, 92)), (0, 92 * k))
out = Image.new('RGBA', (512, 184 * len(cands)), (0, 0, 0, 255))
for k, (p, sz, yo) in enumerate(cands):
    f = mkfont.render(p, sz, yo, chars); panel = bg.copy()
    for j, t in enumerate(S):
        li = line_img(f, t); panel.alpha_composite(li, ((256 - li.width) // 2, 2 + 22 * j))
    out.paste(panel.resize((512, 184), Image.NEAREST), (0, 184 * k))
out.save(sys.argv[1])
