"""Game 3: the password screen's header 密碼的畫面 ("Password Screen") in English.
Program 9986 reads its screen graphics raw from sectors 10018-10047 into VRAM $0800 (CD_READ to VRAM). The header
lies on BG tiles at BAT rows 0-3, columns 9-22 over a key pattern that alternates tiles $520 / $521 ((row+col) even
/ odd). Its cells hold tiles used nowhere else (the few that show the
plain pattern through a shared tile are left alone): they are redrawn as the clean pattern, with "PASSWORD SCREEN" in colour 1 (black, like the
kanji) in a hand-drawn bold 11-pixel font. build(D) -> dict(patches=[(byte offset in the image, 32 bytes)], report)"""
import os
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SECTOR = 10018
FONT = {
 'P': ["####.", "##.##", "##.##", "##.##", "##.##", "####.", "##...", "##...", "##...", "##...", "##..."],
 'A': [".###.", "##.##", "##.##", "##.##", "##.##", "#####", "##.##", "##.##", "##.##", "##.##", "##.##"],
 'S': [".###.", "##.##", "##...", "##...", ".##..", "..##.", "...##", "...##", "...##", "##.##", ".###."],
 'W': ["##...##", "##...##", "##...##", "##...##", "##...##", "##.#.##", "##.#.##", "#######", "###.###", "##...##", "##...##"],
 'O': [".###.", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", ".###."],
 'R': ["####.", "##.##", "##.##", "##.##", "##.##", "####.", "##.#.", "##.##", "##.##", "##.##", "##.##"],
 'D': ["####.", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "##.##", "####."],
 'C': [".###.", "##.##", "##...", "##...", "##...", "##...", "##...", "##...", "##...", "##.##", ".###."],
 'E': ["#####", "##...", "##...", "##...", "##...", "####.", "##...", "##...", "##...", "##...", "#####"],
 'N': ["##..##", "###.##", "###.##", "######", "##.###", "##.###", "##..##", "##..##", "##..##", "##..##", "##..##"],
}
TEXT = 'PASSWORD SCREEN'
ROWS, COLS = range(0, 4), range(9, 23)
TEXT_Y = 6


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


def text_mask():
    cols = []
    for i, ch in enumerate(TEXT):
        if ch == ' ': cols += [[0] * 11] * 4; continue
        g = FONT[ch]
        for x in range(len(g[0])): cols.append([1 if g[y][x] == '#' else 0 for y in range(11)])
        if i + 1 < len(TEXT) and TEXT[i + 1] != ' ': cols.append([0] * 11)
    w = len(cols); W = 8 * len(COLS)
    assert w <= W, w
    x0 = (W - w) // 2
    M = [[0] * W for _ in range(8 * len(ROWS))]
    for x, c in enumerate(cols):
        for y in range(11): M[TEXT_Y + y][x0 + x] = c[y]
    return M, w


def build(D, bat):
    """bat: the 64x32 BAT words as shown on the screen (from a VRAM dump; the map is built by the program)"""
    img = D[SECTOR * 2048:(SECTOR + 30) * 2048]
    off = lambda t: (t * 16 - 0x800) * 2
    pat = {0: tile_dec(img[off(0x520):off(0x520) + 32]), 1: tile_dec(img[off(0x521):off(0x521) + 32])}
    M, w = text_mask()
    pt = []
    for r in ROWS:
        for c in COLS:
            t = bat[r * 64 + c] & 0x7FF
            if sum(1 for e in bat if e & 0x7FF == t) > 1:      # a shared tile: must be the plain pattern, no text
                assert t == (0x520 if (r + c) % 2 == 0 else 0x521), (r, c, hex(t))
                assert not any(M[8*(r-ROWS[0]) + y][8*(c-COLS[0]) + x] for y in range(8) for x in range(8)), (r, c); continue
            T = [row[:] for row in pat[(r + c) % 2]]
            for y in range(8):
                for x in range(8):
                    if M[8*(r-ROWS[0]) + y][8*(c-COLS[0]) + x]: T[y][x] = 1
            pt.append((off(t), tile_enc(T)))
    return dict(patches=pt, report=['password screen header (9986): %r, %d px wide, %d tiles redrawn' % (TEXT, w, len(pt))])
