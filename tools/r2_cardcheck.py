"""Game 2 boot: System Card 3.0 check + English text load (the translation keeps its text in Super RAM).

The boot record (data sector 1) originally loads 8 sectors from sector 2 to $4000 and jumps there. It now loads
CHECK_SECS sectors from CHECK_SECTOR. That program copies its code to $3800, probes Super RAM (bank $68), then:
  * Super RAM there: reads the English store (XSECS sectors from XSECTOR) into banks $68.., then does what the
    boot record did (8 sectors from 2 to $4000, JMP $4000);
  * no Super RAM: shows the English message of game 1's check (r1_cardcheck.message) and stops."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import Asm
import r1_cardcheck

CHECK_SECS = 2
ORIG_BOOT = bytes([0x00, 0x00, 0x02, 0x08])      # sector 2, 8 sectors (-> $4000)
CODE_A = 0x3800


def build(check_sector, xsector, xsecs, xbank=0x68, force_fail=False):
    bat, tiles, _ = r1_cardcheck.message()
    a = Asm(CODE_A)
    n_code = 0x200
    a.tii(0x4000 + 10, CODE_A + 10, n_code - 10)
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
    # English store -> Super RAM (mode 6: banks from xbank through MPR6; MPR6 put back after)
    a.tma('imm', 0x40); a.pha()
    a.label('XL'); a.tii('XARGS', 0x20F8, 8); a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'XL')
    a.pla(); a.tam('imm', 0x40)
    a.label('RD'); a.tii('ARGS', 0x20F8, 8)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'RD')
    a.jmp('abs', 0x4000)
    a.label('NO'); a.txa(); a.sta('abs', 0xDFFF); a.pla(); a.tam('imm', 0x40); a.plp()
    a.label('MSG'); a.sei()
    def reg(r, v): a.lda('imm', r); a.sta('abs', 0x0000); a.lda('imm', v & 0xFF); a.sta('abs', 0x0002); a.lda('imm', v >> 8); a.sta('abs', 0x0003)
    reg(5, 0)
    reg(0, 0x0000); a.lda('imm', 2); a.sta('abs', 0x0000)
    a.lda('imm', 0); a.sta('zp', 0xF8); a.lda('imm', 0x40 + 0x02); a.sta('zp', 0xF9)
    a.ldx('imm', 4)
    a.label('B1'); a.cly()
    a.label('B2'); a.lda('izy', 0xF8); a.sta('abs', 0x0002); a.lda('imm', 1); a.sta('abs', 0x0003)
    a.iny(); a.bne('rel', 'B2'); a.inc('zp', 0xF9); a.dex(); a.bne('rel', 'B1')
    reg(0, 0x1000); a.lda('imm', 2); a.sta('abs', 0x0000)
    a.lda('imm', 0); a.sta('zp', 0xF8); a.lda('imm', 0x46); a.sta('zp', 0xF9)
    a.ldx('imm', len(tiles))
    a.label('T1'); a.cly()
    a.label('T2'); a.lda('izy', 0xF8); a.sta('abs', 0x0002); a.stz('abs', 0x0003); a.iny(); a.cpy('imm', 8); a.bne('rel', 'T2')
    a.ldy('imm', 8)
    a.label('T3'); a.stz('abs', 0x0002); a.stz('abs', 0x0003); a.dey(); a.bne('rel', 'T3')
    a.lda('zp', 0xF8); a.clc(); a.adc('imm', 8); a.sta('zp', 0xF8); a.bcc('rel', 'T4'); a.inc('zp', 0xF9)
    a.label('T4'); a.dex(); a.bne('rel', 'T1')
    a.stz('abs', 0x0400)
    a.stz('abs', 0x0402); a.stz('abs', 0x0403)
    a.stz('abs', 0x0404); a.stz('abs', 0x0405)
    a.lda('imm', 0xFF); a.sta('abs', 0x0404); a.lda('imm', 1); a.sta('abs', 0x0405)
    reg(7, 0); reg(8, 0); reg(9, 0)
    reg(5, 0x0080)
    a.label('HALT'); a.bra('rel', 'HALT')
    a.label('ARGS'); a.db([0x00, 0x40, 0x00, 0x40, ORIG_BOOT[0], ORIG_BOOT[1], ORIG_BOOT[2], 0])    # 16 KB -> $4000
    a.label('XARGS'); a.db([xsecs, 0, xbank, 0, xsector >> 16, (xsector >> 8) & 0xFF, xsector & 0xFF, 6])
    code = bytes(a.assemble())
    assert len(code) <= n_code, len(code)
    img = bytearray(CHECK_SECS * 2048)
    img[:len(code)] = code
    img[0x200:0x600] = bat
    tb = b''.join(tiles); img[0x600:0x600 + len(tb)] = tb
    assert 0x600 + len(tb) <= len(img), len(tb)
    boot = bytes([check_sector >> 16, (check_sector >> 8) & 0xFF, check_sector & 0xFF, CHECK_SECS])
    return bytes(img), boot
