"""Game 3: the yellow screen after a Game Over (program 9378): header 密碼的畫面 -> "PASSWORD SCREEN" and the panda's
sign パスワード / ボヨーン -> "PASSWORD / BOING!".
The screen's tiles are stored raw inside the program (9378: from program offset $7781 = tile $6E3; a second copy of the
same screen sits in another program at sector 9452) and copied to VRAM; every full copy on the disc is patched. The map
is built by the program (saved from a VRAM dump in work/r3_9378_bat.bin, tiles in work/r3_9378_tiles.bin). Some kanji tiles are reused at several places (the map can't be changed), so: every
tile of the two areas is wiped to its background (the cells that share a tile then agree), and the English goes only
on cells with a tile of their own: the header on map row 22 (a bold 8-pixel font, column 17 left blank: its tile is
shared), the sign's two lines inside its white box in a thin font like the original's.
build(D) -> dict(patches=[(byte offset in the disc data, 32 bytes)], report)"""
import os
from collections import defaultdict
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PLAIN = 0x6A0
BOLD = {   # 5x8 (W, N wider)
 'P': ["####.", "##.##", "##.##", "##.##", "####.", "##...", "##...", "##..."],
 'A': [".###.", "##.##", "##.##", "##.##", "#####", "##.##", "##.##", "##.##"],
 'S': [".####", "##...", "##...", ".###.", "...##", "...##", "...##", "####."],
 'W': ["##...##", "##...##", "##...##", "##.#.##", "##.#.##", "#######", "###.###", "##...##"],
 'O': [".###.", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", ".###."],
 'R': ["####.", "##.##", "##.##", "##.##", "####.", "##.#.", "##.##", "##.##"],
 'D': ["####.", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "####."],
 'C': [".####", "##...", "##...", "##...", "##...", "##...", "##...", ".####"],
 'E': ["#####", "##...", "##...", "####.", "##...", "##...", "##...", "#####"],
 'N': ["##..##", "###.##", "###.##", "######", "##.###", "##.###", "##..##", "##..##"],
}
THIN = {   # 4x7, 1-pixel strokes like the sign's katakana
 'P': ["###.", "#..#", "#..#", "###.", "#...", "#...", "#..."],
 'A': [".##.", "#..#", "#..#", "####", "#..#", "#..#", "#..#"],
 'S': [".###", "#...", "#...", ".##.", "...#", "...#", "###."],
 'W': ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
 'O': [".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."],
 'R': ["###.", "#..#", "#..#", "###.", "#.#.", "#..#", "#..#"],
 'D': ["###.", "#..#", "#..#", "#..#", "#..#", "#..#", "###."],
 'B': ["###.", "#..#", "#..#", "###.", "#..#", "#..#", "###."],
 'I': ["###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
 'N': ["#..#", "##.#", "##.#", "#.##", "#.##", "#..#", "#..#"],
 'G': [".###", "#...", "#...", "#.##", "#..#", "#..#", ".###"],
 '!': ["#", "#", "#", "#", "#", ".", "#"],
}
INK = 1
# areas: (map rows, map cols, background colour for wiping ink, inner rect in screen px (x0, y0, x1, y1) or None)
HEADER = dict(rows=range(21, 24), cols=range(6, 26), bg=7, rect=None)
SIGN = dict(rows=range(5, 10), cols=range(20, 27), bg=2, rect=(20 * 8 + 7, 5 * 8 + 7, 20 * 8 + 53, 9 * 8 + 6))
# text: (font, text, left x or None = centred on cx, top y) in screen px
TEXTS = [
    (BOLD, 'PASSWORD', 17 * 8 - 49, None, 22 * 8),           # 49 px, ending at column 16 ...
    (BOLD, 'SCREEN', 18 * 8, None, 22 * 8),                    # ... and 18-25 (column 17's tile is shared)
    (THIN, 'PASSWORD', None, 20 * 8 + 30, 6 * 8 + 1),
    (THIN, 'BOING!', None, 20 * 8 + 30, 8 * 8),
]


def tile_dec(b):
    return [[((b[y*2] >> (7-x)) & 1) | (((b[y*2+1] >> (7-x)) & 1) << 1) | (((b[16+y*2] >> (7-x)) & 1) << 2) | (((b[16+y*2+1] >> (7-x)) & 1) << 3)
             for x in range(8)] for y in range(8)]


def tile_enc(T):
    b = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = T[y][x]; s = 7 - x
            b[y*2] |= (c & 1) << s; b[y*2+1] |= ((c >> 1) & 1) << s; b[16+y*2] |= ((c >> 2) & 1) << s; b[16+y*2+1] |= ((c >> 3) & 1) << s
    return bytes(b)


def render(font, text):
    cols = []
    for i, ch in enumerate(text):
        g = font[ch]
        for x in range(len(g[0])): cols.append([g[y][x] == '#' for y in range(len(g))])
        if i + 1 < len(text): cols.append([False] * len(g))
    return cols


def build(D, bat=None):
    if bat is None:
        b = open(os.path.join(P, 'work', 'r3_9378_bat.bin'), 'rb').read(); bat = [b[2*i] | b[2*i+1] << 8 for i in range(64 * 32)]
    ref = open(os.path.join(P, 'work', 'r3_9378_tiles.bin'), 'rb').read()     # VRAM tiles $6A0-$7AF as on screen
    rt = lambda t: ref[(t - 0x6A0) * 32:(t - 0x6A0) * 32 + 32]
    img = None
    uses = defaultdict(list)
    for i, e in enumerate(bat):
        if i % 64 < 32: uses[e & 0x7FF].append((i // 64, i % 64))      # visible columns only (the screen is 32 wide)
    ink = {}
    for font, text, x0, cx, y0 in TEXTS:
        cols = render(font, text)
        if x0 is None: x0 = cx - len(cols) // 2
        for dx, c in enumerate(cols):
            for dy, on in enumerate(c):
                if on: ink[(x0 + dx, y0 + dy)] = True
    new = {}; rep = []
    for A in (HEADER, SIGN):
        cells = {(r, c) for r in A['rows'] for c in A['cols']}
        for (r, c) in sorted(cells):
            t = bat[r * 64 + c] & 0x7FF
            if t == PLAIN: continue
            T = tile_dec(rt(t))
            for y in range(8):
                for x in range(8):
                    X, Y = c * 8 + x, r * 8 + y
                    inside = A['rect'] is None or (A['rect'][0] <= X <= A['rect'][2] and A['rect'][1] <= Y <= A['rect'][3])
                    if inside and T[y][x] in (1, 3): T[y][x] = A['bg']          # wipe the old lettering
                    if (X, Y) in ink:
                        assert inside; T[y][x] = INK
            enc = tile_enc(T)
            assert all(u in cells for u in uses[t]), ('tile used outside the area', hex(t), uses[t])
            assert new.get(t, enc) == enc, ('shared tile would need two contents', hex(t), (r, c))
            new[t] = enc
    used = {(r, c) for (r, c) in ((Y // 8, X // 8) for (X, Y) in ink)}
    assert all(bat[r * 64 + c] & 0x7FF != PLAIN for r, c in used)
    # every copy of the screen's tiles on the disc (located by tile $6E3, then checked tile by tile)
    # (10011 holds a variant of the screen with the same header but another sign: each area is patched where all of its
    # tiles match)
    groups = {'header': [t for t in new if t < 0x77D], 'sign': [t for t in new if t >= 0x77D]}
    k0 = rt(0x6E3); pt = []; i = D.find(k0)
    while i >= 0:
        for g, ts in groups.items():
            if all(D[i + (t - 0x6E3) * 32:i + (t - 0x6E3) * 32 + 32] == rt(t) for t in ts):
                pt += [(i + (t - 0x6E3) * 32, new[t]) for t in ts]
                rep.append('yellow password screen: %s (%d tiles) patched at sector %d+$%X' % (g, len(ts), i // 2048, i % 2048))
        i = D.find(k0, i + 1)
    assert pt, 'no copy of the yellow screen tiles found'
    return dict(patches=pt, report=rep)
