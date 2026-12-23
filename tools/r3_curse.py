"""Game 3: the hidden "this software is cursed" screen (program 10338) in English.

Three strings of 14 full-width characters (at $5903, $5920, $593D; the screen's pointer table at $595A lists them),
drawn one 16x16 cell per character through the glyph routine $588C (BIOS font, JSR $E060, glyph buffer $58E2).
English: as the credits (tools/r3_credits.py): two characters of the 8x16 font per cell, each string centred in its
28 characters; the glyph routine is replaced by the credits' font copier; the font table goes into the program's
unused FF padding at FONT_AT.

build() -> dict(patches=[(offset in program, bytes)], report)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r3_credits as C

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PROG = 10338; NSEC = 22
GLYPH = 0x588C; BUF = 0x58E2
FONT_AT = 0x6800                   # inside the FF run $5984-$6FFF
STRINGS = {
    0x5903: 'This software is cursed!',      # このソフトは呪われているぞ
    0x5920: 'Those who keep playing it',     # このソフトで遊び続けた者は
    0x593D: 'will die before long.....',     # やがて死ぬ・・・・・
}
CELLS = 14


def build():
    D = open(os.path.join(P, 'work', 'r3_data.bin'), 'rb').read()
    p = D[PROG * 2048:(PROG + NSEC) * 2048]
    font, nch = C.font_table(list(STRINGS.values()))
    chars = sorted({c for t in STRINGS.values() for c in t} | {' '})
    idx = {c: i + 1 for i, c in enumerate(chars)}
    pt = []; rep = []
    for a, text in STRINGS.items():
        o = a - 0x4000
        assert p[o + 2 * CELLS] == 0 and all(p[o + i] >= 0x81 for i in range(0, 2 * CELLS, 2)), hex(a)
        assert len(text) <= 2 * CELLS
        line = text.center(2 * CELLS)
        pt.append((o, bytes(b for i in range(CELLS) for b in (idx[line[2 * i]], idx[line[2 * i + 1]]))))
        rep.append('curse screen $%04X: %r' % (a, text))
    assert p[GLYPH - 0x4000:GLYPH - 0x4000 + 4] == b'\xa5\xf9\xc9\xe0'
    g = C.glyph_code(BUF, FONT_AT, nch, org=GLYPH, bank=None)
    assert len(g) <= BUF - GLYPH
    pt.append((GLYPH - 0x4000, g + bytes([0xEA]) * (BUF - GLYPH - len(g))))
    assert set(p[FONT_AT - 0x4000:FONT_AT - 0x4000 + len(font)]) == {0xFF}
    pt.append((FONT_AT - 0x4000, font))
    rep.append('curse screen: font %d chars (%d bytes) at $%04X, glyph routine %d bytes' % (nch - 1, len(font), FONT_AT, len(g)))
    return dict(patches=pt, report=rep)


if __name__ == '__main__':
    print('\n'.join(build()['report']))
