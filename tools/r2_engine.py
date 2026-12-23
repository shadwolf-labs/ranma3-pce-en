"""Game 2 (Toraware no Hanayome): English text engine, patched into the main program (sectors 378-389 ->
$4000-$9FFF) and fed from the English store in Super RAM (System Card 3.0; loaded at boot by r2_cardcheck).

Messages. The script shows message "#<group>_<n>" by scanning its block for the label ($7536..: JSR $6991
compares names) and then calls the window routine $59CB with [$00] = the message body. At $755B (where [$00]
is set from [$10]) we JSR ENLOOK instead: it reads the label just before the body, finds (group, n) in the
store's index and copies the English body to BUF (our free space in the program), [$00] = BUF. Not found:
[$00] = the Japanese body as before.

Drawing. Store bodies start with code 08 (unused by the game; its jump-table entry was an RTS), which switches
the message to English mode: every two ASCII bytes are drawn together in one 12-px cell from our 5x9 font, so
a 16-cell line holds 32 letters. Line breaks 06, paging, colour 01, waits 03, indent 0A etc. stay the game's.

Patches:
  $59CB  LDA #$0F / STA $32FF (message start)  -> JSR INIT / NOP / NOP   (INIT also clears English mode)
  $5A03  JSR $6038 (byte -> SJIS code)         -> JSR CONV  (English mode: two ASCII bytes -> F9/F8 < $80)
  $5A27  JSR $E060 (font)                      -> JSR FONT  (F9 < $80: our two-letter cell; else the BIOS)
  $5A59  code 08 handler (was $5F8E: RTS)      -> SETEN
  $755B  LDA $10/STA $00/LDA $11/STA $01       -> JSR ENLOOK + 5 NOP
Free space: $995F-$9FFF (1697 bytes of $FF in the original program, untouched while the game runs).

Store (Super RAM from bank XB, loaded from the disc's free end sectors):
  bank XB +0     font: 12 rows x 96 chars (row r of char c at r*96 + c-$20)
  bank XB +$480  index: entries [group lo, group hi, n, bank, offset lo, offset hi(+$C0)], end = group $FFFF
  bank XB+1 +0   list names: [SJIS 0][08 English 0]..., FF  (LCOPY, hooked into the list builder at $56A2)
  then bodies (0-terminated; never across a bank end)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import Asm
import r2_font

PROG_SEC, PROG_N, PROG_A = 378, 12, 0x4000
FREE, FREE_END = 0x995F, 0xA000
# the three chapter programs (loaded at $4000) share this code with other layouts: chapter 1 addresses are
# mapped into chapters 2 / 3 by r2_progmap (matching the surrounding code; program-address operands ignored)
PROGS = {'ch1': (378, 0x995F, 0xA000), 'ch2': (16399, 0x9498, 0x9498 + 2920), 'ch3': (30343, 0x94BE, 0x94BE + 2882)}
MAP_DELTAS = {'ch2': [-279, -277, -278, -56, -40], 'ch3': [-211, -219, -703, 2518, -1]}
CH1_ONLY = {0x4E13, 0x4E2D, 0x4E34, 0x4E64, 0x4E6B, 0x4E78}    # the title's Continue load routine


def addr_map(D, prog, addrs):
    """{ch1 address: address in prog}; asserts a clean match for each"""
    if prog == 'ch1': return {a: a for a in addrs}
    import r2_progmap
    D0 = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'work', 'r2_data.bin'), 'rb').read()
    pr = r2_progmap.progs(D0); out = {}                      # always the original programs
    for a in addrs:
        b, hard, soft, uniq = r2_progmap.locate(pr['ch1'], pr[prog], a, MAP_DELTAS[prog])
        assert hard <= 1 and uniq, (prog, hex(a), hex(b), hard)
        out[a] = b
    return out
BUF_GLYPH = 0x32DF                # the game's 24-byte glyph buffer (12 rows x 2 bytes)
XB = 0x68
IDX_OFF = 0x480
MAXBODY = 640                     # BUF size


def font_planar():
    rows = [r2_font.glyph_rows(chr(c)) for c in range(0x20, 0x80)]
    return bytes(rows[c][r] for r in range(12) for c in range(96))


def map6(a):
    a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('imm', XB); a.tam('imm', 0x40)


def unmap6(a):
    a.pla(); a.tam('imm', 0x40); a.plp()


SYS = {   # the wait icon covers the right half of the last cell: every last line has an odd letter count
    'S_SAVE6': b'\x08Save ',                                   # menu item (6)
    'S_LOAD6': b'\x08Load ',                                   # menu item / overwrite chunk (6)
    'S_ASK': b'\x08Save which file? \x00',                      # (Load which file?)
    'S_CANCEL': b'\x08Cancel     \x0c',                        # first save-list item, 13 bytes
    'S_FILE': b'\x08Ranma 1\x0c',                              # file names, 9 bytes, digit at +7
    'S_DONE': b'\x08Save complete. \x00',
    'S_NOFILE': b'\x08There is no file.\x00',
    'S_NOMEM': b'\x08Not enough free backup\x06memory.\x00',
    'S_ERR': b'\x08Save failed:\x06an error occurred. \x00',
    'S_BATTLE': b"\x08You can't save or load\x06during a battle!!\x00",
}
# TII at address: (original source, our text)
SYS_TII = {0x4BEA: (0x3138, 'S_SAVE6'), 0x4BF4: (0x314E, 'S_LOAD6'), 0x4C11: (0x3154, 'S_ASK'),
           0x4C18: (0x3138, 'S_CANCEL'), 0x4C48: (0x314E, 'S_LOAD6'), 0x4C4F: (0x314E, 'S_CANCEL'),
           0x4C8C: (0x3186, 'S_DONE'), 0x4CB9: (0x3186, 'S_DONE'), 0x4CC0: (0x314E, 'S_LOAD6'),
           0x4CDB: (0x31F7, 'S_NOFILE'), 0x4CE4: (0x31C7, 'S_NOMEM'), 0x4CED: (0x319B, 'S_ERR'),
           0x4CF9: (0x314E, 'S_LOAD6'), 0x4E2D: (0x3154, 'S_ASK'), 0x4E34: (0x314E, 'S_LOAD6'),
           0x4E64: (0x3186, 'S_DONE'), 0x4E6B: (0x314E, 'S_LOAD6'), 0x4E78: (0x31F7, 'S_NOFILE')}


def build(D=None, prog='ch1'):
    sec, free, free_end = PROGS[prog]
    sites = [0x59CB, 0x5A03, 0x5A27, 0x5A59, 0x755B, 0x56A2, 0x6158, 0x4C24, 0x7FF6, 0x7FFA, 0x6038, 0x5F8E] + \
            [x for x in [0x4E13] + sorted(SYS_TII) if prog == 'ch1' or x not in CH1_ONLY]
    M = addr_map(D, prog, sites)
    a = Asm(free)
    a.label('ENF'); a.db([0])
    a.label('SETEN'); a.lda('imm', 1); a.sta('abs', 'ENF'); a.rts()
    a.label('INIT'); a.lda('imm', 0x0F); a.sta('abs', 0x32FF); a.stz('abs', 'ENF'); a.rts()
    # ---- CONV: A = current byte (>= $10). English: F9 = it, F8 = next byte if printable else space ----
    a.label('CONV'); a.ldx('abs', 'ENF'); a.bne('rel', 'CV1'); a.jmp('abs', M[0x6038])
    a.label('CV1'); a.sta('zp', 0xF9)
    a.ldy('imm', 1); a.lda('izy', 0x00); a.cmp('imm', 0x20); a.bcc('rel', 'CV2')
    a.sta('zp', 0xF8); a.lda('imm', 2); a.bra('rel', 'CV3')
    a.label('CV2'); a.lda('imm', 0x20); a.sta('zp', 0xF8); a.lda('imm', 1)
    a.label('CV3'); a.clc(); a.adc('zp', 0x00); a.sta('zp', 0x00); a.bcc('rel', 'CV4'); a.inc('zp', 0x01)
    a.label('CV4'); a.sec(); a.rts()
    # ---- FONT: F9 >= $80 -> BIOS font; else draw F9 (left) and F8 (right) into the glyph buffer ----
    a.label('FONT'); a.lda('zp', 0xF9); a.bpl('rel', 'FN1'); a.jmp('abs', 0xE060)
    a.label('FN1')
    a.sec(); a.sbc('imm', 0x20); a.sta('zp', 0xFA); a.lda('imm', 0xC0); a.sta('zp', 0xFB)
    a.lda('zp', 0xF8); a.sec(); a.sbc('imm', 0x20); a.sta('zp', 0xFC); a.lda('imm', 0xC0); a.sta('zp', 0xFD)
    map6(a)
    a.clx()
    a.label('FN2')
    a.lda('izp', 0xFC); a.sta('zp', 0xFE)
    for _ in range(6): a.lsr('acc')
    a.ora('izp', 0xFA); a.sta('abx', BUF_GLYPH)
    a.lda('zp', 0xFE); a.asl('acc'); a.asl('acc'); a.sta('abx', BUF_GLYPH + 1)
    for p in (0xFA, 0xFC):
        a.lda('zp', p); a.clc(); a.adc('imm', 96); a.sta('zp', p); a.bcc('rel', 'FN3_%X' % p); a.inc('zp', p + 1)
        a.label('FN3_%X' % p)
    a.inx(); a.inx(); a.cpx('imm', 24); a.bne('rel', 'FN2')
    unmap6(a)
    a.cla(); a.rts()
    # ---- ENLOOK: [$10] = Japanese body; label "#ggg_nn\0" just before it ----
    a.label('ENLOOK')
    a.lda('zp', 0x10); a.sta('zp', 0x00); a.lda('zp', 0x11); a.sta('zp', 0x01)     # default: Japanese
    # $FA/$FB = body - 2 (last label byte), walk back to '#'
    a.lda('zp', 0x10); a.sec(); a.sbc('imm', 2); a.sta('zp', 0xFA); a.lda('zp', 0x11); a.sbc('imm', 0); a.sta('zp', 0xFB)
    a.label('EL1'); a.lda('izp', 0xFA); a.cmp('imm', 0x23); a.beq('rel', 'EL2')
    a.lda('zp', 0xFA); a.bne('rel', 'EL1a'); a.dec('zp', 0xFB)
    a.label('EL1a'); a.dec('zp', 0xFA); a.bra('rel', 'EL1')
    # parse decimal group -> $FC/$FD, n -> $FE
    a.label('EL2'); a.stz('zp', 0xFC); a.stz('zp', 0xFD); a.stz('zp', 0xFE)
    a.ldy('imm', 1)
    a.label('EL3'); a.lda('izy', 0xFA); a.cmp('imm', 0x5F); a.beq('rel', 'EL4')
    a.sec(); a.sbc('imm', 0x30); a.pha()
    # FC/FD *= 10
    a.lda('zp', 0xFC); a.asl('acc'); a.sta('zp', 0xF8); a.lda('zp', 0xFD); a.rol('acc'); a.sta('zp', 0xF9)   # x2
    a.asl('zp', 0xFC); a.rol('zp', 0xFD); a.asl('zp', 0xFC); a.rol('zp', 0xFD); a.asl('zp', 0xFC); a.rol('zp', 0xFD)  # x8
    a.lda('zp', 0xFC); a.clc(); a.adc('zp', 0xF8); a.sta('zp', 0xFC); a.lda('zp', 0xFD); a.adc('zp', 0xF9); a.sta('zp', 0xFD)
    a.pla(); a.clc(); a.adc('zp', 0xFC); a.sta('zp', 0xFC); a.bcc('rel', 'EL3a'); a.inc('zp', 0xFD)
    a.label('EL3a'); a.iny(); a.bra('rel', 'EL3')
    a.label('EL4'); a.iny()
    a.label('EL5'); a.lda('izy', 0xFA); a.beq('rel', 'EL6')
    a.sec(); a.sbc('imm', 0x30); a.pha()
    a.lda('zp', 0xFE); a.asl('acc'); a.sta('zp', 0xF8); a.asl('acc'); a.asl('acc'); a.clc(); a.adc('zp', 0xF8); a.sta('zp', 0xFE)
    a.pla(); a.clc(); a.adc('zp', 0xFE); a.sta('zp', 0xFE)
    a.iny(); a.bra('rel', 'EL5')
    # search the index (bank XB at $C000 + IDX_OFF)
    a.label('EL6')
    map6(a)
    a.lda('imm', (0xC000 + IDX_OFF) & 0xFF); a.sta('zp', 0xFA); a.lda('imm', (0xC000 + IDX_OFF) >> 8); a.sta('zp', 0xFB)
    a.label('ES1'); a.ldy('imm', 1); a.lda('izy', 0xFA); a.cmp('imm', 0xFF); a.beq('rel', 'ENO')
    a.cmp('zp', 0xFD); a.bne('rel', 'ES2')
    a.lda('izp', 0xFA); a.cmp('zp', 0xFC); a.bne('rel', 'ES2')
    a.ldy('imm', 2); a.lda('izy', 0xFA); a.cmp('zp', 0xFE); a.beq('rel', 'EFOUND')
    a.label('ES2'); a.lda('zp', 0xFA); a.clc(); a.adc('imm', 6); a.sta('zp', 0xFA); a.bcc('rel', 'ES1'); a.inc('zp', 0xFB)
    a.bra('rel', 'ES1')
    a.label('ENO'); unmap6(a); a.rts()
    a.label('EFOUND')
    a.ldy('imm', 4); a.lda('izy', 0xFA); a.sta('zp', 0xFC); a.iny(); a.lda('izy', 0xFA); a.sta('zp', 0xFD)
    a.ldy('imm', 3); a.lda('izy', 0xFA); a.tam('imm', 0x40)           # body bank
    a.lda('imm', '<BUF'); a.sta('zp', 0xFA); a.lda('imm', '>BUF'); a.sta('zp', 0xFB)
    a.cly()
    a.label('EC1'); a.lda('izy', 0xFC); a.sta('izy', 0xFA); a.beq('rel', 'EC2')
    a.iny(); a.bne('rel', 'EC1'); a.inc('zp', 0xFD); a.inc('zp', 0xFB); a.bra('rel', 'EC1')
    a.label('EC2')
    a.lda('imm', '<BUF'); a.sta('zp', 0x00); a.lda('imm', '>BUF'); a.sta('zp', 0x01)
    unmap6(a); a.rts()
    # ---- LCOPY (list builder $56A2): copy list item [$02] to $330D+[$82]; English from the name table ----
    a.label('LCOPY')
    a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('imm', XB + 1); a.tam('imm', 0x40)
    a.stz('zp', 0xFA); a.lda('imm', 0xC0); a.sta('zp', 0xFB)
    a.label('LC1'); a.lda('izp', 0xFA); a.cmp('imm', 0xFF); a.beq('rel', 'LNO')
    a.cly()
    a.label('LC2'); a.lda('izy', 0xFA); a.cmp('izy', 0x02); a.bne('rel', 'LNX'); a.cmp('imm', 0); a.beq('rel', 'LHIT')
    a.iny(); a.bra('rel', 'LC2')
    a.label('LNX'); a.cly()
    a.label('LN1'); a.lda('izy', 0xFA); a.beq('rel', 'LN2'); a.iny(); a.bra('rel', 'LN1')
    a.label('LN2'); a.iny()
    a.label('LN3'); a.lda('izy', 0xFA); a.beq('rel', 'LN4'); a.iny(); a.bra('rel', 'LN3')
    a.label('LN4'); a.iny(); a.tya(); a.clc(); a.adc('zp', 0xFA); a.sta('zp', 0xFA); a.bcc('rel', 'LC1'); a.inc('zp', 0xFB)
    a.bra('rel', 'LC1')
    a.label('LHIT'); a.iny(); a.ldx('zp', 0x82)
    a.label('LH1'); a.lda('izy', 0xFA); a.beq('rel', 'LH2'); a.sta('abx', 0x330D); a.inx(); a.iny(); a.bra('rel', 'LH1')
    a.label('LH2'); unmap6(a); a.rts()
    a.label('LNO'); unmap6(a)                      # not in the table: the original copy
    a.ldx('zp', 0x82); a.cly()
    a.label('LO1'); a.lda('izy', 0x02); a.beq('rel', 'LO2'); a.sta('abx', 0x330D); a.iny(); a.inx(); a.bra('rel', 'LO1')
    a.label('LO2'); a.rts()
    # ---- LINIT (list window start $6158): also leave English mode (list items switch it on with 08) ----
    a.label('LINIT'); a.lda('imm', 0x0C); a.sta('abs', 0x32FF); a.stz('abs', 'ENF'); a.rts()
    # ---- system texts (save / load / battle): the game copies them with TII from RAM it loads from disc;
    # we point those copies here. 'Save '/'Load ' chunks are 6 bytes: the game overwrites a text's first
    # 6 bytes with the Load chunk when loading (so every text that gets this starts with 08 'Save ').
    for k, s in SYS.items():
        a.label(k); a.db(list(s))
    a.label('BUF')
    code = a.assemble(); L = a.labels
    if prog == 'ch1': assert L['BUF'] + MAXBODY <= CARD_STUB - 64, ('engine + buffer too big', hex(L['BUF']), MAXBODY)
    else: assert L['BUF'] + MAXBODY <= free_end - 64, ('engine + buffer too big', prog)   # last 64: card stub
    w = lambda k: bytes([L[k] & 255, L[k] >> 8])
    patches = [(free, code),
               (M[0x59CB], bytes([0x20]) + w('INIT') + bytes([0xEA, 0xEA])),
               (M[0x5A03], bytes([0x20]) + w('CONV')),
               (M[0x5A27], bytes([0x20]) + w('FONT')),
               (M[0x5A59], w('SETEN')),
               (M[0x755B], bytes([0x20]) + w('ENLOOK') + bytes([0xEA] * 5)),
               (M[0x56A2], bytes([0x20]) + w('LCOPY') + bytes([0x80, 0x08, 0xEA])),    # -> BRA past the copy
               (M[0x6158], bytes([0x20]) + w('LINIT') + bytes([0xEA, 0xEA])),
               (M[0x4C24], w('S_FILE')),
               (M[0x7FF6], bytes([L['S_BATTLE'] & 255])), (M[0x7FFA], bytes([L['S_BATTLE'] >> 8]))]
    orig = {M[0x59CB]: ORIG[0x59CB], M[0x5A03]: bytes([0x20, M[0x6038] & 255, M[0x6038] >> 8]),
            M[0x5A27]: ORIG[0x5A27], M[0x755B]: ORIG[0x755B], M[0x56A2]: ORIG[0x56A2], M[0x6158]: ORIG[0x6158],
            M[0x4C24]: ORIG[0x4C24]}
    if prog == 'ch1':
        patches.append((0x4E13, w('S_FILE'))); orig[0x4E13] = ORIG[0x4E13]
        orig[0x5A59] = ORIG[0x5A59]; orig[0x7FF6] = ORIG[0x7FF6]; orig[0x7FFA] = ORIG[0x7FFA]
    else:
        orig[M[0x5A59]] = bytes([M[0x5F8E] & 255, M[0x5F8E] >> 8])       # code 08's jump-table entry (an RTS)
        orig[M[0x7FF6]] = None; orig[M[0x7FFA]] = None                      # the battle message's own address
    for at, (src, k) in SYS_TII.items():
        if at not in M: continue
        orig[M[at] + 1] = bytes([src & 255, src >> 8])
        patches.append((M[at] + 1, w(k)))
    return patches, L, orig


ORIG = {0x59CB: bytes.fromhex('a90f8dff32'), 0x5A03: bytes.fromhex('203860'), 0x5A27: bytes.fromhex('2060e0'),
        0x5A59: bytes.fromhex('8e5f'), 0x755B: bytes.fromhex('a5108500a5118501'),
        0x56A2: bytes.fromhex('a682b102f007'), 0x6158: bytes.fromhex('a90c8dff32'),
        0x4C24: bytes.fromhex('4531'), 0x4E13: bytes.fromhex('4531'), 0x7FF6: bytes.fromhex('3e'), 0x7FFA: bytes.fromhex('7f')}


def apply(D, prog='ch1'):
    """Patch a chapter program inside the data-track image D (bytearray of user data)."""
    patches, L, orig = build(D, prog)
    sec, free, free_end = PROGS[prog]
    base = sec * 2048 - PROG_A
    for a, b in patches:
        if a in orig:
            if orig[a] is not None: assert D[base + a:base + a + len(orig[a])] == orig[a], (prog, hex(a))
        else: assert set(D[base + a:base + a + len(b)]) == {0xFF}, (prog, hex(a))
        D[base + a:base + a + len(b)] = b
    return L


def names_table(names):
    """names: {Japanese: English} -> [SJIS 0][08 English 0]... FF (bank XB+1 at $C000)."""
    t = bytearray()
    for j, e in names.items():
        t += j.encode('shift_jis') + b'\0' + b'\x08' + e.encode('ascii') + b'\0'
    t += b'\xff'; assert len(t) < 0x2000
    return bytes(t)


def store(msgs, names):
    """msgs: {(group, n): body bytes (starting with 08, 0-terminated)}, names: {jp: en} -> Super RAM image."""
    font = font_planar(); assert len(font) <= IDX_OFF
    keys = sorted(msgs)
    idx_len = 6 * len(keys) + 2
    img = bytearray(IDX_OFF + idx_len)
    img[:len(font)] = font
    assert len(img) <= 0x2000
    img += bytes(0x2000 - len(img)) + names_table(names)
    pos = len(img); idx = bytearray()
    for k in keys:
        b = msgs[k]; assert b[-1] == 0 and len(b) <= MAXBODY, (k, len(b))
        if pos // 0x2000 != (pos + len(b) - 1) // 0x2000: pos = (pos // 0x2000 + 1) * 0x2000
        if len(img) < pos: img += bytes(pos - len(img))
        img += b
        off = 0xC000 + pos % 0x2000
        idx += bytes([k[0] & 255, k[0] >> 8, k[1], XB + pos // 0x2000, off & 255, off >> 8])
        pos += len(b)
    idx += b'\xff\xff'
    img[IDX_OFF:IDX_OFF + len(idx)] = idx
    assert len(img) <= 24 * 0x2000
    return bytes(img)


# ---------------- title screen (boot program, sectors 2-9 at $4000) ----------------
BOOT_SEC, BOOT_A = 2, 0x4000
TITLE_HOOK, TITLE_HOOK_ORIG = 0x5170, bytes.fromhex('ee862e')       # INC $2E86 (after the picture is unpacked)
TITLE_STUB = 0x5F9B                                                  # 101 bytes of $FF padding


def vram_patch_image(blocks, cells, org=0xA000):
    """VRAM writer for two Super RAM banks mapped at org (entry = org):
    blocks [(VRAM word address, bytes)] written with one TIA each; cells [(VRAM word address, word)]."""
    merged = []                                                       # adjacent blocks -> one TIA
    for ad, b in sorted(blocks):
        if merged and merged[-1][0] + len(merged[-1][1]) // 2 == ad: merged[-1] = (merged[-1][0], merged[-1][1] + b)
        else: merged.append((ad, b))
    blocks = merged
    a = Asm(org)
    st0 = lambda v: a.db([0x03, v]); st1 = lambda v: a.db([0x13, v]); st2 = lambda v: a.db([0x23, v])
    for k, (ad, b) in enumerate(blocks):
        st0(0); st1(ad & 255); st2(ad >> 8); st0(2)
        a.tia('BLK%d' % k, 0x0002, len(b))
    if cells:
        a.lda('imm', '<CELLS'); a.sta('zp', 0xFA); a.lda('imm', '>CELLS'); a.sta('zp', 0xFB)
        a.lda('imm', len(cells) & 255); a.sta('zp', 0xFC); a.lda('imm', len(cells) >> 8); a.sta('zp', 0xFD)
        a.label('TC1')
        st0(0); a.lda('izp', 0xFA); a.sta('abs', 0x0002); a.ldy('imm', 1); a.lda('izy', 0xFA); a.sta('abs', 0x0003)
        st0(2); a.iny(); a.lda('izy', 0xFA); a.sta('abs', 0x0002); a.iny(); a.lda('izy', 0xFA); a.sta('abs', 0x0003)
        a.lda('zp', 0xFA); a.clc(); a.adc('imm', 4); a.sta('zp', 0xFA); a.bcc('rel', 'TC2'); a.inc('zp', 0xFB)
        a.label('TC2')
        a.lda('zp', 0xFC); a.bne('rel', 'TC3'); a.dec('zp', 0xFD)
        a.label('TC3'); a.dec('zp', 0xFC); a.lda('zp', 0xFC); a.ora('zp', 0xFD); a.bne('rel', 'TC1')
    a.lda('zp', 0xF7); a.sta('abs', 0x0000)                         # the BIOS's selected VDC register
    a.rts()
    a.label('CELLS')
    a.db(b''.join(bytes([ad & 255, ad >> 8, w & 255, w >> 8]) for ad, w in cells))
    for k, (ad, b) in enumerate(blocks):
        a.label('BLK%d' % k); a.db(b)
    img = a.assemble()
    assert org - 0xA000 + len(img) <= 0x4000, ('VRAM patch over two banks', len(img))
    return img


def title_bank_image(t):
    return vram_patch_image([(t['tile_vram'], t['tiles'])], t['cells'])


def vram_stub(at, bank, tail, entry=0xA000):
    """mapping stub at address `at`: banks bank, bank+1 -> $A000-$DFFF, JSR $A000, restore, then `tail` bytes + RTS"""
    a = Asm(at)
    a.php(); a.sei(); a.tma('imm', 0x20); a.pha(); a.tma('imm', 0x40); a.pha()
    a.lda('imm', bank); a.tam('imm', 0x20); a.inc('acc'); a.tam('imm', 0x40)
    a.jsr('abs', entry)
    a.pla(); a.tam('imm', 0x40); a.pla(); a.tam('imm', 0x20); a.plp()
    a.db(tail); a.rts()
    return a.assemble()


def title_stub(bank):
    return vram_stub(TITLE_STUB, bank, TITLE_HOOK_ORIG)


def apply_title(D, bank):
    """patch the boot program inside D: stub at TITLE_STUB, JSR at TITLE_HOOK"""
    base = BOOT_SEC * 2048 - BOOT_A
    assert D[base + TITLE_HOOK:base + TITLE_HOOK + 3] == TITLE_HOOK_ORIG
    s = title_stub(bank)
    assert set(D[base + TITLE_STUB:base + TITLE_STUB + len(s)]) == {0xFF}
    D[base + TITLE_STUB:base + TITLE_STUB + len(s)] = s
    D[base + TITLE_HOOK:base + TITLE_HOOK + 3] = bytes([0x20, TITLE_STUB & 255, TITLE_STUB >> 8])


# ---------------- PART 1 card (main program $913C..; hook after its map is set up) ----------------
CARD_HOOK, CARD_HOOK_ORIG = 0x91CF, bytes.fromhex('20744f')         # JSR $4F74
CARD_STUB = 0x9FD8                                                   # end of our free space in the main program


def apply_card(D, bank):
    base = PROG_SEC * 2048 - PROG_A
    assert D[base + CARD_HOOK:base + CARD_HOOK + 3] == CARD_HOOK_ORIG
    s = vram_stub(CARD_STUB, bank, CARD_HOOK_ORIG)
    assert CARD_STUB + len(s) <= FREE_END and set(D[base + CARD_STUB:base + CARD_STUB + len(s)]) == {0xFF}
    D[base + CARD_STUB:base + CARD_STUB + len(s)] = s
    D[base + CARD_HOOK:base + CARD_HOOK + 3] = bytes([0x20, CARD_STUB & 255, CARD_STUB >> 8])


# ---------------- PART 2 / PART 3 cards (chapter programs): same VRAM writer, stub in the last 64 free bytes ----
PART_HOOKS = {'ch2': (0x90F1, bytes.fromhex('205e4e')),      # JSR $4E5E, just before track 13 (card drawn)
              'ch3': (0x9408, bytes.fromhex('a90182'))}      # LDA #1 / CLX before LDY #$0C / JSR $4C31 = fade-in
#   (map and tiles final, palette black; hooked before the fade's register set-up, which the stub would clobber)


def apply_part(D, prog, bank, entry=0xA000):
    sec, free, free_end = PROGS[prog]
    hook, orig = PART_HOOKS[prog]
    base = sec * 2048 - PROG_A
    assert D[base + hook:base + hook + len(orig)] == orig, (prog, hex(hook))
    stub_at = free_end - 64
    s = vram_stub(stub_at, bank, orig, entry)
    assert len(s) <= 64 and set(D[base + stub_at:base + stub_at + len(s)]) == {0xFF}
    D[base + stub_at:base + stub_at + len(s)] = s
    D[base + hook:base + hook + len(orig)] = bytes([0x20, stub_at & 255, stub_at >> 8]) + bytes([0xEA] * (len(orig) - 3))


# ---------------- opening: English subtitle for the panda's signs (main program $8EF7 animation) ----------------
PANDA_HOOK, PANDA_HOOK_ORIG = 0x8F67, bytes.fromhex('a97820e94e')  # LDA #$78 / JSR $4EE9: hold the last pose
PANDA_STUB = CARD_STUB - 64                                          # just below the card stub


def panda_bank_image(p, org=0xA000):
    """show (org): tiles -> VRAM; for each cell save the map word, write ours. hide (org+3): put the saved back.
    Returns (image, show entry, hide entry)."""
    cells = p['cells']; n = len(cells); assert n <= 256
    a = Asm(org)
    st0 = lambda v: a.db([0x03, v])
    a.jmp('abs', 'SHOW'); a.jmp('abs', 'HIDE')
    a.label('SHOW')
    ad, b = p['tiles']
    st0(0); a.db([0x13, ad & 255, 0x23, ad >> 8]); st0(2)
    a.tia('TILES', 0x0002, len(b))
    a.ldx('imm', 0)
    a.label('S1')
    st0(1); a.lda('abx', 'ALO'); a.sta('abs', 0x0002); a.lda('abx', 'AHI'); a.sta('abs', 0x0003)
    st0(2); a.lda('abs', 0x0002); a.sta('abx', 'SLO'); a.lda('abs', 0x0003); a.sta('abx', 'SHI')
    st0(0); a.lda('abx', 'ALO'); a.sta('abs', 0x0002); a.lda('abx', 'AHI'); a.sta('abs', 0x0003)
    st0(2); a.lda('abx', 'NLO'); a.sta('abs', 0x0002); a.lda('abx', 'NHI'); a.sta('abs', 0x0003)
    a.inx(); a.cpx('imm', n & 255); a.bne('rel', 'S1')
    a.lda('zp', 0xF7); a.sta('abs', 0x0000); a.rts()
    a.label('HIDE')
    a.ldx('imm', 0)
    a.label('H1')
    st0(0); a.lda('abx', 'ALO'); a.sta('abs', 0x0002); a.lda('abx', 'AHI'); a.sta('abs', 0x0003)
    st0(2); a.lda('abx', 'SLO'); a.sta('abs', 0x0002); a.lda('abx', 'SHI'); a.sta('abs', 0x0003)
    a.inx(); a.cpx('imm', n & 255); a.bne('rel', 'H1')
    a.lda('zp', 0xF7); a.sta('abs', 0x0000); a.rts()
    for nm, vals in (('ALO', [c[0] & 255 for c in cells]), ('AHI', [c[0] >> 8 for c in cells]),
                     ('NLO', [c[1] & 255 for c in cells]), ('NHI', [c[1] >> 8 for c in cells]),
                     ('SLO', [0] * n), ('SHI', [0] * n)):
        a.label(nm); a.db(bytes(vals))
    a.label('TILES'); a.db(b)
    img = a.assemble()
    assert len(img) <= 0x4000
    return img, org, org + 3


def apply_panda(D, bank, show, hide):
    """$8F67 (hold the pose, X=0 -> 256 frames) -> JSR stub: show; wait as before; hide"""
    base = PROG_SEC * 2048 - PROG_A
    assert D[base + PANDA_HOOK:base + PANDA_HOOK + 5] == PANDA_HOOK_ORIG
    a = Asm(PANDA_STUB)

    def call(entry):
        a.php(); a.sei(); a.tma('imm', 0x20); a.pha(); a.tma('imm', 0x40); a.pha()
        a.lda('imm', bank); a.tam('imm', 0x20); a.inc('acc'); a.tam('imm', 0x40)
        a.jsr('abs', entry)
        a.pla(); a.tam('imm', 0x40); a.pla(); a.tam('imm', 0x20); a.plp()
    call(show)
    a.ldx('imm', 0); a.lda('imm', 0x78); a.jsr('abs', 0x4EE9)
    call(hide)
    a.rts()
    s = a.assemble()
    assert len(s) <= CARD_STUB - PANDA_STUB, len(s)
    assert set(D[base + PANDA_STUB:base + PANDA_STUB + len(s)]) == {0xFF}
    D[base + PANDA_STUB:base + PANDA_STUB + len(s)] = s
    D[base + PANDA_HOOK:base + PANDA_HOOK + 5] = bytes([0x20, PANDA_STUB & 255, PANDA_STUB >> 8, 0xEA, 0xEA])


# ---------------- chapter 2 panda sign sets: one CD track (3), told apart by a virtual track number ---------------
# The chapter 2 program's panda routine ($8DEF, set number in A, pushed) plays track 3 for each of its sign sets.
# The subtitle engine keys cards by $2E20, so after the play call $2E20 is set to 61 + set (only the play routine
# itself reads $2E20, right after storing it).
VTRACK_HOOKS = {'ch2': (0x8DF0, bytes.fromhex('a90320e750'), 0x50E7, 61)}    # LDA #3 / JSR play


def apply_vtrack(D, prog):
    sec, free, free_end = PROGS[prog]
    hook, orig, play, first = VTRACK_HOOKS[prog]
    base = sec * 2048 - PROG_A
    assert D[base + hook:base + hook + len(orig)] == orig, (prog, hex(hook))
    at = free_end - 128                                   # below the PART card stub (free_end - 64)
    a = Asm(at)
    a.lda('imm', 3); a.jsr('abs', play)
    a.db([0xBA])                                          # TSX
    a.lda('abx', 0x2103)                                  # the set number pushed by PHA before our JSR
    a.clc(); a.adc('imm', first); a.sta('abs', 0x2E20); a.rts()
    s = a.assemble()
    assert len(s) <= 64 and set(D[base + at:base + at + len(s)]) == {0xFF}
    D[base + at:base + at + len(s)] = s
    D[base + hook:base + hook + len(orig)] = bytes([0x20, at & 255, at >> 8, 0xEA, 0xEA])
