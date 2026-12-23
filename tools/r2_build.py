"""Game 2 build: copy the original disc to <outdir>, apply the English engine and text, rewrite changed sectors
(with EDC/ECC). usage: r2_build.py <outdir>"""
import os, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r2_part2
import r2_part3
import cdsector, r2_engine, r2_cardcheck, r2_script, r2_en, r2_title, r2_part, r2_panda, r2_icons, r2_subs

P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = 'Ranma 1-2 - Toraware no Hanayome (Japan)'
ORIG = os.path.join(P, 'work', 'orig', NAME)
LBA0 = 2441                       # track 2 INDEX 01 in the single-bin image
CHECK_SECTOR = 39032              # the data track's last 150 sectors (39031-39180) are empty in the original
XSECTOR = 39040


def sector_bytes(D, n): return bytes(D[n * 2048:(n + 1) * 2048])


def main(out):
    D0 = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    D = bytearray(D0)
    L = r2_engine.apply(D)
    for prog in ('ch2', 'ch3'): r2_engine.apply(D, prog)
    r2_engine.apply_vtrack(D, 'ch2')                           # panda sign sets -> virtual tracks 61+
    S = r2_script.collect(D0)
    msgs, rep = r2_en.build_all(S, r2_en.load())
    names = {}
    for l in open(os.path.join(P, 'text', 'r2_names_en.txt'), encoding='utf8'):
        l = l.strip()
        if l and not l.startswith(';'):
            j, e = l.split('=', 1); assert len(e) <= 12, e; names[j] = e
    st = r2_engine.store(msgs, names)
    # command icons + frame logo: every copy of their sprite cells on the disc
    ipatch, irep, _ = r2_icons.build(D0)
    for o, n in ipatch:
        assert D[o:o + len(n)] == D0[o:o + len(n)], ('icon cell overlaps another patch', o)
        D[o:o + len(n)] = n
    rep += irep
    # title screen: its bank follows the store
    tb = r2_engine.XB + (len(st) + 0x1FFF) // 0x2000
    st = st + bytes((tb - r2_engine.XB) * 0x2000 - len(st)) + r2_engine.title_bank_image(r2_title.build())
    r2_engine.apply_title(D, tb)
    # PART 1 card: the next two banks
    cb = tb + 2
    card = r2_part.build()
    st = st + bytes((cb - r2_engine.XB) * 0x2000 - len(st)) + r2_engine.vram_patch_image(card['blocks'], card['cells'])
    r2_engine.apply_card(D, cb)
    pb = cb + 2                                               # opening panda subtitle
    pimg, pshow, phide = r2_engine.panda_bank_image(r2_panda.build())
    st = st + bytes((pb - r2_engine.XB) * 0x2000 - len(st)) + pimg
    r2_engine.apply_panda(D, pb, pshow, phide)
    sb = pb + 2                                               # voiced-scene subtitles: a bank pair per chapter
    import r2_cells
    subcards = {}
    for t_, cs in r2_subs.load().items(): subcards[t_] = [(round(s * r2_subs.FPS), round(e * r2_subs.FPS), 2 * r2_subs.nsprites(ls)) for s, e, ls in cs]
    import json
    tlen = json.load(open(os.path.join(P, 'work', 'r2_tracklen.json')))     # audio lengths (s) of the extracted tracks
    tlen['62'] = 7.4           # ch2 panda set 1: the scene returns at about 7.4 s
    tlen['61'] = 11.0          # ch2 panda set 0 (track 3, 7.5 s): the last pose is held to about 11.3 s while the game clock runs on
    for t_, cs in r2_subs.load().items():
        assert cs[-1][1] <= tlen[str(t_)], ('subtitle past the end of track', t_)
    bases, crep = r2_cells.pick(subcards); rep += crep
    scratch = sb + 2 * len(r2_subs.PROGS)
    for prog in sorted(r2_subs.PROGS):
        sub = r2_subs.build(prog, bases)
        st = st + bytes((sb - r2_engine.XB) * 0x2000 - len(st)) + sub['image']
        r2_subs.apply(D, prog, sb, sub['entry'], scratch)
        rep += sub['report']; rep.append('  %s subtitles in banks $%02X-$%02X' % (prog, sb, sb + 1))
        sb += 2
    rep.append('  subtitle scratch bank $%02X (not stored)' % scratch)
    sb = scratch + 1
    # PART 2 / PART 3 cards: packed one after the other from bank sb; each mapped from the bank it starts in
    pos = (sb - r2_engine.XB) * 0x2000
    for prog, mod in (('ch2', r2_part2), ('ch3', r2_part3)):
        pc = mod.build(); rep += pc['report']
        bank, off = r2_engine.XB + pos // 0x2000, pos % 0x2000
        img = r2_engine.vram_patch_image(pc['blocks'], pc['cells'], org=0xA000 + off)
        st = st + bytes(pos - len(st)) + img
        r2_engine.apply_part(D, prog, bank, 0xA000 + off)
        rep.append('  %s PART card: %d bytes from bank $%02X +$%04X' % (prog, len(img), bank, off))
        pos += len(img)
    # attract intro: English captions for the chase's hand-drawn shouts (tools/r2_intro.py), packed after the cards
    import r2_intro
    bank, off = r2_engine.XB + pos // 0x2000, pos % 0x2000
    it = r2_intro.build(org=0xA000 + off); rep += it['report']
    assert off + len(it['image']) <= 0x2000, 'intro captions must fit in one bank'
    st = st + bytes(pos - len(st)) + it['image']
    n = r2_intro.apply(D, bank, it['entry'], r2_engine.TITLE_STUB + len(r2_engine.title_stub(tb)))
    rep.append('  intro captions: %d bytes from bank $%02X +$%04X, boot stub %d bytes' % (len(it['image']), bank, off, n))
    pos += len(it['image'])
    sb = r2_engine.XB + (pos + 0x1FFF) // 0x2000
    assert sb <= 0x80, 'Super RAM full'          # (the third mapped bank of a two-bank image may lie past it: unused)
    rep.append('title screen: banks $%02X-$%02X, PART 1 card: banks $%02X-$%02X, panda: banks $%02X-$%02X'
               % (tb, tb + 1, cb, cb + 1, pb, pb + 1))
    xsecs = (len(st) + 2047) // 2048
    assert XSECTOR + xsecs <= len(D0) // 2048 and not any(D0[CHECK_SECTOR * 2048:(XSECTOR + xsecs) * 2048]), 'free end sectors'
    D[XSECTOR * 2048:XSECTOR * 2048 + len(st)] = st
    img, boot = r2_cardcheck.build(CHECK_SECTOR, XSECTOR, xsecs, force_fail=bool(os.environ.get('R2_FORCE_FAIL')))
    D[CHECK_SECTOR * 2048:CHECK_SECTOR * 2048 + len(img)] = img
    assert D0[2048:2052] == r2_cardcheck.ORIG_BOOT; D[2048:2052] = boot
    rep.append('English: %d messages, store %d bytes (%d sectors at %d), boot check at %d' % (len(msgs), len(st), xsecs, XSECTOR, CHECK_SECTOR))
    os.makedirs(out, exist_ok=True)
    binp = os.path.join(out, NAME + '.bin')
    shutil.copyfile(ORIG + '.bin', binp); shutil.copyfile(ORIG + '.cue', os.path.join(out, NAME + '.cue'))
    changed = [n for n in range(len(D0) // 2048) if D[n * 2048:(n + 1) * 2048] != D0[n * 2048:(n + 1) * 2048]]
    with open(binp, 'r+b') as f:
        for n in changed:
            f.seek((LBA0 + n) * 2352); raw = bytearray(f.read(2352))
            raw[16:16 + 2048] = sector_bytes(D, n)
            raw = cdsector.fix_mode1(raw)
            f.seek((LBA0 + n) * 2352); f.write(raw)
    print('engine: ENLOOK $%04X, buffer $%04X-$%04X' % (L['ENLOOK'], L['BUF'], L['BUF'] + r2_engine.MAXBODY - 1))
    for r in rep: print(r)
    print('sectors changed:', len(changed))


if __name__ == '__main__':
    main(sys.argv[1])
