"""Narrow (8x16) English font patch for the mission-briefing renderer of
Macross: Eternal Love Song (PC Engine Super CD-ROM2).

Mission 01 briefing overlay: data-track offsets 0x413000-0x414FFF, loaded at CPU $6000-$7FFF.
Renderer facts (from disassembly):
  $7409 main loop; $741E LDA [$12] / CMP #$FF / BEQ newline; $7424 JSR $7568 (draw 16x16 SJIS glyph)
  $27A7 = x (tiles), $27A8 = y (tile rows), $27A9 = palette, $27AA/B = text pointer,
  $27AC/D = next free VRAM address (tiles, wraps $7A00 -> $2000 via $7486),
  $76E9 = write one 8x8 tile: src [$18] (1bpp, stride 2), dest VRAM <$1A/$1B.
  BAT buffer at $C000 (MPR6), row stride $40 bytes.
New behaviour: a text byte $20-$7F is one narrow letter: 2 tiles (top/bottom), x += 1, ptr += 1.
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from asm import Asm
import mkfont

FONT_TTF = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf'
FIRST, LAST = 0x21, 0x7A          # glyphs stored: '!' .. 'z'
ROW0, NROWS = 1, 14               # glyph rows 1..14 of 16 are stored

def font_bytes():
    chars = [chr(c) for c in range(FIRST, LAST + 1)]
    g = mkfont.render(FONT_TTF, 13, -1, chars)
    out = bytearray()
    for c in chars:
        rows = g[c]
        if c == '_': rows = rows[1:] + [0]          # underscore sits on the last row; lift it 1px
        assert not any(rows[:ROW0]) and not any(rows[ROW0 + NROWS:]), c
        out += bytes(rows[ROW0:ROW0 + NROWS])
    return bytes(out), g

def build_code(org):
    a = Asm(org)
    # ---- hook: replaces JSR $7568 at $7424 ----
    a.label('HOOK')
    a.lda('izp', 0x12)
    a.bmi('rel', 'SJIS')
    a.pla(); a.pla()                       # drop return address: we finish the char ourselves
    a.phx(); a.lda('izp', 0x12)            # (PLA clobbered A) reload the letter
    a.jsr('abs', 'DRAW'); a.plx()
    a.inc('abs', 0x27A7)                   # x += 1 tile
    a.inc('abs', 0x27AA); a.bne('rel', 'P1'); a.inc('abs', 0x27AB)
    a.label('P1')                          # text ptr += 1
    a.clc(); a.lda('abs', 0x27AC); a.adc('imm', 0x20); a.sta('abs', 0x27AC)
    a.lda('abs', 0x27AD); a.adc('imm', 0x00); a.sta('abs', 0x27AD)   # VRAM += 2 tiles
    a.jsr('abs', 0x7486)                   # VRAM wrap check
    a.jmp('abs', 0x7409)                   # next character
    a.label('SJIS')
    a.jmp('abs', 0x7568)
    # ---- DRAW: A = ASCII byte ----
    a.label('DRAW')
    a.pha()
    a.cla(); a.ldx('imm', 0x1F)
    a.label('CLR'); a.sta('abx', 0x2B00); a.dex(); a.bpl('rel', 'CLR')
    a.pla()
    a.cmp('imm', FIRST); a.bcc('rel', 'TILES')          # space/control -> blank
    a.cmp('imm', LAST + 1); a.bcs('rel', 'TILES')       # beyond font -> blank
    a.sec(); a.sbc('imm', FIRST); a.tax()
    a.lda('imm', '<FONT'); a.sta('zp', 0x1A); a.lda('imm', '>FONT'); a.sta('zp', 0x1B)
    a.label('MUL')                                      # ptr += index * NROWS
    a.cpx('imm', 0); a.beq('rel', 'COPY')
    a.clc(); a.lda('zp', 0x1A); a.adc('imm', NROWS); a.sta('zp', 0x1A)
    a.bcc('rel', 'M1'); a.inc('zp', 0x1B)
    a.label('M1'); a.dex(); a.bra('rel', 'MUL')
    a.label('COPY')
    a.cly(); a.ldx('imm', ROW0 * 2)
    a.label('CP'); a.lda('izy', 0x1A); a.sta('abx', 0x2B00)
    a.inx(); a.inx(); a.iny(); a.cpy('imm', NROWS); a.bne('rel', 'CP')
    a.label('TILES')
    a.lda('abs', 0x27AC); a.sta('zp', 0x1A); a.lda('abs', 0x27AD); a.sta('zp', 0x1B)
    a.stz('zp', 0x18); a.lda('imm', 0x2B); a.sta('zp', 0x19)
    a.jsr('abs', 0x76E9)                                # top 8x8 tile
    a.clc(); a.lda('zp', 0x1A); a.adc('imm', 0x10); a.sta('zp', 0x1A)
    a.lda('zp', 0x1B); a.adc('imm', 0); a.sta('zp', 0x1B)
    a.lda('imm', 0x10); a.sta('zp', 0x18)
    a.jsr('abs', 0x76E9)                                # bottom 8x8 tile
    # BAT entry = (VRAM >> 4) | palette << 12
    a.lda('abs', 0x27AC); a.sta('zp', 0x12); a.lda('abs', 0x27AD); a.sta('zp', 0x13)
    a.ldx('imm', 4)
    a.label('SH'); a.lsr('zp', 0x13); a.ror('zp', 0x12); a.dex(); a.bne('rel', 'SH')
    a.lda('abs', 0x27A9); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.asl('acc')
    a.ora('zp', 0x13); a.sta('zp', 0x13)
    # BAT buffer address = $C000 + x*2 + y*64
    a.lda('abs', 0x27A7); a.asl('acc'); a.sta('zp', 0x14); a.stz('zp', 0x15)
    a.lda('abs', 0x27A8); a.sta('zp', 0x1A); a.stz('zp', 0x1B)
    a.ldx('imm', 6)
    a.label('S6'); a.asl('zp', 0x1A); a.rol('zp', 0x1B); a.dex(); a.bne('rel', 'S6')
    a.clc(); a.lda('zp', 0x14); a.adc('zp', 0x1A); a.sta('zp', 0x14)
    a.lda('zp', 0x15); a.adc('zp', 0x1B); a.adc('imm', 0xC0); a.sta('zp', 0x15)
    a.cly(); a.lda('zp', 0x12); a.sta('izy', 0x14); a.iny(); a.lda('zp', 0x13); a.sta('izy', 0x14)
    a.inc('zp', 0x12)                                   # bottom tile index (top is even: no carry)
    a.ldy('imm', 0x40); a.lda('zp', 0x12); a.sta('izy', 0x14); a.iny(); a.lda('zp', 0x13); a.sta('izy', 0x14)
    a.rts()
    a.label('FONT')
    return a

def encode_text(lines):
    """ASCII lines -> renderer bytes: newline = FF FF, end = FF FE."""
    out = b''
    for i, l in enumerate(lines):
        b = l.encode('ascii'); assert all(0x20 <= c <= LAST for c in b), l
        assert len(l) <= 28, (len(l), l)
        out += b + (b'\xff\xff' if i < len(lines) - 1 else b'\xff\xfe')
    return out
