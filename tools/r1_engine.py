"""Subtitle engine for Ranma 1/2 (game 1, CD-ROM2, original System Card: no Super RAM).

How it gets in (no resident RAM is left by the game, so the hook lives INSIDE the game's own loader):
  * every program reinstalls the CD loader at $2616 (121 bytes) from its own copy at $400A. We rewrite all
    copies on disc with a compact loader of identical behaviour for the only entry ever used (JMP $2616);
    the second entry ($263A, call-and-return) is never used by the game (checked: no JSR/JMP to it).
  * after loading a program whose sector is >= $1400 (all cutscenes; never stages or the title), the
    loader reads ENGINE (1 sector) to $3800 and jumps to BOOT; otherwise JMP $4000 as before.
  * BOOT looks the program up in its scene table; for a subtitled scene it reads that scene's cue blob
    (pre-drawn sprite pictures, 1-4 sectors) into a CD RAM bank the scene never touches, restores the
    loader's ZP/MPR4 state, then JMP $4000. Unknown programs: restore, JMP $4000 (just a little later).
Inside the scene (scene programs are patched ON DISC; addresses come from tools/r1_patch.py):
  * JSR $E012 (CD_PLAY of the voice track) -> JSR PLAYn  (n = which track of the blob)
  * JSR $E07B (vsync wait) in the shot script / main waits -> JSR FRAME  (never the palette-fade loops)
  * JSR $E09F (SAT DMA) -> JSR SPRD (puts our sprites into the SAT before the game's DMA)
FRAME: clock from the BIOS vsync counter $2241, resynced to the CD's real play position (CD_SUBQ).
  It does NOTHING while the display is off ($F3 bits 6/7 clear) -- no drawing, showing or hiding in a black.
  States: wait/render the next card (2 sprites per frame into free VRAM), show at its start, hide at its end.
Pixels: sprite colour 1 = outline (black), colour 3 = ink (white); planes 2/3 empty.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from asm import Asm

Asm.OPS.update({('CMP', 'izy'): 0xD1, ('LDA', 'izy'): 0xB1, ('CMP', 'abx'): 0xDD, ('CMP', 'aby'): 0xD9,
                ('LDX', 'aby'): 0xBE, ('ADC', 'aby'): 0x79, ('ADC', 'abx'): 0x7D, ('EOR', 'imm'): 0x49,
                ('AND', 'abs'): 0x2D, ('CPY', 'abs'): 0xCC, ('CPX', 'abs'): 0xEC, ('SBC', 'izy'): 0xF1,
                ('SBC', 'aby'): 0xF9, ('LDA', 'zpx'): 0xB5, ('STA', 'zpx'): 0x95, ('LDY', 'aby'): 0xBE + 0,
                ('ST0', 'imm'): 0x03, ('ST1', 'imm'): 0x13, ('ST2', 'imm'): 0x23, ('NOP', 'imp'): 0xEA,
                ('CMP', 'zp'): 0xC5, ('ADC', 'izy'): 0x71, ('STZ', 'zpx'): 0x74, ('DEC', 'abx'): 0xDE,
                ('ROR', 'abs'): 0x6E, ('ROL', 'abs'): 0x2E, ('ROR', 'acc'): 0x6A, ('ROL', 'acc'): 0x2A, ('CLI', 'imp'): 0x58})
del Asm.OPS[('LDY', 'aby')]
Asm.OPS[('JMP', 'iax')] = 0x7C; Asm.SIZE['iax'] = 3

LOADER = 0x2616
# Work RAM image read by the loader for every cutscene program (IMG_LEN bytes to IMG), memory map:
#   $3080-$31FF  scene table (BOOT only)          | after BOOT: WIN (ADPCM mode, <= 8 + 76*14 = 1072 bytes, to $34AF)
#   $3200-$34AF  BOOT (runs once, before JMP $4000) |          or PBUF (bank modes, private-SAT save buffer, 512 bytes)
#   $34B0-$35EF  scratch (sprite rows, SAT entries, ZP save; HDR at boot)
#   $35F0-$3EFF  engine body ("resident" mode)
#   $3F00-$3FFF  STUB: the hooks the patched programs call + all engine variables
# Eight cutscene programs copy their own code library to $2F00-$3EFF when they start (TII from their banks), so
# for them the resident body is lost: those scenes use "banked" mode (System Card 3.0 only, like their Super RAM
# subtitle data): the body, assembled for $A000, sits in Super RAM bank ENGB and the stub maps it at MPR5 for
# each call, interrupts off (CD_SUBQ, which needs them, is called through the stub with MPR5 restored).
# $3F00-$3FFF is never written by any cutscene program (surveys of all 46).
IMG = 0x3080
IMG_LEN = 0x4000 - IMG
SCN_A = 0x3080; BOOT_A = 0x3200; BODY_A = 0x35F0; STUB = 0x3F00
ENGINE = BOOT_A                 # the loader jumps here
ENGINE_LEN = STUB - BODY_A      # room for the resident body
BANKED = 0xA000                 # banked body address (MPR5) and bank
ENGB = 0x6A
RES_SECS = (IMG_LEN + 2047) // 2048
BNK_SECS = 2
ENGINE_SECS = RES_SECS + BNK_SECS   # sectors: resident image, then the banked body
PBUF = 0x3080                   # private SAT save buffer (resident bank mode): low bytes, high bytes +256
WIN = 0x3080
WIN_LEN = 8 + 76 * 14           # ADPCM card window: $3080-$34AF
# scratch per mode: (SPRB, HB, MB, SATE, TMPZ, T0, PBUF)
SCR_RES = dict(SPRB=0x34B0, HB=0x34F4, MB=0x3534, SATE=0x3574, TMPZ=0x35E4, T0=0x35EC, PBUF=PBUF)
SCR_BNK = dict(SPRB=0xB400, HB=0xB444, MB=0xB484, SATE=0xB4C4, TMPZ=0xB534, T0=0xB53C, PBUF=0xB600)
ENGINE_SECTOR = 11234           # first of the 150 empty sectors at the end of the data track
CAPTION_SECTOR = 11382          # opening captions: chunk table + glyph hook (2 sectors, read as bytes to CAPTION_ADDR)
XDATA_SECTOR = 11356            # program 4994's extra data (caption chunk table, title logo): XDATA_SECS sectors read
XDATA_SECS = 22                 # (up to the card check) into System Card 3.0 Super RAM banks XDATA_BANK.. by XLOAD (r1_captions) at its start
XDATA_BANK = 0x70               # (the engine uses $68-$6A); +0 captions, +1 title logo, +2.. ending credits
CAPTION_ADDR = 0x3080           # work RAM $3080-$3FFF is never used while program 4994 (opening/title) runs
CAPTION_LEN = 0x1000 - 0x80
FPS = 59.826                    # PC Engine vsync rate (262 lines x 455 dots / 7.159 MHz)
SPF = 2                         # sprites rendered per frame
LEAD = 64                       # frames before a card's start when its drawing may begin (r1_params.LEAD_S)
RSYNC_EVERY = 64                # frames between CD_SUBQ resyncs (while not drawing)
SUBQ_BUSY_CHECK = False         # set by r3_engine (game 3): no CD_SUBQ while the drive is busy
LEAVE_STOP = None               # game 3: once synced, the drive busy on 3 resync tries in a row = the game cut our
                                # track off without CD_PLAY (9250: 'yes' -> the card game's music, drive left busy):
                                # take the card down and stop. And resync on the first frame after a black.
SCN_SPLIT = False               # set by r3_engine (game 3): scene table as 6 columns (BOOT's 8-bit index reaches
                                # 42 entries of 6 bytes only; game 3 has more scenes)
SCN_N = [0]                     # scene count (split table: column k starts at SCN + k * (count + 1))

# loader variants: (arg save FC,FD,FE,F8; 8-byte ZP save; MPR4 save)
VARIANTS = {'stage': (0x2FE4, 0x2FE8, 0x2FF0), 'title': (0x269D, 0x26A1, 0x26A9), 'other': (0x2E31, 0x2E35, 0x2E3D)}


_lb = [0]
def lb(a, cond, target):
    """long conditional branch: inverted short branch over a JMP"""
    inv = {'beq': 'bne', 'bne': 'beq', 'bcc': 'bcs', 'bcs': 'bcc', 'bmi': 'bpl', 'bpl': 'bmi'}
    if cond == 'bra': a.jmp('abs', target); return
    _lb[0] += 1; n = '_LB%d' % _lb[0]
    getattr(a, inv[cond])('rel', n); a.jmp('abs', target); a.label(n)


def loader(variant):
    """121 bytes for $2616-$268E (padded with the original's trailing bytes length)."""
    a4, b8, m4 = VARIANTS[variant]
    a = Asm(LOADER)
    a.tii(0x20FC, a4, 3)
    a.lda('zp', 0xF8); a.sta('abs', a4 + 3)
    a.jsr('abs', 'SAVE')
    a.label('L1'); a.jsr('abs', 'REST')
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'L1')
    a.jsr('abs', 'REST')
    a.lda('zp', 0xFD); a.cmp('imm', 0x14); a.bcc('rel', 'GO')
    a.label('L2'); a.tii('CONST', 0x20F8, 8)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'L2')
    a.jmp('abs', ENGINE)
    a.label('GO'); a.jmp('abs', 0x4000)
    # CAPL: program 4994 (opening + title) jumps here right after installing this loader (its JMP $4083 at $4007
    # is patched), however it was started (System Card boot or a program load): read the caption image (chunk
    # table + glyph hook) into work RAM, with ZP F8-FF and MPR4 kept, then continue at $4083
    a.label('CAPL'); a.jsr('abs', 'SAVE')
    a.label('L3'); a.tii('CONST2', 0x20F8, 8)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'L3')
    a.jsr('abs', 'REST'); a.jmp('abs', CAPTION_ADDR)     # XLOAD (first thing in the caption image), then $4083
    a.label('SAVE'); a.tii(0x20F8, b8, 8); a.tma('imm', 0x10); a.sta('abs', m4); a.rts()
    a.label('REST'); a.tii(b8, 0x20F8, 8); a.lda('abs', m4); a.tam('imm', 0x10); a.rts()
    # CD_READ args: IMG_LEN bytes to IMG (mode 0 = address, length in bytes)
    a.label('CONST'); a.db([IMG_LEN & 0xFF, IMG_LEN >> 8, IMG & 0xFF, IMG >> 8, ENGINE_SECTOR >> 16,
                             (ENGINE_SECTOR >> 8) & 0xFF, ENGINE_SECTOR & 0xFF, 0])
    # CD_READ mode 0 = to an address, length in bytes (F8/F9)
    a.label('CONST2'); a.db([CAPTION_LEN & 0xFF, CAPTION_LEN >> 8, CAPTION_ADDR & 0xFF, CAPTION_ADDR >> 8,
                             CAPTION_SECTOR >> 16, (CAPTION_SECTOR >> 8) & 0xFF, CAPTION_SECTOR & 0xFF, 0])
    code = a.assemble()
    assert len(code) <= 0x79, len(code)
    return code + bytes(0x79 - len(code)), a.labels


def _body(a, zp):
    """the engine routines (resident at BODY_A or banked at BANKED; scratch addresses are equates)"""
    # map / unmap the blob bank at $C000 (MPR6); interrupts off while mapped
    a.label('MAPB'); a.php(); a.pla(); a.sta('abs', 'TMP'); a.sei()
    a.tma('imm', 0x40); a.sta('abs', 'SAVM'); a.tma('imm', 0x80); a.sta('abs', 'SAV7')
    a.lda('abs', 'BANK'); a.tam('imm', 0x40); a.inc('acc'); a.tam('imm', 0x80); a.rts()
    # BANK+1 is mapped at $E000 too (interrupts are off and no BIOS call is made while mapped), so a
    # Super RAM blob may run over 8 KB into the next bank: blob addresses $C000-$FFFF
    # (restores only the interrupt flag: the carry from ELGE must survive)
    a.label('UNMB'); a.lda('abs', 'SAV7'); a.tam('imm', 0x80); a.lda('abs', 'SAVM'); a.tam('imm', 0x40); a.lda('abs', 'TMP'); a.and_('imm', 0x04); a.bne('rel', 'UNM1')
    a.cli()
    a.label('UNM1'); a.rts()

    # ADRD: AD_READ A bytes (< 256) from ADPCM NA to WIN (ZP F8-FF kept)
    a.label('ADRD'); a.stz('abs', 'TH'); a.sta('abs', 'TL')
    a.label('ADR2')
    a.tii(0x20F8, 'TMPZ', 8)
    a.lda('abs', 'TL'); a.sta('zp', 0xF8); a.lda('abs', 'TH'); a.sta('zp', 0xF9)
    a.lda('imm', WIN & 0xFF); a.sta('zp', 0xFA); a.lda('imm', WIN >> 8); a.sta('zp', 0xFB)
    a.lda('abs', 'NAL'); a.sta('zp', 0xFC); a.lda('abs', 'NAH'); a.sta('zp', 0xFD); a.stz('zp', 0xFF)
    a.jsr('abs', 0xE036)
    a.tii('TMPZ', 0x20F8, 8)
    a.rts()
    # LDW: fetch the card at NA into WIN (6-byte head first for its size), NP := WIN
    a.label('LDW')
    # always the whole window: a card's size (with a sprite snapshot) is only known once it is read
    a.lda('imm', WIN_LEN & 0xFF); a.sta('abs', 'TL'); a.lda('imm', WIN_LEN >> 8); a.sta('abs', 'TH'); a.jsr('abs', 'ADR2')
    a.lda('imm', WIN & 0xFF); a.sta('abs', 'NPL'); a.lda('imm', WIN >> 8); a.sta('abs', 'NPH')
    a.rts()
    # SKL: T2/T3 := length of the shown card's sprite snapshot list (1 + 9*count after its entries; 0 if none)
    a.label('SKL')
    a.stz('abs', 'T2'); a.stz('abs', 'T3')
    a.lda('abs', 'SNP'); a.beq('rel', 'SK9')
    a.lda('zp', zp); a.pha(); a.lda('zp', zp + 1); a.pha()
    a.lda('abs', 'SATN'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('imm', 8)
    a.clc(); a.adc('abs', 'CPL'); a.sta('zp', zp); a.lda('abs', 'CPH'); a.adc('imm', 0); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB'); a.lda('izp', zp); a.sta('abs', 'T0'); a.jsr('abs', 'UNMB')
    a.pla(); a.sta('zp', zp + 1); a.pla(); a.sta('zp', zp)
    a.lda('abs', 'T0')
    for _ in range(3): a.asl('acc'); a.rol('abs', 'T3')
    a.sec(); a.adc('abs', 'T0'); a.sta('abs', 'T2'); a.bcc('rel', 'SK9'); a.inc('abs', 'T3')      # 9*count + 1
    a.label('SK9'); a.rts()
    # CLEN: TL/TH := 8 + 76*A  (size of a card with A sprites, ADPCM layout)
    a.label('CLEN')
    a.tax(); a.lda('imm', 8); a.sta('abs', 'TL'); a.stz('abs', 'TH')
    a.label('CL1'); a.cpx('imm', 0); a.beq('rel', 'CL2')
    a.lda('abs', 'TL'); a.clc(); a.adc('imm', 76); a.sta('abs', 'TL'); a.bcc('rel', 'CL3'); a.inc('abs', 'TH')
    a.label('CL3'); a.dex(); a.bra('rel', 'CL1')
    a.label('CL2'); a.rts()

    # ================= track start (stub PLAYn: JSR $E012 replaced) =================
    a.label('V_PLY')                                  # A = which track of the blob (from the stub's PLAYn)
    a.ldx('abs', 'BANK'); a.cpx('imm', 0xFF); a.beq('rel', 'PLX')
    a.sta('abs', 'TRK'); a.tax()
    a.lda('abx', 'TABL'); a.sta('abs', 'NPL'); a.sta('abs', 'NAL'); a.lda('abx', 'TABH'); a.sta('abs', 'NPH'); a.sta('abs', 'NAH')
    a.lda('abs', 'ADM'); a.beq('rel', 'PL0'); a.jsr('abs', 'LDW')
    a.label('PL0')
    a.stz('abs', 'RDY'); a.stz('abs', 'SPI')
    a.stz('abs', 'ELL'); a.lda('imm', 0x80); a.sta('abs', 'ELH')   # 'not started' until CD_SUBQ finds our track
    a.stz('abs', 'SYNC')
    if LEAVE_STOP is not None: a.stz('abs', 'BSYC')
    a.lda('abs', 0x2241); a.sta('abs', 'LAST')
    a.stz('abs', 'RSC')
    a.lda('abs', 'VIS'); a.beq('rel', 'PL1')
    a.jsr('abs', 'HIDE')
    a.label('PL1')
    a.lda('imm', 1); a.sta('abs', 'STATE')
    a.label('PLX'); a.rts()

    # ================= FADEV: replaces JSR $E07B in the palette-fade loops =================
    # only takes a visible card down (a fade = the shot is ending: the card must not ride through it)
    a.label('V_FAD')
    a.jsr('abs', 'PENDS')
    a.lda('abs', 'STATE'); a.beq('rel', 'FV1'); a.lda('abs', 'VIS'); a.beq('rel', 'FV1')
    a.jsr('abs', 'HIDE')
    a.label('FV1'); a.rts()

    # ================= SPRD: replaces JSR $E09F =================
    a.label('V_SPR')
    a.lda('abs', 'VIS'); a.beq('rel', 'SP1'); a.lda('abs', 'PSH'); a.bne('rel', 'SP2')
    a.jsr('abs', 'SATW')
    a.label('SP1')
    a.rts()
    # card with a private table: the game is about to DMA its own table, so that table is valid now: copy it into
    # the private one + our entries (SLOT bit 7 = copy), DMA from it, tell the stub to skip the game's DMA call
    a.label('SP2')                                    # (COPYW is in the body: fine in ADPCM mode too)
    a.lda('abs', 'SLOT'); a.pha(); a.ora('imm', 0x80); a.sta('abs', 'SLOT')
    a.jsr('abs', 'PSET'); a.pla(); a.sta('abs', 'SLOT'); a.lda('imm', 1); a.sta('abs', 'SKP'); a.rts()

    # ================= FRAME: replaces JSR $E07B =================
    a.label('V_FRM')
    a.lda('zp', zp); a.pha(); a.lda('zp', zp + 1); a.pha()
    a.jsr('abs', 'PENDS')
    a.lda('abs', 'STATE'); lb(a, 'beq', 'FX')
    # clock
    a.lda('abs', 0x2241); a.tax(); a.sec(); a.sbc('abs', 'LAST'); a.stx('abs', 'LAST')
    a.clc(); a.adc('abs', 'ELL'); a.sta('abs', 'ELL'); a.bcc('rel', 'F1'); a.inc('abs', 'ELH')
    a.label('F1')
    # display off = a black: touch nothing
    if LEAVE_STOP is None:
        a.lda('zp', 0xF3); a.and_('imm', 0xC0); a.cmp('imm', 0xC0); lb(a, 'bne', 'FX')
    else:
        a.lda('zp', 0xF3); a.and_('imm', 0xC0); a.cmp('imm', 0xC0); a.beq('rel', 'F1V')
        a.stz('abs', 'RSC'); lb(a, 'bra', 'FX')
        a.label('F1V')
    # resync to the CD position every RSYNC_EVERY frames (not while a card is half drawn)
    a.lda('abs', 'RSC'); a.bne('rel', 'F2')
    a.lda('abs', 'SPI'); a.bne('rel', 'F3')
    a.jsr('abs', 'RSYNC')
    a.lda('imm', 6); a.ldx('abs', 'SYNC'); a.beq('rel', 'F2a')
    if LEAVE_STOP is not None: a.ldx('abs', 'BSYC'); a.bne('rel', 'F2a')
    a.lda('imm', RSYNC_EVERY)
    a.label('F2a'); a.sta('abs', 'RSC')
    a.bra('rel', 'F3')
    a.label('F2'); a.dec('abs', 'RSC')
    a.label('F3')
    a.lda('abs', 'ELH'); lb(a, 'bmi', 'FX')            # audio not started yet
    # visible card over?
    a.lda('abs', 'VIS'); a.beq('rel', 'F4')
    a.lda('abs', 'CPL'); a.sta('zp', zp); a.lda('abs', 'CPH'); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB')
    a.ldy('imm', 1); a.jsr('abs', 'ELGE')                # EL >= end ?
    a.jsr('abs', 'UNMB')
    a.bcc('rel', 'F4')
    a.jsr('abs', 'HIDE')
    a.label('F4')
    # next card
    a.lda('abs', 'NPL'); a.sta('zp', zp); a.lda('abs', 'NPH'); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB')
    a.ldy('imm', 1); a.lda('izy', zp); a.cmp('imm', 0xFF); a.bne('rel', 'F5')
    a.jsr('abs', 'UNMB'); lb(a, 'bra', 'FX')            # no more cards
    a.label('F5')
    a.lda('abs', 'RDY'); a.bne('rel', 'F6')
    # draw only from LEAD frames before the card's start (keeps the VRAM it needs free for a short time only)
    a.lda('abs', 'ELL'); a.pha(); a.lda('abs', 'ELH'); a.pha()
    a.lda('abs', 'ELL'); a.clc(); a.adc('imm', LEAD); a.sta('abs', 'ELL'); a.bcc('rel', 'F5a'); a.inc('abs', 'ELH')
    a.label('F5a'); a.ldy('imm', 0); a.jsr('abs', 'ELGE')
    a.pla(); a.sta('abs', 'ELH'); a.pla(); a.sta('abs', 'ELL')
    a.jsr('abs', 'UNMB')
    lb(a, 'bcc', 'FX')
    a.jsr('abs', 'DRAW'); lb(a, 'bra', 'FX')
    a.label('F6')
    a.ldy('imm', 0); a.jsr('abs', 'ELGE')                # EL >= start ?
    a.jsr('abs', 'UNMB')
    lb(a, 'bcc', 'FX')
    a.lda('abs', 'VIS'); a.beq('rel', 'F7'); a.jsr('abs', 'HIDE')
    a.label('F7')
    a.jsr('abs', 'SHOW')
    a.label('FX')
    a.pla(); a.sta('zp', zp + 1); a.pla(); a.sta('zp', zp)
    a.rts()

    # ELGE: C=1 if EL >= 16-bit word at ([zp] + 2*Y)   (bank mapped)
    a.label('ELGE')
    a.tya(); a.asl('acc'); a.tay()
    a.lda('abs', 'ELL'); a.cmp('izy', zp); a.iny()
    a.lda('abs', 'ELH'); a.sbc('izy', zp)
    a.rts()

    # ---- card layout in the blob (at [NP]):  start(2) end(2) nspr(1) SAT slot(1) private SAT VRAM address(2, 0 = none)
    #      then nspr x [vram addr(2), sat x(2), sat y(2), data offset(2)]  (data: 128 bytes) ----
    # DRAW: render SPF sprites of the next card; RDY=1 when all are in VRAM
    a.label('DRAW')
    # a hidden card's borrowed VRAM is put back at the next frame hook (PENDS): draw nothing until then - this card's
    # saves would overwrite the buffers that put-back reads (cards k and k+2 share a buffer half; t41: 8258's first
    # card put back the third card's saved graphics, a band on Ranma's trousers for the rest of the scene)
    a.lda('abs', 'RPH'); a.beq('rel', 'DR0'); a.rts()
    a.label('DR0')
    a.lda('imm', SPF); a.sta('abs', 'MUL')
    a.label('DR1')
    a.lda('abs', 'NPL'); a.sta('zp', zp); a.lda('abs', 'NPH'); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB')
    a.ldy('imm', 4); a.lda('izy', zp); a.sta('abs', 'NSPR')
    a.lda('abs', 'SPI'); a.cmp('abs', 'NSPR'); a.bcc('rel', 'DR2')
    a.jsr('abs', 'UNMB')
    a.lda('imm', 1); a.sta('abs', 'RDY'); a.stz('abs', 'SPI'); a.rts()
    a.label('DR2')
    # entry = 8 + 8*SPI
    a.asl('acc'); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('imm', 8); a.tay()
    a.lda('izy', zp); a.sta('abs', 'TL'); a.iny(); a.lda('izy', zp); a.sta('abs', 'TH')   # VRAM address
    a.iny(); a.iny(); a.lda('izy', zp); a.lsr('acc'); a.lsr('acc'); a.lsr('acc'); a.sta('abs', 'SLT')   # save slot + 1
    a.iny(); a.iny(); a.iny()
    a.lda('izy', zp); a.sta('abs', 'DRC+1'); a.iny(); a.lda('izy', zp); a.sta('abs', 'DRC+2')   # data ($C000+)
    a.label('DRC'); a.tii(0xC000, 'SPRB', 68)            # source operand rewritten just above
    a.jsr('abs', 'UNMB')
    a.jsr('abs', 'OUTL')
    a.lda('abs', 'SLT'); a.beq('rel', 'DRS'); a.jsr('abs', 'SAVEV')
    a.label('DRS')
    # VRAM write: MAWR = TL/TH; per cell: plane0 = outline rows, plane1 = ink rows, planes 2/3 zero
    a.jsr('abs', 'SETW')
    for cell in (0, 1):
        for src in ('MB', 'SPRB'):
            a.ldx('imm', 2 * cell)
            lab = 'W%s%d' % (src, cell)
            a.label(lab)
            a.lda('abx', src + '+1'); a.sta('abs', 0x0002); a.lda('abx', src); a.sta('abs', 0x0003)
            a.inx(); a.inx(); a.inx(); a.inx(); a.cpx('imm', 64 + 2 * cell); a.bne('rel', lab)
        a.ldy('imm', 32)
        a.label('WZ%d' % cell); a.db([0x13, 0x00, 0x23, 0x00]); a.dey(); a.bne('rel', 'WZ%d' % cell)
    a.inc('abs', 'SPI')
    a.dec('abs', 'MUL'); lb(a, 'bne', 'DR1')
    a.rts()

    # OUTL: SPRB = 16 rows x 4 bytes ink (left to right) + left edge word + right edge word (bit y = row y)
    #       HB = ink dilated sideways, MB = HB dilated up/down (outline + ink)
    a.label('OUTL')
    a.ldx('imm', 0)
    a.label('OL1')
    a.lsr('abs', 'SPRB+65'); a.ror('abs', 'SPRB+64')          # C = pixel left of this row
    for k in range(4): a.lda('abx', 'SPRB+%d' % k); a.ror('acc'); a.sta('abs', 'T%d' % k)
    a.lsr('abs', 'SPRB+67'); a.ror('abs', 'SPRB+66')          # C = pixel right of this row
    for k in (3, 2, 1, 0):
        a.lda('abx', 'SPRB+%d' % k); a.rol('acc'); a.ora('abs', 'T%d' % k); a.ora('abx', 'SPRB+%d' % k); a.sta('abx', 'HB+%d' % k)
    a.inx(); a.inx(); a.inx(); a.inx(); a.cpx('imm', 64); a.bne('rel', 'OL1')
    a.tii('HB', 'MB', 64)
    a.ldx('imm', 4)
    a.label('OL2'); a.lda('abx', 'MB'); a.ora('abx', 'HB-4'); a.sta('abx', 'MB'); a.inx(); a.cpx('imm', 64); a.bne('rel', 'OL2')
    a.ldx('imm', 0)
    a.label('OL3'); a.lda('abx', 'MB'); a.ora('abx', 'HB+4'); a.sta('abx', 'MB'); a.inx(); a.cpx('imm', 60); a.bne('rel', 'OL3')
    a.rts()

    # SHOW: current := next, write SAT entries + palette, VIS=1; next := following card
    a.label('SHOW')
    a.lda('abs', 'NPL'); a.sta('abs', 'CPL'); a.lda('abs', 'NPH'); a.sta('abs', 'CPH')
    # this card's first SAT slot (card byte 5)
    a.lda('abs', 'CPL'); a.sta('zp', zp); a.lda('abs', 'CPH'); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB'); a.ldy('imm', 5); a.lda('izy', zp); a.sta('abs', 'SLOT')
    a.iny(); a.lda('izy', zp); a.sta('abs', 'PSL'); a.iny(); a.lda('izy', zp); a.tax(); a.jsr('abs', 'UNMB')   # (UNMB uses A)
    a.txa(); a.and_('imm', 0x7F); a.sta('abs', 'PSH'); a.txa(); a.and_('imm', 0x80); a.sta('abs', 'PSV')   # bit 15: save it
    a.lda('abs', 'PSL'); a.and_('imm', 1); a.sta('abs', 'SNP'); a.lda('abs', 'PSL'); a.and_('imm', 0xFE); a.sta('abs', 'PSL')  # bit 0: snapshot
    a.jsr('abs', 'BSAT')                                # build SATE from the card (bank mapped inside)
    a.lda('imm', 1); a.sta('abs', 'VIS')
    a.jsr('abs', 'PALW')
    a.jsr('abs', 'PSET')
    a.lda('abs', 'ADM'); a.beq('rel', 'SH0')
    # ADPCM mode: keep this card's times in CPC, NA += card size, fetch the next card
    a.jsr('abs', 'SKL')                                 # (reads the card in WIN: before CP moves to CPC)
    a.tii(WIN, 'CPC', 4); a.lda('imm', '<CPC'); a.sta('abs', 'CPL'); a.lda('imm', '>CPC'); a.sta('abs', 'CPH')
    a.lda('abs', 'SATN'); a.jsr('abs', 'CLEN')
    a.lda('abs', 'TL'); a.clc(); a.adc('abs', 'T2'); a.sta('abs', 'TL'); a.lda('abs', 'TH'); a.adc('abs', 'T3'); a.sta('abs', 'TH')
    a.lda('abs', 'NAL'); a.clc(); a.adc('abs', 'TL'); a.sta('abs', 'NAL'); a.lda('abs', 'NAH'); a.adc('abs', 'TH'); a.sta('abs', 'NAH')
    a.jsr('abs', 'LDW'); a.bra('rel', 'SH1')
    a.label('SH0')
    # advance NP by 8 + 8*nspr
    a.lda('abs', 'SATN'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('imm', 8)
    a.clc(); a.adc('abs', 'NPL'); a.sta('abs', 'NPL'); a.bcc('rel', 'SH0a'); a.inc('abs', 'NPH')
    a.label('SH0a')
    # a card with a sprite snapshot: then [count, count x (slot, 4 SAT words)] -> NP += 1 + 9*count
    a.jsr('abs', 'SKL')
    a.lda('abs', 'NPL'); a.clc(); a.adc('abs', 'T2'); a.sta('abs', 'NPL'); a.lda('abs', 'NPH'); a.adc('abs', 'T3'); a.sta('abs', 'NPH')
    a.label('SH1')
    a.stz('abs', 'RDY'); a.stz('abs', 'SPI')
    a.rts()

    # HIDE: SAT entries moved off screen (y=0), DMA, VIS=0
    a.label('HIDE')
    a.ldx('imm', 0)
    a.label('HI1'); a.stz('abx', 'SATE'); a.inx(); a.cpx('imm', 112); a.bne('rel', 'HI1')
    a.lda('abs', 'PSH'); a.beq('rel', 'HI2'); a.lda('abs', 'PSV'); a.bne('rel', 'HI2'); a.lda('abs', 'SLOT'); a.bmi('rel', 'HI2')
    a.jsr('abs', 'SWQ'); a.jsr('abs', 'SDMA'); a.bra('rel', 'HI3')
    a.label('HI2'); a.jsr('abs', 'PSET')
    a.label('HI3'); a.stz('abs', 'VIS')
    # put back the VRAM pairs the shown card borrowed (bank modes; RST lives in AUX, overwritten in ADPCM mode)
    a.lda('abs', 'ADM'); a.beq('rel', 'HI4'); a.rts()
    # not now: the VDC shows our sprites until the SAT DMA at the next vblank, so the restore (game graphics into
    # our cells) waits for the next frame hook (PENDS), or they flash as a garbage bar for a frame
    a.label('HI4'); a.lda('abs', 'CPL'); a.sta('abs', 'RPL'); a.lda('abs', 'CPH'); a.sta('abs', 'RPH'); a.rts()
    # PENDS (frame hooks): work left for after the vblank DMA: private table put back, borrowed VRAM put back
    a.label('PENDS')
    a.lda('abs', 'PEND'); a.beq('rel', 'PN1'); a.jsr('abs', 'RSTP')
    a.label('PN1'); a.lda('abs', 'RPH'); a.beq('rel', 'PN2'); a.jsr('abs', 'RST')
    a.label('PN2'); a.rts()

    # BSAT: SATE[i] = y, x, pattern (vram>>5), attr ($0180 | PAL) for the card at CP; fills SATN
    a.label('BSAT')
    a.lda('abs', 'CPL'); a.sta('zp', zp); a.lda('abs', 'CPH'); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB')
    a.ldy('imm', 4); a.lda('izy', zp); a.sta('abs', 'SATN')
    a.ldx('imm', 0); a.ldy('imm', 8)
    a.label('BS1')
    a.cpx('imm', 112); a.beq('rel', 'BS9')
    a.txa(); a.lsr('acc'); a.lsr('acc'); a.lsr('acc'); a.cmp('abs', 'SATN'); a.bcs('rel', 'BS8')
    # vram -> pattern = vram >> 5
    a.lda('izy', zp); a.sta('abs', 'TL'); a.iny(); a.lda('izy', zp); a.sta('abs', 'TH'); a.iny()
    for _ in range(5): a.lsr('abs', 'TH'); a.ror('abs', 'TL')
    a.lda('izy', zp); a.sta('abx', 'SATE+2'); a.iny(); a.lda('izy', zp); a.and_('imm', 0x03); a.sta('abx', 'SATE+3'); a.iny()   # x (bits 3-7: save slot)
    a.lda('izy', zp); a.sta('abx', 'SATE'); a.iny(); a.lda('izy', zp); a.sta('abx', 'SATE+1'); a.iny()     # y
    a.iny(); a.iny()                                                                                  # data ptr
    a.lda('abs', 'TL'); a.sta('abx', 'SATE+4'); a.lda('abs', 'TH'); a.sta('abx', 'SATE+5')
    a.lda('abs', 'PAL'); a.ora('imm', 0x80); a.sta('abx', 'SATE+6'); a.lda('imm', 0x01); a.sta('abx', 'SATE+7')
    a.txa(); a.clc(); a.adc('imm', 8); a.tax(); a.bra('rel', 'BS1')
    a.label('BS8'); a.stz('abx', 'SATE'); a.inx(); a.bra('rel', 'BS1')
    a.label('BS9')
    a.jmp('abs', 'UNMB')

    # SATW: copy SATE (14 entries) into the VRAM SAT copy at [$2214] + 4*SLOT words
    #       or, for a card with a private SAT (the game keeps graphics where its SAT copy would be and shows no
    #       sprites), into that table: our 14 entries + 50 empty ones; SDMA then points the VDC's SAT DMA at it
    a.label('SATW')
    a.lda('abs', 'PSH'); lb(a, 'beq', 'SWG')
    a.lda('abs', 'SLOT'); a.bpl('rel', 'SWP'); a.jsr('abs', 'COPYW'); a.bra('rel', 'SWQ')
    a.label('SWP')
    # private table: 256 zero words, then the game's sprites as they are in the VDC (snapshot from the original
    # disc, when the game's VRAM table no longer matches them), then our 14 entries at SLOT
    a.lda('abs', 'PSL'); a.sta('abs', 'TL'); a.lda('abs', 'PSH'); a.sta('abs', 'TH'); a.jsr('abs', 'SETW')
    a.ldx('imm', 0)
    a.label('SWZ'); a.stz('abs', 0x0002); a.stz('abs', 0x0003); a.inx(); a.bne('rel', 'SWZ')
    a.lda('abs', 'SNP'); a.beq('rel', 'SWQ'); a.jsr('abs', 'SNAPW')
    a.label('SWQ')
    a.lda('abs', 'SLOT'); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('abs', 'PSL'); a.sta('abs', 'TL')
    a.lda('abs', 'PSH'); a.adc('imm', 0); a.sta('abs', 'TH'); a.bra('rel', 'SWC')
    a.label('SWG')
    a.lda('abs', 'SLOT'); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('abs', 0x2214); a.sta('abs', 'TL')
    a.lda('abs', 0x2215); a.adc('imm', 0); a.sta('abs', 'TH')
    a.label('SWC')
    a.jsr('abs', 'SETW')
    # the game's own table: only this card's SATN entries (the slots after them may hold game sprites or, when the
    # table lies inside the BG map, visible BG); a private table: all 14
    a.lda('imm', 112); a.sta('abs', 'SWN')
    a.lda('abs', 'PSH'); a.bne('rel', 'SW0')
    a.lda('abs', 'SATN'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.sta('abs', 'SWN')
    a.label('SW0')
    a.ldx('imm', 0)
    a.label('SW1'); a.lda('abx', 'SATE'); a.sta('abs', 0x0002); a.inx(); a.lda('abx', 'SATE'); a.sta('abs', 0x0003); a.inx()
    a.cpx('abs', 'SWN'); a.bne('rel', 'SW1')
    a.rts()
    # SETW: VDC write address := TL/TH, register 2 selected
    a.label('SETR'); a.lda('imm', 1); a.bra('rel', 'SETX')
    a.label('SETW'); a.lda('imm', 0)
    a.label('SETX'); a.php(); a.sei(); a.sta('zp', 0xF7); a.sta('abs', 0x0000)
    a.lda('abs', 'TL'); a.sta('abs', 0x0002); a.lda('abs', 'TH'); a.sta('abs', 0x0003)
    a.lda('imm', 2); a.sta('zp', 0xF7); a.sta('abs', 0x0000)
    a.plp(); a.rts()
    # SDMA: SAT DMA from the game's table ($E09F: VDC reg 19 = [$2214]) or from the card's private table
    a.label('SDMA')
    a.lda('abs', 'PSH'); a.bne('rel', 'SD1'); a.jmp('abs', 0xE09F)
    a.label('SD1'); a.lda('imm', 0x13); a.sta('zp', 0xF7); a.sta('abs', 0x0000)
    a.lda('abs', 'PSL'); a.sta('abs', 0x0002); a.lda('abs', 'PSH'); a.sta('abs', 0x0003); a.rts()
    # PSET: write the SAT entries and start the SAT DMA; a private table on VRAM the game needs later is saved first
    #       and put back one frame later (RSTP from FRAME/FADEV, after the DMA at vblank has read it)
    a.label('PSET')
    a.lda('abs', 'PEND'); a.beq('rel', 'PT1'); a.jsr('abs', 'RSTP')
    a.label('PT1'); a.lda('abs', 'PSV'); a.beq('rel', 'PT2'); a.jsr('abs', 'SAVEP')
    a.label('PT2'); a.jsr('abs', 'SATW'); a.jsr('abs', 'SDMA')
    a.lda('abs', 'PSV'); a.sta('abs', 'PEND'); a.rts()
    # PALW: colour 1 = black, colour 3 = white in sprite palette PAL: VCE + both of the scene's buffers
    a.label('PALW')
    a.lda('abs', 'PAL'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.sta('abs', 'TL')   # entry lo
    a.php(); a.sei()
    for idx, col in ((1, 0x000), (3, 0x1FF)):
        a.lda('abs', 'TL'); a.ora('imm', idx); a.sta('abs', 0x0402); a.lda('imm', 1); a.sta('abs', 0x0403)
        a.lda('imm', col & 0xFF); a.sta('abs', 0x0404); a.lda('imm', col >> 8); a.sta('abs', 0x0405)
    a.plp()
    # buffer byte offset = $200 + 32*PAL (+ 2*idx): pointer = PB + $200 + 32*PAL
    a.lda('abs', 'PAL'); a.lsr('acc'); a.lsr('acc'); a.lsr('acc'); a.sta('abs', 'TH')        # (32*PAL) >> 8
    a.lda('abs', 'PAL'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.sta('abs', 'TL')
    for pb in ('PB1', 'PB2'):
        a.lda('abs', pb + 'L'); a.clc(); a.adc('abs', 'TL'); a.sta('zp', zp)
        a.lda('abs', pb + 'H'); a.adc('abs', 'TH'); a.clc(); a.adc('imm', 2); a.sta('zp', zp + 1)
        for idx, col in ((1, 0x000), (3, 0x1FF)):
            a.ldy('imm', 2 * idx); a.lda('imm', col & 0xFF); a.sta('izy', zp)
            a.iny(); a.lda('imm', col >> 8); a.sta('izy', zp)
    a.rts()

    # RSYNC: EL := track-relative CD time (CD_SUBQ) in vsync frames; only if the CD is in our track
    a.label('RSYNC')
    if SUBQ_BUSY_CHECK:          # game 3: a hook can run inside a CD_READ (the opening reads with a per-sector
        a.lda('abs', 0x1800); a.bpl('rel', 'RSQOK')   # callback that runs its animation): CD busy (BSY) -> try later
        if LEAVE_STOP is not None:                    # busy on 3 tries in a row once synced: our play was cut off
            a.lda('abs', 'SYNC'); a.beq('rel', 'RSB9')
            a.inc('abs', 'BSYC'); a.lda('abs', 'BSYC'); a.cmp('imm', 3); a.bcc('rel', 'RSB9'); a.jmp('abs', 'LEAVE')
            a.label('RSB9')
        a.rts()
        a.label('RSQOK')
        if LEAVE_STOP is not None: a.stz('abs', 'BSYC')
    a.tii(0x20F8, 'TMPZ', 8)
    a.lda('imm', '<QBUF'); a.sta('zp', 0xFA); a.lda('imm', '>QBUF'); a.sta('zp', 0xFB)
    a.jsr('abs', 'SUBQ')                               # CD_SUBQ through the stub (banked: MPR5 + IRQs back)
    a.tii('TMPZ', 0x20F8, 8)
    a.ldx('abs', 'TRK'); a.lda('abs', 'QBUF+2'); a.cmp('abx', 'TRKBCD'); a.beq('rel', 'RS0')
    # (another track in CD_SUBQ is NOT a reason to stop: when our track ends the drive moves on, and sign cards
    # timed to the picture can come after the voice - 5954's "Truly a tragedy..." sign; t26 regression)
    a.rts()
    if LEAVE_STOP is not None:
        a.label('LEAVE')
        a.lda('abs', 'VIS'); a.beq('rel', 'RSL1'); a.jsr('abs', 'HIDE')
        a.label('RSL1'); a.stz('abs', 'STATE'); a.inc('abs', 'LVC'); a.rts()
    a.label('RS0')
    a.lda('abs', 'QBUF+4'); a.jsr('abs', 'BCD'); a.sta('abs', 'REM')
    a.lda('abs', 'QBUF+5'); a.jsr('abs', 'BCD'); a.sta('abs', 'MUL')
    a.ldx('abs', 'REM')
    a.label('RS1'); a.cpx('imm', 0); a.beq('rel', 'RS2')
    a.clc(); a.lda('abs', 'MUL'); a.adc('imm', 60); a.sta('abs', 'MUL'); a.dex(); a.bra('rel', 'RS1')
    a.label('RS2')
    a.lda('abs', 'QBUF+6'); a.jsr('abs', 'BCD'); a.sta('abs', 'TL'); a.stz('abs', 'TH')
    a.ldx('abs', 'MUL')
    a.label('RS3'); a.cpx('imm', 0); a.beq('rel', 'RS4')
    a.clc(); a.lda('abs', 'TL'); a.adc('imm', 75); a.sta('abs', 'TL'); a.bcc('rel', 'RS3a'); a.inc('abs', 'TH')
    a.label('RS3a'); a.dex(); a.bra('rel', 'RS3')
    a.label('RS4')       # EL = T*4/5 - T/512   (= T * 0.79805; true ratio 59.826/75 = 0.79768)
    a.lda('abs', 'TH'); a.lsr('acc'); a.sta('abs', 'T9')           # T>>9 (T < 2^16)
    a.asl('abs', 'TL'); a.rol('abs', 'TH'); a.asl('abs', 'TL'); a.rol('abs', 'TH')
    a.stz('abs', 'REM'); a.ldx('imm', 16)
    a.label('DV1')
    a.asl('abs', 'TL'); a.rol('abs', 'TH'); a.rol('abs', 'REM')
    a.lda('abs', 'REM'); a.cmp('imm', 5); a.bcc('rel', 'DV2')
    a.sbc('imm', 5); a.sta('abs', 'REM'); a.inc('abs', 'TL')
    a.label('DV2'); a.dex(); a.bne('rel', 'DV1')
    a.lda('abs', 'TL'); a.sec(); a.sbc('abs', 'T9'); a.sta('abs', 'ELL')
    a.lda('abs', 'TH'); a.sbc('imm', 0); a.sta('abs', 'ELH')
    a.lda('abs', 0x2241); a.sta('abs', 'LAST')
    a.lda('imm', 1); a.sta('abs', 'SYNC')
    a.rts()
    a.label('BCD'); a.pha(); a.lsr('acc'); a.lsr('acc'); a.lsr('acc'); a.lsr('acc'); a.tax()
    a.pla(); a.and_('imm', 0x0F)
    a.label('BC1'); a.cpx('imm', 0); a.beq('rel', 'BC2'); a.clc(); a.adc('imm', 10); a.dex(); a.bra('rel', 'BC1')
    a.label('BC2'); a.rts()



AUX_A = 0x3390      # resident mode: bank-mode-only routines after BOOT (free once BOOT has run, except in ADPCM
                    # mode, whose card window WIN covers $3080-$34AF: these routines are never called there)
AUX_END = 0x34B0


def _aux(a, zp):
    """routines used only in bank modes (VRAM borrow/restore, saved private tables, sprite snapshots, table copy)"""
    # RST: restore saved pairs of the card at CP (bank mode only) from their buffers ($E000 - 256*slot)
    a.label('RST')
    a.lda('zp', zp); a.pha(); a.lda('zp', zp + 1); a.pha()
    a.lda('abs', 'RPL'); a.sta('zp', zp); a.lda('abs', 'RPH'); a.sta('zp', zp + 1); a.stz('abs', 'RPH')
    a.jsr('abs', 'MAPB')
    a.ldy('imm', 4); a.lda('izy', zp); a.sta('abs', 'RCN')
    a.ldy('imm', 11)
    a.label('RS_1'); a.dec('abs', 'RCN'); a.bmi('rel', 'RS_9')
    a.lda('izy', zp); a.lsr('acc'); a.lsr('acc'); a.lsr('acc'); a.beq('rel', 'RS_8')
    a.sta('abs', 'T0'); a.lda('abs', 'SVH'); a.sec(); a.sbc('abs', 'T0'); a.sta('abs', 'RSA+2'); a.sta('abs', 'RSB+2')
    a.dey(); a.dey(); a.dey()
    a.lda('izy', zp); a.sta('abs', 'TL'); a.iny(); a.lda('izy', zp); a.sta('abs', 'TH'); a.iny(); a.iny(); a.jsr('abs', 'SETW')
    a.ldx('imm', 0)
    a.label('RS_2')
    a.label('RSA'); a.lda('abx', 0xDF00); a.sta('abs', 0x0002); a.inx()
    a.label('RSB'); a.lda('abx', 0xDF00); a.sta('abs', 0x0003); a.inx(); a.bne('rel', 'RS_2')
    a.label('RS_8'); a.tya(); a.clc(); a.adc('imm', 8); a.tay(); a.bra('rel', 'RS_1')
    a.label('RS_9')
    a.jsr('abs', 'UNMB')
    a.pla(); a.sta('zp', zp + 1); a.pla(); a.sta('zp', zp)
    a.rts()

    # SAVEV: copy the 128 VRAM words at TL/TH to the buffer of slot SLT-1 (bank mapped while copying)
    a.label('SAVEV')
    a.sta('abs', 'T0'); a.lda('abs', 'SVH'); a.sec(); a.sbc('abs', 'T0'); a.sta('abs', 'SVA+2'); a.sta('abs', 'SVB+2')
    a.jsr('abs', 'MAPB')
    a.jsr('abs', 'SETR')
    a.ldx('imm', 0)
    a.label('SV_1')
    a.lda('abs', 0x0002); a.label('SVA'); a.sta('abx', 0xDF00); a.inx()
    a.lda('abs', 0x0003); a.label('SVB'); a.sta('abx', 0xDF00); a.inx(); a.bne('rel', 'SV_1')
    a.jmp('abs', 'UNMB')

    # SAVEP: 256 VRAM words at PSL/PSH -> PBUF (lo) / PBUF+256 (hi); RX := that address
    a.label('SAVEP')
    a.lda('abs', 'PSL'); a.sta('abs', 'RXL'); a.sta('abs', 'TL'); a.lda('abs', 'PSH'); a.sta('abs', 'RXH'); a.sta('abs', 'TH')
    a.jsr('abs', 'SETR')
    a.ldx('imm', 0)
    a.label('SP_1'); a.lda('abs', 0x0002); a.sta('abx', 'PBUF'); a.lda('abs', 0x0003); a.sta('abx', 'PBUF+256'); a.inx(); a.bne('rel', 'SP_1')
    a.rts()
    # RSTP: PBUF -> 256 VRAM words at RX; PEND := 0
    a.label('RSTP')
    a.lda('abs', 'RXL'); a.sta('abs', 'TL'); a.lda('abs', 'RXH'); a.sta('abs', 'TH'); a.jsr('abs', 'SETW')
    a.ldx('imm', 0)
    a.label('RP_1'); a.lda('abx', 'PBUF'); a.sta('abs', 0x0002); a.lda('abx', 'PBUF+256'); a.sta('abs', 0x0003); a.inx(); a.bne('rel', 'RP_1')
    a.stz('abs', 'PEND'); a.rts()



def _aux2(a, zp):
    """bank-mode-only routines kept in the body (no room after BOOT)"""
    # SNAPW: the card's snapshot list [count, (slot, 4 words)...] (after its sprite entries) into the private table
    a.label('SNAPW')
    a.lda('zp', zp); a.pha(); a.lda('zp', zp + 1); a.pha()
    a.lda('abs', 'SATN'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('imm', 8)
    a.clc(); a.adc('abs', 'CPL'); a.sta('zp', zp); a.lda('abs', 'CPH'); a.adc('imm', 0); a.sta('zp', zp + 1)
    a.jsr('abs', 'MAPB')
    a.lda('izp', zp); a.sta('abs', 'T1')
    a.ldy('imm', 1)
    a.label('SN1'); a.dec('abs', 'T1'); a.bmi('rel', 'SN9')
    a.lda('izy', zp); a.iny(); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('abs', 'PSL'); a.sta('abs', 'TL')
    a.lda('abs', 'PSH'); a.adc('imm', 0); a.sta('abs', 'TH'); a.jsr('abs', 'SETW')
    a.ldx('imm', 4)
    a.label('SN2'); a.lda('izy', zp); a.sta('abs', 0x0002); a.iny(); a.lda('izy', zp); a.sta('abs', 0x0003); a.iny(); a.dex(); a.bne('rel', 'SN2')
    a.tya(); a.clc(); a.adc('zp', zp); a.sta('zp', zp); a.bcc('rel', 'SN3'); a.inc('zp', zp + 1)
    a.label('SN3'); a.ldy('imm', 0); a.bra('rel', 'SN1')
    a.label('SN9'); a.jsr('abs', 'UNMB')
    a.pla(); a.sta('zp', zp + 1); a.pla(); a.sta('zp', zp)
    a.rts()
    # copied SAT (SLOT bit 7: the game's SAT copy lies inside its BG map, so our entries must not go there): copy the
    # game's 256-word table to the private one (VDC read and write pointers are separate), then our entries at SLOT
    a.label('COPYW')
    a.lda('abs', 0x2214); a.sta('abs', 'TL'); a.lda('abs', 0x2215); a.sta('abs', 'TH'); a.jsr('abs', 'SETR')
    # the game's slots 0-49 go to 14-63 (same order), so our entries (slots 0-13) are drawn on top of its sprites
    a.lda('abs', 'PSL'); a.clc(); a.adc('imm', 56); a.sta('abs', 'TL'); a.lda('abs', 'PSH'); a.adc('imm', 0); a.sta('abs', 'TH')
    a.jsr('abs', 'SETW')
    a.ldx('imm', 200)
    a.label('SWL'); a.lda('abs', 0x0002); a.sta('abs', 0x0002); a.lda('abs', 0x0003); a.sta('abs', 0x0003); a.dex(); a.bne('rel', 'SWL')
    a.rts()


def _boot(a, REST, RL, BL):
    """BOOT, assembled at BOOT_A (runs once per program load, before JMP $4000)"""
    C = lambda k: ('SCN+%d' % (k * (SCN_N[0] + 1)) if k else 'SCN') if SCN_SPLIT else ('SCN+%d' % k if k else 'SCN')
    # ================= BOOT (from the loader, after the program read) =================
    a.label('BOOT')
    a.jsr('abs', REST)                         # ZP F8-FF and MPR4 as the program load left them
    a.tii(0x20F8, 'SAVZ', 8)
    a.ldx('imm', 0)
    a.label('B1')
    a.lda('abx', C(0)); a.cmp('imm', 0xFF); a.beq('rel', 'BOUT')
    a.cmp('zp', 0xFD); a.bne('rel', 'B2')
    a.lda('abx', C(1)); a.cmp('zp', 0xFE); a.beq('rel', 'BFOUND')
    if SCN_SPLIT:
        a.label('B2'); a.inx(); a.bra('rel', 'B1')
    else:
        a.label('B2'); a.txa(); a.clc(); a.adc('imm', 6); a.tax(); a.bra('rel', 'B1')
    a.label('BOUT')
    a.stz('abs', 'STATE'); a.lda('imm', 0xFF); a.sta('abs', 'BANK')
    a.jmp('abs', 0x4000)
    a.label('BFOUND')
    a.stz('abs', 'BKD')
    a.ldy('imm', 7)                                    # vectors: resident body
    a.label('BV1'); a.lda('aby', 'RVEC'); a.sta('aby', 'VEC'); a.dey(); a.bpl('rel', 'BV1')
    # bank byte >= $80: blob read into that CD RAM bank (mapped at $C000 when used);
    #           <  $80: ADPCM mode, blob in ADPCM RAM at (byte << 9), each card fetched into WIN when needed
    #                   (BANK = $F8 then, so MAPB/UNMB just map work RAM again at $C000: harmless)
    a.stz('abs', 'ADM'); a.lda('imm', 0xE0); a.sta('abs', 'SVH')   # save buffers below $E000 (CD RAM bank)
    a.lda('abx', C(4)); a.sta('zp', 0xF8); a.stz('zp', 0xF9)
    a.stz('zp', 0xFC); a.lda('abx', C(3)); a.sta('zp', 0xFE)
    a.lda('abx', C(2)); a.sta('zp', 0xFD)
    a.lda('abx', C(5)); a.sta('abs', 'BANK'); a.bmi('rel', 'BBK')
    a.asl('acc'); a.sta('zp', 0xFB); a.sta('abs', 'NAH'); a.stz('zp', 0xFA); a.stz('abs', 'NAL')
    a.stz('zp', 0xFF); a.inc('abs', 'ADM'); a.lda('imm', 0xF8); a.sta('abs', 'BANK')
    a.lda('imm', 0x33); a.sta('abs', 'BJ+1')                # AD_TRANS ($E033) instead of CD_READ ($E009)
    a.bra('rel', 'BRD')
    a.label('BBK')
    # $88-$9F: System Card 3.0 Super RAM bank (byte - $20 = $68-$7F), used only if that RAM answers
    a.cmp('imm', 0x88); a.bcc('rel', 'BBK2')
    a.stx('abs', 'T0')                                 # (the probe uses X)
    a.sec(); a.sbc('imm', 0x20); a.sta('abs', 'BANK')
    a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('abs', 'BANK'); a.tam('imm', 0x40)
    a.lda('abs', 0xDFFF); a.pha(); a.lda('imm', 0x5A); a.sta('abs', 0xDFFF); a.ldx('abs', 0xDFFF)
    a.pla(); a.sta('abs', 0xDFFF); a.pla(); a.tam('imm', 0x40); a.plp()
    a.cpx('imm', 0x5A); a.beq('rel', 'BBK1')
    a.tii('SAVZ', 0x20F8, 8); a.jmp('abs', 'BOUT')            # original card: no Super RAM, no subtitles here
    a.label('BBK1'); a.stz('abs', 'SVH')                     # Super RAM: buffers below $10000 (second bank)
    # banked mode: the body into Super RAM bank ENGB, vectors to it
    a.tma('imm', 0x40); a.pha()
    a.label('BK3'); a.tii('BKC', 0x20F8, 8)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'BK3')
    a.pla(); a.tam('imm', 0x40)
    a.inc('abs', 'BKD')
    a.ldy('imm', 7)
    a.label('BV2'); a.lda('aby', 'BVEC'); a.sta('aby', 'VEC'); a.dey(); a.bpl('rel', 'BV2')
    a.ldx('abs', 'T0')
    a.lda('abx', C(4)); a.sta('zp', 0xF8); a.stz('zp', 0xF9)        # (the blob read args again)
    a.stz('zp', 0xFC); a.lda('abx', C(3)); a.sta('zp', 0xFE); a.lda('abx', C(2)); a.sta('zp', 0xFD)
    a.lda('abs', 'BANK')
    a.label('BBK2')
    # CD_READ count, mode 6 (MPR6 -> bank), sector
    a.sta('zp', 0xFA); a.stz('zp', 0xFB)
    a.lda('imm', 6); a.sta('zp', 0xFF)
    a.label('BRD')
    a.tma('imm', 0x40); a.pha()
    a.tii(0x20F8, 'TMPZ', 8)
    a.label('B3')
    a.tii('TMPZ', 0x20F8, 8)
    a.label('BJ'); a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'B3')
    a.pla(); a.tam('imm', 0x40)
    # scene header (blob offset 0): PAL, SLOT, PB1 (2), PB2 (2), then 4 x [track BCD, table ptr (2)] -> HDR
    a.lda('abs', 'ADM'); a.beq('rel', 'BH1')
    a.lda('imm', 18); a.jsr('abs', 'ADRD')
    a.tii(WIN, 'HDR', 18); a.bra('rel', 'BH2')
    a.label('BH1')
    a.jsr('abs', 'MAPB'); a.tii(0xC000, 'HDR', 18); a.jsr('abs', 'UNMB')
    a.label('BH2')
    a.ldx('imm', 0)
    a.label('B4'); a.lda('abx', 'HDR'); a.sta('abx', 'PAL'); a.inx(); a.cpx('imm', 6); a.bne('rel', 'B4')
    a.ldy('imm', 0)
    a.label('B5'); a.lda('abx', 'HDR'); a.sta('aby', 'TRKBCD'); a.inx()
    a.lda('abx', 'HDR'); a.sta('aby', 'TABL'); a.inx()
    a.lda('abx', 'HDR'); a.sta('aby', 'TABH'); a.inx()
    a.iny(); a.cpy('imm', 4); a.bne('rel', 'B5')
    a.ldx('imm', 4)                                   # STATE VIS RDY PEND RPH (adjacent): a load starts clean
    a.label('CLR5'); a.stz('abx', 'STATE'); a.dex(); a.bpl('rel', 'CLR5')
    a.tii('SAVZ', 0x20F8, 8)
    a.jmp('abs', 0x4000)
    # CD_READ args of the banked body: BNK_SECS sectors, bank ENGB, mode 6
    a.label('BKC'); a.db([BNK_SECS, 0, ENGB, 0, (ENGINE_SECTOR + RES_SECS) >> 16, ((ENGINE_SECTOR + RES_SECS) >> 8) & 0xFF,
                          (ENGINE_SECTOR + RES_SECS) & 0xFF, 6])
    a.label('RVEC'); a.db([x for k in ('V_PLY', 'V_FRM', 'V_FAD', 'V_SPR') for x in (RL[k] & 0xFF, RL[k] >> 8)])
    a.label('BVEC'); a.db([x for k in ('V_PLY', 'V_FRM', 'V_FAD', 'V_SPR') for x in (BL[k] & 0xFF, BL[k] >> 8)])




def _stub(a):
    """$3F00-$3FFF: the hooks patched into the programs + engine variables (kept in every cutscene program)"""
    for n in range(4):
        a.label('PLAY%d' % n); a.jsr('abs', 0xE012); a.pha(); a.lda('imm', n); a.bra('rel', 'PLY')
    a.label('PLY'); a.ldx('imm', 0); a.jsr('abs', 'TRAMP'); a.pla(); a.rts()
    a.label('FRAME'); a.jsr('abs', 0xE07B); a.pha(); a.phx(); a.phy(); a.ldx('imm', 2); a.bra('rel', 'HK')
    a.label('FADEV'); a.jsr('abs', 0xE07B); a.pha(); a.phx(); a.phy(); a.ldx('imm', 4)
    a.label('HK'); a.jsr('abs', 'TRAMP'); a.ply(); a.plx(); a.pla(); a.rts()
    a.label('SPRD'); a.pha(); a.phx(); a.phy(); a.ldx('imm', 6); a.jsr('abs', 'TRAMP'); a.ply(); a.plx()
    a.lda('abs', 'SKP'); a.beq('rel', 'SPG'); a.stz('abs', 'SKP'); a.pla(); a.rts()   # copied-SAT card: DMA already set
    a.label('SPG'); a.pla(); a.jmp('abs', 0xE09F)
    # TRAMP: call body routine X (vector table VEC); banked: map the body at MPR5, interrupts off meanwhile
    a.label('TRAMP'); a.php(); a.pha()
    a.lda('abs', 'BKD'); a.beq('rel', 'TR1')
    a.sei(); a.tma('imm', 0x20); a.sta('abs', 'SAV5'); a.lda('imm', ENGB); a.tam('imm', 0x20)
    a.label('TR1'); a.pla(); a.jsr('abs', 'DISP')
    a.lda('abs', 'BKD'); a.beq('rel', 'TR2'); a.lda('abs', 'SAV5'); a.tam('imm', 0x20)
    a.label('TR2'); a.plp(); a.rts()
    a.label('DISP'); a.jmp('iax', 'VEC')
    # SUBQ: CD_SUBQ for the body (banked: with the game's MPR5 and interrupts back during the call)
    a.label('SUBQ'); a.lda('abs', 'BKD'); a.beq('rel', 'SQ1')
    a.lda('abs', 'SAV5'); a.tam('imm', 0x20); a.cli(); a.jsr('abs', 0xE01E); a.sei(); a.lda('imm', ENGB); a.tam('imm', 0x20)
    a.rts()
    a.label('SQ1'); a.jmp('abs', 0xE01E)
    a.label('STUBEND')


VARNAMES = [('STATE', 1), ('VIS', 1), ('RDY', 1), ('PEND', 1), ('RPH', 1),     # cleared together at BOOT (CLR5)
            ('TRK', 1), ('ELL', 1), ('ELH', 1), ('LAST', 1), ('RSC', 1), ('BANK', 1),
            ('CPL', 1), ('CPH', 1), ('NPL', 1), ('NPH', 1), ('SPI', 1), ('SAVM', 1), ('TMP', 1),
            ('PAL', 1), ('SLOT', 1), ('PB1L', 1), ('PB1H', 1), ('PB2L', 1), ('PB2H', 1), ('TRKBCD', 4), ('TABL', 4), ('TABH', 4),
            ('SAVZ', 8), ('QBUF', 10), ('TL', 1), ('TH', 1), ('REM', 1), ('MUL', 1), ('NSPR', 1), ('SATN', 1),
            ('T9', 1), ('SYNC', 1), ('CNT', 1), ('ADM', 1), ('NAL', 1), ('NAH', 1), ('CPC', 4), ('SLT', 1), ('RCN', 1),
            ('SAV7', 1), ('SVH', 1), ('PSL', 1), ('PSH', 1), ('PSV', 1), ('RXL', 1), ('RXH', 1), ('RPL', 1),
            ('BKD', 1), ('SAV5', 1), ('SKP', 1), ('SWN', 1), ('SNP', 1), ('VEC', 8)]
VARS_LEN = sum(n for _, n in VARNAMES)
VARS = 0x4000 - VARS_LEN        # the variables fill the end of the stub page


def _equates(a, scr, stub_labels):
    off = VARS
    for n, sz in VARNAMES:
        a.equ(n, off); off += sz
    a.equ('SCN', SCN_A); a.equ('HDR', SCR_RES['SPRB'])
    for k in ('SPRB', 'HB', 'MB', 'SATE', 'TMPZ'): a.equ(k, scr[k])
    for i in range(4): a.equ('T%d' % i, scr['T0'] + i)
    for k in ('SUBQ',): a.equ(k, stub_labels[k])


def _asm_stub():
    a = Asm(STUB)
    off = VARS
    for n, sz in VARNAMES:
        a.equ(n, off); off += sz
    _stub(a)
    code = a.assemble()
    assert STUB + len(code) <= VARS, ('stub overlaps its variables', hex(STUB + len(code)), hex(VARS))
    return code, a.labels


def engine(scenes):
    """scenes: list of dict(sector, blob_sector, blob_count, bank).
    Returns (resident image for IMG.., labels, banked body for BANKED.., banked labels)."""
    global PBUF
    if SCN_SPLIT: SCN_N[0] = len(scenes)
    _, LL = loader('stage')
    stub, SL = _asm_stub()
    out = {}
    for mode, org, scr in (('bnk', BANKED, SCR_BNK), ('res', BODY_A, SCR_RES)):
        a = Asm(org)
        _equates(a, scr, SL)
        a.equ('PBUF', scr['PBUF'])
        _body(a, 0x10)
        _aux2(a, 0x10)
        if mode == 'res': a.seg(AUX_A)          # resident: bank-mode-only routines after BOOT
        _aux(a, 0x10)
        code = a.assemble()
        out[mode] = (code, dict(a.labels), a.segs)
    bcode, BL, _ = out['bnk']; _, RL, rsegs = out['res']
    (b0, rcode), (a0, acode) = rsegs
    assert b0 == BODY_A and a0 == AUX_A
    assert len(rcode) <= STUB - BODY_A, ('resident body too big', len(rcode), STUB - BODY_A)
    assert AUX_A + len(acode) <= AUX_END, ('AUX too big', len(acode), AUX_END - AUX_A)
    assert len(bcode) <= BNK_SECS * 2048 and BANKED + len(bcode) <= SCR_BNK['SPRB'], len(bcode)
    a = Asm(BOOT_A)
    _equates(a, SCR_RES, SL)
    for k in ('MAPB', 'UNMB', 'ADRD'): a.equ(k, RL[k])
    _boot(a, LL['REST'], RL, BL)
    boot = a.assemble()
    assert BOOT_A + len(boot) <= AUX_A, ('BOOT too big', len(boot))
    tab = bytearray()
    rows = [bytes([(s['sector'] >> 8) & 0xFF, s['sector'] & 0xFF, (s['blob_sector'] >> 8) & 0xFF, s['blob_sector'] & 0xFF,
                   s['blob_count'], s['bank']]) for s in scenes]
    if SCN_SPLIT:
        assert SCN_N[0] == len(scenes), 'SCN_N not set to the scene count'
        for k in range(6):
            tab += bytes(r[k] for r in rows) + (b'\xff' if k == 0 else b'\x00')
    else:
        for r in rows: tab += r
        tab += b'\xff'
        assert len(scenes) <= 42, 'BOOT scans the table with an 8-bit index: 42 scenes at most (use SCN_SPLIT)'
    assert SCN_A + len(tab) <= BOOT_A, len(tab)
    img = bytearray(IMG_LEN)
    def put(addr, data): img[addr - IMG:addr - IMG + len(data)] = data
    put(SCN_A, tab); put(BOOT_A, boot); put(BODY_A, rcode); put(AUX_A, acode); put(STUB, stub)
    L = dict(SL); L.update({k: v for k, v in a.labels.items() if k in ('BOOT', 'BJ', 'BH1', 'BBK', 'BBK1', 'BOUT')})
    L.update({k: RL[k] for k in RL if k in ('SHOW', 'HIDE', 'V_PLY', 'V_FRM', 'V_FAD', 'V_SPR')})
    L['ELL'] = SL['ELL']
    BLx = {k: BL[k] for k in ('SHOW', 'HIDE', 'V_PLY', 'V_FRM', 'V_FAD', 'V_SPR')}
    global LAST_BL
    LAST_BL = dict(RL)        # resident engine (body + AUX), all labels: for traces
    return bytes(img), L, bytes(bcode), BLx


if __name__ == '__main__':
    for v in VARIANTS:
        c, L = loader(v); print(v, len(c.rstrip(b'\0')), {k: hex(x) for k, x in L.items()})
    code, L, a = engine([dict(sector=5154, blob_sector=11235, blob_count=2, bank=0x85)] * 46)
    print('engine', len(code), 'bytes (46 scenes)', {k: hex(L[k]) for k in ('BOOT', 'PLAY0', 'FRAME', 'SPRD', 'SCN')})
