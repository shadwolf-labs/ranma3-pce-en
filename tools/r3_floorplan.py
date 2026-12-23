"""Game 3: the Old Maid game's floor plan of the Tendo house (program 9282) - its header 天道家平面図 ("Tendo house
floor plan") is 10x2 raw tiles at sector 9340 +$300 (VRAM tiles $718-$721 over $728-$731; 80x16 px, ink colour 0 on
colour 1, underline on pixel row 13). The kanji (rows 0-11) are wiped and "TENDO HOUSE" drawn in a thin 5x9 font
(1-pixel strokes like the original), centred; the underline stays. The 1F / 2F labels are already Latin.
build(D) -> (list of (disc offset, bytes), report line)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from r3_pwyellow import tile_dec, tile_enc

SEC, OFF = 9340, 0x300          # top row of tiles; the bottom row follows 16 tiles later
INK, BG = 0, 1
TEXT, TOP = 'TENDO HOUSE', 2
F = {
 'T': ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
 'E': ["#####", "#....", "#....", "#....", "####.", "#....", "#....", "#....", "#####"],
 'N': ["#...#", "##..#", "##..#", "#.#.#", "#.#.#", "#.#.#", "#..##", "#..##", "#...#"],
 'D': ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
 'O': [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
 'H': ["#...#", "#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#", "#...#"],
 'U': ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
 'S': [".####", "#....", "#....", "#....", ".###.", "....#", "....#", "....#", "####."],
 ' ': ["...", "...", "...", "...", "...", "...", "...", "...", "..."],
}


def build(D):
    o = SEC * 2048 + OFF
    idx = [o + k * 32 for k in range(10)] + [o + (16 + k) * 32 for k in range(10)]
    img = [[0] * 80 for _ in range(16)]
    for k, a in enumerate(idx):
        T = tile_dec(D[a:a + 32])
        for y in range(8):
            for x in range(8): img[y + 8 * (k >= 10)][(k % 10) * 8 + x] = T[y][x]
    assert all(v == INK for v in img[13][:76]), 'underline not where expected'
    for y in range(12):
        img[y] = [BG] * 80
    cols = []
    for i, ch in enumerate(TEXT):
        g = F[ch]
        cols += [[g[y][x] == '#' for y in range(9)] for x in range(len(g[0]))]
        if i + 1 < len(TEXT): cols.append([False] * 9)
    x0 = (76 - len(cols)) // 2
    for x, col in enumerate(cols):
        for y, on in enumerate(col):
            if on: img[TOP + y][x0 + x] = INK
    out = []
    for k, a in enumerate(idx):
        T = [img[y + 8 * (k >= 10)][(k % 10) * 8:(k % 10) * 8 + 8] for y in range(8)]
        out.append((a, tile_enc(T)))
    return out, 'floor-plan header (9340): "%s", %d px wide' % (TEXT, len(cols))
