"""Game 3: the red card before the opening (program 4994): 中国では / みんなで遊ぶ、/ みんなで楽しい。 in vertical
text -> English, horizontal. The card's map is a run stream in the program at $66C9 (+$4000; 28 rows x 32 cells:
[high byte, count, count low bytes], tile = (high << 8 | low) + $0040, see 4994 $5B05) and its tiles are raw at
sector 5033 (VRAM tile $200 on). The text used tiles $21D-$272 (86 tiles) on the pattern 215 218 / 21B 21C. Here
the old text cells go back to the pattern, the English is drawn in the same colours (fill 0 dark green, outline 7
near white) and the cells it touches take the freed tiles $21D on; the stream is re-encoded (must not grow).
build(D) -> (list of (disc offset, bytes), report line)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r3_pwyellow import tile_dec, tile_enc

PROG, NSEC = 4994, 17
STREAM, STREAM_END = 0x66C9, 0x6A8D     # program offsets
BASE = 0x40
TSEC = 5033                              # VRAM tile $200 = sector 5033 +0
T0, T1 = 0x21D, 0x273                    # tiles free for the text
W, H = 32, 28
FILL, LINE = 0, 7
LINES = ['In China,', 'everyone plays,', 'everyone has fun.']
TOP = [9 * 8, 12 * 8, 15 * 8]
CX = 128
FONT = ('C:/Windows/Fonts/arialbd.ttf', 15)


def decode(p, o, n):
    out = []
    while len(out) < n:
        hi, k = p[o], p[o + 1]; o += 2
        for j in range(k):
            v = p[o + j] + BASE; out.append(((hi + (v >> 8)) << 8) | (v & 0xFF))
        o += k
    return out, o


def encode(cells):
    out = bytearray(); i = 0
    while i < len(cells):
        v = cells[i] - BASE; hi = v >> 8; j = i
        while j < len(cells) and j - i < 255 and (cells[j] - BASE) >> 8 == hi: j += 1
        out += bytes([hi, j - i]) + bytes((c - BASE) & 0xFF for c in cells[i:j]); i = j
    return bytes(out)


def text_mask(t):
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(*FONT)
    im = Image.new('L', (200, 24), 0); d = ImageDraw.Draw(im); d.fontmode = '1'
    d.text((2, 0), t, font=f, fill=255)
    bb = im.getbbox(); im = im.crop((bb[0], 0, bb[2], 24))
    return [[im.getpixel((x, y)) > 127 for x in range(im.width)] for y in range(24)]


def build(D):
    p = D[PROG * 2048:(PROG + NSEC) * 2048]
    cells, end = decode(p, STREAM, W * H)
    assert end == STREAM_END, hex(end)
    tiles = {t: tile_dec(D[TSEC * 2048 + (t - 0x200) * 32:][:32]) for t in set(cells) | set(range(T0, T1))}
    # the old text back to the pattern (even rows 215/218, odd rows 21B/21C by column parity)
    pat = lambda r, c: (0x215, 0x218)[c % 2] if r % 2 == 0 else (0x21B, 0x21C)[c % 2]
    for i, t in enumerate(cells):
        if T0 <= t < T1: cells[i] = pat(i // W, i % W)
    assert all(not (T0 <= t < T1) for t in cells)
    # the screen image of the area, then the English on it
    img = [[tiles[cells[(y // 8) * W + x // 8]][y % 8][x % 8] for x in range(W * 8)] for y in range(H * 8)]
    touched = set()
    for t, top in zip(LINES, TOP):
        m = text_mask(t); mw = len(m[0]); x0 = CX - mw // 2
        rows = [y for y in range(24) if any(m[y])]; y0 = top + (16 - (rows[-1] - rows[0] + 1)) // 2 - rows[0]
        on = lambda x, y: 0 <= y < 24 and 0 <= x < mw and m[y][x]
        for y in range(-1, 25):
            for x in range(-1, mw + 1):
                if on(x, y): v = FILL
                elif any(on(x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1)): v = LINE
                else: continue
                X, Y = x0 + x, y0 + y; img[Y][X] = v; touched.add((Y // 8, X // 8))
    nxt = T0; newt = {}
    for (r, c) in sorted(touched):
        T = [img[r * 8 + y][c * 8:c * 8 + 8] for y in range(8)]
        assert nxt < T1, 'not enough free tiles'
        newt[nxt] = T; cells[r * W + c] = nxt; nxt += 1
    s = encode(cells)
    assert len(s) <= STREAM_END - STREAM, ('stream grew', len(s), STREAM_END - STREAM)
    s += p[STREAM + len(s):STREAM_END]          # leftover bytes past the new end are never read
    out = [(PROG * 2048 + STREAM, s)]
    for t, T in newt.items(): out.append((TSEC * 2048 + (t - 0x200) * 32, tile_enc(T)))
    for t in range(nxt, T1): out.append((TSEC * 2048 + (t - 0x200) * 32, tile_enc(tiles[0x215])))
    return out, 'red card (4994): %d English tiles of %d, map stream %d of %d bytes' % (nxt - T0, T1 - T0, len(encode(cells)), STREAM_END - STREAM)


if __name__ == '__main__':
    D = open(os.path.join(os.path.dirname(__file__), '..', 'work', 'r3_data.bin'), 'rb').read()
    print(build(D)[1])
