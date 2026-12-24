"""Game 3: the fight pause caption 一時的停止 ("paused") -> English "PAUSE".
The caption is 19 uncompressed BG tiles ($18E-$1A0) shown 2 rows x 10 cells at screen x 88-167, y 209-224 (row 1 starts
one cell in: its first cell is not the caption's). Each fight stage's data holds its own copy (11 on the disc).
Colours: a vertical gradient on black, indices 12 (dark orange), 13, 14 (yellow), 15 (white) - kept.
art() -> 19 tiles x 32 bytes, in the disc's order. Found from the user's save state (work/r3pause)."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
GRAD = [12, 12, 12, 13, 13, 14, 14, 15, 15, 14, 14, 13, 13, 12, 12, 12]
CELLS = [(0, 1 + i) for i in range(9)] + [(1, i) for i in range(10)]       # (row, col) of tiles $18E.. in order
TEXT, FONT, SIZE = 'PAUSE', 'C:/Windows/Fonts/ariblk.ttf', 18

def picture():
    f = ImageFont.truetype(FONT, SIZE)
    im = Image.new('L', (160, 40), 0); ImageDraw.Draw(im).text((10, 0), TEXT, font=f, fill=255)
    a = np.asarray(im) > 127; ys = np.nonzero(a.any(1))[0]; xs = np.nonzero(a.any(0))[0]
    a = a[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]; h, w = a.shape
    out = np.zeros((16, 80), np.uint8)
    y0 = (16 - h) // 2; x0 = 8 + (72 - w) // 2                                 # inside cols 8-79 (row 1 has no col 0)
    for r in range(h):
        out[y0 + r, x0:x0 + w][a[r]] = GRAD[y0 + r]
    assert not out[:8, :8].any()
    return out

def enc(t):
    b = bytearray(32)
    for r in range(8):
        for x in range(8):
            p = int(t[r, x]); s = 7 - x
            b[2 * r] |= (p & 1) << s; b[2 * r + 1] |= ((p >> 1) & 1) << s
            b[16 + 2 * r] |= ((p >> 2) & 1) << s; b[17 + 2 * r] |= ((p >> 3) & 1) << s
    return bytes(b)

def art():
    p = picture()
    return b''.join(enc(p[r * 8:r * 8 + 8, c * 8:c * 8 + 8]) for r, c in CELLS)

ROW_SHA = ('20e0bd1adf6605bc4b89ebf36b49cfccaa157a45', 'e5bb43160c1a05b2f3df8fa54f4b91286505fbb3')
# data-track offsets of row 1 (9 tiles) and row 2 (10 tiles) in each of the 12 fight stages' data; in two stages
# other tiles sit between the rows. The build checks each place's content by hash before writing.
ROW1 = [0x341c0, 0x74980, 0xb4b00, 0xf4040, 0x1341a0, 0x174160, 0x1b4700, 0x1f2d00, 0x232940, 0x272a60, 0x2b2a60, 0x2f37a0]
ROW2 = [0x342e0, 0x74aa0, 0xb4c20, 0xf4160, 0x1342c0, 0x174280, 0x1b4820, 0x1f2e20, 0x232a60, 0x272c00, 0x2b2c00, 0x2f38c0]

def build(D0):
    """-> ([(data offset, bytes)], report line)"""
    import hashlib
    new = art(); out = []
    for offs, sha, b in ((ROW1, ROW_SHA[0], new[:288]), (ROW2, ROW_SHA[1], new[288:])):
        for o in offs:
            assert hashlib.sha1(D0[o:o + len(b)]).hexdigest() == sha, ('pause caption not found', hex(o))
            out.append((o, b))
    return out, 'pause caption: "%s" written to %d places (12 fight stages x 2 rows)' % (TEXT, len(out))


if __name__ == '__main__':
    import sys
    COL = {0: (0, 0, 0), 12: (255, 109, 0), 13: (255, 145, 0), 14: (255, 255, 72), 15: (255, 255, 255)}
    p = picture(); shot = Image.open(sys.argv[1]).convert('RGB'); s = np.array(shot)
    for r in range(16):
        for c in range(80):
            if (r < 8 and c < 8): continue
            s[209 + r, 88 + c] = COL[int(p[r, c])]
    Image.fromarray(s).resize((768, 720), Image.NEAREST).save(sys.argv[2]); print(sys.argv[2])
