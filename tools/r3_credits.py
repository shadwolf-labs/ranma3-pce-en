"""Game 3: the ending credits in English (programs 8386 and 8482: ending variants A and B, same page data).

How the game draws them: 30 pages (table at $6128: text ptr, records ptr, frames). A page's text is a VRAM word address
and full-width SJIS codes, each drawn with the BIOS font into its own 16x16 sprite cell ($5F0D -> $5F2D -> $5F6E ->
JSR $E060 into the glyph buffer $5FC4). Its records place the sprites: [flag (FF = end)] SAT addr, x, y, first
pattern, attributes, pattern step, x advance, [count]; the records pointer points one byte after the flag, which for
the first record is the text's 00 terminator. Pages are shown by JSR $3220 in program order (not table order); after a
page, SAT entries from $3316 on are cleared, so a header line (palette 1/2, e.g. "CAST") stays up while the next pages
start right after it ($3318 keeps those palettes lit).

English: a monospace 8x16 font (Consolas Bold 14), two characters per 16x16 cell. A cell's code is (left char index,
right char index); the glyph routine at $5F6E (its BIOS call and its one custom glyph) is replaced by a 40-byte routine
that copies the two halves from the font table into the glyph buffer. The font (16 rows x the characters used) is
read with the scene's subtitle blob into Super RAM bank $78 (r3_build appends it); the routine maps that bank at $C000
while it copies. Each line becomes one record (MERGE_ROWS), centred.
Page data and records are rewritten in the same region
($61DC-$6F80); the page table and the $3316 values of the program's calls are patched to the new layout.

build() -> dict(patches={sector: [(offset in program, bytes)]}, report, preview)"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import Asm

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PROGS = {8386: dict(nsec=19, shift=0), 8482: dict(nsec=17, shift=1)}   # 8482's code is 1 byte later from $4FA4 on
TABLE = 0x6128; NPAGES = 30
REGION = (0x61DC, 0x6F80)          # page texts + records (end = the last record list's FF, exclusive)
GLYPH = 0x5F6E; GLYPH_END = 0x5FC4  # routine to replace (+shift); the glyph buffer follows
CALLS = (0x4FA3, 0x5181)           # the program's page calls (+shift)
VRAM0, VRAM_CAP = 0x6000, 0x7200   # credit glyph cells: the original pages use up to $7200
SAT0, SAT_CAP = 0x7F00, 0x8000
FONT = ('consolab', 14)
MERGE_ROWS = True                  # one record per row (the page data region is small)
BANK = 0x78                        # the font rides at the end of the scene's subtitle blob (Super RAM bank $78)

# English, per page (table index): rows (sprite y, text, header?). Text in a row: runs separated by 2+ spaces become
# separate records. A header row keeps the original header's palette and stays up for the pages chained after it.
# Readings marked (?) in docs/credits3_draft.md.
PAGES = {
    0: [(128, 'Original Story'), (160, 'Rumiko Takahashi'), (192, "(Serialized in Shogakukan's"), (208, 'Weekly Shonen Sunday)')],
    1: [(144, 'General Director'), (176, 'Hiroshi Minami')],
    2: [(120, 'Producer'), (144, 'Toshiro Tsuchida'), (184, 'Assistant Producer'), (208, 'Hikaru Sato')],
    3: [(96, '- Cast -', 'H'), (160, 'Ranma         Kappei Yamaguchi'), (184, 'Girl Ranma    Megumi Hayashibara')],
    4: [(144, 'Akane         Noriko Hidaka'), (168, 'Nabiki        Minami Takayama'), (192, 'Kasumi        Kikuko Inoue')],
    5: [(160, 'Genma         Kenichi Ogata'), (184, 'Soun          Ryusuke Obayashi')],
    6: [(144, 'Kuno          Hirotaka Suzuoki'), (168, 'Ryoga         Koichi Yamadera'), (192, 'Mousse        Toshihiko Seki')],
    7: [(144, 'Shampoo       Rei Sakuma'), (168, 'Ukyo          Hiromi Tsuru'), (192, 'Kodachi       Saeko Shimazu')],
    8: [(160, 'Cologne       Miyoko Aso')],
    9: [(144, 'Guide          Koichi Yamadera'), (168, 'Principal      Tatsuyuki Jinnai'), (192, 'Gambling King  Takeshi Aono')],
    10: [(160, 'Shinobu Adachi  Momoko Ishi'), (184, 'Toshihiko Nakajima  Rin Mizuhara')],
    11: [(160, 'Happosai      Ichiro Nagai')],
    12: [(96, '- Game Part -', 'H'), (144, 'Supervisor'), (176, 'Takayuki Jingu')],
    13: [(144, 'Programmers (KLON)'), (176, 'Kureaki Takahashi'), (200, 'Kazumi Kobayashi')],
    14: [(144, 'Graphic Designers (KLON)'), (176, 'Kaoru Nagata'), (200, 'Mayumi Sugawara')],
    15: [(96, '- Visual Part -', 'H'), (144, 'Script, Storyboards & Direction'), (176, 'Hiroshi Minami')],
    16: [(136, 'Programmer'), (160, 'Hiroshi Minami'), (192, 'Technical Support'), (216, 'Yukihiro Higuchi')],
    17: [(144, 'Key Animation & In-betweens'), (176, 'Takehiro Fukushima'), (192, '(Micro Creative)')],
    18: [(128, 'Graphic Designers', 'H'), (156, 'Hisaki Takizawa'), (180, 'Takahide Saito'), (204, 'Kairo (XP)'),
         (228, 'Masanori Sakurai (WINDS)'), (252, 'Etoki Minami (FSB)')],
    19: [(120, 'Music (KLON)'), (152, 'Atsuhiro Motoyama'), (176, 'Miyuki Takagi'), (200, 'Kayoko Maeda'),
         (224, 'Taku Iwasaki')],
    20: [(156, 'Kuma-san Team:'), (176, 'Takeo Otsuka    Keiji Nakamura'), (196, 'Mamoru Uematsu  Kayoko Arima'),
         (228, 'M.P.RUN')],
    21: [(120, 'Sound Effects'), (152, 'Atsuhiro Motoyama (KLON)'), (176, 'Hiroshi Iizuka (KLON)'), (208, 'Ongaku Tankentai')],
    22: [(96, 'Opening Theme'), (128, '"Jajauma ni Sasenaide"'), (160, 'Music: Kunio Muramatsu'),
         (184, 'Arrangement: Atsuhiro Motoyama'), (208, 'Lyrics: Yukinojo Mori')],
    23: [(112, 'Recording Support'), (144, 'Omnibus Promotion'), (184, 'Recording Studio'), (216, 'New Japan Studio')],
    24: [(120, 'Special Thanks', 'H'), (152, 'Kitty Film'), (176, 'Yoko Matsushita'), (200, 'Junpei Nakagawa')],
    25: [(136, 'Sound Director'), (168, 'Shigeharu Shiba'), (184, '(Omnibus Promotion)')],
    26: [(144, 'Executive Producer'), (176, 'Yasumasa Shirakura')],
    27: [(152, 'Shogakukan Productions'), (176, 'Takao Suganuma'), (200, 'Hajime Tachihara'), (224, 'Hisashi Senda')],
    28: [(120, 'Sales Promoters'), (152, 'Akio Matsuda'), (176, 'Norihiko Yonesaka'), (200, 'Norihiko Iwamoto'),
         (224, 'Takashi Kikuchi')],
    29: [(144, 'Produced by'), (176, 'Nippon Computer Systems Corp.')],
}


def data(sec):
    D = open(os.path.join(P, 'work', 'r3_data.bin'), 'rb').read()
    return D[sec * 2048:sec * 2048 + PROGS[sec]['nsec'] * 2048]


def parse(p):
    w = lambda a: p[a - 0x4000] | p[a - 0x3FFF] << 8
    pages = []
    for k in range(NPAGES):
        t, r, dur = w(TABLE + 6 * k), w(TABLE + 6 * k + 2), w(TABLE + 6 * k + 4)
        recs = []; a = r - 1
        while p[a - 0x4000] != 0xFF:
            f = [w(a + 1 + 2 * i) for i in range(7)]
            recs.append(dict(sat=f[0], x=f[1], y=f[2], pat=f[3], attr=f[4], step=f[5], adv=f[6], n=p[a + 15 - 0x4000])); a += 16
        pages.append(dict(text=t, recs=r, end=a + 1, dur=dur, vram=w(t), recs_l=recs))
    return pages


def calls(p, shift):
    """[(page, $3316 value, address of the LDA #lo that set it)] in display order"""
    st = {0x3316: (0, None), 0x3317: (0, None), 0x3318: (0, None)}
    f8 = f9 = 0; a = CALLS[0] + shift; out = []; acc = None; acc_at = None
    while a < CALLS[1] + shift:
        o = a - 0x4000; op = p[o]
        if op == 0xA9: acc = p[o + 1]; acc_at = a + 1; a += 2
        elif op == 0x85 and p[o + 1] in (0xF8, 0xF9):
            if p[o + 1] == 0xF8: f8 = acc
            else: f9 = acc
            a += 2
        elif op == 0x8D and (p[o + 1] | p[o + 2] << 8) in st: st[p[o + 1] | p[o + 2] << 8] = (acc, acc_at); a += 3
        elif op == 0x9C and (p[o + 1] | p[o + 2] << 8) in st: st[p[o + 1] | p[o + 2] << 8] = (0, None); a += 3
        elif op == 0x20:
            if p[o + 1:o + 3] == b'\x20\x32':
                assert st[0x3317][0] == 0x7F
                out.append((((f8 | f9 << 8) - TABLE) // 6, st[0x3316][0] | 0x7F00, st[0x3316][1]))
            a += 3
        else: raise ValueError('unexpected opcode %02X at %04X' % (op, a))
    assert sorted(c[0] for c in out) == list(range(NPAGES)), out
    return out


def font_cells(chars):
    """char -> 16 rows of 8 bits (bit 7 = left)"""
    f = ImageFont.truetype(os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts', FONT[0] + '.ttf'), FONT[1])
    asc = f.getmetrics()[0]
    out = {}
    for ch in chars:
        g = Image.new('L', (8, 16), 0)
        if ch != ' ':
            bb = f.getbbox(ch); w = bb[2] - bb[0]
            ImageDraw.Draw(g).text(((8 - w) // 2 - bb[0], 13 - asc), ch, font=f, fill=255)
        a = np.array(g) >= 100
        out[ch] = [int(sum(1 << (7 - x) for x in range(8) if a[y, x])) for y in range(16)]
    return out


def runs(text):
    """[(char position, run)]: the text split at 2+ spaces, each run where it is typed"""
    out = []; pos = 0
    for part in text.split('  '):
        if part.strip(): out.append((pos + len(part) - len(part.lstrip()), part.strip()))
        pos += len(part) + 2
    return out


def layout(pages, order):
    """-> per page: dict(vram, sat0, cells [(l, r)], recs [...]), new $3316 per call, report"""
    chars = sorted({c for rows in PAGES.values() for r in rows for c in r[1]} | {' '})
    idx = {c: i + 1 for i, c in enumerate(chars)}          # index 0 unused (a cell's left code must not be 0)
    new = {}; clear = []; rep = []
    chain_sat, chain_vram = SAT0, VRAM0
    for k, (pg, c3316, at) in enumerate(order):
        orig = pages[pg]
        hdr_pal = [r['attr'] & 0x0F for r in orig['recs_l'] if r['attr'] & 0x0F]
        fresh = orig['recs_l'][0]['sat'] == SAT0
        sat, vram = (SAT0, VRAM0) if fresh else (chain_sat, chain_vram)
        cells = []; recs = []; rowsprites = {}
        hdr_end = None
        two = [runs(r[1]) for r in PAGES[pg] if len(runs(r[1])) == 2]
        col = max(len(rr_[0][1]) for rr_ in two) + 2 if two else None     # the page's second column: 2 after its longest role
        for row in PAGES[pg]:
            y, text = row[0], row[1]; hdr = len(row) > 2
            rr = runs(text)
            if len(rr) == 2: rr = [(0, rr[0][1]), (col, rr[1][1])]
            width = max(p + len(s) for p, s in rr)
            blockw = max(col + len(r_[1][1]) for r_ in two) if len(rr) == 2 else width   # two-column rows: one block
            if MERGE_ROWS:                                   # one record per row: blank cells cost 2 bytes, a record 16
                line = [' '] * width
                for p_, s_ in rr: line[p_:p_ + len(s_)] = s_
                rr = [(0, ''.join(line))]
            x0 = 32 + (256 - 8 * blockw) // 2
            for pos, s in rr:
                if len(s) % 2: s += ' '
                n = len(s) // 2
                first = len(cells)
                for i in range(n): cells.append((idx[s[2 * i]], idx[s[2 * i + 1]]))
                attr = (0x80 | hdr_pal[0]) if hdr else 0x80
                recs.append(dict(sat=sat, x=x0 + 8 * pos, y=y, pat=(vram // 0x20) + 2 * first, attr=attr, step=2, adv=16, n=n))
                sat += 4 * n
                rowsprites[y] = rowsprites.get(y, 0) + n
            if hdr: hdr_end = (sat, vram + 0x40 * len(cells))
        vend = vram + 0x40 * len(cells)
        assert sat <= SAT_CAP and vend <= VRAM_CAP, (pg, hex(sat), hex(vend))
        assert all(v <= 16 for v in rowsprites.values()), (pg, rowsprites)
        if hdr_end: chain_sat, chain_vram = hdr_end
        new[pg] = dict(vram=vram, cells=cells, recs=recs)
        clear.append((at, SAT0 if c3316 == SAT0 else chain_sat))
        rep.append('credits page %2d: %2d cells, %2d sprites, %d records, SAT $%04X-$%04X, VRAM $%04X-$%04X%s' % (
            pg, len(cells), sum(r['n'] for r in recs), len(recs), recs[0]['sat'], sat, vram, vend,
            ', keeps the header' if c3316 != SAT0 else ''))
    return new, clear, chars, rep


def glyph_code(buf, font_at, nch, org=GLYPH, bank=BANK):
    """F9 = left char index, F8 = right; writes 16 rows (right half, left half) into buf (bank: Super RAM bank of the
    font, mapped at $C000 while copying; None = the font is in the program)"""
    a = Asm(org)
    if bank is not None:
        a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('imm', bank); a.tam('imm', 0x40)     # font bank at $C000
    a.lda('imm', font_at & 0xFF); a.sta('zp', 0xFC); a.lda('imm', font_at >> 8); a.sta('zp', 0xFD)
    a.ldx('imm', 0)
    a.label('L')
    a.ldy('zp', 0xF8); a.lda('izy', 0xFC); a.sta('abx', buf); a.inx()
    a.ldy('zp', 0xF9); a.lda('izy', 0xFC); a.sta('abx', buf); a.inx()
    a.clc(); a.lda('zp', 0xFC); a.adc('imm', nch); a.sta('zp', 0xFC); a.bcc('rel', 'N'); a.inc('zp', 0xFD)
    a.label('N'); a.cpx('imm', 0x20); a.bne('rel', 'L')
    if bank is not None: a.pla(); a.tam('imm', 0x40); a.plp()
    a.rts()
    return a.assemble()


def font_table(texts=None):
    """the font (row-major: row r of char index i at r * NCH + i) and NCH; chars = those in texts (default: PAGES)"""
    if texts is None: texts = [r[1] for rows in PAGES.values() for r in rows]
    chars = sorted({c for t in texts for c in t} | {' '})
    nch = len(chars) + 1; fc = font_cells(chars)
    font = bytearray(16 * nch)
    for i, c in enumerate(chars):
        for r in range(16): font[r * nch + i + 1] = fc[c][r]
    return bytes(font), nch


def build(font_at=None):
    """font_at: {program sector: CPU address of the font with bank BANK at $C000} (default: right after a 1-sector blob)"""
    font_at = font_at or {s: 0xC800 for s in PROGS}
    report = []; patches = {}
    p0 = data(8386); pages = parse(p0)
    for sec, cfg in PROGS.items():
        p = data(sec); sh = cfg['shift']
        assert parse(p) == pages, sec                        # same page data in both programs
        order = calls(p, sh)
        new, clear, chars, rep = layout(pages, order)
        font, nch = font_table()
        assert nch == len(chars) + 1
        # region: each page's text + records
        out = bytearray(); ptrs = {}
        for pg in range(NPAGES):
            n = new[pg]; t = REGION[0] + len(out)
            out += bytes([n['vram'] & 0xFF, n['vram'] >> 8])
            for l, r in n['cells']: out += bytes([l, r])
            rp = REGION[0] + len(out) + 1
            for rc in n['recs']:
                out += b'\x00' + b''.join(v.to_bytes(2, 'little') for v in (rc['sat'], rc['x'], rc['y'], rc['pat'], rc['attr'], rc['step'], rc['adv'])) + bytes([rc['n']])
            out += b'\xff'
            ptrs[pg] = (t, rp)
        assert REGION[0] + len(out) <= REGION[1], ('credits data too big', len(out), REGION[1] - REGION[0])
        out += bytes(REGION[1] - REGION[0] - len(out))
        pt = []
        tab = bytearray(p[TABLE - 0x4000:TABLE - 0x4000 + 6 * NPAGES])
        for pg in range(NPAGES):
            tab[6 * pg:6 * pg + 4] = ptrs[pg][0].to_bytes(2, 'little') + ptrs[pg][1].to_bytes(2, 'little')
        pt.append((TABLE - 0x4000, bytes(tab)))
        pt.append((REGION[0] - 0x4000, bytes(out)))
        g = glyph_code(GLYPH_END + sh, font_at[sec], nch)
        assert len(g) <= GLYPH_END - GLYPH, len(g)
        assert p[GLYPH + sh - 0x4000:GLYPH + sh - 0x4000 + 2] == b'\xa5\xf9'
        pt.append((GLYPH + sh - 0x4000, g + bytes([0xEA]) * (GLYPH_END - GLYPH - len(g))))
        for at, v in clear:
            if at is not None:
                assert p[at - 0x4000] in (0x00, 0x10, 0x18, 0x2C, 0x34, 0x6C), hex(at)
                pt.append((at - 0x4000, bytes([v & 0xFF])))
        patches[sec] = pt
        report.append('credits %d: %d chars in the font (%d bytes, bank $%02X at $%04X), page data %d of %d bytes, glyph routine %d bytes' % (
            sec, len(chars), len(font), BANK, font_at[sec], len(out.rstrip(b'\0')), REGION[1] - REGION[0], len(g)))
        if sec == 8386: report += rep
    return dict(patches=patches, report=report, preview=preview(patches[8386], font))


def preview(pt, font):
    """render every page as the game would (from the patched program bytes)"""
    p = bytearray(data(8386))
    for o, b in pt: p[o:o + len(b)] = b
    pages = parse(bytes(p)); order = calls(bytes(p), 0)
    w = lambda a: p[a - 0x4000] | p[a - 0x3FFF] << 8
    nch = None
    # font table geometry from the glyph routine: lda #lo / lda #hi / ... adc #nch
    nch = len(font) // 16
    tiles = Image.new('RGB', (256 * 5, 240 * 6), (40, 10, 0))
    vram = {}; sat = {}
    for k, (pg, c3316, _) in enumerate(order):
        pgd = pages[pg]; a = pgd['text'] + 2; va = pgd['vram']
        while p[a - 0x4000]:
            l, r = p[a - 0x4000], p[a - 0x3FFF]
            img = np.zeros((16, 16), bool)
            for y in range(16):
                for x in range(8):
                    img[y, x] = font[y * nch + l] >> (7 - x) & 1
                    img[y, 8 + x] = font[y * nch + r] >> (7 - x) & 1
            vram[va // 0x20] = img; va += 0x40; a += 2
        for rc in pgd['recs_l']:
            for i in range(rc['n']):
                sat[rc['sat'] + 4 * i] = (rc['x'] + rc['adv'] * i, rc['y'], rc['pat'] + rc['step'] * i, rc['attr'])
        im = Image.new('RGB', (256, 240), (90, 30, 0)); px = im.load()
        for s, (x, y, pat, attr) in sat.items():
            col = (255, 255, 255) if attr & 0x0F == 0 else (255, 230, 120)
            cell = vram.get(pat)
            if cell is None: continue
            for yy in range(16):
                for xx in range(16):
                    X, Y = x - 32 + xx, y - 64 + yy
                    if cell[yy, xx] and 0 <= X < 256 and 0 <= Y < 240: px[X, Y] = col
        ImageDraw.Draw(im).text((2, 2), 'page %d' % pg, fill=(255, 255, 0))
        tiles.paste(im, ((k % 5) * 256, (k // 5) * 240))
        for s in [s for s in sat if s >= c3316]: del sat[s]
    return tiles
