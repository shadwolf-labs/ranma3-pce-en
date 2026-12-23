"""Opening captions of game 1 (program 4994): the game draws each caption string with the BIOS kanji font,
one 16x16 sprite cell per character (plane 0 only), and shows them with 20-byte layout records.
English: each caption is rendered with a proportional font, cut into 16x16 chunks; the string is replaced with
codes $F000+n (user-defined SJIS area, absent from the BIOS font) and a hook in place of the BIOS glyph call
copies chunk n from our table. The English must fit in the caption's original number of characters (= cells);
layout records are rewritten (x, cell start, count) within the original number of records.

build() -> dict(patches=[(program offset, bytes)], table=bytes (32 bytes per chunk, BIOS row order), report)."""
import os
from PIL import Image, ImageDraw, ImageFont

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BASE = 0x4000
FONTS = [('arialbd', 12), ('arialbd', 11), ('calibrib', 13), ('calibrib', 12), ('trebucbd', 11)]      # tried in order until a caption fits

# desc address: [records]; a record is (text, centre x on screen or None = keep original centre, y or None)
# or ('reuse', record index whose cells to show, extra x offset) ; sizes: tried largest first
CAPS = {
    0x4834: [("Dear Soun, I'm bringing Ranma.", None, None)],
    0x483C: [("From China, Genma Saotome", None, None)],
    0x4844: [("R-Ranma is coming...!", None, None)],
    0x484C: [("How I've waited for this day!", None, None)],
    0x4B48: [("Ranma Saotome", None, None), ("Girl-type Ranma", None, None)],
    0x4C18: [("Genma Saotome", None, None), ("Soun Tendo", None, None)],
    0x4CAB: [("Fianc\u00e9e...?!", None, None)],
    0x4CB3: [("Don't decide that for me!", None, None)],
    0x4DD1: [("Akane Tendo", None, None), ("Nabiki Tendo", None, None), ("Kasumi Tendo", None, None)],
    0x4F01: [("Guide", None, None), ("Dr. Tofu", None, None)],
    0x50E7: [("Ryoga Hibiki", None, None), ("Tatewaki Kuno", None, None)],
    0x51AC: [("Is that Ranma...?", None, None)],
    # Shampoo / Cologne / "Shampoo's" (reuses the Shampoo cells + an "'s" cell) / "dad"
    0x538D: [("Shampoo|'s", None, None), ("Cologne", None, None), ('reuse', 0, 0), ("dad", None, None)],
    0x5428: [("A g-girl?!", None, None)],
}

# New captions on shots the game shows without one (signs). Each replaces the shot's 11-byte
# "LDA #lo/STA FE/LDA #hi/STA FF/JSR $55FA" at `site` with JSR to a routine in the caption image that copies the
# letter scene's sprite palettes ($6120 -> sprite palette buffer, as the letter segment does at $47D7), points F8/F9
# at a new caption descriptor and jumps to the game's caption routine $578A (which draws the caption, sets its
# layout and runs the same shot script). Lines: (text, centre x on screen, y on screen); template = layout record
# copied for each line; vram = where the glyph cells go (free during that shot: work/op_vram.py); max cells.
# vram must stay untouched until the game itself reuses it (work/op_life.npz from work/op_vram_life.py) AND stay out
# of $42E0-$789F: at frame ~3317 the opening copies packed art back OUT of that VRAM (TAI at $425E/$42A5,
# work/op_vrr.py) for later shots - the letter note at $6000 broke Dr. Tofu's shot (t40).
#   DOJO   $7A00-$7FBF: free until the game rewrites $7C00+ at frame 1191, after the sign's shot
#   LETTER $3F00-$42BF: free until frame 3311
NEWCAPS = [
    dict(name='DOJO', site=0x47B0, script=0x47BE, vram=0x7A00, cells=23, template=0x4B7D,
         lines=[('Sign: "Tendo Dojo -', 96, 104), ('Anything-Goes', 96, 122), ('Martial Arts"', 96, 140)]),
    # Genma's letter: the scribble on it (早乙女だよ～ん, under his panda doodle) said in the letter's second caption,
    # which here becomes a 2-line caption of its own (more cells than the original 13: glyphs at $6000, free during
    # the letter shots, work/op_letter_vram.py). site = the letter's own 'LDA #<$483C ... JSR $578A'.
    dict(name='LETTER', site=0x47EE, kind='desc', desc=0x483C, script=0x485A, vram=0x3F00, cells=15, template=0x4AF0, hide=[(9, 2)],
         lines=[('From China, Genma Saotome', 112, 190), ('"It\'s Saotome~!"', 112, 207, 11)]),
    # SAT slots in the letter shots (work/op_sat.py): captions 0-10; 16-23 = the game's mask (eight invisible 32x64
    # sprites at x -32, y 192: they fill the 16-cells-per-line limit so the letter, slots 24-32, vanishes when lowered
    # below the picture); 11-15 free. The note takes 11-15 (5 cells: both lines in calibrib 12). The next caption
    # ('R-Ranma is coming...!', 8 cells) would leave the note and the end of line 1 on screen: its call gets the same
    # records plus ones moving slots 8-15 off screen (y 0), placed first.
    dict(name='HIDE1', site=0x4816, kind='hidewrap', desc=0x4844, hide=[(8, 8)]),   # this shot shows 160 lines (VDW $9F), its picture starts 32 px further right
]


if os.environ.get('RANMA_NO_NEWCAPS'): NEWCAPS = [n for n in NEWCAPS if n['name'] not in os.environ['RANMA_NO_NEWCAPS'].split(',')]          # test switch


def prog():
    D = open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read()
    return bytearray(D[4994 * 2048:(4994 + 16) * 2048])


def w16(p, a): return p[a - BASE] | p[a - BASE + 1] << 8


def strlen(p, a):
    o = a - BASE; n = 0
    while p[o + 2 * n]: n += 1
    return n


def records(p, lay):
    out = []; a = lay
    while True:
        r = p[a - BASE:a - BASE + 20]
        out.append(dict(addr=a, sat=r[0] | r[1] << 8, pat=r[4] | r[5] << 8, x=r[8] | r[9] << 8, y=r[10] | r[11] << 8,
                        n=r[12], dx=r[14] | r[15] << 8))
        if r[18]: return out
        a += 20


def render(text, fs):
    """-> 16-row 1-bit image; '|' marks a forced cell boundary (text after it starts on the next cell)."""
    size = fs[1]; f = ImageFont.truetype('C:/Windows/Fonts/%s.ttf' % fs[0], size)
    parts = text.split('|')
    imgs = []
    for k, t in enumerate(parts):
        l, _, r, _ = f.getbbox(t)
        w = r - l
        im = Image.new('1', (w + 24, 16), 0)
        asc, desc = f.getmetrics()
        ImageDraw.Draw(im).text((4 - l, (16 - asc - desc) // 2 + (1 if size <= 12 else 0)), t, font=f, fill=1)
        bb = im.getbbox()                         # the real ink (1-bit rendering can be wider than getbbox says)
        im = im.crop((bb[0], 0, bb[2], 16))
        imgs.append(im)
    return imgs


def cells_of(imgs, right_align_first):
    """join parts on 16-px cell boundaries; the first part is right-aligned in its cells when more parts follow"""
    out = []
    for k, im in enumerate(imgs):
        n = (im.width + 15) // 16
        c = Image.new('1', (n * 16, 16), 0)
        off = n * 16 - im.width if (k == 0 and right_align_first) else 0
        c.paste(im, (off, 0))
        out.append(c)
    W = sum(c.width for c in out)
    full = Image.new('1', (W, 16), 0); x = 0
    for c in out: full.paste(c, (x, 0)); x += c.width
    return full


def chunk_bytes(im, i):
    b = bytearray()
    for y in range(16):
        v = 0
        for x in range(16):
            if im.getpixel((i * 16 + x, y)): v |= 0x8000 >> x
        b += bytes([v >> 8, v & 0xFF])          # BIOS order: left byte first (the game swaps into VRAM order)
    return bytes(b)


def build():
    p = prog()
    table = [bytes(32)]; index = {bytes(32): 0}
    patches = []; rep = []
    for d, spec in CAPS.items():
        sp, vr, lay = w16(p, d), w16(p, d + 2), w16(p, d + 4)
        T = strlen(p, sp)
        recs = [r for r in records(p, lay) if vr <= r['pat'] < vr + 0x40 * max(T, 16)]
        assert len(spec) <= len(recs), (hex(d), len(spec), len(recs))
        for size in FONTS:
            imgs = []; ok = True; used = 0
            for s in spec:
                if s[0] == 'reuse': imgs.append(None); continue
                im = cells_of(render(s[0], size), '|' in s[0]); imgs.append(im); used += im.width // 16
            if used <= T: break
        else:
            raise SystemExit('caption %04X does not fit in %d cells: %s' % (d, T, spec))
        codes = []; starts = []
        for s, im in zip(spec, imgs):
            if im is None: starts.append(None); continue
            starts.append(len(codes))
            for i in range(im.width // 16):
                cb = chunk_bytes(im, i)
                if cb not in index: index[cb] = len(table); table.append(cb)
                codes.append(index[cb])
        while len(codes) < T: codes.append(0)
        sb = bytearray()
        for c in codes: sb += bytes([0xF0 + (c >> 8), c & 0xFF])
        patches.append((sp - BASE, bytes(sb)))
        # layout records
        sat = recs[0]['sat']; line = []
        for k, (s, im) in enumerate(zip(spec, imgs)):
            r = recs[k]
            if im is None:
                src = s[1]; n = imgs[src].width // 16; start = starts[src]
            else:
                n = im.width // 16; start = starts[k]
                if '|' in s[0]: n = (render(s[0].split('|')[0], size)[0].width + 15) // 16
            cx = r['x'] + 8 * r['n'] if s[1] is None or s[0] == 'reuse' else s[1] + 32
            x = cx - 8 * n
            if s[0] == 'reuse': x = r['x'] + s[2]
            y = r['y'] if s[0] == 'reuse' or s[2] is None else s[2] + 64
            if im is not None and k > 0 and spec[k - 1][0] == 'reuse':     # continuation line: left-align with the reused line
                x = recs[k - 1]['x'] + 8
            x = max(32, min(x, 32 + 256 - 16 * n))
            pat = vr + 0x40 * start
            rb = bytearray(p[r['addr'] - BASE:r['addr'] - BASE + 20])
            rb[0], rb[1] = sat & 0xFF, sat >> 8
            rb[4], rb[5] = pat & 0xFF, pat >> 8
            rb[8], rb[9] = x & 0xFF, x >> 8
            rb[10], rb[11] = y & 0xFF, y >> 8
            rb[12] = n
            rb[18] = 0xFF if k == len(spec) - 1 else 0
            patches.append((r['addr'] - BASE, bytes(rb)))
            line.append('%s@(%d,%d)x%d' % (s[0] if im is not None else 'reuse', x - 32, y - 64, n))
            sat += 4 * n
        rep.append('%04X  %2d/%2d cells  %s  %s' % (d, sum(im.width // 16 for im in imgs if im is not None), T, size, '  '.join(line)))
        old_end = max(r['sat'] + 4 * r['n'] for r in recs)
        assert sat <= max(old_end, recs[0]['sat'] + 4 * sum(r['n'] for r in recs)), ('SAT range grew', hex(d))
    new = []
    pp = bytearray(p)
    for off, data in patches: pp[off:off + len(data)] = data
    for nc in NEWCAPS:
        if nc.get('kind') == 'hidewrap':
            # the game's own caption (as translated) + records moving our extra slots off screen
            d = nc['desc']; lay = w16(pp, d + 4); recs = bytearray()
            while True:
                r = bytearray(pp[lay - BASE:lay - BASE + 20]); last = r[18] == 0xFF
                r[18] = 0; recs += r; lay += 20
                if last: break
            tmpl = bytearray(recs[:20]); hides = bytearray()
            for (slot, n) in nc['hide']:
                rb = bytearray(tmpl); s = 0x800 + 4 * slot
                rb[0], rb[1] = s & 0xFF, s >> 8
                rb[10], rb[11] = 0, 0
                rb[12] = n; hides += rb
            recs = hides + recs
            recs[-20 + 18] = 0xFF
            assert p[nc['site'] - BASE:nc['site'] - BASE + 11] == bytes([0xA9, d & 0xFF, 0x85, 0xF8, 0xA9, d >> 8, 0x85, 0xF9, 0x20, 0x8A, 0x57])
            new.append(dict(nc, strptr=w16(pp, d), vram=w16(pp, d + 2), script=w16(pp, d + 6), string=b'', records=bytes(recs)))
            rep.append('caption call at $%04X: + hides SAT slots %s' % (nc['site'], nc['hide']))
            continue
        for size in FONTS:
            ims = [cells_of(render(ln[0], size), False) for ln in nc['lines']]
            if sum(im.width // 16 for im in ims) <= nc['cells']: break
        else:
            raise SystemExit('new caption %s does not fit' % nc['name'])
        codes = []; recs = bytearray(); sat = None
        tmpl = bytearray(p[nc['template'] - BASE:nc['template'] - BASE + 20])
        sat = tmpl[0] | tmpl[1] << 8
        for k, (ln, im) in enumerate(zip(nc['lines'], ims)):
            t, cx, y = ln[:3]
            if len(ln) > 3: sat = 0x800 + 4 * ln[3]
            n = im.width // 16; start = len(codes)
            for i in range(n):
                cb = chunk_bytes(im, i)
                if cb not in index: index[cb] = len(table); table.append(cb)
                codes.append(index[cb])
            rb = bytearray(tmpl); pat = nc['vram'] + 0x40 * start
            x = cx + 32 - 8 * n; Y = y + 64
            rb[0], rb[1] = sat & 0xFF, sat >> 8
            rb[4], rb[5] = pat & 0xFF, pat >> 8
            rb[8], rb[9] = x & 0xFF, x >> 8
            rb[10], rb[11] = Y & 0xFF, Y >> 8
            rb[12] = n
            rb[18] = 0xFF if k == len(nc['lines']) - 1 else 0
            recs += rb; sat += 4 * n
        for (slot, n) in nc.get('hide', []):          # slots left over from the previous caption: off screen
            rb = bytearray(tmpl); s0 = 0x800 + 4 * slot
            rb[0], rb[1] = s0 & 0xFF, s0 >> 8; rb[10], rb[11] = 0, 0; rb[12] = n; rb[18] = 0
            recs = rb + recs
        assert nc['vram'] + 0x40 * len(codes) <= 0x7FF0
        sb = bytearray()
        for c in codes: sb += bytes([0xF0 + (c >> 8), c & 0xFF])
        sb += b'\0\0'
        if nc.get('kind') == 'desc':        # replaces the game's own caption call (descriptor -> $578A)
            assert p[nc['site'] - BASE:nc['site'] - BASE + 11] == bytes([0xA9, nc['desc'] & 0xFF, 0x85, 0xF8, 0xA9, nc['desc'] >> 8, 0x85, 0xF9, 0x20, 0x8A, 0x57])
            assert w16(p, nc['desc'] + 6) == nc['script']
        else:
            assert p[nc['site'] - BASE:nc['site'] - BASE + 11] == bytes([0xA9, nc['script'] & 0xFF, 0x85, 0xFE, 0xA9, nc['script'] >> 8, 0x85, 0xFF, 0x20, 0xFA, 0x55])
        new.append(dict(nc, string=bytes(sb), records=bytes(recs)))
        rep.append('new caption %s at $%04X: %d cells, %s, %s' % (nc['name'], nc['site'], len(codes), size, ' / '.join(ln[0] for ln in nc['lines'])))
    return dict(patches=patches, table=b''.join(table), nchunks=len(table), report=rep, new=new)


def preview(out):
    """draw every caption as the game will: chunks at their layout positions on a grey 256x224 screen"""
    b = build(); p = prog()
    for off, data in b['patches']: p[off:off + len(data)] = data
    tab = b['table']
    shots = []
    for d in CAPS:
        sp, vr, lay = w16(p, d), w16(p, d + 2), w16(p, d + 4)
        T = strlen(p, sp)
        cells = []
        for i in range(T):
            c = (p[sp - BASE + 2 * i] - 0xF0) << 8 | p[sp - BASE + 2 * i + 1]
            cells.append(tab[c * 32:(c + 1) * 32])
        im = Image.new('RGB', (256, 224), (60, 70, 90))
        for r in records(p, lay):
            if not (vr <= r['pat'] < vr + 0x40 * T): continue
            for j in range(r['n']):
                ci = (r['pat'] - vr) // 0x40 + j
                if ci >= T: continue
                g = cells[ci]
                for y in range(16):
                    v = g[2 * y] << 8 | g[2 * y + 1]
                    for x in range(16):
                        if v & (0x8000 >> x):
                            X = r['x'] - 32 + 16 * j + x; Y = r['y'] - 64 + y
                            if 0 <= X < 256 and 0 <= Y < 224: im.putpixel((X, Y), (255, 255, 255))
        shots.append(im)
    W = Image.new('RGB', (256 * 4 + 12, 224 * 4 + 12), (0, 0, 0))
    for i, im in enumerate(shots): W.paste(im, ((i % 4) * 260, (i // 4) * 228))
    W = W.resize((W.width * 2, W.height * 2), Image.NEAREST)
    W.save(out)


if __name__ == '__main__':
    b = build()
    print('\n'.join(b['report'])); print(b['nchunks'], 'chunks,', len(b['table']), 'bytes')
    preview(os.path.join(P, 'work', 'captions_preview.png'))


R0, R1 = 2, 15            # chunk rows stored (the rest are always blank): 13 rows = 26 bytes per chunk
GBUF = 0x5D77             # the game's glyph buffer (FA/FB are set to it at $5D35 before the font call)


def image(extra=b''):
    """-> (caption image bytes for CAPTION_ADDR, program patches, build info, xdata bytes for XDATA_SECTOR).
    Caption image: [XLOAD] [GLYPH] [LOGOT/LOGOB] [TITLEFIX + title data].
    XLOAD (the loader's CAPL jumps here instead of $4083): reads XDATA (r1_engine.XDATA_SECS sectors) into Super RAM
    banks XDATA_BANK.. (System Card 3.0), ZP F8-FF and MPR6 kept, then JMP $4083.
    XDATA: bank +0 = caption chunk table (rows R0..R1-1 of each chunk); bank +1 = title BAT rows (r1_logo) at 0,
    logo tiles at LOGO_TILES_OFF.
    GLYPH replaces the program's JSR $E060 (BIOS kanji font) at $5D3F: codes >= $F000 copy chunk n (from Super RAM,
    mapped at MPR6 with interrupts off) into the game's 32-byte glyph buffer; others go to the BIOS.
    TITLEFIX replaces the title's JSR $475A at $45C6 (r1_title); it writes the logo tiles once (LOGOT) and TWRITE
    writes the logo's BAT rows (LOGOB) each time it rewrites the menu."""
    import r1_engine, r1_title, r1_logo
    from asm import Asm
    b = build()
    full = b['table']; n = len(full) // 32
    assert n < 256
    for i in range(n):
        assert not any(full[i * 32:i * 32 + 2 * R0]) and not any(full[i * 32 + 2 * R1:i * 32 + 32]), 'ink outside stored rows'
    tab = b''.join(full[i * 32 + 2 * R0:i * 32 + 2 * R1] for i in range(n))
    assert len(tab) <= 0x2000
    SZ = 2 * (R1 - R0)
    lg = r1_logo.build()
    LOGO_TILES_OFF = 0x800
    assert len(lg['bat']) <= LOGO_TILES_OFF and LOGO_TILES_OFF + len(lg['tiles']) <= 0x2000
    xb1 = lg['bat'] + bytes(LOGO_TILES_OFF - len(lg['bat'])) + lg['tiles']
    xdata = tab + bytes(0x2000 - len(tab)) + xb1
    if extra:                                   # bank +2..: ending credits chunk table (r1_credits)
        xdata = xdata + bytes(0x4000 - len(xdata)) + extra
    assert len(xdata) <= r1_engine.XDATA_SECS * 2048
    XB = r1_engine.XDATA_BANK; XS = r1_engine.XDATA_SECTOR
    org = r1_engine.CAPTION_ADDR
    a = Asm(org)
    # ---- XLOAD ----
    a.label('XLOAD')
    a.tii(0x20F8, 'XZ', 8)
    a.tma('imm', 0x40); a.pha()
    a.label('XL1'); a.tii('XC', 0x20F8, 8); a.jsr('abs', 0xE009); a.cmp('imm', 0); a.bne('rel', 'XL1')
    a.pla(); a.tam('imm', 0x40)
    a.tii('XZ', 0x20F8, 8)
    a.jmp('abs', 0x4083)
    a.label('XC'); a.db([(len(xdata) + 2047) // 2048, 0, XB, 0, XS >> 16, (XS >> 8) & 0xFF, XS & 0xFF, 6])
    a.label('XZ'); a.db(bytes(8))
    # ---- GLYPH ----
    a.label('GLYPH')
    a.lda('zp', 0xF9); a.cmp('imm', 0xF0); a.bcs('rel', 'MINE'); a.jmp('abs', 0xE060)
    a.label('MINE')
    a.stz('abs', 'GT+1'); a.lda('imm', 0xC0); a.sta('abs', 'GT+2')
    a.ldx('zp', 0xF8); a.beq('rel', 'G2')
    a.label('G1'); a.lda('abs', 'GT+1'); a.clc(); a.adc('imm', SZ); a.sta('abs', 'GT+1')
    a.bcc('rel', 'G3'); a.inc('abs', 'GT+2')
    a.label('G3'); a.dex(); a.bne('rel', 'G1')
    a.label('G2')
    for k in list(range(2 * R0)) + list(range(2 * R1, 32)): a.stz('abs', GBUF + k)
    a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('imm', XB); a.tam('imm', 0x40)
    a.label('GT'); a.tii(0xC000, GBUF + 2 * R0, SZ)
    a.pla(); a.tam('imm', 0x40); a.plp()
    a.cla(); a.rts()
    # ---- LOGOT / LOGOB: Super RAM bank XB+1 -> VRAM ----
    def vcopy(label, src, vaddr, length):
        a.label(label)
        a.php(); a.sei(); a.tma('imm', 0x40); a.pha(); a.lda('imm', XB + 1); a.tam('imm', 0x40)
        a.lda('imm', 0); a.sta('zp', 0xF7); a.sta('abs', 0x0000)
        a.lda('imm', vaddr & 0xFF); a.sta('abs', 0x0002); a.lda('imm', vaddr >> 8); a.sta('abs', 0x0003)
        a.lda('imm', 2); a.sta('zp', 0xF7); a.sta('abs', 0x0000)
        a.tia(0xC000 + src, 0x0002, length)
        a.pla(); a.tam('imm', 0x40); a.plp(); a.rts()
    vcopy('LOGOT', LOGO_TILES_OFF, lg['tile_vram'], len(lg['tiles']))
    vcopy('LOGOB', 0, lg['bat_vram'], len(lg['bat']))
    # ---- new captions (NEWCAPS) ----
    for nc in b['new']:
        L = nc['name']
        a.label('NC_' + L)
        if nc.get('kind') != 'hidewrap': a.tii(0x6120, 0x2CCA, 0x40)
        a.lda('imm', '<ND_' + L); a.sta('zp', 0xF8); a.lda('imm', '>ND_' + L); a.sta('zp', 0xF9)
        a.jmp('abs', 0x578A)
        a.label('ND_' + L); a.dw([nc.get('strptr', 'NS_' + L), nc['vram'], 'NR_' + L, nc['script']])
        a.label('NS_' + L); a.db(nc['string'])
        a.label('NR_' + L); a.db(nc['records'])
    blank = 0x3140
    tdata, trep, _ = r1_title.build(blank)
    r1_title.code(a)
    a.label('TDATA'); a.db(tdata)
    code = a.assemble()
    img = code
    assert len(img) <= r1_engine.CAPTION_LEN, (len(img), r1_engine.CAPTION_LEN)
    G = a.labels['GLYPH']; T = a.labels['TITLEFIX']
    assert a.labels['XLOAD'] == org
    p = prog()
    assert p[0x5D35 - BASE:0x5D3D - BASE] == bytes([0xA9, GBUF & 0xFF, 0x85, 0xFA, 0xA9, GBUF >> 8, 0x85, 0xFB])
    assert p[0x5D3F - BASE:0x5D42 - BASE] == b'\x20\x60\xe0'
    assert p[0x45C6 - BASE:0x45C9 - BASE] == b'\x20\x5a\x47'
    assert p[0x45D2 - BASE:0x45D5 - BASE] == b'\x20\x7b\xe0'
    # the palette fade's frame wait ($5F2F in $5F17, used by every fade of this program): the title graphics are
    # still being unpacked during the title's fade-in, which put the Japanese menu map back for ~12 frames (t28).
    # TITLEVS there too (it only rewrites in the 60 frames after TITLEFIX; TFRM starts at 60, so other fades
    # just wait for the frame as before)
    assert p[0x5F2F - BASE:0x5F32 - BASE] == b'\x20\x7b\xe0'
    V = a.labels['TITLEVS']
    _, LL = r1_engine.loader('title')
    assert p[0x4007 - BASE:0x400A - BASE] == b'\x4c\x83\x40'
    newp = []
    for nc in b['new']:
        A = a.labels['NC_' + nc['name']]
        newp.append((nc['site'] - BASE, bytes([0x20, A & 0xFF, A >> 8]) + bytes([0xEA] * 8)))
    assert p[0x6120 - BASE:0x6160 - BASE] == p[0x6120 - BASE:0x6160 - BASE]
    patches = b['patches'] + newp + [(0x5D3F - BASE, bytes([0x20, G & 0xFF, G >> 8])),
                              (0x45C6 - BASE, bytes([0x20, T & 0xFF, T >> 8])),
                              (0x45D2 - BASE, bytes([0x20, V & 0xFF, V >> 8])),
                              (0x5F2F - BASE, bytes([0x20, V & 0xFF, V >> 8])),
                              (0x4008 - BASE, bytes([LL['CAPL'] & 0xFF, LL['CAPL'] >> 8]))]
    b['report'] += trep + lg['report'] + ['caption image %d of %d bytes, xdata %d bytes' % (len(img), r1_engine.CAPTION_LEN, len(xdata))]
    return img, patches, b, xdata
