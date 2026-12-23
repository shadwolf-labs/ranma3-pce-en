"""Subtitle engine for game 3 (Datou, 1992): the game-1 engine (tools/r1_engine.py), loaded as a separate module
instance with game-3 constants, plus game 3's own loader.

Differences from game 1:
  * the translation needs the System Card 3.0 (like games 1 and 2). Game 3 itself uses Super RAM banks $68-$77
    when a 3.0 card is present (EX_MEMOPEN + 8); banks $78-$7F are never touched (survey 2026-12-20), so:
    subtitle blobs in $78/$79 (bank code $98), banked engine body in $7A, extra data (captions, logo) from $7B.
  * every scene runs in "banked" mode (engine body in Super RAM): only the stub page $3F00-$3FFF stays resident.
  * loader copies: 4994 installs a 0x7F-byte loader (vars $269C/$26A0/$26A8, SEI/CLI around CD_READ); stage
    copies ($2FE4) and game-1 leftovers ('other' $2E31, 6530 = game 1 'title' $269D) are 0x79 bytes as in game 1.
  * engine/blob sectors: the 150 empty sectors at the end of the data track (10818-10967).
  * a loaded program is a cutscene if its sector is >= $1200 (4608): scenes 4770-10338; stages, title and
    hub programs below that never load the engine (BOOT also ignores programs not in its table).
"""
import os, sys, importlib.util
sys.path.insert(0, os.path.dirname(__file__))
from asm import Asm

_spec = importlib.util.spec_from_file_location('_r1_engine_for_r3', os.path.join(os.path.dirname(__file__), 'r1_engine.py'))
E = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(E)

ENGINE_SECTOR = 10818
E.ENGINE_SECTOR = ENGINE_SECTOR
E.ENGB = 0x7A
E.XDATA_BANK = 0x7B
E.CAPTION_SECTOR = 10966          # opening captions image (2 sectors, last two of the track)
E.XDATA_SECTOR = 10940
E.XDATA_SECS = 26
SUPER = 0x78                      # blob bank (and +1); scene table byte 0x98 = SUPER + $20
SUPER_CODE = SUPER + 0x20
SCENE_MIN_HI = 0x12               # loader: FD >= this -> cutscene, load ENGINE
TITLE_PROG = 3330                 # opening part 2 + title: gets the T3 image (tools/r3_title.py)
T3_SECTOR = 10940                 # T3 image (code + English title BAT: T3_SECS sectors), then title tiles (T3_TILE_SECS)
T3_SECS = 2
T3_LEN = 0x900                    # bytes of the T3 image read to $3600 ($3600-$3EFF)
T3_TILE_SECS = 9
PRE = 0x35A0                      # in the engine image's gap after BOOT's code: the engine's scratch (SATE) later, but
                                  # PRE only runs straight after the image is read, before BOOT
for k in ('ENGB', 'XDATA_BANK', 'CAPTION_SECTOR', 'XDATA_SECTOR', 'XDATA_SECS', 'RES_SECS', 'BNK_SECS', 'ENGINE_SECS',
          'IMG', 'IMG_LEN', 'STUB', 'BOOT_A', 'BODY_A', 'SCN_A', 'BANKED', 'LOADER', 'CAPTION_ADDR', 'CAPTION_LEN', 'FPS'):
    globals()[k] = getattr(E, k)
ENGINE_SECS = E.ENGINE_SECS

# loader variants: (length, arg save FC,FD,FE,F8; 8-byte ZP save; MPR4 save; SEI/CLI around CD_READ)
VARIANTS = {'title3': (0x7F, 0x269C, 0x26A0, 0x26A8, True), 'stage': (0x79, 0x2FE4, 0x2FE8, 0x2FF0, False),
            'other': (0x79, 0x2E31, 0x2E35, 0x2E3D, False), 'title1': (0x79, 0x269D, 0x26A1, 0x26A9, False)}
LOADER_COPIES = {4994: 'title3', 2178: 'stage', 2434: 'stage', 2562: 'stage', 2690: 'stage', 2818: 'stage',
                 2946: 'stage', 3714: 'stage', 1087: 'other', 5888: 'other', 6530: 'title1'}


def sei(a, si):
    """SEI where the original copy has it, else NOP: every copy then has the same layout, so the engine's JSR REST
    (one address) lands on the REST of whichever copy is resident (each restores from its own save area)"""
    a.sei() if si else a.db([0xEA])


def cli(a, si):
    a.cli() if si else a.db([0xEA])


def loader(variant):
    """the loader for $2616.. : same entry behaviour as the original (JMP $2616: load the program, JMP $4000), and
    after a cutscene load the engine image is read to IMG and BOOT runs. Returns (code padded to the copy length,
    labels). (The original's second entry, call-and-return, is never used in game 3: no JSR/JMP to it.)"""
    n, a4, b8, m4, si = VARIANTS[variant]
    a = Asm(E.LOADER)
    a.tii(0x20FC, a4, 3)
    a.lda('zp', 0xF8); a.sta('abs', a4 + 3)
    a.jsr('abs', 'SAVE')
    a.label('L1'); a.jsr('abs', 'REST')
    sei(a, si)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'L1')
    cli(a, si)
    a.jsr('abs', 'REST')
    # cutscenes (FD >= $12) and the title program 3330 ($0D02) take the engine path; PRE sorts them out
    a.lda('zp', 0xFD); a.cmp('imm', SCENE_MIN_HI); a.bcs('rel', 'L2')
    a.cmp('imm', TITLE_PROG >> 8); a.bne('rel', 'GO'); a.lda('zp', 0xFE); a.cmp('imm', TITLE_PROG & 0xFF); a.bne('rel', 'GO')
    a.label('L2'); a.tii('CONST', 0x20F8, 8)
    sei(a, si)
    a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'L2')
    cli(a, si)
    a.jmp('abs', PRE)
    a.label('GO'); a.jmp('abs', 0x4000)
    a.label('SAVE'); a.tii(0x20F8, b8, 8); a.tma('imm', 0x10); a.sta('abs', m4); a.rts()
    a.label('REST'); a.tii(b8, 0x20F8, 8); a.lda('abs', m4); a.tam('imm', 0x10); a.rts()
    a.label('CONST'); a.db([E.IMG_LEN & 0xFF, E.IMG_LEN >> 8, E.IMG & 0xFF, E.IMG >> 8, ENGINE_SECTOR >> 16,
                             (ENGINE_SECTOR >> 8) & 0xFF, ENGINE_SECTOR & 0xFF, 0])
    code = a.assemble()
    assert len(code) <= n, (variant, len(code), n)
    return code + bytes(n - len(code)), a.labels


def pre(rest):
    """PRE: program 3330 -> read the T3 image to $3600 and run it; anything else -> the engine's BOOT"""
    import r3_title
    a = Asm(PRE)
    a.jsr('abs', rest)
    a.lda('zp', 0xFD); a.cmp('imm', TITLE_PROG >> 8); a.bne('rel', 'PB')
    a.lda('zp', 0xFE); a.cmp('imm', TITLE_PROG & 0xFF); a.bne('rel', 'PB')
    a.label('P1'); a.tii('PC', 0x20F8, 8); a.sei(); a.jsr('abs', 0xE009); a.cli(); a.cmp('imm', 0); a.bne('rel', 'P1')
    a.jmp('abs', r3_title.T3ADDR)
    a.label('PB'); a.jmp('abs', E.ENGINE)
    a.label('PC'); a.db([T3_LEN & 0xFF, T3_LEN >> 8, r3_title.T3ADDR & 0xFF, r3_title.T3ADDR >> 8,
                         T3_SECTOR >> 16, (T3_SECTOR >> 8) & 0xFF, T3_SECTOR & 0xFF, 0])
    return a.assemble()


E.SUBQ_BUSY_CHECK = True
E.LEAVE_STOP = (0x02,)        # track 2 = the data track
E.SCN_SPLIT = True           # 46+ scenes: BOOT's table as columns (see r1_engine)
# $3FFF stays the opening's own byte: program 4994 reads it as a once-only flag (0 at power-on -> it checks the save
# memory, then stores $FF there). The engine's variables end at $3FFE.
E.VARNAMES = E.VARNAMES + [('BSYC', 1), ('LVC', 1), ('OPEN3FFF', 1)]   # BSYC/LVC: LEAVE_STOP
E.VARS = 0x4000 - sum(n for _, n in E.VARNAMES)


def engine(scenes):
    """as r1_engine.engine; the loader labels it needs (REST) come from the game-3 'title3' loader (every copy has
    REST at the same address); PRE is added in the image's gap"""
    E.loader = lambda v: loader('title3')
    code, L, bcode, BL = E.engine(scenes)
    code = bytearray(code)
    p = pre(loader('title3')[1]['REST'])
    o = PRE - E.IMG
    assert PRE + len(p) <= E.BODY_A and not any(code[o:o + len(p)]), 'PRE does not fit the gap'
    code[o:o + len(p)] = p
    return bytes(code), L, bcode, BL


if __name__ == '__main__':
    for v in VARIANTS:
        c, L = loader(v); print(v, len(c.rstrip(b'\0')), 'of', VARIANTS[v][0])
    code, L, b, BL = engine([dict(sector=5154, blob_sector=10820, blob_count=4, bank=SUPER_CODE)] * 50)
    print('engine', len(code), {k: hex(L[k]) for k in ("BOOT", "PLAY0", "FRAME", "SPRD")})
