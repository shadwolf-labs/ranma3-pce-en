"""Game 3: screens of System Card font text (drawn one 16x16 cell per full-width character through a glyph routine that
calls the BIOS font, JSR $E060) in English. As tools/r3_curse.py: the glyph routine is replaced by the credits' font
copier (tools/r3_credits.glyph_code), each cell then shows two characters of the 8x16 font, and the font table goes
into the program's unused $FF padding. Each line keeps its byte length (2 English characters per former cell).

SCREENS: program -> dict(nsec, glyph, buf, font_at, first, lines)
  first: address of the first line of the string block; lines: the English, one per original line, in order
  ('=' keeps a line of full-width spaces blank). A line's text is padded (or centred, CENTER) to its own width.
build() -> dict(patches={program: [(offset in program, bytes)]}, report)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r3_credits as C

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
CENTER = '^'          # first character of a line: centre it in its width

SCREENS = {
    # the Tendo house room list (program 9282; 14 entries of 8 cells, centred like the original)
    9282: dict(nsec=32, glyph=0x6F7E, buf=0x6FD4, font_at=0x7800, first=0x46E2, lines=[
        '^Entrance', '^Hall & Stairs', '^Toilet', '^Washroom & Bath', '^Futon & Closet', '^Kitchen',
        '^Guest Room', '^Living Room', "^Soun's Room", "^Kasumi's Room", "^Nabiki's Room", "^Akane's Room",
        '^Ranma/Genma Room', '^Tendo Dojo']),
    # the Gambling King's reward after you beat him (program 10658): how to enter the hidden modes
    10658: dict(nsec=6, glyph=0x55AA, buf=0x5600, font_at=0x5980, first=0x5621, lines=[
        'You beat me? Superb!',          # 余を負かすとは見事！
        'Splendid.',                     # あっぱれじゃ。
        'As a reward,',                  # ほうびとして
        'I shall teach you',             # 裏モードの入り方を
        '  the hidden modes.',           # 　　教えてつかわす。
        'There are two.',                # 裏モードは二つある。
        'How they',                      # 二つの違いは
        'differ, I won\'t say.',         # 　あえて説明せぬ。
        'Find out for yourself.',        # 自分で確かめるがよい。
        'The first one',                 # まず、一つめは
        '        is this.',              # 　　　　これじゃ。
        'And the second',                # そして、二つめは
        '          is this.',            # 　　　　　これじゃ。
        '=', '=', '=', '=', '=', '=', '=',
        'For both',                      # いずれの
        'passwords, hold',               # ＰＡＳＳＷＯＲＤも、
        'Down+SELECT while',             # 下＋ＳＥＬＥＣＴを
        'you enter them.',               # 押さえながら入力する
        'Do not',                        # ことを
        '  forget that!',                # 　忘れてはいかんぞ。
        'Now, farewell!',                # では、さらばじゃ！
        '=', '=']),
}


def lines_of(p, first, n):
    """(address, cells) of n consecutive 00-terminated full-width lines from first"""
    out = []; o = first - 0x4000
    for _ in range(n):
        k = o
        while p[k] != 0: k += 2
        assert (k - o) % 2 == 0 and all(p[j] >= 0x81 for j in range(o, k, 2)), hex(0x4000 + o)
        out.append((0x4000 + o, (k - o) // 2)); o = k + 1
    return out


def build(screens=SCREENS):
    D = open(os.path.join(P, 'work', 'r3_data.bin'), 'rb').read()
    patches = {}; rep = []
    for prog, S in screens.items():
        p = D[prog * 2048:(prog + S['nsec']) * 2048]
        texts = [t for t in S['lines'] if t != '=']
        font, nch = C.font_table([t.lstrip(CENTER) for t in texts])
        chars = sorted({c for t in texts for c in t.lstrip(CENTER)} | {' '})
        idx = {c: i + 1 for i, c in enumerate(chars)}
        pt = []
        for (a, cells), t in zip(lines_of(p, S['first'], len(S['lines'])), S['lines']):
            if t == '=':
                assert p[a - 0x4000:a - 0x4000 + 2 * cells] == b'\x81\x40' * cells, ('not a blank line', hex(a)); t = ''
            if t.startswith(CENTER): t = t[1:].center(2 * cells)
            assert len(t) <= 2 * cells, ('line too long', prog, hex(a), t, 2 * cells)
            t = t.ljust(2 * cells)
            pt.append((a - 0x4000, bytes(idx[c] for c in t)))
        g0 = S['glyph'] - 0x4000
        assert p[g0:g0 + 3] == b'\xa5\xf9\xc9', hex(S['glyph'])
        assert p[g0 + 15:g0 + 17] == bytes([S['buf'] & 0xFF, S['buf'] >> 8]), 'glyph buffer (the TII destination)'
        g = C.glyph_code(S['buf'], S['font_at'], nch, org=S['glyph'], bank=None)
        assert len(g) <= S['buf'] - S['glyph']
        pt.append((g0, g + bytes([0xEA]) * (S['buf'] - S['glyph'] - len(g))))
        f0 = S['font_at'] - 0x4000
        assert set(p[f0:f0 + len(font)]) == {0xFF}, ('font space not free', prog)
        pt.append((f0, font))
        patches[prog] = pt
        rep.append('font-text screen %d: %d lines, font %d chars (%d bytes) at $%04X' % (prog, len(S['lines']), nch - 1, len(font), S['font_at']))
    return dict(patches=patches, report=rep)


if __name__ == '__main__':
    print('\n'.join(build()['report']))
