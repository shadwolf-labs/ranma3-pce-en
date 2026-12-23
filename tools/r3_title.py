"""English title screen of game 3 (program 3330, which also plays the second half of the opening).

The title picture is compressed, so it is not changed on disc. Instead the finished English screen (BAT + tiles) is
stored in free sectors and read straight into VRAM by a hook that runs after the game has drawn its picture and
before the fade-in:
  * the title script ($6D56, read by the script player at $5200) draws the picture with the entry
    [$4000, $46E8] (command 4: picture data at $46E8, routine $513A). T3INIT changes that entry to
    [$1000, TFIX] (command 1: JSR TFIX). TFIX draws the picture exactly as command 4 does, then reads the English BAT
    (1 sector -> VRAM $0000) and tiles (-> VRAM $5500 = tile $550, the title's first own tile) from the disc.
  * T3INIT/TFIX live in work RAM $3600-$3EFF, which program 3330 never touches (work/r3_ramtest.py: $3000-$3FFF
    untouched through opening + title). The loader sends a load of sector 3330 down the engine path. The engine
    image's PRE routine sees it is 3330, reads the T3 image (1 sector) to $3600 and jumps to T3INIT, which patches
    the script in RAM (only if it holds the expected bytes) and starts the program at $4000.
Screen content: "Ranma" logo in the original's style (red fill, white border, black outline) in place of らんま;
the subtitle 打倒、元祖無差別格闘流! -> two English lines; KAO PASS -> PASSWORD, 熱闘MODE -> BATTLE MODE in the
menu's own lettering style; "Translation by shadwolf-labs" under the logo. Everything else is pixel-identical.
build() -> dict(bat=bytes 2048, tiles=bytes (whole sectors), t3=bytes 2048, report, preview)"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(__file__))
from asm import Asm

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VRAM = os.path.join(P, 'work', 'r3gfx', 'title_vram.bin')      # the title at its menu (work/r3_dump.py)
PAL = os.path.join(P, 'work', 'r3gfx', 'title_pal.bin')
TILE0 = 0x550                       # the title picture's own tiles: $550-$718
TILE_END = 0x719
FREE0, FREE1 = 0x766, 0x7F0             # VRAM $7660-$7EFF: empty during the title (SAT at $7F00)
T3ADDR = 0x3600
FADE_JMP = 0x52DB                   # script player: JMP $5697 (fade-in) at a script's end
SCRIPT_ENTRY = 0x6D5A               # [$4000, $46E8] in the title script
PIC = 0x46E8
TITLE_PLAY = [0x58, 0x13, 0x68, 0x40, 0x60, 0x12, 0x44, 0x43]   # ZP F8-FF at the title's CD_PLAY ($40F3), logged
BG_TILES = range(0x550, 0x556)      # the tan brick texture (palette 0)
LOGO_BOX = (22, 172, 36, 97)        # x0, x1, y0, y1 of the new logo
CREDIT = ('Translation by shadwolf-labs', 102)
SUB = (['Down with the Founder of', 'Anything-Goes Martial Arts!'], 14, 18)     # lines, BAT rows [14, 18)
MENU = [('PASSWORD', 24), ('BATTLE MODE', 26)]                   # (text, first BAT row); START stays
MENU_X = 96                         # left edge of the menu words (START's first pixel)
RED, WHITE, BLACK, TAN = 0x038, 0x1FF, 0x000, 0x1FC
MENU_BANDS = [(3, 0x1EC), (4, 0x1A3), (99, 0x119)]               # menu letters: colour by row from the top


def tile_px(v, t):
    w = v[t * 16:t * 16 + 16]; o = np.zeros((8, 8), int)
    for y in range(8):
        for x in range(8):
            b = 7 - x
            o[y, x] = (w[y] >> b & 1) | (w[y] >> (8 + b) & 1) << 1 | (w[8 + y] >> b & 1) << 2 | (w[8 + y] >> (8 + b) & 1) << 3
    return o


def tile_bytes(px):
    b = bytearray(32)
    for y in range(8):
        for x in range(8):
            c = int(px[y, x]); bit = 0x80 >> x
            if c & 1: b[2 * y] |= bit
            if c & 2: b[2 * y + 1] |= bit
            if c & 4: b[16 + 2 * y] |= bit
            if c & 8: b[17 + 2 * y] |= bit
    return bytes(b)


def dil(m, r=1):
    o = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + r:
                o |= np.roll(np.roll(m, dy, 0), dx, 1)
    return o


def text_mask(text, font, size, stretch=1.0):
    f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % font, size)
    im = Image.new('L', (int(f.getlength(text)) + 20, size * 2), 0)
    ImageDraw.Draw(im).text((4, 2), text, font=f, fill=255)
    a = np.array(im) > 110
    ys, xs = np.nonzero(a); a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    if stretch != 1.0:
        a = np.array(Image.fromarray((a * 255).astype(np.uint8)).resize((max(1, round(a.shape[1] * stretch)), a.shape[0]), Image.LANCZOS)) > 110
    return a


def compose():
    v = np.frombuffer(open(VRAM, 'rb').read(), '<u2')
    pal = np.frombuffer(open(PAL, 'rb').read(), '<u2')
    bat = v[:1024].reshape(32, 32).astype(int)
    C = np.zeros((224, 256), int)
    for r in range(28):
        for c in range(32):
            e = bat[r, c]; C[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = pal[(e >> 12) * 16 + tile_px(v, e & 0x7FF)]
    C0 = C.copy()
    # background texture for any cell: the tile seen at the same place in the 8 x 8-cell repeat
    known = {(r, c): bat[r, c] & 0x7FF for r in range(28) for c in range(32)
             if (bat[r, c] & 0x7FF) in BG_TILES and bat[r, c] >> 12 == 0}
    groups = {}
    for (r, c), t in known.items(): groups.setdefault((r % 8, c % 8), []).append(t)
    def bg_cell(r, c):
        g = groups.get((r % 8, c % 8)) or [0x550]
        return pal[tile_px(v, max(set(g), key=g.count))]
    def clear(r0, r1, c0, c1, only_pal=None):
        for r in range(r0, r1):
            for c in range(c0, c1):
                if (bat[r, c] & 0x7FF) in BG_TILES: continue
                if only_pal is not None and bat[r, c] >> 12 not in only_pal: continue
                C[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = bg_cell(r, c)
    # logo: palette-0 cells of rows 3-13, columns 2-21 hold only らんま and texture
    clear(3, 14, 2, 22, only_pal={0})
    # the logo's top edge also reaches into the romaji line's cells (row 3, palette 2): its red/white pixels and the
    # black outline touching them -> texture (the romaji letters don't touch the logo)
    lm = np.isin(C0, [RED, WHITE]); lm |= dil(lm, 1) & (C0 == BLACK)
    for c in range(2, 22):
        if bat[3, c] >> 12 == 2:
            sl = (slice(24, 32), slice(c * 8, c * 8 + 8))
            C[sl][lm[sl]] = bg_cell(3, c)[lm[sl]]
    x0, x1, y0, y1 = LOGO_BOX
    core, wb = 1, 2
    pad = core + wb + 1
    g = text_mask('Ranma', 'ariblk', 120)
    h = y1 - y0 - 2 * pad; w = min(x1 - x0 - 2 * pad, round(g.shape[1] * h / g.shape[0] * 1.15))
    g = np.array(Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS)) > 110
    full = np.zeros((224, 256), bool)
    X = x0 + (x1 - x0 - w) // 2; full[y0 + pad:y0 + pad + h, X:X + w] = g
    fill = dil(full, core); white = dil(fill, wb) & ~fill; outl = dil(fill | white, 1) & ~(fill | white)
    C[outl] = BLACK; C[white] = WHITE; C[fill] = RED
    # credit line under the logo
    f = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 9)
    im = Image.new('1', (300, 14), 0); ImageDraw.Draw(im).text((1, 0), CREDIT[0], font=f, fill=1)
    a = np.array(im); ys, xs = np.nonzero(a); a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    cx = (x0 + x1) // 2; X = cx - a.shape[1] // 2; Y = CREDIT[1]
    C[Y:Y + a.shape[0], X:X + a.shape[1]][a] = BLACK
    # subtitle: rows 14-17 -> texture, then two English lines in black
    lines, r0, r1 = SUB
    clear(r0, r1, 0, 32, only_pal={4})
    for size in range(15, 8, -1):
        ms = [text_mask(t, 'arialbd', size) for t in lines]
        if max(m.shape[1] for m in ms) <= 236 and sum(m.shape[0] for m in ms) + 3 <= (r1 - r0) * 8 - 2: break
    Y = r0 * 8 + ((r1 - r0) * 8 - sum(m.shape[0] for m in ms) - 3) // 2
    for m in ms:
        X = 128 - m.shape[1] // 2
        sh = np.zeros((224, 256), bool); sh[Y:Y + m.shape[0], X:X + m.shape[1]] = m
        C[dil(sh, 1) & ~sh] = WHITE                       # light edge so the words read on the texture
        C[sh] = BLACK
        Y += m.shape[0] + 3
    # menu: the two Japanese/odd lines -> English in the menu's lettering (colour bands + black shadow)
    for text, row in MENU:
        clear(row, row + 2, 0, 32, only_pal={3})
        m = text_mask(text, 'arialbd', 15)
        top = row * 8 + 3                                   # START's letters start 3 px into their row
        sh = np.zeros((224, 256), bool); sh[top:top + m.shape[0], MENU_X:MENU_X + m.shape[1]] = m
        shadow = (np.roll(sh, 1, 0) | np.roll(sh, 1, 1) | np.roll(np.roll(sh, 1, 0), 1, 1)) & ~sh
        C[shadow] = BLACK
        for y in range(top, top + m.shape[0]):
            k = y - top; col = next(c for n, c in [(3, 0x1EC), (7, 0x1A3), (99, 0x119)] if k < n)
            C[y][sh[y]] = col
    return C, C0, v, pal, bat


def build():
    C, C0, v, pal, bat = compose()
    pals = [set(int(x) for x in pal[p * 16:p * 16 + 16]) for p in range(16)]
    changed = [(r, c) for r in range(28) for c in range(32)
               if not np.array_equal(C[r * 8:r * 8 + 8, c * 8:c * 8 + 8], C0[r * 8:r * 8 + 8, c * 8:c * 8 + 8])]
    chs = set(changed)
    keep = {int(bat[r, c] & 0x7FF) for r in range(32) for c in range(32) if (r, c) not in chs}
    # slots for new tiles: title tiles only the changed cells used, then the empty VRAM $7660-$7EFF
    slots = [t for t in range(TILE0, TILE_END) if t not in keep] + list(range(FREE0, FREE1))
    vb = v.astype('<u2').tobytes()
    index = {}; newbat = bat.copy(); rep = []; newt = {}
    for t in range(TILE0, FREE1):                  # an unchanged cell may already show the needed tile
        if t in keep: index.setdefault(vb[t * 32:t * 32 + 32], t)
    for r, c in changed:
        cell = C[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
        cols = set(int(x) for x in cell.flatten())
        p0 = int(bat[r, c] >> 12)
        p = next((p for p in [p0] + list(range(7)) if cols <= pals[p]), None)
        assert p is not None, ('no palette for cell', r, c, [hex(x) for x in cols])
        lut = {}
        for i in range(15, -1, -1): lut[int(pal[p * 16 + i])] = i
        px = np.vectorize(lambda x: lut[int(x)])(cell)
        tb = tile_bytes(px)
        if tb not in index:
            assert slots, 'out of tile slots'
            t = slots.pop(0); index[tb] = t; newt[t] = tb
        newbat[r, c] = p << 12 | index[tb]
    hi = max(newt) + 1
    nsec = ((hi - TILE0) * 32 + 2047) // 2048
    td = bytearray(vb[TILE0 * 32:TILE0 * 32 + nsec * 2048])
    for t, tb in newt.items(): td[(t - TILE0) * 32:(t - TILE0) * 32 + 32] = tb
    tdata = bytes(td)
    rep.append('title: %d cells changed, %d new tiles in $%03X-$%03X (read: %d sectors from tile $%03X)' % (
        len(changed), len(newt), min(newt), hi - 1, nsec, TILE0))
    # preview
    v2 = np.frombuffer(vb, '<u2').copy()
    v2[TILE0 * 16:TILE0 * 16 + len(tdata) // 2] = np.frombuffer(tdata, '<u2')
    img = np.zeros((224, 256, 3), np.uint8)
    for r in range(28):
        for c in range(32):
            e = int(newbat[r, c]); cc = pal[(e >> 12) * 16 + tile_px(v2, e & 0x7FF)]
            img[r * 8:r * 8 + 8, c * 8:c * 8 + 8] = np.stack([(cc >> 3 & 7) * 36, (cc >> 6 & 7) * 36, (cc & 7) * 36], -1)
    batb = newbat[:28].astype('<u2').tobytes()                # rows 0-27 (the screen)
    return dict(bat=batb, tiles=tdata, tile_secs=nsec, report=rep, preview=Image.fromarray(img))


# program 3330's vsync waits (JSR $E07B)
VSYNC_SITES = [0x413D, 0x5079, 0x54FC, 0x5601, 0x562E, 0x56BB, 0x5786, 0x586F, 0x5EA5]


def t3_code(bat, tile_sector, tile_secs, rest, caps=None, labels=None):
    """T3 image at T3ADDR: T3INIT, TFIX, TFIX2, then the English BAT (rows 0-27). rest = the loader's REST.
    caps (tools/r3_captions): T3INIT also reads the opening captions' chunk table into Super RAM and points the
    program's font call at GLYPH (only if it holds the expected JSR $E060).
    labels (tools/r3_labels: dict(bank, base, sector, bytes)): T3INIT reads the cast-label bank, TPOST calls its LCHK."""
    import r3_captions as RC
    a = Asm(T3ADDR)
    a.label('T3INIT')
    a.jsr('abs', rest)
    if caps:
        a.tii(0x20F8, 'ZS', 8)
        a.label('TC1'); a.tii('CT', 0x20F8, 8); a.sei(); a.jsr('abs', 0xE009); a.cli(); a.cmp('imm', 0); a.bne('rel', 'TC1')
        a.tii('ZS', 0x20F8, 8)
        a.ldx('imm', 2)
        a.label('TC2'); a.lda('abx', RC.FONT_SITE); a.cmp('abx', 'OLDF'); a.bne('rel', 'TC4'); a.dex(); a.bpl('rel', 'TC2')
        a.ldx('imm', 2)
        a.label('TC3'); a.lda('abx', 'NEWF'); a.sta('abx', RC.FONT_SITE); a.dex(); a.bpl('rel', 'TC3')
        a.label('TC4')
    if labels:
        a.tii(0x20F8, 'ZS', 8); a.tma('imm', 0x40); a.pha(); a.lda('imm', labels['bank']); a.tam('imm', 0x40)
        a.label('TL1'); a.tii('LBA', 0x20F8, 8); a.sei(); a.jsr('abs', 0xE009); a.cli(); a.cmp('imm', 0); a.bne('rel', 'TL1')
        a.pla(); a.tam('imm', 0x40)
        a.tii('ZS', 0x20F8, 8)
        # every vsync wait of the program (JSR $E07B) -> JSR LVS: the mosaic transitions rewrite tiles frame by
        # frame, so the labels are checked (and put back when needed) once per frame (sites checked at build time)
        a.lda('imm', '<LVS')
        for x in VSYNC_SITES: a.sta('abs', x + 1)
        a.lda('imm', '>LVS')
        for x in VSYNC_SITES: a.sta('abs', x + 2)
    # patch, only if all three places hold the expected bytes:
    #   title script [$4000, $46E8] (draw picture) -> [$1000, TFIX]
    #   the script player's fade-in jump at $52DB (JMP $5697) -> JMP TPOST
    a.ldx('imm', 3)
    a.label('TI1'); a.lda('abx', SCRIPT_ENTRY); a.cmp('abx', 'OLD'); a.bne('rel', 'TIGO'); a.dex(); a.bpl('rel', 'TI1')
    a.ldx('imm', 2)
    a.label('TI3'); a.lda('abx', FADE_JMP); a.cmp('abx', 'OLDJ'); a.bne('rel', 'TIGO'); a.dex(); a.bpl('rel', 'TI3')
    a.ldx('imm', 3)
    a.label('TI2'); a.lda('abx', 'NEW'); a.sta('abx', SCRIPT_ENTRY); a.dex(); a.bpl('rel', 'TI2')
    a.ldx('imm', 2)
    a.label('TI4'); a.lda('abx', 'NEWJ'); a.sta('abx', FADE_JMP); a.dex(); a.bpl('rel', 'TI4')
    a.stz('abs', 'TFLG')
    a.label('TIGO'); a.cli(); a.jmp('abs', 0x4000)
    # TFIX: command 4 with $46E8 (as the script player's $5319-$5332), then the English tiles into VRAM
    a.label('TFIX')
    a.lda('imm', PIC & 0xFF); a.sta('zp', 0xFC); a.sta('zp', 0xFA)
    a.lda('imm', PIC >> 8); a.sta('zp', 0xFD); a.sta('zp', 0xFB)
    a.lda('zp', 0xFE); a.pha(); a.lda('zp', 0xFF); a.pha()
    a.jsr('abs', 0x513A)
    a.pla(); a.sta('zp', 0xFF); a.pla(); a.sta('zp', 0xFE)
    a.tii(0x20F8, 'ZS', 8)
    # CD_READ mode $FF: F8 = sectors, FA/FB = VRAM word address
    a.label('TF2'); a.tii('RT', 0x20F8, 8); a.sei(); a.jsr('abs', 0xE009); a.cli(); a.cmp('imm', 0); a.bne('rel', 'TF2')
    # the read stopped the title music (played at $40F3, before the script); the menu loop leaves for the demo
    # when the CD stops playing, so start the same track again with the game's own CD_PLAY arguments
    a.label('TF3'); a.tii('PL', 0x20F8, 8); a.jsr('abs', 0xE012); a.cmp('imm', 0); a.bne('rel', 'TF3')
    a.tii('ZS', 0x20F8, 8)
    a.lda('imm', 1); a.sta('abs', 'TFLG')
    a.rts()
    # TPOST: every script's fade-in passes here; right after the title picture (TFLG set by TFIX) the game has just
    # written the title's BAT (queued by the picture command, written at the script's end): put the English BAT over
    # it while the screen is still blank, then fade in as before
    a.label('TPOST')
    if labels:
        a.jsr('abs', 'LCALL')
    a.lda('abs', 'TFLG'); a.beq('rel', 'TP9'); a.stz('abs', 'TFLG')
    a.php(); a.sei()
    a.lda('imm', 0); a.sta('zp', 0xF7); a.sta('abs', 0x0000); a.stz('abs', 0x0002); a.stz('abs', 0x0003)   # MAWR = 0
    a.lda('imm', 2); a.sta('zp', 0xF7); a.sta('abs', 0x0000)                                             # VWR
    a.tia('BAT', 0x0002, len(bat))
    a.plp()
    a.label('TP9'); a.jmp('abs', 0x5697)
    if labels:
        # check before the wait: the game has written this frame's tiles (a mosaic step rewrites them all each
        # frame), and the patch lands before the frame is shown
        a.label('LVS'); a.pha(); a.jsr('abs', 'LCALL'); a.pla(); a.jmp('abs', 0xE07B)
        a.label('LCALL')
        a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('imm', labels['bank']); a.tam('imm', 0x40)
        a.jsr('abs', labels['base'])
        a.pla(); a.tam('imm', 0x40); a.plp(); a.rts()
    a.label('OLD'); a.db([0x00, 0x40, PIC & 0xFF, PIC >> 8])
    a.label('NEW'); a.db([0x00, 0x10]); a.dw(['TFIX'])
    a.label('OLDJ'); a.db([0x4C, 0x97, 0x56])
    a.label('NEWJ'); a.db([0x4C]); a.dw(['TPOST'])
    a.label('TFLG'); a.db([0])
    a.label('RT'); a.db([tile_secs, 0, (TILE0 * 16) & 0xFF, (TILE0 * 16) >> 8,
                         tile_sector >> 16, (tile_sector >> 8) & 0xFF, tile_sector & 0xFF, 0xFF])
    a.label('PL'); a.db(TITLE_PLAY)
    a.label('ZS'); a.db([0] * 8)
    if caps:
        RC.glyph(a, caps)
        L_ = len(caps['table'])   # CD_READ mode 0: F8/F9 = bytes, FA/FB = address
        a.label('CT'); a.db([L_ & 0xFF, L_ >> 8, RC.TABLE & 0xFF, RC.TABLE >> 8, RC.SECTOR >> 16, (RC.SECTOR >> 8) & 0xFF, RC.SECTOR & 0xFF, 0])
        a.label('OLDF'); a.db([0x20, 0x60, 0xE0])
        a.label('NEWF'); a.db([0x20]); a.dw(['GLYPH'])
    if labels:      # CD_READ mode 0: F8/F9 = bytes, FA/FB = address (the bank is mapped at MPR6 for the read)
        ls = labels['sector']; n = labels['bytes']
        a.label('LBA'); a.db([n & 0xFF, n >> 8, labels['base'] & 0xFF, labels['base'] >> 8, ls >> 16, (ls >> 8) & 0xFF, ls & 0xFF, 0])
    a.label('BAT'); a.db(bat)
    code = a.assemble()
    assert T3ADDR + len(code) <= 0x3F00, len(code)
    import r3_engine
    assert len(code) <= r3_engine.T3_LEN, (len(code), r3_engine.T3_LEN)
    return code, a.labels


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].resize((768, 672), Image.NEAREST).save(os.path.join(P, 'work', 'r3gfx', 'title_en_preview.png'))
    c, L = t3_code(b['bat'], 10942, b['tile_secs'], 0x2667)
    print('T3 code', len(c.rstrip(b'\0')), 'bytes; TFIX', hex(L['TFIX']))
