"""PART title cards of game 3: English titles, the game-1 method (tools/r1_parts.py build_mapped).
Each card's picture is read raw from the disc into VRAM; its map (BAT, 32 x 28, run-length [hi][count]+bytes) is in
the scene program. The map is re-laid so the English is centred in the text box, drawn into the card's former text
tiles. Differences from game 1: the card BAT is 32 cells wide; the red field is a 2 x 2-cell pattern (new
tiles keep the pattern under the ink); the text is black with a 1-px yellow edge, like the originals; the map and the tile block are found by searching
the disc for what the VRAM dump shows (work/r3_partmap.py; dumps work/r3part/p<sec>_vram.bin from work/r3_jump.py
DUMP=1 at the card), instead of from a CD-read log.
build(D) -> (patches [(byte offset in data track, bytes)], report lines, preview image)"""
import os, sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(__file__))
import r1_parts as R

P = R.P
# scene program -> English title lines; Japanese in docs/DECISIONS.md (game 3, PART title cards)
CARDS = {
    5154: ['Battle at', 'the Bathhouse'],
    5410: ['Kodachi,', 'the Black Rose'],
    6018: ['Okonomiyaki', 'Ukyo'],
    10178: ['Ryoga', 'the Wanderer'],
    6754: ['The Principal', 'Returns'],
    7298: ['Mousse Attacks!'],
    5858: ['The Love Pills'],
    8002: ['Hiryu Shoten Ha'],
}
BATW = {10178: 64, 8002: 64}        # these two cards' screens use a 64-cell-wide BAT (the card is its left 32 columns)
# map data (disc byte offset after the 3-byte header, format), from work/r3_partmap.py; the 2nd 5154 map is the
# copy in the mosaic program 3202 (found again by build_mapped's copy search)
MAPS = {5154: [(5158 * 2048 + 1716, 'rle')], 5410: [(5415 * 2048 + 1664, 'rle')], 5858: [(5863 * 2048 + 2, 'rle')],
        6018: [(6022 * 2048 + 1042, 'rle')], 10178: [(10182 * 2048 + 1472, 'rle')], 6754: [(6758 * 2048 + 850, 'rle')],
        7298: [(7303 * 2048 + 110, 'rle')], 8002: [(8007 * 2048 + 674, 'rle')]}


def pattern_of(bat):
    """the card's background: a 2 x 2-cell repeating pattern -> {(row parity, column parity): tile}"""
    pat = {}
    for pr in (0, 1):
        for pc in (0, 1):
            ts = [int(bat[r, c]) for r in range(9, 24) for c in range(3, 29) if r % 2 == pr and c % 2 == pc]
            pat[(pr, pc)] = max(set(ts), key=ts.count)
    return pat


def build_card(D, sec, lines, v, patches):
    vb = v.astype('<u2').tobytes()
    W = BATW.get(sec, 32)
    bat = (v[:W * 32].reshape(32, W) & 0x7FF).astype(int)[:, :32]
    pat = pattern_of(bat)
    isbg = lambda r, c: bat[r, c] == pat[(r % 2, c % 2)]
    cnt = {}
    for t in bat[:28, :32].flatten().tolist(): cnt[t] = cnt.get(t, 0) + 1
    # text cells: once-used tiles in the box (rows 10-23, columns 3-28; the PART.n label is rows 7-8)
    cells = {(r, c): int(bat[r, c]) for r in range(10, 24) for c in range(3, 29) if cnt[bat[r, c]] == 1}
    where = {}
    for r in range(28):
        for c in range(32): where.setdefault(int(bat[r, c]), []).append((r, c))
    clear = {t for t, ps in where.items() if t not in pat.values() and t not in cells.values() and len(ps) > 1
             and all(10 <= r < 24 and 3 <= c < 29 for r, c in ps)}
    others = [(r, c) for r in range(10, 24) for c in range(3, 29) if not isbg(r, c) and (r, c) not in cells
              and int(bat[r, c]) not in clear]
    assert not others, ('PART card %d: unexpected cells' % sec, others)
    pool = sorted(set(cells.values()) | clear)
    ts = pool; t0 = ts[0]; probe = vb[t0 * 32:t0 * 32 + 32]; base = None; i = -1; Db = bytes(D)
    while base is None:
        i = Db.find(probe, i + 1)
        if i < 0: raise SystemExit('PART card %d: tiles not found on disc' % sec)
        b2 = i - t0 * 32
        if all(D[b2 + t * 32:b2 + t * 32 + 32] == vb[t * 32:t * 32 + 32] for t in ts): base = b2
    # map(s): this card's and exact copies elsewhere
    o0, f0 = MAPS[sec][0]
    tb = int(bat[0, 0]) - R.map_cells(D, o0, f0, 0)[1][0]
    pos, tiles = R.map_cells(D, o0, f0, tb)
    assert tiles == bat[:28, :32].flatten().tolist(), 'PART card %d: map does not decode to the screen' % sec
    ln = max(p for p, _ in pos) + 1 - o0
    blk = bytes(D[o0 - 3:o0 + ln]); maps = [(o0, f0)]; i = -1
    while True:
        i = Db.find(blk, i + 1)
        if i < 0: break
        if i + 3 != o0: maps.append((i + 3, f0))
    # the map is re-encoded whole (new [hi][count] segments), so any tile fits any cell as long as the new encoding
    # is no longer than the old one
    segok = lambda k, t: True
    old_len = ln
    # box: the text rows, grown with background rows up to 8 rows (rows 10-23)
    r0 = min(r for r, _ in cells); r1 = max(r for r, _ in cells) + 1
    R0, R1 = r0, r1
    while R1 - R0 < 8:
        if R0 > 10: R0 -= 1
        if R1 - R0 < 8 and R1 < 24: R1 += 1
        if R0 <= 10 and R1 >= 24: break
    W = 26 * 8; H = (R1 - R0) * 8
    got = None
    for nfree in range(len(pool), 0, -1):
        fr = R.fit_free(lines, nfree, H, W)              # (leaves >= 2 px margins: room for the edge)
        if not fr: break
        font, size, m = fr
        o = np.zeros_like(m)                                   # 1-px outline (8 neighbours)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1): o |= np.roll(np.roll(m, dy, 0), dx, 1)
        o &= ~m
        any_ = m | o
        ink_cells = [(r, c) for r in range(R0, R1) for c in range(3, 29)
                     if any_[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8].any()]
        avail = list(pool); assign = {}
        # fewest segment changes: the background tiles' segment first, then the rest in order
        bh = (pat[(0, 0)] - tb) >> 8
        avail.sort(key=lambda t: (((t - tb) >> 8) != bh, t))
        for (r, c) in ink_cells:
            k = r * 32 + c
            t = next((t for t in avail if segok(k, t)), None)
            if t is None: break
            assign[(r, c)] = t; avail.remove(t)
        else:
            full = [int(x) for x in bat[:28, :32].flatten()]
            for r in range(10, 24):
                for c in range(3, 29): full[r * 32 + c] = assign.get((r, c), pat[(r % 2, c % 2)])
            enc = rle(full, tb)
            if len(enc) <= old_len: got = (font, size, m, o, assign, enc); break
    if not got: raise SystemExit('PART card %d: %r does not fit its map' % (sec, lines))
    font, size, m, o, assign, enc = got
    newmap = {}
    for r in range(10, 24):
        for c in range(3, 29):
            newmap[(r, c)] = assign.get((r, c), pat[(r % 2, c % 2)])
    for off, fmt in maps:
        patches.append((off, enc))
        assert R.map_cells(bytes(D[:off]) + enc + bytes(D[off + len(enc):off + len(enc) + 16]), off, 'rle', tb)[1] == \
            [newmap.get((k // 32, k % 32), int(bat[k // 32, k % 32])) for k in range(32 * 28)]
    newt = {}
    for (r, c), t in assign.items():
        pt = pat[(r % 2, c % 2)]
        a = R.tile_px(vb[pt * 32:pt * 32 + 32]).copy()
        sl = (slice((r - R0) * 8, (r - R0) * 8 + 8), slice((c - 3) * 8, (c - 3) * 8 + 8))
        a[o[sl]] = OUTLINE; a[m[sl]] = INK
        newt[t] = R.px_tile(a)
    locs = R.tile_locs(D, pool, vb, base)
    for b2 in locs:
        for t, data in newt.items(): patches.append((b2 + t * 32, data))
    pv = np.zeros(((R1 - R0) * 8, 26 * 8), int)
    for r in range(R0, R1):
        for c in range(3, 29):
            t = newmap[(r, c)]
            pv[(r - R0) * 8:(r - R0) * 8 + 8, (c - 3) * 8:(c - 3) * 8 + 8] = R.tile_px(newt.get(t, vb[t * 32:t * 32 + 32]))
    note = 'PART card %d: %s  (%s %d, rows %d-%d, %d of %d text tiles, maps at %s, tiles at sectors %s)' % (
        sec, ' / '.join(lines), font, size, R0, R1 - 1, len(assign), len(pool),
        ', '.join('%d+%d' % (oo // 2048, oo % 2048) for oo, f in maps), ', '.join(str((b2 + pool[0] * 32) // 2048) for b2 in locs))
    return note, pv


def rle(tiles, tb):
    """[hi][count]+bytes segments (count 0 = 256)"""
    out = bytearray(); k = 0
    while k < len(tiles):
        hi = (tiles[k] - tb) >> 8; n = 0
        while k + n < len(tiles) and n < 256 and (tiles[k + n] - tb) >> 8 == hi: n += 1
        out += bytes([hi, n & 0xFF]) + bytes((t - tb) & 0xFF for t in tiles[k:k + n]); k += n
    return bytes(out)


INK, OUTLINE = 0, 1                 # the cards' own text: black (colour 0) with a yellow edge (colour 1)


def build(D):
    patches, rep, prev = [], [], []
    for sec, lines in CARDS.items():
        v = np.frombuffer(open(os.path.join(P, 'work', 'r3part', 'p%d_vram.bin' % sec), 'rb').read(), dtype='<u2')
        note, pv = build_card(D, sec, lines, v, patches)
        rep.append(note); prev.append((sec, pv))
    pal = np.frombuffer(open(os.path.join(P, 'work', 'r3part', 'p5154_pal.bin'), 'rb').read(), '<u2')
    cols = [((c >> 3 & 7) * 36, (c >> 6 & 7) * 36, (c & 7) * 36) for c in pal[:16]]
    H = sum(p.shape[0] + 4 for _, p in prev)
    im = Image.new('RGB', (26 * 8, H), (0, 0, 0)); y = 0
    for _, p in prev:
        rgb = np.array([cols[i] for i in p.flatten()], np.uint8).reshape(p.shape + (3,))
        im.paste(Image.fromarray(rgb), (0, y)); y += p.shape[0] + 4
    return patches, rep, im.resize((im.width * 3, im.height * 3), Image.NEAREST)


if __name__ == '__main__':
    D = bytearray(open(os.path.join(P, 'work', 'r3_data.bin'), 'rb').read())
    p, r, im = build(D)
    print('\n'.join(r)); im.save(os.path.join(P, 'work', 'r3part', 'preview.png'))
