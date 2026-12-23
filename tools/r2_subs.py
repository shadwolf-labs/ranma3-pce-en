"""Game 2: subtitles for the voiced scenes that have no on-screen text (text/r2_subs_en.txt).

How it works
* Every chapter program (ch1 sector 378, ch2 16399, ch3 30343) plays CD tracks through one routine that stores
  the track number in $2E20, zeroes a clock ($2E3A min, $2E3B sec, $2E3C frame) and sets $2E39 = 1 once the track
  is playing; the vsync handler advances that clock. Subtitles are timed from it.
* The vsync handler's sprite-table copy (LDA $2272 / ... / TIA $2620 -> VRAM $7F00) is replaced by a jump into our
  code: the chapter's two Super RAM banks at $8000-$BFFF plus a shared scratch bank at $C000 (line buffer, saved
  VRAM); the handler restores MPR4-6 itself right after. Our code
  does the same copy; while a card shows it then rewrites the VRAM sprite table as our 16 sprites followed by the
  game's entries 0-47 (it uses 0-28 in these scenes), so ours have top priority (16-sprites-per-line limit).
* A card is rendered when it starts: outlined text with the game's 5x9 font (r2_font) into a line buffer, then
  uploaded as 32x16 sprites into 32 sprite cells chosen per card (tools/r2_cells.py: cells the original scene leaves
  idle while the card is up, from time-resolved surveys). The cells' old contents are saved first and written back
  when the card goes (or the next card needs other cells), so data the game keeps there (e.g. the icons) survives.
  Glyphs come pre-shifted (lines start on a multiple of 8 px and letters advance 6 px, so 4 shifts).
  Colours: sprite palette 15, 1 = black outline, 3 = white (rewritten each frame while a card shows).
* Line buffer: column-major, one byte column (8 px) = 11 rows; plane 0 = outline+ink, plane 1 = ink.
build() -> dict(image=bytes for the bank pair, entries={prog: entry address}, report)"""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import Asm
import r2_font

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC = os.path.join(P, 'text', 'r2_subs_en.txt')
FPS = 60
ORG = 0x8000                      # chapter code/cards/glyphs: two banks at $8000-$BFFF (MPR4-5)
SCRATCH = 0xC000                  # shared scratch bank at $C000 (MPR6): line buffer + saved VRAM
NSAVE = 32 * 128                  # 32 sprite cells
BUF = SCRATCH
SAVE = SCRATCH + 2 * 2 * 34 * 11
SLOT0, NSLOT = 48, 16
SATADDR = 0x7F00
YLINE = (200, 212)                # sprite top of the upper / lower line (text rows +2..+12)
YTOP = 6                          # a line written '^text' goes to the top of the screen (signs during dialogue)
ROWS = 11                         # text rows per line incl. outline
NCOL = 34                         # byte columns per line buffer (32 + margin)
MAXCH = 42
ZPS = 0xE0                        # zero page we use (saved / restored)
P0, P1, Q0, Q1, S0, S1, S2, S3, TL, TH, UL, UH = range(ZPS, ZPS + 12)
# program hook sites: first byte of "LDA $2272 / CMP #1 / BEQ / LDA <$63 / BEQ / ST0.. / TIA" (38 bytes) in the
# program loaded at $4000 from sector .. ; we jump back to site+38
PROGS = {'ch1': (378, 0x434E), 'ch2': (16399, 0x4326), 'ch3': (30343, 0x434D)}
TRACKS = {'ch1': (4, 5, 6, 7, 8, 9, 11, 26, 27), 'ch2': (14, 15, 16, 17, 29, 61, 62), 'ch3': (3, 19, 20, 21, 22, 31)}   # 61/62: ch2 panda sets 0/1 (r2_engine.apply_vtrack)
SITE_ORIG = bytes.fromhex('ad7222c901f01fa563f01b')
SITE_LEN = 38


def load():
    tracks = {}; cur = None
    for ln in open(SRC, encoding='utf8'):
        ln = ln.rstrip('\n')
        if not ln.strip() or ln.startswith(';'): continue
        if ln.startswith('#t'): cur = int(ln[2:]); tracks[cur] = []; continue
        a, b, txt = ln.split(' ', 2)
        lines = [s.strip() for s in txt.split(' / ')]
        assert len(lines) <= 2 and all(len(s.lstrip('^')) <= MAXCH for s in lines), ln
        assert all(not s.startswith('^') for s in lines[1:]), ('only the first line can go to the top', ln)
        tracks[cur].append((float(a), float(b), lines))
    for t, cs in tracks.items():
        for (a, b, _), (c, d, _) in zip(cs, cs[1:]): assert a < b <= c + 0.001, (t, a, b, c)
    return tracks


def glyph_box(ch):
    """11 rows x 7 cols: (outline incl. ink, ink) as lists of 7-bit row values (bit 6 = left)"""
    g = r2_font.G[ch]
    ink = [[0] * 7 for _ in range(ROWS)]
    for y in range(9):
        for x in range(5):
            if g[y][x] == '#': ink[y + 1][x + 1] = 1
    out = [[0] * 7 for _ in range(ROWS)]
    for y in range(ROWS):
        for x in range(7):
            out[y][x] = int(any(ink[yy][xx] for yy in range(max(0, y - 1), min(ROWS, y + 2))
                                for xx in range(max(0, x - 1), min(7, x + 2))))
    val = lambda rows: [sum(r[x] << (7 - x) for x in range(7)) for r in rows]   # bits 7..1
    return val(out), val(ink)


def glyph_entry(ch, s):
    """44 bytes: out hi[11], out lo[11], ink hi[11], ink lo[11] for a box starting s px into a byte"""
    o, i = glyph_box(ch)
    hl = lambda v: ((v >> s) & 255, (v << (8 - s)) & 255)
    b = bytearray()
    for rows in (o, i):
        b += bytes(hl(v)[0] for v in rows); b += bytes(hl(v)[1] for v in rows)
    return bytes(b)


def layout(line):
    """x0 (multiple of 8), [(char, shift, byte column)], used byte columns"""
    n = len(line); w = 6 * n + 1
    x0 = max(0, (256 - w) // 2) // 8 * 8
    out = []
    for i, ch in enumerate(line):
        bx = x0 + 6 * i
        out.append((ch, bx & 7, bx >> 3))
    assert x0 + w <= 256, line
    return x0, out


def nsprites(lines):
    """32x16 sprites a card needs (2 cells each)"""
    n = 0
    for line in lines:
        line = line.lstrip('^')
        x0, _ = layout(line); w = 6 * len(line) + 1
        n += (x0 + w + 31) // 32 - x0 // 32
    return n


def build(prog, bases=None):
    """the bank-pair image for one chapter program; bases: {track: [cell base per card]} (r2_cells.pick)"""
    tracks = {k: v for k, v in load().items() if k in TRACKS[prog]}
    chars = sorted({c for cs in tracks.values() for _, _, ls in cs for l in ls for c in l})
    for c in chars: assert c in r2_font.G, repr(c)
    gidx = {}; gl = []
    for c in chars:
        for s in (0, 2, 4, 6):
            gidx[(c, s)] = len(gl); gl.append(glyph_entry(c, s))
    assert len(gl) <= 256, len(gl)
    a = Asm(ORG)
    zp = lambda n: n
    st0 = lambda v: a.db([0x03, v]); st1 = lambda v: a.db([0x13, v]); st2 = lambda v: a.db([0x23, v])
    ents = {}
    sec, site = PROGS[prog]
    a.label('ENTRY'); a.jsr('abs', 'MAIN'); a.jmp('abs', site + SITE_LEN)
    # ---------------- per-vsync ----------------
    a.label('MAIN')
    a.lda('abs', 0x2272); a.cmp('imm', 1); a.beq('rel', 'M1'); a.lda('zp', 0x63); a.beq('rel', 'M1')
    st0(0); st1(SATADDR & 255); st2(SATADDR >> 8); st0(2); a.tia(0x2620, 0x0002, 0x200)
    a.label('M1')
    # our clock: while the game waits for the track to end it clears $2E39 and its clock stops, but the audio
    # plays on; count on from the game's last time while the track number is still the one we timed (OT)
    a.lda('abs', 0x2E39); a.bne('rel', 'M2'); a.lda('abs', 'OT'); a.cmp('imm', 0xFF); a.beq('rel', 'M2')
    a.cmp('abs', 0x2E20); a.bne('rel', 'M2')
    a.inc('abs', 'OCL'); a.bne('rel', 'M2'); a.inc('abs', 'OCH')
    a.label('M2')
    a.tii(0x2000 + ZPS, 'ZSAVE', 12)
    a.jsr('abs', 'SUB')
    a.tii('ZSAVE', 0x2000 + ZPS, 12)
    a.lda('zp', 0xF7); a.sta('abs', 0x0000)
    a.rts()
    a.label('SUB')
    # the game sets $63 = 0 (or $2272 = 1) while its main code writes VRAM: then we don't touch VRAM/VCE either
    a.lda('abs', 0x2272); a.cmp('imm', 1); a.beq('rel', 'S_X'); a.lda('zp', 0x63); a.bne('rel', 'S_GO')
    # gate closed: still safe if the main code is idling in the BIOS vsync wait (CMP $2241 / BEQ loop):
    # Japanese 3.0 card $E3C1-$E3C5, US (TurboGrafx) 3.0 card $E3DA-$E3DE. Which card: the loop's CMP opcode ($CD).
    # Interrupted PC on the stack: at ENTRY it is at S+10/S+11; here (ENTRY -> MAIN -> SUB) at S+14/S+15
    a.label('S_X')
    a.tsx(); a.lda('abx', 0x2100 + 15); a.cmp('imm', 0xE3); a.bne('rel', 'S_X9')
    a.lda('abs', 0xE3C1); a.cmp('imm', 0xCD); a.bne('rel', 'S_XU')
    a.lda('abx', 0x2100 + 14); a.cmp('imm', 0xC1); a.bcc('rel', 'S_X9'); a.cmp('imm', 0xC6); a.bcc('rel', 'S_GO')
    a.rts()
    a.label('S_XU')
    a.lda('abs', 0xE3DA); a.cmp('imm', 0xCD); a.bne('rel', 'S_X9')
    a.lda('abx', 0x2100 + 14); a.cmp('imm', 0xDA); a.bcc('rel', 'S_X9'); a.cmp('imm', 0xDF); a.bcc('rel', 'S_GO')
    a.label('S_X9'); a.rts()
    a.label('S_GO')
    # the VDC copied the sprite table at the start of this vblank, so sprites hidden last frame are gone only now:
    # put the card's borrowed cells back a frame after hiding it (else one frame shows the old cells as junk)
    a.lda('abs', 'PEND'); a.beq('rel', 'S_P9'); a.stz('abs', 'PEND'); a.jsr('abs', 'RESTORE')
    a.label('S_P9')
    a.lda('abs', 0x2E20); a.cmp('imm', 64); a.bcc('rel', 'S_T0'); a.jmp('abs', 'OFF')
    a.label('S_T0')
    a.lda('abs', 0x2E39); a.bne('rel', 'S_T1')
    a.lda('abs', 0x2E20); a.cmp('abs', 'OT'); a.beq('rel', 'S_T1'); a.jmp('abs', 'OFF')
    a.label('S_T1')
    a.lda('abs', 0x2E20); a.tax(); a.lda('abx', 'TRKH'); a.bne('rel', 'S_T2'); a.jmp('abs', 'OFF')
    a.label('S_T2')
    a.sta('zp', P1); a.lda('abx', 'TRKL'); a.sta('zp', P0)
    a.lda('abs', 0x2E39); a.bne('rel', 'S_GC')
    a.lda('abs', 'OCL'); a.sta('zp', TL); a.lda('abs', 'OCH'); a.sta('zp', TH); a.bra('rel', 'SCAN')
    a.label('S_GC')
    # T = (min*60 + sec)*60 + frame
    a.lda('abs', 0x2E3A); a.sta('zp', TL); a.stz('zp', TH); a.jsr('abs', 'MUL60')
    a.lda('zp', TL); a.clc(); a.adc('abs', 0x2E3B); a.sta('zp', TL); a.bcc('rel', 'S_T3'); a.inc('zp', TH)
    a.label('S_T3'); a.jsr('abs', 'MUL60')
    a.lda('zp', TL); a.clc(); a.adc('abs', 0x2E3C); a.sta('zp', TL); a.bcc('rel', 'S_T4'); a.inc('zp', TH)
    a.label('S_T4'); a.lda('abs', 0x2E20); a.sta('abs', 'OT'); a.lda('zp', TL); a.sta('abs', 'OCL'); a.lda('zp', TH); a.sta('abs', 'OCH')
    a.label('SCAN')                                   # entries: start, end (frames), card pointer; end: $FF
    a.ldy('imm', 1); a.lda('izy', P0); a.cmp('imm', 0xFF); a.beq('rel', 'SEND')
    a.ldy('imm', 0); a.lda('zp', TL); a.sec(); a.sbc('izy', P0); a.iny(); a.lda('zp', TH); a.sbc('izy', P0)
    a.bcc('rel', 'OFFJ')                              # T < start (sorted): nothing yet
    a.iny(); a.lda('zp', TL); a.sec(); a.sbc('izy', P0); a.iny(); a.lda('zp', TH); a.sbc('izy', P0)
    a.bcc('rel', 'FOUND')                             # T < end
    a.lda('zp', P0); a.clc(); a.adc('imm', 8); a.sta('zp', P0); a.bcc('rel', 'SCAN'); a.inc('zp', P1)
    a.bra('rel', 'SCAN')
    a.label('OFFJ'); a.jmp('abs', 'OFF')
    a.label('SEND')                                   # past the track's last card: stop our own clock
    a.lda('abs', 0x2E39); a.bne('rel', 'OFFJ'); a.lda('imm', 0xFF); a.sta('abs', 'OT'); a.bra('rel', 'OFFJ')
    a.label('FOUND')
    a.iny(); a.lda('izy', P0); a.tax(); a.iny(); a.lda('izy', P0)     # A = card hi, X = card lo
    a.cmp('abs', 'CURH'); a.bne('rel', 'F1'); a.cpx('abs', 'CURL'); a.bne('rel', 'F1'); a.jmp('abs', 'SHOW')
    # a new card is drawn over several frames, so no frame's work runs long (else the game's own vsync
    # work runs late and the picture jumps): line 0 into the buffer, line 1 (old card still shown),
    # hide the old card, then (its table is no longer latched) upload the cells and show
    a.label('F1')
    a.cmp('abs', 'PRH'); a.bne('rel', 'F2'); a.cpx('abs', 'PRL'); a.beq('rel', 'F3')
    a.label('F2')
    a.sta('abs', 'PRH'); a.stx('abs', 'PRL')
    a.iny(); a.lda('izy', P0); a.sta('abs', 'PBL'); a.iny(); a.lda('izy', P0); a.sta('abs', 'PBH')
    a.stz('abs', 'STG')
    a.label('F3')
    a.lda('abs', 'PRH'); a.sta('zp', P1); a.lda('abs', 'PRL'); a.sta('zp', P0)
    a.lda('abs', 'STG'); a.bne('rel', 'F4')
    a.jsr('abs', 'RND0'); a.inc('abs', 'STG'); a.bra('rel', 'FSH')
    a.label('F4'); a.cmp('imm', 1); a.bne('rel', 'F5')
    a.jsr('abs', 'RND1'); a.inc('abs', 'STG')
    a.label('FSH'); a.lda('abs', 'CURH'); a.beq('rel', 'FRT'); a.jmp('abs', 'SHOW')
    a.label('FRT'); a.rts()
    a.label('F5'); a.lda('abs', 'CURH'); a.beq('rel', 'F6'); a.jmp('abs', 'HIDE')
    a.label('F6')
    a.lda('abs', 'PBL'); a.sta('abs', 'CBL'); a.lda('abs', 'PBH'); a.sta('abs', 'CBH')
    # the VRAM the card needs: if another area is borrowed, put it back (this frame) first
    a.lda('abs', 'CBL'); a.cmp('abs', 'SVL'); a.bne('rel', 'F7'); a.lda('abs', 'CBH'); a.cmp('abs', 'SVH'); a.beq('rel', 'F9')
    a.label('F7'); a.lda('abs', 'SVL'); a.ora('abs', 'SVH'); a.beq('rel', 'F8'); a.jmp('abs', 'RESTORE')
    a.label('F8')
    a.lda('abs', 'CBL'); a.sta('abs', 'SVL'); a.lda('abs', 'CBH'); a.sta('abs', 'SVH')
    a.jsr('abs', 'VADDR'); st0(1); a.lda('zp', TL); a.sta('abs', 0x0002); a.lda('zp', TH); a.sta('abs', 0x0003); st0(2)
    a.tai(0x0002, SAVE, NSAVE)
    a.label('F9')
    a.jsr('abs', 'RNDS')
    a.lda('abs', 'PRH'); a.sta('abs', 'CURH'); a.lda('abs', 'PRL'); a.sta('abs', 'CURL')
    a.stz('abs', 'PRH'); a.stz('abs', 'PRL'); a.stz('abs', 'STG')
    a.label('SHOW')
    a.lda('imm', 0xF1); a.sta('abs', 0x0402); a.lda('imm', 0x01); a.sta('abs', 0x0403)
    a.tia('PALD', 0x0404, 6)
    # our sprites first (highest priority: the 16-per-line limit drops the last ones), then the game's 0-47
    st0(0); st1(SATADDR & 255); st2(SATADDR >> 8); st0(2)
    a.tia('SATB', 0x0002, NSLOT * 8)
    a.tia(0x2620, 0x0002, (64 - NSLOT) * 8)
    a.rts()
    a.label('HIDE')                                   # game's table back, keep the borrowed cells
    a.stz('abs', 'CURH'); a.stz('abs', 'CURL')
    st0(0); st1(SATADDR & 255); st2(SATADDR >> 8); st0(2)
    a.tia(0x2620, 0x0002, 0x200)
    a.rts()
    a.label('OFF')                                    # put the game's own table back (once)
    a.lda('abs', 'CURH'); a.beq('rel', 'OFF9')
    a.stz('abs', 'CURH'); a.stz('abs', 'CURL')
    st0(0); st1(SATADDR & 255); st2(SATADDR >> 8); st0(2)
    a.tia(0x2620, 0x0002, 0x200)
    a.lda('imm', 1); a.sta('abs', 'PEND')
    a.label('OFF9'); a.rts()
    # put the saved VRAM back (if any)
    a.label('RESTORE')
    a.lda('abs', 'SVL'); a.ora('abs', 'SVH'); a.beq('rel', 'RS9')
    a.lda('abs', 'SVL'); a.sta('zp', TL); a.lda('abs', 'SVH'); a.sta('zp', TH); a.jsr('abs', 'VSH')
    st0(0); a.lda('zp', TL); a.sta('abs', 0x0002); a.lda('zp', TH); a.sta('abs', 0x0003); st0(2)
    a.tia(SAVE, 0x0002, NSAVE)
    a.stz('abs', 'SVL'); a.stz('abs', 'SVH')
    a.label('RS9'); a.rts()
    # TL/TH = CB * 64 (VRAM word address of the card's cells)
    a.label('VADDR'); a.lda('abs', 'CBL'); a.sta('zp', TL); a.lda('abs', 'CBH'); a.sta('zp', TH)
    a.label('VSH')
    for _ in range(6): a.asl('zp', TL); a.rol('zp', TH)
    a.rts()
    # T *= 60  (T*64 - T*4)
    a.label('MUL60')
    for _ in range(2): a.asl('zp', TL); a.rol('zp', TH)
    a.lda('zp', TL); a.sta('zp', UL); a.lda('zp', TH); a.sta('zp', UH)
    for _ in range(4): a.asl('zp', TL); a.rol('zp', TH)
    a.lda('zp', TL); a.sec(); a.sbc('zp', UL); a.sta('zp', TL); a.lda('zp', TH); a.sbc('zp', UH); a.sta('zp', TH)
    a.rts()
    # ---------------- render a card (P0 -> card) ----------------
    # card: n0, n0 x (glyph, col), n1, n1 x (glyph, col), nspr, nspr x (line<<3 | k), SAT bytes (16 x 8)
    a.label('RND0')
    a.stz('abs', BUF); a.tii(BUF, BUF + 1, 2 * 2 * NCOL * ROWS - 1)
    a.ldy('imm', 0)
    for L in range(2):
        base = BUF + L * 2 * NCOL * ROWS
        if L: a.label('RND1'); a.ldy('abs', 'RY')
        a.lda('izy', P0); a.sta('abs', 'CNT'); a.iny()
        a.label('RL%d' % L)
        a.lda('abs', 'CNT'); a.bne('rel', 'RC%d' % L); a.jmp('abs', 'RD%d' % L)
        a.label('RC%d' % L)
        a.lda('izy', P0); a.tax(); a.iny()                                   # glyph index
        a.lda('abx', 'GPL'); a.sta('zp', S0); a.lda('abx', 'GPH'); a.sta('zp', S1)
        a.lda('izy', P0); a.tax(); a.iny()                                   # byte column
        a.phy()
        a.lda('abx', 'M11L'); a.clc(); a.adc('imm', base & 255); a.sta('zp', Q0)
        a.lda('abx', 'M11H'); a.adc('imm', base >> 8); a.sta('zp', Q1)
        a.jsr('abs', 'BLIT')
        a.ply(); a.dec('abs', 'CNT'); a.jmp('abs', 'RL%d' % L)
        a.label('RD%d' % L)
        a.sty('abs', 'RY'); a.rts()
    # sprites: upload cells, fill SATB
    a.label('RNDS'); a.ldy('abs', 'RY')
    a.lda('izy', P0); a.sta('abs', 'CNT'); a.iny()
    a.ldx('imm', 0)                                   # SATB offset
    a.stz('abs', 'CELL')
    a.label('SP1')
    a.lda('abs', 'CNT'); a.bne('rel', 'SP2'); a.jmp('abs', 'SP9')
    a.label('SP2')
    a.lda('izy', P0); a.iny(); a.phy(); a.phx()
    a.sta('abs', 'SPB')
    # SAT entry: y, x, pattern, attr
    a.plx(); a.phx()
    a.and_('imm', 0x10); a.beq('rel', 'SPYN'); a.lda('imm', (YTOP + 64) & 255); a.bra('rel', 'SPY1')
    a.label('SPYN'); a.lda('abs', 'SPB')
    a.and_('imm', 8); a.beq('rel', 'SPY0'); a.lda('imm', (YLINE[1] + 64) & 255); a.bra('rel', 'SPY1')
    a.label('SPY0'); a.lda('imm', (YLINE[0] + 64) & 255)
    assert (YLINE[0] + 64) >> 8 == (YLINE[1] + 64) >> 8 == 1 and (YTOP + 64) >> 8 == 0
    a.label('SPY1'); a.sta('abx', 'SATB')
    a.lda('abs', 'SPB'); a.and_('imm', 0x10); a.beq('rel', 'SPH1'); a.lda('imm', 0); a.bra('rel', 'SPH2')
    a.label('SPH1'); a.lda('imm', 1)
    a.label('SPH2'); a.sta('abx', 'SATB+1')
    a.lda('abs', 'SPB'); a.and_('imm', 7); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.asl('acc'); a.asl('acc')
    a.clc(); a.adc('imm', 32); a.sta('abx', 'SATB+2'); a.lda('imm', 0); a.adc('imm', 0); a.sta('abx', 'SATB+3')
    a.lda('abs', 'CELL'); a.clc(); a.adc('abs', 'CBL'); a.sta('zp', TL); a.lda('abs', 'CBH'); a.adc('imm', 0)
    a.sta('zp', TH); a.asl('zp', TL); a.rol('zp', TH)
    a.lda('zp', TL); a.sta('abx', 'SATB+4'); a.lda('zp', TH); a.sta('abx', 'SATB+5')
    a.lda('imm', 0x8F); a.sta('abx', 'SATB+6'); a.lda('imm', 0x01); a.sta('abx', 'SATB+7')
    # cells: left = byte columns 4k, 4k+1; right = 4k+2, 4k+3 of line (SPB>>3)
    for half in range(2):
        a.lda('abs', 'SPB'); a.and_('imm', 7); a.asl('acc'); a.asl('acc')
        if half: a.clc(); a.adc('imm', 2)
        a.tax()
        a.lda('abs', 'SPB'); a.and_('imm', 8); a.beq('rel', 'SL%d' % half)
        a.lda('abx', 'M11L'); a.clc(); a.adc('imm', (BUF + 2 * NCOL * ROWS) & 255); a.sta('zp', Q0)
        a.lda('abx', 'M11H'); a.adc('imm', (BUF + 2 * NCOL * ROWS) >> 8); a.sta('zp', Q1); a.bra('rel', 'SM%d' % half)
        a.label('SL%d' % half)
        a.lda('abx', 'M11L'); a.clc(); a.adc('imm', BUF & 255); a.sta('zp', Q0)
        a.lda('abx', 'M11H'); a.adc('imm', BUF >> 8); a.sta('zp', Q1)
        a.label('SM%d' % half)
        # VRAM address = (CELL0 + CELL) * 64
        a.lda('abs', 'CELL'); a.clc(); a.adc('abs', 'CBL'); a.sta('zp', TL); a.lda('abs', 'CBH'); a.adc('imm', 0)
        a.sta('zp', TH)
        if half: a.inc('zp', TL)                      # the base is even: no carry
        for _ in range(6): a.asl('zp', TL); a.rol('zp', TH)
        st0(0); a.lda('zp', TL); a.sta('abs', 0x0002); a.lda('zp', TH); a.sta('abs', 0x0003); st0(2)
        a.jsr('abs', 'UPCELL')
    a.inc('abs', 'CELL'); a.inc('abs', 'CELL')
    a.plx(); a.txa(); a.clc(); a.adc('imm', 8); a.tax()
    a.ply(); a.dec('abs', 'CNT'); a.jmp('abs', 'SP1')
    a.label('SP9')
    # clear the rest of SATB
    a.label('SPZ'); a.cpx('imm', NSLOT * 8); a.beq('rel', 'SPZ9'); a.stz('abx', 'SATB'); a.inx(); a.bra('rel', 'SPZ')
    a.label('SPZ9'); a.rts()
    # one 16x16 cell from columns Q (left byte = hi) and Q+11 (lo): plane 0 = outline, plane 1 = ink
    a.label('UPCELL')
    a.lda('zp', Q0); a.clc(); a.adc('imm', ROWS); a.sta('zp', S0); a.lda('zp', Q1); a.adc('imm', 0); a.sta('zp', S1)
    for plane in range(2):
        for _ in range(2): a.stz('abs', 0x0002); a.stz('abs', 0x0003)
        a.ldy('imm', 0)
        if plane:
            # advance Q and S by one plane (NCOL*ROWS bytes)
            for zl, zh in ((Q0, Q1), (S0, S1)):
                a.lda('zp', zl); a.clc(); a.adc('imm', (NCOL * ROWS) & 255); a.sta('zp', zl)
                a.lda('zp', zh); a.adc('imm', (NCOL * ROWS) >> 8); a.sta('zp', zh)
        a.label('UC%d' % plane)
        a.lda('izy', S0); a.sta('abs', 0x0002); a.lda('izy', Q0); a.sta('abs', 0x0003)
        a.iny(); a.cpy('imm', ROWS); a.bne('rel', 'UC%d' % plane)
        for _ in range(16 - 2 - ROWS): a.stz('abs', 0x0002); a.stz('abs', 0x0003)
    for zl, zh in ((Q0, Q1),):
        a.lda('zp', zl); a.sec(); a.sbc('imm', (NCOL * ROWS) & 255); a.sta('zp', zl)
        a.lda('zp', zh); a.sbc('imm', (NCOL * ROWS) >> 8); a.sta('zp', zh)
    a.ldx('imm', 32)
    a.label('UCZ'); a.stz('abs', 0x0002); a.stz('abs', 0x0003); a.dex(); a.bne('rel', 'UCZ')
    a.rts()
    # OR one glyph (S -> 44 bytes) into columns Q, Q+11 of plane 0 and plane 1
    a.label('BLIT')
    for pl in range(2):
        a.ldy('imm', 0)
        a.label('BL%d' % pl)
        a.lda('izy', Q0); a.ora('izy', S0); a.sta('izy', Q0)
        a.phy(); a.tya(); a.clc(); a.adc('imm', ROWS); a.tay()
        a.lda('izy', Q0); a.ora('izy', S0); a.sta('izy', Q0)
        a.ply(); a.iny(); a.cpy('imm', ROWS); a.bne('rel', 'BL%d' % pl)
        if pl == 0:
            a.lda('zp', S0); a.clc(); a.adc('imm', 2 * ROWS); a.sta('zp', S0); a.bcc('rel', 'BLS'); a.inc('zp', S1)
            a.label('BLS')
            a.lda('zp', Q0); a.clc(); a.adc('imm', (NCOL * ROWS) & 255); a.sta('zp', Q0)
            a.lda('zp', Q1); a.adc('imm', (NCOL * ROWS) >> 8); a.sta('zp', Q1)
    a.rts()
    # ---------------- data ----------------
    for nm, n in (('CURL', 1), ('CURH', 1), ('PEND', 1), ('PRL', 1), ('PRH', 1), ('PBL', 1), ('PBH', 1), ('STG', 1), ('RY', 1), ('CNT', 1), ('CELL', 1), ('SPB', 1), ('ZSAVE', 12)):
        a.label(nm); a.db(bytes(n))
    a.label('PALD'); a.db(bytes([0, 0, 0, 0, 0xFF, 0x01]))          # colours 1, 2, 3
    a.label('SATB'); a.db(bytes(NSLOT * 8))
    a.label('M11L'); a.db(bytes((k * ROWS) & 255 for k in range(NCOL)))
    a.label('M11H'); a.db(bytes((k * ROWS) >> 8 for k in range(NCOL)))
    a.label('GPL'); a.dlh(['GL%d' % k for k in range(len(gl))], 0)
    a.label('GPH'); a.dlh(['GL%d' % k for k in range(len(gl))], 1)
    # cards
    cards = []; entries = {}; nc = 0
    for t, cs in sorted(tracks.items()):
        ent = []
        for s, e, lines in cs:
            top = lines[0].startswith('^')
            ls = [lines[0].lstrip('^')] + lines[1:]
            if len(ls) == 1: ls = (ls + ['']) if top else ([''] + ls)
            body = bytearray(); spr = []
            for L, line in enumerate(ls):
                x0, chs = layout(line) if line else (0, [])
                body.append(len(chs))
                for ch, sh, col in chs: body += bytes([gidx[(ch, sh)], col])
                if line:
                    w = 6 * len(line) + 1
                    for k in range(x0 // 32, (x0 + w + 31) // 32): spr.append(L << 3 | k | (0x10 if top and L == 0 else 0))
            assert len(spr) <= NSLOT, (t, lines)
            body.append(len(spr)); body += bytes(spr)
            cards.append(('C%d' % nc, bytes(body)))
            cb = (bases or {}).get(t)
            cb = cb[len(ent)] if cb else 0x1D4
            assert cb % 2 == 0 and 0x40 <= cb <= 0x1FC - 2 * nsprites(lines)
            ent.append((round(s * FPS), round(e * FPS), 'C%d' % nc, cb)); nc += 1
        entries[t] = ent
    a.label('OT'); a.db([0xFF]); a.label('OCL'); a.db([0]); a.label('OCH'); a.db([0])   # our clock (track, frames)
    a.label('CBL'); a.db([0]); a.label('CBH'); a.db([0])          # cell base of the card shown
    a.label('SVL'); a.db([0]); a.label('SVH'); a.db([0])          # cell base saved in SAVE (0 = none)
    a.label('TRKL'); a.dlh([('T%d' % t) if t in entries else None for t in range(64)], 0)
    a.label('TRKH'); a.dlh([('T%d' % t) if t in entries else None for t in range(64)], 1)
    for t, ent in entries.items():
        a.label('T%d' % t)
        for s, e, c, b in ent: a.dw([s, e, c, b])
        a.db(b'\x00\xff')
    for nm, body in cards: a.label(nm); a.db(body)
    for k, g in enumerate(gl): a.label('GL%d' % k); a.db(g)
    img = a.assemble()
    assert len(img) <= SCRATCH - ORG, ('subtitles over two banks', prog, len(img))
    assert SAVE + NSAVE <= SCRATCH + 0x2000
    banks = 2
    rep = ['subtitles %s: %d tracks, %d cards, %d glyphs (%d chars), %d bytes' % (prog, len(entries), nc, len(gl), len(chars), len(img))]
    return dict(image=img, banks=banks, labels=a.labels, entry=a.labels['ENTRY'], report=rep, tracks=tracks)


def apply(D, prog, bank, e, scratch):
    """patch the program's vsync sprite copy: map bank, bank+1 at $8000-$BFFF, the scratch bank at $C000 / JMP entry"""
    if True:
        sec, site = PROGS[prog]
        o = sec * 2048 + site - 0x4000
        assert bytes(D[o:o + len(SITE_ORIG)]) == SITE_ORIG, prog
        D[o:o + 14] = bytes([0xA9, bank, 0x53, 0x10, 0x1A, 0x53, 0x20, 0xA9, scratch, 0x53, 0x40, 0x4C, e & 255, e >> 8])


if __name__ == '__main__':
    for pr in PROGS: print('\n'.join(build(pr)['report']))
