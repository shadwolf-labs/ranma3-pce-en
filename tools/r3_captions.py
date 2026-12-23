"""Game 3: the captions of the opening's second half (program 3330: Happosai's return).

The program draws each caption string (12 full-width SJIS characters) with the BIOS kanji font, one 16x16 sprite cell
per character (plane 0): $5D99 walks the string, $5E18 calls the font (JSR $E060) into its glyph buffer $5E50.
English: each caption is rendered with a proportional font, centred over the same 12 cells and cut into 16x16 chunks.
Cells with ink get codes $F000+n (absent from the BIOS font), empty cells stay the full-width space $8140.
GLYPH (in the T3 image, tools/r3_title.py) replaces the JSR $E060: codes >= $F000 copy chunk n from Super RAM bank
BANK (read there by T3INIT from SECTOR) into the glyph buffer; others go to the BIOS as before.

build() -> dict(patches=[(program offset, bytes)], table=bytes (32 bytes per chunk, BIOS order), report, preview)"""
import os
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PROG = 3330
BASE = 0x4000
CELLS = 12
FONT_SITE = 0x5E18          # JSR $E060
GBUF = 0x5E50
TABLE = 0x3000              # chunk table in work RAM $3000-$35FF (program 3330 never touches $3000-$3FFF; the T3 image
TABLE_END = 0x3600          # is at $3600). (Super RAM bank $7B is NOT free here: the opening's second half uses it.)
SECTOR = 10954              # chunk table on disc (free sectors after the card check)
FONTS = [('arialbd', 12), ('arialbd', 11), ('calibrib', 13), ('calibrib', 12)]

# string address -> English (the table at $6D8F points at these; $6DB7 is shown twice)
CAPS = {
    0x6DB7: "Master...!",                   # お師匠さま・・・
    0x6DD0: "Long time no see!",            # 久しぶりじゃのー
    0x6DE9: "Back then,",                   # あの時
    0x6E02: "leaving me alive",             # トドメをささなんだのが
    0x6E1B: "was your mistake!",            # おまえらの甘さじゃい
    0x6E34: "May you rest in peace...",     # 安らかにお休みください
    0x6E4D: "It's not too late, even now!",  # 今からでも 遅くはない！
    0x6E66: "Beat me,",                     # わしに勝てたら
    0x6E7F: "and this is your reward!",     # ほーびにこれをやろう
}


def prog():
    D = open(os.path.join(P, 'work', 'r3_data.bin'), 'rb').read()
    return D[PROG * 2048:PROG * 2048 + 0xC000]


def render(text):
    """-> 1-bit image CELLS*16 x 16, text centred; the first font that fits"""
    W = CELLS * 16
    for name, size in FONTS:
        f = ImageFont.truetype(os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts', name + '.ttf'), size)
        x0, y0, x1, y1 = f.getbbox(text)
        if x1 - x0 <= W - 2 and y1 - y0 <= 15:
            im = Image.new('L', (W, 16), 0)
            ImageDraw.Draw(im).text(((W - (x1 - x0)) // 2 - x0, (16 - (y1 - y0)) // 2 - y0), text, font=f, fill=255)
            return im.point(lambda v: 255 if v >= 110 else 0), '%s %d' % (name, size)
    raise ValueError('caption too wide: %r' % text)


def build():
    p = prog()
    chunks, index, patches, report = [], {}, [], []
    prev = Image.new('L', (CELLS * 16, 20 * len(CAPS)), 40)
    for k, (addr, text) in enumerate(sorted(CAPS.items())):
        o = addr - BASE
        old = p[o:o + 2 * CELLS + 1]
        assert len(old) == 2 * CELLS + 1 and old[-1] == 0 and all(old[i] >= 0x81 for i in range(0, 2 * CELLS, 2)), hex(addr)
        im, font = render(text)
        prev.paste(im, (0, 20 * k))
        s = b''
        for c in range(CELLS):
            cell = im.crop((16 * c, 0, 16 * c + 16, 16))
            px = cell.load()
            g = bytes(sum(0x80 >> b for b in range(8) if px[h * 8 + b, r]) for r in range(16) for h in range(2))
            if not any(g):
                s += b'\x81\x40'; continue
            if g not in index:
                index[g] = len(chunks); chunks.append(g)
            s += bytes([0xF0, index[g]])
        patches.append((o, s))
        report.append('caption $%04X: %r (%s), %d cells with ink' % (addr, text, font, sum(1 for i in range(0, len(s), 2) if s[i] == 0xF0)))
    assert len(chunks) < 256
    assert p[FONT_SITE - BASE:FONT_SITE - BASE + 3] == b'\x20\x60\xe0'
    assert p[0x5E0E - BASE:0x5E16 - BASE] == bytes([0xA9, GBUF & 0xFF, 0x85, 0xFA, 0xA9, GBUF >> 8, 0x85, 0xFB])
    rows = [r for r in range(16) if any(c[2 * r] or c[2 * r + 1] for c in chunks)]
    r0, r1 = rows[0], rows[-1] + 1
    table = b''.join(c[2 * r0:2 * r1] for c in chunks)
    assert TABLE + len(table) <= TABLE_END, len(table)
    report.append('opening captions: %d chunks, rows %d-%d, %d bytes (sector %d -> $%04X)' % (len(chunks), r0, r1 - 1, len(table), SECTOR, TABLE))
    return dict(patches=patches, table=table, report=report, preview=prev, r0=r0, r1=r1)


def glyph(a, caps):
    """GLYPH, assembled into the T3 image: replaces JSR $E060 at FONT_SITE"""
    r0, r1 = caps['r0'], caps['r1']; SZ = 2 * (r1 - r0)
    a.label('GLYPH')
    a.lda('zp', 0xF9); a.cmp('imm', 0xF0); a.bcs('rel', 'GMINE'); a.jmp('abs', 0xE060)
    a.label('GMINE')
    a.lda('imm', TABLE & 0xFF); a.sta('abs', 'GSRC+1'); a.lda('imm', TABLE >> 8); a.sta('abs', 'GSRC+2')
    a.ldx('zp', 0xF8); a.beq('rel', 'GM2')
    a.label('GM1'); a.lda('abs', 'GSRC+1'); a.clc(); a.adc('imm', SZ); a.sta('abs', 'GSRC+1')
    a.bcc('rel', 'GM3'); a.inc('abs', 'GSRC+2')
    a.label('GM3'); a.dex(); a.bne('rel', 'GM1')
    a.label('GM2')
    a.cla(); a.ldx('imm', 31)
    a.label('GM4'); a.sta('abx', GBUF); a.dex(); a.bpl('rel', 'GM4')
    a.label('GSRC'); a.tii(TABLE, GBUF + 2 * r0, SZ)
    a.cla(); a.rts()


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((CELLS * 16 * 3, 20 * len(CAPS) * 3), Image.NEAREST).save(os.path.join(P, 'work', 'r3_captions_preview.png'))
