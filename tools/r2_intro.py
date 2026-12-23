"""Game 2 attract intro (the chase before the title): the small hand-drawn shouts -> English captions.

The shouts are part of the game's compressed sprite art (Kuno's two sword poses carry やーっ / とうっ, Ryoga's
balloon あかねさーん, and on the island Akane's stomach goes グ〜), so they are not redrawn. Instead each one gets
an English caption in sprites on the free strip below the bottom border bar (screen y 229-240), centred under the
character and following it: Kuno's above the top bar, Ryoga's and the island's below the bottom bar.

How: every frame the boot program builds its RAM sprite list ($2620, 64 entries of 8 bytes) and at $5D14 starts
copying it to the SAT (VRAM $7F00, TIA at $5D28). $5D14 (LDA #0 / STA $0000) becomes JSR to a stub in the boot
program's $FF padding (after the title stub) that maps our Super RAM bank at $A000, calls ENTRY, then does the
two replaced instructions. ENTRY scans list slots
0-55 for the four signatures (cell + size; only entries
with SAT y $20-$FF, i.e. on screen: y 0 = hidden leftover, larger = parked off screen), writes caption sprites into slots 56-63 (unused by the intro: it uses
at most 0-38), and uploads the caption cells to VRAM $7800 (cells $1E0-: never used by the intro) when the
captions come on. When none is on any more it clears slots 56-63 once. No zero-page use, A/X/Y saved.
build() -> dict(image, entry, report, preview)"""
import os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(__file__))
from asm import Asm

HOOK, HOOK_ORIG = 0x5D14, bytes.fromhex('a9008d0000')  # LDA #0 / STA $0000: the list is built, next comes TIA $2620->SAT
LIST = 0x2620                                          # the game's RAM sprite list
SLOT0 = 56                                             # our slots 56-63
CELL0 = 0x1E0                                          # caption cells (VRAM word $7800); the intro uses $1D0/$1D1 (bars), $1DF (blank)
INK, EDGE = 15, 14                                     # sprite palette 0: 15 white, 14 black
TOP_Y, BOT_Y = 64, 290                                # SAT y: the strip above the top bar / below the bottom bar
# (pattern word, size bits of the attribute high byte & $31, x offset of the caption centre from the sprite's x,
#  SAT y, caption).  Kuno's captions go on top so they never overlap Ryoga's when the two pass each other.
SIGS = [(0x0200, 0x31, 16, TOP_Y, 'Yaaah!'),           # Kuno, sword raised: やーっ
        (0x0220, 0x31, 16, TOP_Y, 'Hyah!'),            # Kuno, sword thrust: とうっ
        (0x0250, 0x11, 16, BOT_Y, 'Akaneee!'),         # Ryoga's balloon: あかねさーん
        (0x033A, 0x10, 8, BOT_Y, '*growl*')]           # island balloon (Akane's stomach): グ〜
# Kuno's pose cells ($100/$110, 32x64) are reused by the big Ranma/Akane portraits at the start of the intro, where
# both show at once. A Kuno pose counts only with its partner sprite and without the other pose:
PARTNERS = [(0x0210, 0x01), (0x0218, 0x11)]            # raised: cell $108 32x16; thrust: cell $10C 32x32


def caption_px(s):
    f = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 11)
    im = Image.new('L', (200, 30), 0); ImageDraw.Draw(im).text((4, 2), s, font=f, fill=255)
    a = np.array(im) > 110
    ys, xs = np.nonzero(a)
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    W = (a.shape[1] + 2 + 31) // 32 * 32
    c = np.zeros((16, W), int)
    m = np.zeros((16, W), bool); x0 = (W - a.shape[1]) // 2; y0 = 1 + (12 - a.shape[0]) // 2
    m[y0:y0 + a.shape[0], x0:x0 + a.shape[1]] = a
    e = np.zeros_like(m)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1): e |= np.roll(np.roll(m, dy, 0), dx, 1)
    c[e] = EDGE; c[m] = INK
    return c


def cell_bytes(px):
    w = [0] * 64
    for p in range(4):
        for y in range(16):
            v = 0
            for x in range(16): v |= ((int(px[y, x]) >> p) & 1) << (15 - x)
            w[p * 16 + y] = v
    return b''.join(bytes([x & 255, x >> 8]) for x in w)


def build(org=0xA000):
    rep = []; cells = b''; chunks = []; cell = CELL0; prev = []
    for i, (pw, sz, cx, yv, txt) in enumerate(SIGS):
        c = caption_px(txt); W = c.shape[1]; prev.append(c)
        ch = []
        for j in range(W // 32):
            cells += cell_bytes(c[:, j * 32:j * 32 + 16]) + cell_bytes(c[:, j * 32 + 16:j * 32 + 32])
            dx = cx - W // 2 + 32 * j
            ch.append((dx & 0xFFFF, cell * 2, yv)); cell += 2
        chunks.append(ch)
        rep.append('intro caption %d: %r, %d px, %d sprites' % (i, txt, W, len(ch)))
    assert max(len(chunks[0]), len(chunks[1])) + len(chunks[2]) + len(chunks[3]) <= 8
    assert cell <= 0x1FC
    a = Asm(org)
    st0 = lambda v: a.db([0x03, v]); st1 = lambda v: a.db([0x13, v]); st2 = lambda v: a.db([0x23, v])
    a.label('ENTRY'); a.pha(); a.phx(); a.phy()
    for i in range(6): a.stz('abs', 'FND%d' % i)
    for base, n in ((LIST, 32), (LIST + 256, SLOT0 - 32)):
        a.ldx('imm', 0)
        lp = 'LP%X' % base; nx = 'NX%X' % base
        a.label(lp)
        # only entries drawn on screen: SAT y $20-$FF (screen y -32..191); y 0 = hidden leftover, y past the screen = parked
        a.lda('abx', base + 1); a.bne('rel', 'J%X' % base); a.lda('abx', base); a.cmp('imm', 0x20); a.bcs('rel', 'V%X' % base)
        a.label('J%X' % base); a.jmp('abs', nx)
        a.label('V%X' % base)
        a.lda('abx', base + 7); a.and_('imm', 0x31); a.sta('abs', 'SZ')
        for i, (pw, sz) in enumerate([(g[0], g[1]) for g in SIGS] + PARTNERS):
            nm = 'N%X_%d' % (base, i)
            a.lda('abx', base + 4); a.cmp('imm', pw & 255); a.bne('rel', nm)
            a.lda('abx', base + 5); a.cmp('imm', pw >> 8); a.bne('rel', nm)
            a.lda('abs', 'SZ'); a.cmp('imm', sz); a.bne('rel', nm)
            if i < 4: a.lda('abx', base + 2); a.sta('abs', 'XL%d' % i); a.lda('abx', base + 3); a.sta('abs', 'XH%d' % i)
            a.lda('imm', 1); a.sta('abs', 'FND%d' % i)
            a.label(nm)
        a.label(nx)
        a.txa(); a.clc(); a.adc('imm', 8); a.tax()
        a.cpx('imm', (n * 8) & 255); a.beq('rel', 'D%X' % base); a.jmp('abs', lp)
        a.label('D%X' % base)
    # Kuno: both poses at once = the portraits -> neither; a pose without its partner -> no
    a.lda('abs', 'FND0'); a.and_('abs', 'FND1'); a.beq('rel', 'K1'); a.stz('abs', 'FND0'); a.stz('abs', 'FND1')
    a.label('K1'); a.lda('abs', 'FND4'); a.bne('rel', 'K2'); a.stz('abs', 'FND0')
    a.label('K2'); a.lda('abs', 'FND5'); a.bne('rel', 'K3'); a.stz('abs', 'FND1')
    a.label('K3')
    a.ldy('imm', 0)
    S = LIST + SLOT0 * 8
    for i, ch in enumerate(chunks):
        sk = 'SK%d' % i
        a.lda('abs', 'FND%d' % i); a.bne('rel', 'DO%d' % i); a.jmp('abs', sk)
        a.label('DO%d' % i)
        for dx, pw, yv in ch:
            a.lda('imm', yv & 255); a.sta('aby', S); a.lda('imm', yv >> 8); a.sta('aby', S + 1)
            a.lda('abs', 'XL%d' % i); a.clc(); a.adc('imm', dx & 255); a.sta('aby', S + 2)
            a.lda('abs', 'XH%d' % i); a.adc('imm', dx >> 8); a.and_('imm', 0x03); a.sta('aby', S + 3)
            a.lda('imm', pw & 255); a.sta('aby', S + 4); a.lda('imm', pw >> 8); a.sta('aby', S + 5)
            a.lda('imm', 0x80); a.sta('aby', S + 6); a.lda('imm', 0x01); a.sta('aby', S + 7)
            a.tya(); a.clc(); a.adc('imm', 8); a.tay()
        a.label(sk)
    a.cpy('imm', 0); a.beq('rel', 'NONE')
    a.lda('abs', 'ACT'); a.bne('rel', 'ZR')
    st0(0); st1(0x00); st2(CELL0 * 64 >> 8); st0(2)                    # captions come on: cells -> VRAM
    a.tia('CELLS', 0x0002, len(cells))
    a.lda('zp', 0xF7); a.sta('abs', 0x0000)
    a.lda('imm', 1); a.sta('abs', 'ACT')
    a.label('ZR'); a.cpy('imm', 64); a.beq('rel', 'OUT')
    a.lda('imm', 0); a.sta('aby', S); a.iny(); a.bra('rel', 'ZR')
    a.label('NONE'); a.lda('abs', 'ACT'); a.beq('rel', 'OUT')
    a.stz('abs', 'ACT'); a.ldy('imm', 0)
    a.label('Z2'); a.lda('imm', 0); a.sta('aby', S); a.iny(); a.cpy('imm', 64); a.bne('rel', 'Z2')
    a.label('OUT'); a.ply(); a.plx(); a.pla(); a.rts()
    a.label('SZ'); a.db([0]); a.label('ACT'); a.db([0])
    for i in range(6):
        a.label('FND%d' % i); a.db([0]); a.label('XL%d' % i); a.db([0]); a.label('XH%d' % i); a.db([0])
    a.label('CELLS'); a.db(cells)
    img = bytes(a.assemble())
    assert len(img) <= 0x2000
    rep.append('intro captions: %d bytes, %d cells at VRAM $%04X' % (len(img), len(cells) // 128, CELL0 * 64))
    W = max(c.shape[1] for c in prev)
    pv = np.full((18 * len(prev), W), 1, int)
    for k, c in enumerate(prev): pv[18 * k:18 * k + 16, :c.shape[1]] = c
    col = {0: (182, 145, 109), 1: (182, 145, 109), EDGE: (0, 0, 0), INK: (252, 252, 252)}
    rgb = np.array([[col[v] for v in row] for row in pv], np.uint8)
    return dict(image=img, entry=org, report=rep, preview=Image.fromarray(rgb).resize((W * 4, 18 * len(prev) * 4), Image.NEAREST))


def apply(D, bank, entry, stub_at):
    """boot program: stub at stub_at (in the $FF padding after the title stub), JSR at HOOK"""
    import r2_engine
    base = r2_engine.BOOT_SEC * 2048 - r2_engine.BOOT_A
    assert D[base + HOOK:base + HOOK + 5] == HOOK_ORIG
    a = Asm(stub_at)
    a.php(); a.sei(); a.tma('imm', 0x20); a.pha(); a.tma('imm', 0x40); a.pha()
    a.lda('imm', bank); a.tam('imm', 0x20); a.inc('acc'); a.tam('imm', 0x40)
    a.jsr('abs', entry)
    a.pla(); a.tam('imm', 0x40); a.pla(); a.tam('imm', 0x20); a.plp()
    a.db(HOOK_ORIG); a.rts()
    s = bytes(a.assemble())
    assert stub_at + len(s) <= 0x6000 and set(D[base + stub_at:base + stub_at + len(s)]) == {0xFF}, 'boot padding'
    D[base + stub_at:base + stub_at + len(s)] = s
    D[base + HOOK:base + HOOK + 5] = bytes([0x20, stub_at & 255, stub_at >> 8, 0xEA, 0xEA])
    return len(s)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report']))
    b['preview'].save(os.path.join(os.path.dirname(__file__), '..', 'work', 'r2_intro_preview.png'))
