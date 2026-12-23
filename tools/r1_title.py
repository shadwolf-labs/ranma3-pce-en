"""Title screen of game 1 (program 4994, set up at $455F-$45CF): English menu + translation credit.
The menu graphics are compressed on disc, so instead of re-packing them, TITLEFIX (called in place of the
title's JSR $475A at $45C6, i.e. after the title picture is in VRAM, before it fades in) writes new tiles and
BAT entries. Tile data is 1 bit per pixel, expanded when written:
  menu  (palette 3): background colour 1, ink colour 2   -> plane0 = ~ink, plane1 = ink
  small (palette 2): background colour 1, ink colour 3   -> plane0 = $FF,  plane1 = ink
Tiles go to the old menu tiles $26F-$29C and to $2AB-$2FF (not used by the title picture).

data:  tile blocks  [count, mode, vram lo, vram hi, count x (row mask, non-zero rows)] ... 0
       BAT runs     [count, addr lo, addr hi, word lo, word hi, step] ... 0
"""
import os
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BATW = 64                                  # title BAT is 64x64
MENU = [(21, 'START'), (23, 'PASSWORD'), (25, 'BATTLE MODE')]   # (first of the 2 tile rows, text)
MENU_COL = 12
CREDIT = (27, 'Translation by shadwolf-labs')
TILE_RANGES = [[0x26F, 0x29D], [0x2AB, 0x300]]        # [first, end) - each run of tiles stays inside one range
BLANK_MENU = None                           # taken from the title's own BAT (the tile left of the menu)


def render(text, font, size, h, track=0, y=0):
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
    W = int(sum(f.getlength(c) + track for c in text)) + 8
    im = Image.new('1', (W, h), 0); d = ImageDraw.Draw(im); x = 1
    for c in text:
        d.text((x, y), c, font=f, fill=1); x += f.getlength(c) + track
    bb = im.getbbox()
    return im.crop((0, 0, bb[2] + 1, h))


def tiles_of(im, rows):
    """-> list per tile row of lists of 8-byte 1bpp tiles"""
    n = (im.width + 7) // 8
    out = []
    for r in range(rows):
        row = []
        for t in range(n):
            b = bytearray()
            for y in range(8):
                v = 0
                for x in range(8):
                    X = t * 8 + x; Y = r * 8 + y
                    if X < im.width and im.getpixel((X, Y)): v |= 0x80 >> x
                b.append(v)
            row.append(bytes(b))
        out.append(row)
    return out


def build(blank_word=0x3140):
    """-> (data bytes, report, preview image)"""
    ranges = [list(r) for r in TILE_RANGES]
    def take(n):
        for r in ranges:
            if r[1] - r[0] >= n: r[0] += n; return list(range(r[0] - n, r[0]))
        raise SystemExit('title: out of tiles')
    blocks = []; bats = []
    prev = Image.new('RGB', (256, 224), (170, 255, 255))
    for row, text in MENU:
        im = render(text, 'arialbd', 13, 16, track=1, y=1)
        tr = tiles_of(im, 2)
        n = len(tr[0])
        for r in range(2):
            ids = take(n)
            blocks.append((0, ids[0], tr[r]))
            bats.append((n, (row + r) * BATW + MENU_COL, 0x3000 | ids[0], 1))
            if MENU_COL + n < 21:          # clear what is left of the old entries (columns 12-20)
                bats.append((21 - MENU_COL - n, (row + r) * BATW + MENU_COL + n, blank_word, 0))
        for y in range(16):
            for x in range(im.width):
                if im.getpixel((x, y)): prev.putpixel((MENU_COL * 8 + x, row * 8 + y), (136, 136, 255))
    row, text = CREDIT
    im = render(text, 'arial', 9, 8, track=0, y=-1)
    tr = tiles_of(im, 1); n = len(tr[0])
    col = (32 - n) // 2
    ids = take(n)
    blocks.append((1, ids[0], tr[0]))
    bats.append((n, row * BATW + col, 0x2000 | ids[0], 1))
    for y in range(8):
        for x in range(im.width):
            if im.getpixel((x, y)): prev.putpixel((col * 8 + x, row * 8 + y), (36, 36, 109))
    d = bytearray()
    for mode, first, tl in blocks:
        d += bytes([len(tl), mode, (first * 16) & 0xFF, (first * 16) >> 8])
        for t in tl:                      # row mask (bit 7 = row 0) + the non-zero rows
            d.append(sum(0x80 >> y for y in range(8) if t[y])); d += bytes(x for x in t if x)
    d.append(0)
    for cnt, addr, word, step in bats:
        d += bytes([cnt, addr & 0xFF, addr >> 8, word & 0xFF, word >> 8, step])
    d.append(0)
    rep = ['title: %d tile blocks, %d tiles, %d BAT runs, %d data bytes' % (
        len(blocks), sum(len(b[2]) for b in blocks), len(bats), len(d))]
    return bytes(d), rep, prev


def code(a, data_label='TDATA'):
    """emit TITLEFIX into Asm a (caller places the data at data_label)"""
    # TITLEFIX: in place of the title setup's JSR $475A: original call, then restart the frame counter
    a.label('TITLEFIX')
    # write our tiles + map at once (the unpacked title, Japanese menu included, is already on screen: t27 showed
    # the old menu for a few frames before the first vsync rewrite), then the original call
    a.stz('abs', 'TFRM'); a.jsr('abs', 'LOGOT'); a.jsr('abs', 'TWRITE'); a.jsr('abs', 0x475A); a.rts()   # LOGOT/LOGOB: r1_captions
    # TITLEVS: in place of the title loop's JSR $E07B ($45D2): the game draws the menu map from its vsync work a
    # frame or more after the setup, so re-write our tiles + map after each of the first 60 frames
    a.label('TITLEVS')
    a.jsr('abs', 0xE07B)
    a.lda('abs', 'TFRM'); a.cmp('imm', 60); a.bcc('rel', 'TV1'); a.rts()
    a.label('TV1'); a.inc('abs', 'TFRM')
    a.label('TWRITE')
    a.jsr('abs', 'LOGOB')
    a.php(); a.sei()
    a.lda('imm', '<' + data_label); a.sta('abs', 'TGB+1'); a.lda('imm', '>' + data_label); a.sta('abs', 'TGB+2')
    a.label('TBLK'); a.jsr('abs', 'TGB'); a.beq('rel', 'TBATS')
    a.sta('abs', 'TCNT'); a.jsr('abs', 'TGB'); a.sta('abs', 'TMODE')
    a.jsr('abs', 'TMAW')
    a.label('TT'); a.jsr('abs', 'TGB'); a.sta('abs', 'TMSK'); a.ldy('imm', 8)
    a.label('TR'); a.asl('abs', 'TMSK'); a.cla(); a.bcc('rel', 'TR0'); a.jsr('abs', 'TGB')
    a.label('TR0'); a.tax()
    a.lda('abs', 'TMODE'); a.bne('rel', 'TM1'); a.txa(); a.eor('imm', 0xFF); a.bra('rel', 'TM2')
    a.label('TM1'); a.lda('imm', 0xFF)
    a.label('TM2'); a.sta('abs', 0x0002); a.stx('abs', 0x0003)
    a.dey(); a.bne('rel', 'TR')
    a.ldy('imm', 8)
    a.label('TZ'); a.stz('abs', 0x0002); a.stz('abs', 0x0003); a.dey(); a.bne('rel', 'TZ')
    a.dec('abs', 'TCNT'); a.bne('rel', 'TT')
    a.bra('rel', 'TBLK')
    a.label('TBATS'); a.jsr('abs', 'TGB'); a.beq('rel', 'TDONE')
    a.sta('abs', 'TCNT'); a.jsr('abs', 'TMAW')
    a.jsr('abs', 'TGB'); a.sta('abs', 'TWL'); a.jsr('abs', 'TGB'); a.sta('abs', 'TWH'); a.jsr('abs', 'TGB'); a.sta('abs', 'TMODE')
    a.label('TBW'); a.lda('abs', 'TWL'); a.sta('abs', 0x0002); a.lda('abs', 'TWH'); a.sta('abs', 0x0003)
    a.lda('abs', 'TMODE'); a.beq('rel', 'TB2')
    a.inc('abs', 'TWL'); a.bne('rel', 'TB2'); a.inc('abs', 'TWH')
    a.label('TB2'); a.dec('abs', 'TCNT'); a.bne('rel', 'TBW')
    a.bra('rel', 'TBATS')
    a.label('TDONE'); a.plp(); a.rts()
    # set MAWR from the next 2 data bytes, then select VWR
    a.label('TMAW'); a.lda('imm', 0); a.sta('zp', 0xF7); a.sta('abs', 0x0000)
    a.jsr('abs', 'TGB'); a.sta('abs', 0x0002); a.jsr('abs', 'TGB'); a.sta('abs', 0x0003)
    a.lda('imm', 2); a.sta('zp', 0xF7); a.sta('abs', 0x0000); a.rts()
    # next data byte -> A (flags from A)
    a.label('TGB'); a.lda('abs', 0xFFFF); a.pha()
    a.inc('abs', 'TGB+1'); a.bne('rel', 'TG1'); a.inc('abs', 'TGB+2')
    a.label('TG1'); a.pla(); a.rts()
    a.label('TFRM'); a.db([60]); a.label('TMSK'); a.db([0]); a.label('TCNT'); a.db([0]); a.label('TMODE'); a.db([0]); a.label('TWL'); a.db([0]); a.label('TWH'); a.db([0])


if __name__ == '__main__':
    import numpy as np
    v = np.frombuffer(open(os.path.join(P, 'work', 'title_vram.bin'), 'rb').read(), '<u2')
    blank = int(v[21 * 64 + 11])
    d, rep, prev = build(blank)
    print('\n'.join(rep), 'blank word %04X' % blank)
    orig = Image.open(os.path.join(P, 'work', 'title_orig.png')).convert('RGB').resize((256, 224))
    W = Image.new('RGB', (512, 224)); W.paste(orig, (0, 0)); W.paste(prev, (256, 0))
    W.resize((1024, 448), Image.NEAREST).save(os.path.join(P, 'work', 'title_preview.png'))
