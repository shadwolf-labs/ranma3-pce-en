"""System Card check (the translation needs System Card 3.0 throughout: user decision 2026-12-18).

The disc's boot record (data sector 1) originally loads 16 sectors from sector 4994 to $4000 and jumps there. It
now loads CHECK_SECS sectors from CHECK_SECTOR instead. That program copies its code to $3800, probes Super RAM
(bank $68, two test patterns, old byte put back), and then:
  * Super RAM there (System Card 3.0): does exactly what the boot record did (16 sectors from 4994 to $4000,
    JMP $4000; the memory map the System Card set up is untouched)
  * no Super RAM (older card): shows an English message (pre-drawn tiles) and stops.
force_fail=True builds a test variant whose probe always fails (only 3.0 BIOS files are available here)."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from asm import Asm
from PIL import Image, ImageDraw, ImageFont

CHECK_SECTOR = 11378            # 4 sectors before the opening captions (11382); scene blobs end far below
CHECK_SECS = 2
ORIG_IPL = (0x001382, 16)       # boot record's original load: sector 4994, 16 sectors
CODE_A = 0x3800                 # code runs here (the game load overwrites $4000-$BFFF)
TAIL_A = 0x2D00                 # game 3: the tail that reads the engine over $3080-$3FFF runs here (free at boot)
LINES = ['This English translation', 'requires the Super System', 'Card 3.0 (Super CD-ROM2).', '',
         'Please restart with a', 'Super System Card 3.0.']


def message():
    """-> (BAT tile indices 32x32 bytes, tile bitmaps 8 bytes each; index 0 = blank)"""
    f = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 12)
    im = Image.new('1', (256, 256), 0)
    d = ImageDraw.Draw(im); d.fontmode = '1'
    y0 = 124 - 8 * len(LINES)
    for i, t in enumerate(LINES):
        if not t: continue
        if t.endswith('CD-ROM2).'):         # superscript 2
            t = t.replace('CD-ROM2', 'CD-ROM\u00b2')
        w = d.textlength(t, font=f)
        d.text(((256 - w) // 2, y0 + 16 * i), t, font=f, fill=1)
    tiles = [bytes(8)]; bat = bytearray(1024)
    for ty in range(32):
        for tx in range(32):
            b = bytes(sum((im.getpixel((tx * 8 + x, ty * 8 + y)) and 1) << (7 - x) for x in range(8)) for y in range(8))
            if b not in tiles: tiles.append(b)
            bat[ty * 32 + tx] = tiles.index(b)
    assert len(tiles) < 256, len(tiles)
    return bytes(bat), tiles, im


def build(force_fail=False, check_sector=None, ipl=None, then=None):
    """check_sector / ipl (sector, count): defaults are game 1's; game 3 passes its own (r3_build).
    then (game 3): after the program is read, instead of JMP $4000 copy a tail to TAIL_A and run it there: it reads
    then['args'] (8 CD_READ bytes: the subtitle engine image, which overwrites this code at $3800), puts the
    program's own read arguments back in $F8-$FF (the engine's BOOT looks the program up by them) and jumps to
    then['entry']."""
    check_sector = CHECK_SECTOR if check_sector is None else check_sector
    ipl = ORIG_IPL if ipl is None else ipl
    """-> (CHECK_SECS sectors of program, 4 boot-record bytes for sector 1 offset 0)"""
    bat, tiles, _ = message()
    a = Asm(CODE_A)
    n_code = 0x200                                       # code copied to $3800 (<= 512 bytes)
    a.tii(0x4000 + 10, CODE_A + 10, n_code - 10)         # (this TII + JMP run at $4000 and are 10 bytes)
    a.jmp('abs', 'GO')
    a.label('GO')
    a.php(); a.sei()
    a.tma('imm', 0x40); a.pha(); a.lda('imm', 0x68); a.tam('imm', 0x40)
    a.lda('abs', 0xDFFF); a.tax()
    a.lda('imm', 0x5A); a.sta('abs', 0xDFFF); a.cmp('abs', 0xDFFF); a.bne('rel', 'NO')
    a.lda('imm', 0xA5); a.sta('abs', 0xDFFF); a.cmp('abs', 0xDFFF); a.bne('rel', 'NO')
    a.txa(); a.sta('abs', 0xDFFF)
    a.pla(); a.tam('imm', 0x40); a.plp()
    if force_fail: a.jmp('abs', 'MSG')
    nb = ipl[1] * 2048; assert nb <= 0x8000 + 0x1000
    a.label('RD'); a.tii('ARGS', 0x20F8, 8)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'RD')
    if then is None: a.jmp('abs', 0x4000)
    else:
        t = Asm(TAIL_A)
        t.label('T1'); t.tii('EA', 0x20F8, 8); t.jsr('abs', 0xE009); t.cmp('imm', 0); t.bne('rel', 'T1')
        t.tii('PA', 0x20F8, 8); t.jmp('abs', then['entry'])
        t.label('EA'); t.db(then['args'])
        t.label('PA'); t.db([nb & 0xFF, nb >> 8, 0x00, 0x40, ipl[0] >> 16, (ipl[0] >> 8) & 0xFF, ipl[0] & 0xFF, 0])
        tail = bytes(t.assemble())
        a.tii('TAIL', TAIL_A, len(tail)); a.jmp('abs', TAIL_A)
    a.label('NO'); a.txa(); a.sta('abs', 0xDFFF); a.pla(); a.tam('imm', 0x40); a.plp()
    # ---- message: BAT 32x32 at $0000, tiles at $1000 (tile $100 + index), colour 1 white, BG only ----
    a.label('MSG'); a.sei()
    def reg(r, v): a.lda('imm', r); a.sta('abs', 0x0000); a.lda('imm', v & 0xFF); a.sta('abs', 0x0002); a.lda('imm', v >> 8); a.sta('abs', 0x0003)
    reg(5, 0)                                            # display off, no VDC interrupts
    reg(0, 0x0000); a.lda('imm', 2); a.sta('abs', 0x0000)
    a.lda('imm', 0); a.sta('zp', 0xF8); a.lda('imm', 0x40 + 0x02); a.sta('zp', 0xF9)   # BAT data at $4200
    a.ldx('imm', 4)
    a.label('B1'); a.cly()
    a.label('B2'); a.lda('izy', 0xF8); a.sta('abs', 0x0002); a.lda('imm', 1); a.sta('abs', 0x0003)
    a.iny(); a.bne('rel', 'B2'); a.inc('zp', 0xF9); a.dex(); a.bne('rel', 'B1')
    reg(0, 0x1000); a.lda('imm', 2); a.sta('abs', 0x0000)
    a.lda('imm', 0); a.sta('zp', 0xF8); a.lda('imm', 0x46); a.sta('zp', 0xF9)          # tile data at $4600
    a.ldx('imm', len(tiles))
    a.label('T1'); a.cly()
    a.label('T2'); a.lda('izy', 0xF8); a.sta('abs', 0x0002); a.stz('abs', 0x0003); a.iny(); a.cpy('imm', 8); a.bne('rel', 'T2')
    a.ldy('imm', 8)
    a.label('T3'); a.stz('abs', 0x0002); a.stz('abs', 0x0003); a.dey(); a.bne('rel', 'T3')
    a.lda('zp', 0xF8); a.clc(); a.adc('imm', 8); a.sta('zp', 0xF8); a.bcc('rel', 'T4'); a.inc('zp', 0xF9)
    a.label('T4'); a.dex(); a.bne('rel', 'T1')
    a.stz('abs', 0x0400)                                 # VCE: 5.37 MHz dot clock
    a.stz('abs', 0x0402); a.stz('abs', 0x0403)
    a.stz('abs', 0x0404); a.stz('abs', 0x0405)           # colour 0 black
    a.lda('imm', 0xFF); a.sta('abs', 0x0404); a.lda('imm', 1); a.sta('abs', 0x0405)   # colour 1 white
    reg(7, 0); reg(8, 0); reg(9, 0)                      # no scroll, 32x32 map
    reg(5, 0x0080)                                       # BG on
    a.label('HALT'); a.bra('rel', 'HALT')
    a.label('ARGS'); a.db([nb & 0xFF, nb >> 8, 0x00, 0x40, ipl[0] >> 16, (ipl[0] >> 8) & 0xFF, ipl[0] & 0xFF, 0])
    if then is not None: a.label('TAIL'); a.db(tail)
    code = bytes(a.assemble())
    assert len(code) <= n_code, len(code)
    img = bytearray(CHECK_SECS * 2048)
    img[:len(code)] = code
    img[0x200:0x600] = bat
    tb = b''.join(tiles); img[0x600:0x600 + len(tb)] = tb
    assert 0x600 + len(tb) <= len(img), len(tb)
    boot = bytes([check_sector >> 16, (check_sector >> 8) & 0xFF, check_sector & 0xFF, CHECK_SECS])
    return bytes(img), boot, dict(code=len(code), tiles=len(tiles))


if __name__ == '__main__':
    bat, tiles, im = message()
    im.convert('L').resize((768, 768), Image.NEAREST).save(sys.argv[1] if len(sys.argv) > 1 else 'cardcheck_preview.png')
    print(len(tiles), 'tiles', build()[2])
