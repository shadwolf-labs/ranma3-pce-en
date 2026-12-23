"""Game 1 ending credits in English (programs 10754 = staff, 10914 = cast and songs).

The credits scroll as rows of 16x16 sprites: each row of the program's row table points at a NUL-terminated string
of up to 16 Shift-JIS characters, drawn one 16-px square each with the System Card font (JSR $E060, the call at
$5A0E / $5E56).  English lines are drawn here in a proportional font across the 256-px row and cut into 16-px
chunks; a chunk's code is $F000 + n (high byte $F0-$F3 = Super RAM bank XB+2.., low byte = chunk in the bank).
CHOOK, put in filler bytes of the program that the scene never touches (checked: work/ff_check.py), replaces the
font call: codes >= $F000 copy the 32-byte chunk from Super RAM (mapped at MPR6, interrupts off) into the game's
glyph buffer (FA/FB); others go to the BIOS as before.  The chunk table rides in XDATA (r1_captions), which XLOAD
reads into Super RAM at boot, so it is there when the ending comes.
Rows keep their places in the table (the scroll is timed to the song); strings are rewritten in the program's
string area, overflowing into the filler.
Characters are drawn in pairs (one 32x16 sprite each) from a ring of 64 glyph cells in VRAM, so: every string has an
even length (an odd one shifts the next row by half a sprite - t41), and a pair that is wholly blank is written as
two SKIP codes ($FEFE): SKIP (on the string walker's draw call) only moves the pen, so it uses no glyph cell or
sprite - English rows then need fewer cells than the Japanese ones did."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image, ImageDraw, ImageFont
from asm import Asm

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
FONT = ('arialbd', 13); FONT_SMALL = ('arialbd', 12)
BLANK = b'\x81\x40'
SKIPC = b'\xfe\xfe'                      # full-width space: the BIOS draws an empty square
RING, RING_ROWS = 62, 13                # VRAM ring of 64 glyph cells, less one: each write also blanks the start of the
                                         # next (oldest) cell; pairs, so 62. Rows on screen at once (+1 for safety)
RING_SLOT0 = 14                          # programs with ring14: first SAT entry of the scroll's ring
COL_ROLE, COL_NAME = 10, 116             # cast lines: role and name columns (x on screen)

# sector, string area [start, end), row table, rows, filler [start, end) free for strings + hook, font call site
PROGS = {
    10754: dict(strings=(0x5A67, 0x5E90), table=0x5E90, rows=153, free=(0x6590, 0x7000), site=0x5A0E, walker=0x58FD, ring14=True),
    10914: dict(strings=(0x5EAF, 0x632B), table=0x632B, rows=150, free=(0x6A20, 0x6C00), site=0x5E56, walker=0x5D45),
}
# row -> text; a tuple (role, name) = two columns
STAFF = {
    0: 'Original Story', 3: 'Rumiko Takahashi',
    5: "(Serialized in Shogakukan's", 6: 'Weekly Shonen Sunday)',
    10: 'Producer', 13: 'Toshiro Tsuchida',
    18: 'Director', 21: 'Hiroshi Minami',
    26: 'Assistant Producer', 29: 'Norihiko Yonesaka',
    33: '- Game Part -',
    37: 'Technical Leader', 40: 'Shinji Hamada',
    44: 'Programmers', 47: 'Yukihiro Higuchi', 49: 'Naoya Kawakami',
    54: 'Graphic Designers', 57: 'Masaharu Abe (winds)', 59: 'Kairo', 61: 'Takahide Saito',
    67: '- Visual Part -',
    71: 'Script, Storyboards & Direction', 74: 'Hiroshi Minami',
    80: 'Technical Leader', 83: 'Yukihiro Higuchi',
    87: 'Programmers', 90: 'Hiroshi Minami', 92: 'Naoya Kawakami',
    96: 'Key Animation & In-betweens', 99: 'Takehiro Fukushima', 100: '(Micro Creative)',
    107: 'Graphic Designers', 110: 'Koichiro Kobayashi (winds)', 112: 'Jun Hayashida (winds)', 116: 'M.P.RUN',
    120: 'Takeo Otsuka (Kuma-san Team)', 124: 'FunkyKing Minami', 126: 'AAC PON',
    130: 'Music & Sound Effects', 133: 'Koji Hayama (winds)',
    137: 'Executive Director', 140: 'Yasumasa Shirakura',
}
CAST = {
    0: 'Cast',
    3: ('Ranma', 'Kappei Yamaguchi'), 6: ('Girl Ranma', 'Megumi Hayashibara'), 10: ('Akane', 'Noriko Hidaka'),
    13: ('Nabiki', 'Minami Takayama'), 16: ('Kasumi', 'Kikuko Inoue'), 20: ('Genma', 'Kenichi Ogata'),
    23: ('Soun', 'Ryusuke Obayashi'), 27: ('Kuno', 'Hirotaka Suzuoki'), 30: ('Ryoga', 'Koichi Yamadera'),
    35: ('Shampoo', 'Rei Sakuma'), 38: ('Cologne', 'Miyoko Aso'), 41: ("Shampoo's Dad", ''), 43: ('', 'Banjo Ginga'),
    48: ('Dr. Tofu', 'Yuji Mitsuya'), 51: ('Guide', 'Koichi Yamadera'), 54: ('', 'Koji Tsujitani'),
    58: 'Recording Assistance', 61: 'Omnibus Promotion',
    64: 'Recording Studio', 67: 'New Japan Studio',
    72: 'Opening Theme', 77: 'Jajauma ni Sasenaide', 78: '(Kitty Records)', 80: 'Etsuko Nishio',
    83: 'Lyrics: Yukinojo Mori', 85: 'Music: Kunio Muramatsu', 87: 'Arrangement: Kazuo Shiina',
    92: 'Ending Theme', 96: 'Ranma Da\u2605RANMA', 97: '(Pony Canyon)', 100: 'Ranma-teki Kagekidan Goikkosama',
    103: 'Lyrics: Ranma-teki Kagekidan Bungeibu', 106: 'Music & Arr.: Kenji Kawai',
    111: 'Production Assistance', 114: 'Shonen Sunday', 116: 'Kitty Film', 118: 'Kitty Video',
    123: 'Special Thanks', 126: 'Masayuki Suzuki', 128: 'Hisaki Takizawa', 132: 'Furuno (M.C)',
    135: 'Satoru Nakai (winds)', 137: 'Tomoharu Saito (winds)',
}
TEXT = {10754: STAFF, 10914: CAST}
NEW_ROWS = {10754: {6}, 10914: set()}        # rows blank in the original that get English (a long line split in two)


def _font(fs): return ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % fs[0], fs[1])


def _draw(im, x, text, fs):
    """draw text with its ink starting at x; returns the ink width. A star is drawn by hand (Arial has none)."""
    f = _font(fs); d = ImageDraw.Draw(im)
    asc, desc = f.getmetrics(); y = (16 - asc - desc) // 2
    parts = text.split('\u2605'); X = x
    for k, t in enumerate(parts):
        if t:
            l, _, r, _ = f.getbbox(t); d.text((X - l, y), t, font=f, fill=1); X += r - l + 1
        if k < len(parts) - 1:
            star = ['....#....', '....#....', '...###...', '#########', '.#######.', '..#####..', '..#####..',
                    '.###.###.', '.##...##.', '#.......#']
            for yy, row in enumerate(star):
                for xx, c in enumerate(row):
                    if c == '#': im.putpixel((X + 1 + xx, 3 + yy), 1)
            X += 12
    return X - x


def width(text, fs):
    im = Image.new('1', (600, 16), 0); _draw(im, 8, text, fs)
    bb = im.getbbox(); return bb[2] - bb[0] if bb else 0


def _pairs(x, w):
    """32-px sprite pairs that ink from x to x+w-1 touches"""
    return (x + w - 1) // 32 - x // 32 + 1 if w else 0


def _best(lo, hi, w, want):
    """x in [lo, hi] touching the fewest pairs, then nearest to want"""
    return min(range(lo, hi + 1), key=lambda x: (_pairs(x, w), abs(x - want)))


def line_image(entry):
    """Lines are placed to touch as few 32-px pairs as possible (a centred line moves up to 16 px off centre): the
    glyph ring holds 64 cells and the original songs section already filled it (t41: a newer row overwrote an older
    one still on screen)."""
    im = Image.new('1', (256, 16), 0)
    if isinstance(entry, tuple):
        role, name = entry
        if role: wr = width(role, FONT); _draw(im, _best(4, 20, wr, COL_ROLE), role, FONT)
        if name:
            wn = width(name, FONT); assert COL_NAME + wn <= 252, name
            _draw(im, _best(COL_NAME - 8, 252 - wn, wn, COL_NAME), name, FONT)
    else:
        fs = FONT if width(entry, FONT) <= 248 else FONT_SMALL
        w = width(entry, fs); assert w <= 250, entry
        c = (256 - w) // 2
        _draw(im, _best(max(2, c - 16), min(254 - w, c + 16), w, c), entry, fs)
    return im


def chunk(im, i):
    b = bytearray()
    for y in range(16):
        v = 0
        for x in range(16):
            if im.getpixel((i * 16 + x, y)): v |= 0x8000 >> x
        b += bytes([v >> 8, v & 0xFF])          # BIOS order: left byte first (the game swaps it into VRAM order)
    return bytes(b)


def build(D, xb):
    """D: original data track bytes; xb: Super RAM bank of chunk 0.
    -> (patches [(data offset, bytes)], chunk table bytes, report lines)"""
    table = []; index = {}; patches = []; rep = []
    for sec, pr in PROGS.items():
        base = sec * 2048 - 0x4000
        prog = bytearray(D[sec * 2048:(sec + 7) * 2048])
        def rd(a): return prog[a - 0x4000]
        s0, s1 = pr['strings']; f0, f1 = pr['free']
        blank_ptr = s0 - 1
        assert rd(blank_ptr) == 0
        t = pr['table']
        old = [rd(t + 2 * k) | rd(t + 2 * k + 1) << 8 for k in range(pr['rows'])]
        assert all(s0 - 1 <= p < s1 for p in old) and rd(t + 2 * pr['rows']) == 0 and rd(t + 2 * pr['rows'] + 1) == 0
        assert all(old[k] != blank_ptr for k in TEXT[sec] if k not in NEW_ROWS[sec]), 'English on a row that was blank'
        assert all(old[k] == blank_ptr for k in range(pr['rows']) if k not in TEXT[sec]), \
            'row with Japanese left untranslated: %s' % [k for k in range(pr['rows']) if k not in TEXT[sec] and old[k] != blank_ptr]
        assert set(prog[f0 - 0x4000:f1 - 0x4000]) == {0xFF}
        # hook
        a = Asm(f0)
        a.label('CHOOK')
        a.lda('zp', 0xF9); a.cmp('imm', 0xF0); a.bcs('rel', 'MINE'); a.jmp('abs', 0xE060)
        a.label('MINE')
        a.lda('zp', 0xF8)
        for _ in range(5): a.asl('acc')
        a.sta('abs', 'GT+1')
        a.lda('zp', 0xF8)
        for _ in range(3): a.lsr('acc')
        a.clc(); a.adc('imm', 0xC0); a.sta('abs', 'GT+2')
        a.lda('zp', 0xFA); a.sta('abs', 'GT+3'); a.lda('zp', 0xFB); a.sta('abs', 'GT+4')
        a.lda('zp', 0xF9); a.clc(); a.adc('imm', (xb - 0xF0) & 0xFF); a.tax()
        a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.txa(); a.tam('imm', 0x40)
        a.label('GT'); a.tii(0xC000, 0x0000, 32)
        a.pla(); a.tam('imm', 0x40); a.plp(); a.cla(); a.rts()
        w = pr['walker']
        assert bytes(prog[w - 0x4000:w - 0x4000 + 13]) == bytes([0xB1, 0xAF, 0xF0, prog[w - 0x4000 + 3], 0x85, 0xF9, 0xC8, 0xB1, 0xAF, 0x85, 0xF8, 0xC8, 0x44])
        draw = w + 14 + ((prog[w - 0x4000 + 13] ^ 0x80) - 0x80)
        a.label('SKIP')                         # replaces  INY / BSR draw  after the walker reads a character
        a.iny(); a.lda('zp', 0xF9); a.cmp('imm', SKIPC[0]); a.beq('rel', 'SK'); a.jmp('abs', draw)
        a.label('SK'); a.rts()                  # back to the walker, which moves the pen 16 px
        if pr.get('ring14'):
            # subtitle cards show during this scroll: keep SAT entries 0-13 for them (r1_params.CREDIT_RING). The
            # scroll (VSync handler) moves entries 14-63 only, and the row writer starts a sprite at entry 14 after 63.
            # Before (t30-t41) the cards shared entries with the scroll and rows ended up jumbled for seconds.
            assert bytes(prog[0x597E - 0x4000:0x5982 - 0x4000]) == bytes([0x03, 0x00, 0xA5, 0xAB])
            a.label('WRAP')                     # replaces  ST0 #0 / LDA <$AB  where a new sprite entry is begun
            a.lda('zp', 0xAB); a.cmp('imm', 4 * RING_SLOT0); a.bcs('rel', 'WR1')
            a.lda('imm', 4 * RING_SLOT0); a.sta('zp', 0xAB)
            a.label('WR1'); a.st0('imm', 0); a.lda('zp', 0xAB); a.rts()
        hook = a.assemble(); SK = a.labels['SKIP']
        assert rd(pr['site']) == 0x20 and rd(pr['site'] + 1) == 0x60 and rd(pr['site'] + 2) == 0xE0
        # strings
        strs = {}
        nchunks = 0
        for row, entry in sorted(TEXT[sec].items()):
            im = line_image(entry)
            cs = [chunk(im, i) for i in range(16)]
            while cs and not any(cs[-1]): cs.pop()
            if len(cs) & 1: cs.append(bytes(32))
            sb = bytearray()
            for i, c in enumerate(cs):
                if not any(c):
                    sb += SKIPC if not any(cs[i ^ 1]) else BLANK; continue
                if c not in index: index[c] = len(table); table.append(c)
                n = index[c]; sb += bytes([0xF0 + (n >> 8), n & 0xFF]); nchunks += 1
            strs[row] = bytes(sb) + b'\0'
        # glyph ring: the rows on screen together (12 rows) must not need more than the 64 cells the ring holds
        cells = {r: sum(2 for i in range(0, len(sb) - 1, 4) if sb[i] != SKIPC[0]) for r, sb in strs.items()}
        worst = max(sum(cells.get(k, 0) for k in range(i, i + RING_ROWS)) for i in range(pr['rows']))
        assert worst <= RING, 'credits %d: %d glyph cells on screen at once (ring %d)' % (sec, worst, RING)
        # place: string area first, then the filler after the hook
        areas = [[s0, s1], [f0 + len(hook), f1]]
        ptr = {}
        for row, sb in strs.items():
            for ar in areas:
                if ar[0] + len(sb) <= ar[1]:
                    ptr[row] = ar[0]; prog[ar[0] - 0x4000:ar[0] - 0x4000 + len(sb)] = sb; ar[0] += len(sb); break
            else:
                raise SystemExit('credits %d: no room for row %d' % (sec, row))
        for k in range(pr['rows']):
            p = ptr.get(k, blank_ptr); prog[t - 0x4000 + 2 * k] = p & 0xFF; prog[t - 0x4000 + 2 * k + 1] = p >> 8
        prog[f0 - 0x4000:f0 - 0x4000 + len(hook)] = hook
        prog[pr['site'] - 0x4000 + 1] = f0 & 0xFF; prog[pr['site'] - 0x4000 + 2] = f0 >> 8
        prog[w - 0x4000 + 11:w - 0x4000 + 14] = bytes([0x20, SK & 0xFF, SK >> 8])
        if pr.get('ring14'):
            WR = a.labels['WRAP']; n = 64 - RING_SLOT0
            fix = [(0x597E, [0x03, 0x00, 0xA5, 0xAB], [0x20, WR & 0xFF, WR >> 8, 0xEA]),
                   (0x5696, [0x03, 0x01, 0x13, 0x00, 0x23, 0x08], [0x03, 0x01, 0x13, 4 * RING_SLOT0, 0x23, 0x08]),
                   (0x569E, [0xF3, 0x02, 0x00, 0xE1, 0x56, 0x00, 0x02], [0xF3, 0x02, 0x00, 0xE1, 0x56, (8 * n) & 0xFF, (8 * n) >> 8]),
                   (0x56A5, [0xA2, 0x40], [0xA2, n]),
                   (0x56CD, [0x03, 0x00, 0x13, 0x00, 0x23, 0x08], [0x03, 0x00, 0x13, 4 * RING_SLOT0, 0x23, 0x08]),
                   (0x56D5, [0xE3, 0xE1, 0x56, 0x02, 0x00, 0x00, 0x02], [0xE3, 0xE1, 0x56, 0x02, 0x00, (8 * n) & 0xFF, (8 * n) >> 8])]
            for ad, old_b, new_b in fix:
                assert bytes(prog[ad - 0x4000:ad - 0x4000 + len(old_b)]) == bytes(old_b), hex(ad)
                prog[ad - 0x4000:ad - 0x4000 + len(new_b)] = bytes(new_b)
            rep.append('credits %d: sprite entries 0-%d kept for subtitle cards (scroll ring %d-63)' % (sec, RING_SLOT0 - 1, RING_SLOT0))
        orig = D[sec * 2048:(sec + 7) * 2048]
        for i in range(len(prog)):
            if prog[i] != orig[i]: patches.append((sec * 2048 + i, bytes([prog[i]])))
        rep.append('credits %d: %d rows in English, %d chunks drawn, hook at $%04X (%d bytes), strings: area left %d, filler left %d'
                   % (sec, len(strs), nchunks, f0, len(hook), areas[0][1] - areas[0][0], areas[1][1] - areas[1][0]))
    tab = b''.join(table)
    assert len(table) <= 4 * 256
    rep.append('credits chunk table: %d chunks, %d bytes (Super RAM banks $%02X..)' % (len(table), len(tab), xb))
    return patches, tab, rep


def preview(out):
    """both credit lists as they will scroll: rows of 16 px, blank rows kept"""
    ims = []
    for sec, pr in PROGS.items():
        im = Image.new('RGB', (256, 16 * pr['rows']), (30, 30, 60))
        for row, entry in TEXT[sec].items():
            li = line_image(entry).convert('RGB')
            mask = line_image(entry).convert('L')
            im.paste((255, 255, 255), (0, 16 * row), mask)
        ims.append(im)
    H = max(i.height for i in ims)
    W = Image.new('RGB', (sum(i.width for i in ims) + 16, H), (0, 0, 0)); x = 0
    for i in ims: W.paste(i, (x, 0)); x += i.width + 16
    W.save(out)


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read()
    pt, tab, rep = build(D, 0x72)
    print('\n'.join(rep))
    preview(sys.argv[1] if len(sys.argv) > 1 else os.path.join(P, 'work', 'credits_preview.png'))
