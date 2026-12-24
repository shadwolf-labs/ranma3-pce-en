"""Build the English game-3 disc image (never touches the original).
  * every copy of the CD loader (11 on disc) -> loader + subtitle hook (tools/r3_engine.loader)
  * ENGINE sectors + one cue blob per subtitled scene in the empty sectors at the end of the data track
  * scene programs: CD_PLAY / vsync / SAT-DMA call sites redirected (tools/r3_patch.py plan)
  * every scene runs banked: engine body + subtitle data in System Card 3.0 Super RAM ($7A; $78/$79)
usage: r3_build.py <out dir> [scene sector ...]   (default: every scene that has subtitles)
Scene parameters (VRAM pools, SAT slots, palette) come from the game-3 surveys via tools/r1_params.py (RGAME=3)."""
import os, sys, json, shutil, re
os.environ['RGAME'] = '3'
sys.path.insert(0, os.path.dirname(__file__))
import cdsector, rgame, r1_shifts, r3_engine, r3_patch, r3_script, r3_parts, r3_title, r1_blob, r1_timing, r1_params, r3_credits

P = rgame.P
ORIG = os.path.join(P, 'work', 'orig', 'Ranma 1-2 - Datou Ganso Musabetsu Kakutou-ryuu (Japan).bin')
CUE = rgame.CUE
NAME = 'Ranma 1-2 - Datou Ganso Musabetsu Kakutou-ryuu (Japan)'
DATA0 = 2594                     # disc frame of data-track sector 0 (INDEX 01 at 00:34:44)
# not subtitled by the scene engine (yet): 9378 = game over + password screen, whose two voice clips start in the middle
# of tracks 32/38 and run on into the next track (see docs/progress.md)
EXCLUDE = {9378} | {int(x) for x in os.environ.get('R3_EXCL', '').split(',') if x}                     # 4994 (the opening) is started by the boot program: the card check loads the engine
LAST_FREE = int(os.environ.get("R3_LAST_FREE", "10940"))                # blobs end before the title/extra-data sectors (r3_engine.T3_SECTOR)
# second free stretch (2026-12-22, the audit's extra lines no longer fit): after the cast labels (10955-10956) up to the
# engine's reserved last two sectors (E.CAPTION_SECTOR 10966); empty on the original disc and in every build so far
FREE2 = (10957, 10966)


def bcd(b): return (b >> 4) * 10 + (b & 15)


def track_starts():
    cue = open(CUE).read(); st = {}; cur = None
    for line in cue.splitlines():
        m = re.match(r'\s*TRACK (\d+)', line)
        if m: cur = int(m.group(1))
        m = re.match(r'\s*INDEX 01 (\d+):(\d+):(\d+)', line)
        if m: st[cur] = (int(m.group(1)) * 60 + int(m.group(2))) * 75 + int(m.group(3)) + 150
    return st


def site_tracks(D, sec, sites):
    """track each CD_PLAY site plays: the start MSF loaded into ZP F8-FA just before it (LDA #/STA <$F8..);
    if the site only sets the end (FC-FE), the track that ends there"""
    st = track_starts(); out = {}
    def at(a):
        for t in sorted(st):
            if st[t] - 2 <= a < st.get(t + 1, 10 ** 9): return t
    for a in sites:
        o = sec * 2048 + a - 0x4000
        w = D[max(0, o - 60):o]; regs = {}
        for k in re.finditer(rb'\xa9(.)\x85([\xf8-\xff])', w, re.S): regs[k.group(2)[0]] = k.group(1)[0]
        if regs.get(0xFB) == 0x40 and all(k in regs for k in (0xF8, 0xF9, 0xFA)):
            out[a] = at((bcd(regs[0xF8]) * 60 + bcd(regs[0xF9])) * 75 + bcd(regs[0xFA]))
        elif all(k in regs for k in (0xFC, 0xFD, 0xFE)):
            e = (bcd(regs[0xFC]) * 60 + bcd(regs[0xFD])) * 75 + bcd(regs[0xFE])
            t = at(e); out[a] = (t - 1) if t and st.get(t) is not None and abs(st[t] - e) <= 2 else t
        else: out[a] = None
    return out


def palette_buffers(D, sec, cnt):
    """the program's two palette buffers: sources of its TIA xxxx,$0404,$0400 uploads (the larger one first)"""
    p = D[sec * 2048:(sec + cnt) * 2048]
    s = sorted({m.group(1)[0] | m.group(1)[1] << 8 for m in re.finditer(rb'\xe3(..)\x04\x04\x00\x04', p, re.S)})
    assert len(s) == 2, (sec, [hex(x) for x in s])
    return s[1], s[0]


def cut_for(sec, track):
    f = os.path.join(rgame.CUTS, 's%d_t%d.json' % (sec, track))
    return json.load(open(f)) if os.path.exists(f) else None


def main(outdir, only=None):
    r3_script.S = r1_shifts.apply(r3_script.S)        # lines nudged to where VRAM is free (work/r3_shifts.json)
    D = bytearray(open(rgame.DATA, 'rb').read())
    D0 = bytes(D)
    report = []
    # ---- loaders ----
    for sec, var in sorted(r3_engine.LOADER_COPIES.items()):
        n = r3_engine.VARIANTS[var][0]
        assert D0[sec * 2048:sec * 2048 + 7] == bytes([0x73, 0x0A, 0x40, 0x16, 0x26, n, 0]), sec
        code, _ = r3_engine.loader(var)
        D[sec * 2048 + 10:sec * 2048 + 10 + n] = code
    report.append('loaders rewritten: %d' % len(r3_engine.LOADER_COPIES))
    # ---- the fight programs' own scene loaders ----
    # Each fight program (every 128 sectors from 26) builds a small loader at $201A for the scenes after the fight (win,
    # lose, game over): TII $2039->$20F8 (8 args), LDA $FFF5 / STA $FA, SEI, JSR CD_READ, CLI, retry, TAM #2, JMP $4000.
    # It never passes the $2616 loader, so the subtitle engine was never loaded: v1.0 showed no subtitles in these 35
    # scenes in real play (found 2026-12-23 from the user's fight: work/r3pause/lose3.py). Now: map the bank, then
    # JMP $2616 (resident: the fight was itself loaded through it), which loads the program as before and the engine.
    import re
    FL_OLD = bytes.fromhex('733920f8200800' 'adf5ff85fa' '782009e058aad0ec' 'adf5ff5304' '4c0040')
    FL_NEW = bytes.fromhex('733920f8200800' 'adf5ff85fa' '5304' '4c1626') + bytes([0xEA]) * 11
    assert len(FL_OLD) == len(FL_NEW)
    fl = [m.start() for m in re.finditer(re.escape(FL_OLD), D0) if m.start() // 2048 < 1400]
    assert len(fl) == 35, len(fl)
    for at in fl:
        assert (at // 2048 - 26) % 128 == 0
        D[at:at + len(FL_NEW)] = FL_NEW
    # two more fight-program copies (starting at 2050 and 2306; nothing found that loads them, kept consistent anyway)
    # load their scenes with inline code: ... LDA #$02 STA $FF, JSR CD_READ, TAX, BNE retry, JMP $4000
    FL2_OLD = bytes.fromhex('a90285ff' '2009e0aad0dd4c0040'); FL2_NEW = bytes.fromhex('a90285ff' '4c1626') + bytes([0xEA]) * 6
    fl2 = [m.start() for m in re.finditer(re.escape(FL2_OLD), D0)]
    assert sorted(a // 2048 for a in fl2) == [2053, 2053, 2053, 2309, 2309], fl2
    for at in fl2: D[at:at + len(FL2_NEW)] = FL2_NEW
    report.append('fight scene loaders sent through $2616: %d (+%d in the copies at 2050/2306)' % (len(fl), len(fl2)))
    # ---- PART title cards ----
    pp, prep, _ = r3_parts.build(D0)
    for o, b in pp: D[o:o + len(b)] = b
    report += prep
    # ---- every load of program 4834 goes to 3330 ----
    # 4834 is the game's copy of the opening's second half + title for cards without Super RAM; the opening (4994)
    # picks it only when the card has no Super RAM, but four programs load it directly to return to the title (9986
    # with $D3=$FF = skip the opening) or replay the opening. This translation needs System Card 3.0, so they load
    # 3330 (31 sectors, as 4994 does) and get the English title, captions and cast labels. 3330 treats $D3 the same
    # way (with $FF it loads no opening data and shows the title).
    redir = 0
    for sec, off, cnt in ((6178, 0xDF, 0x12), (6530, 0x344, 0x06), (6530, 0x360, 0x06), (9954, 0x688, 0x12),
                          (9986, 0x9B, 0x12)):
        o = sec * 2048 + off
        old = bytes([0xA9, 0x00, 0x85, 0xFC, 0xA9, 0x12, 0x85, 0xFD, 0xA9, 0xE2, 0x85, 0xFE, 0xA9, 0x02, 0x85, 0xFF,
                     0xAD, 0xF5, 0xFF, 0x85, 0xFA, 0xA9, cnt, 0x85, 0xF8, 0x4C, 0x16, 0x26])
        assert bytes(D0[o:o + len(old)]) == old, (sec, hex(off), bytes(D0[o:o + len(old)]).hex())
        D[o + 5] = 0x0D; D[o + 9] = 0x02; D[o + 22] = 0x1F
        redir += 1
    report.append('loads of 4834 sent to 3330: %d' % redir)
    # ---- English title screen (T3 image, BAT, tiles) ----
    tt = r3_title.build()
    assert tt['tile_secs'] <= r3_engine.T3_TILE_SECS
    import r3_captions
    caps = r3_captions.build()
    import r3_labels
    lb = r3_labels.build(); lbank, _ = r3_labels.bank_image(lb)
    lsec = r3_labels.SECTOR; limg = bytes(lbank) + bytes(r3_labels.SECS * 2048 - len(lbank))
    assert len(lbank) <= r3_labels.SECS * 2048 and not any(D0[lsec * 2048:lsec * 2048 + len(limg)])
    assert lsec >= r3_captions.SECTOR + (len(caps['table']) + 2047) // 2048
    D[lsec * 2048:lsec * 2048 + len(limg)] = limg
    report += lb['report'] + ['cast labels: %d bytes, sector %d, to Super RAM bank $%02X at $%04X' % (len(lbank), lsec, r3_labels.BANK, r3_labels.BASE)]
    for x in r3_title.VSYNC_SITES:
        assert bytes(D0[3330 * 2048 + x - 0x4000:3330 * 2048 + x - 0x4000 + 3]) == b'\x20\x7b\xe0', hex(x)
    assert bytes(D0[3330 * 2048 + 0x12A5:3330 * 2048 + 0x12A8]) == b'\x20\xb7\x59'
    lab = None if os.environ.get('R3_NOLABELS') else dict(bank=r3_labels.BANK, base=r3_labels.BASE, sector=lsec, bytes=len(lbank))
    t3, _ = r3_title.t3_code(tt['bat'], r3_engine.T3_SECTOR + r3_engine.T3_SECS, tt['tile_secs'],
                             r3_engine.loader('title3')[1]['REST'], caps=caps, labels=lab)
    cb = r3_captions.PROG * 2048
    for o, b in caps['patches']:
        assert len(b) == 2 * r3_captions.CELLS
        D[cb + o:cb + o + len(b)] = b
    cs_ = r3_captions.SECTOR; ctab = caps['table'] + bytes(-len(caps['table']) % 2048)
    assert not any(D0[cs_ * 2048:cs_ * 2048 + len(ctab)]) and cs_ * 2048 + len(ctab) <= len(D0)
    D[cs_ * 2048:cs_ * 2048 + len(ctab)] = ctab
    report += caps['report']
    assert len(t3) <= r3_engine.T3_LEN <= r3_engine.T3_SECS * 2048
    ts = r3_engine.T3_SECTOR
    img = t3 + bytes(r3_engine.T3_SECS * 2048 - len(t3)) + tt['tiles']
    assert not any(D0[ts * 2048:ts * 2048 + len(img)])
    D[ts * 2048:ts * 2048 + len(img)] = img
    report += tt['report']
    # ---- blobs ----
    credit_font = {}; credit_font_bytes = r3_credits.font_table()[0]
    next_sec = r3_engine.ENGINE_SECTOR + r3_engine.ENGINE_SECS
    scenes = []
    E = r3_engine.engine([dict(sector=0, blob_sector=0, blob_count=1, bank=0)])[1]
    # palette-upload vsync sites that are NOT fades: the scene calls them every frame for a palette animation
    # (9154: the SPECIAL PART card's cycling squares and the sunburst behind the deed sheets go through its shared
    # "vsync + upload $2A9C" routine at $5137). As FADEV they took every card down the frame it showed (found t17);
    # as FRAME they behave like any vsync. The cues there end before the real fades anyway (cut maps).
    # t19: the same routine exists in every program (found the same fault in 5602, 6018, 6114, 6754, 8002 by
    # work/r3_fadecheck.py): any palette site that is `JSR $E07B / TIA src,$0404,$0400 / RTS` (no fade counter
    # after it) is that shared upload routine -> FRAME. The counted fade loops (DEC $2E9D after the TIA) stay FADEV.
    FADE_AS_FRAME = {}
    def as_frame(sec, a):
        o = sec * 2048 - 0x4000 + a
        return D0[o + 3] == 0xE3 and D0[o + 6:o + 8] == b'\x04\x04' and D0[o + 10] == 0x60
    fade_frame_n = [0]
    def patch(sec, pl, plays):
        base = sec * 2048 - 0x4000
        for n, a in enumerate(plays):
            assert D0[base + a:base + a + 3] == b'\x20\x12\xe0'
            t = E['PLAY%d' % n]; D[base + a + 1:base + a + 3] = bytes([t & 0xFF, t >> 8])
        for a in pl['frame']:
            assert D0[base + a:base + a + 3] == b'\x20\x7b\xe0'
            D[base + a + 1:base + a + 3] = bytes([E['FRAME'] & 0xFF, E['FRAME'] >> 8])
        for a, why in pl.get('frame_rej', []):
            if why != 'palette': continue
            assert D0[base + a:base + a + 3] == b'\x20\x7b\xe0'
            h = E['FRAME'] if as_frame(sec, a) else E['FADEV']
            fade_frame_n[0] += h == E['FRAME']
            D[base + a + 1:base + a + 3] = bytes([h & 0xFF, h >> 8])
        for a in pl['sprd']:
            assert D0[base + a:base + a + 3] == b'\x20\x9f\xe0'
            D[base + a + 1:base + a + 3] = bytes([E['SPRD'] & 0xFF, E['SPRD'] >> 8])
    for sec, cnt in sorted(rgame.SC.items()):
        if only and sec not in only: continue
        if sec in EXCLUDE: report.append('%d: excluded (EXCLUDE)' % sec); continue
        pl = r3_patch.plan(D0, sec, cnt)
        tr = site_tracks(D0, sec, pl['play'])
        plays = [a for a in pl['play'] if tr.get(a) in r3_script.S]
        if not plays: report.append('%d: no subtitled track (%s)' % (sec, sorted(set(tr.values()), key=str))); continue
        if len(pl['play']) <= 4: plays = pl['play']        # keep every site (track index = site order)
        assert len(plays) <= 4, (sec, plays)
        trks = [tr.get(a) for a in plays]
        if not os.path.exists(os.path.join(rgame.SURVEY, 's%d.npz' % sec)):
            report.append('%d: no survey yet - skipped' % sec); continue
        pr = r1_params.params(sec)
        tracks = []; missing = False
        for t in trks:
            cues = []
            if t in r3_script.S:
                cut = cut_for(sec, t)
                if cut is None: missing = True; break
                cues, log = r1_timing.fit([c for c in r3_script.S[t] if c[3]], r1_timing.blacks_of(cut))
                report += ['%d track %d: %s' % (sec, t, l) for l in log]
            tracks.append((t or 0, cues))
        if missing: report.append('%d: no black-screen list yet - skipped' % sec); continue
        pb1, pb2 = palette_buffers(D0, sec, cnt)
        tl = [t for t, _ in tracks]
        def mk(h):
            return r1_blob.build(tracks, pr['pal'], 0, pb1, pb2, pr['pools'], adpcm=None, save_slots=h, room=0x4000,
                                 slot_for=r1_params.slot_chooser(sec, tl), vram_for=r1_params.vram_chooser(sec, tl),
                                 y_for=r1_params.y_chooser(sec, tl), geom_for=r1_params.geom_chooser(sec, tl))
        blob = None
        for h in range(15, 0, -1):
            try:
                blob, rep = mk(h); break
            except AssertionError as ex:
                if 'save buffers' not in str(ex): report.append('%d: FAILED %s - skipped' % (sec, ex)); break
        if blob is None: continue
        if len(blob) > 16384: report.append('%d: blob %d > 16 KB - skipped' % (sec, len(blob))); continue
        if sec in r3_credits.PROGS:                      # the English credits' font rides after the blob (bank $78)
            blob = blob + bytes(-len(blob) % 2048)
            credit_font[sec] = 0xC000 + len(blob)
            blob += credit_font_bytes
            assert len(blob) <= 0x2000, ('credits font must stay in bank $78', sec, len(blob))
        cnt_b = (len(blob) + 2047) // 2048
        if next_sec + cnt_b > LAST_FREE and next_sec <= LAST_FREE: next_sec = FREE2[0]
        assert next_sec + cnt_b <= (LAST_FREE if next_sec < FREE2[0] else FREE2[1]), 'out of free sectors'
        D[next_sec * 2048:(next_sec + cnt_b) * 2048] = blob + bytes(cnt_b * 2048 - len(blob))
        scenes.append(dict(sector=sec, blob_sector=next_sec, blob_count=cnt_b, bank=r3_engine.SUPER_CODE))
        nd = sum(1 for r in rep if 'CARD DROPPED' in r); ns = sum(1 for r in rep if 'saved+restored' in r)
        report.append('%d tracks %s: blob %d bytes at %d, pal %d, pb %04X/%04X%s%s' % (
            sec, trks, len(blob), next_sec, pr['pal'], pb1, pb2,
            ', %d cards borrow+restore VRAM' % ns if ns else '', ', %d CARDS DROPPED' % nd if nd else ''))
        report += ['    ' + r for r in rep]
        next_sec += cnt_b
        patch(sec, pl, plays)
    report.append('palette-upload routines run as FRAME (not fades): %d' % fade_frame_n[0])
    # ---- ending credits in English (programs 8386/8482; font after their blobs) ----
    if not only or all(s in only for s in r3_credits.PROGS):
        assert sorted(credit_font) == sorted(r3_credits.PROGS), ('credits scenes need their blobs', credit_font)
        cr = r3_credits.build(credit_font)
        for sec, pt in cr['patches'].items():
            for o, b in pt:
                at = sec * 2048 + o
                assert D[at:at + len(b)] in (D0[at:at + len(b)], b), ('credits patch overlaps another change', sec, hex(o), bytes(D0[at - 4:at + 6]).hex(), bytes(D[at - 4:at + 6]).hex())
                D[at:at + len(b)] = b
        report += cr['report']
    # ---- the password screens' header (9954 + 9986 share the VRAM image at 10018 and this part of the map) ----
    import r3_pwscreen
    bat = open(os.path.join(rgame.W, 'r3_9986_bat.bin'), 'rb').read()
    pw = r3_pwscreen.build(D0, [bat[2 * i] | bat[2 * i + 1] << 8 for i in range(64 * 32)])
    for o, b in pw['patches']:
        at = r3_pwscreen.SECTOR * 2048 + o
        assert D[at:at + 32] == D0[at:at + 32]; D[at:at + 32] = b
    report += pw['report']
    import r3_pwyellow
    py = r3_pwyellow.build(D0)
    for at, b in py['patches']:
        assert D[at:at + 32] == D0[at:at + 32]; D[at:at + 32] = b
    report += py['report']
    # ---- the hidden "cursed software" screen (program 10338) in English ----
    import r3_curse
    cu = r3_curse.build()
    for o, b in cu['patches']:
        at = r3_curse.PROG * 2048 + o
        assert D[at:at + len(b)] == D0[at:at + len(b)], ('curse patch overlaps another change', hex(o))
        D[at:at + len(b)] = b
    report += cu['report']
    # ---- other System Card font-text screens (room list 9282, the Gambling King's reward 10658) ----
    import r3_biostext
    bt = r3_biostext.build()
    for prog, pt in bt['patches'].items():
        for o, b in pt:
            at = prog * 2048 + o
            assert D[at:at + len(b)] == D0[at:at + len(b)], ('font-text patch overlaps another change', prog, hex(o))
            D[at:at + len(b)] = b
    report += bt['report']
    import r3_floorplan
    fp, line = r3_floorplan.build(D0)
    for at, b in fp:
        assert D[at:at + len(b)] == D0[at:at + len(b)], ('floor-plan patch overlaps another change', hex(at))
        D[at:at + len(b)] = b
    report.append(line)
    import r3_redcard
    rc, line = r3_redcard.build(D0)
    for at, b in rc:
        assert D[at:at + len(b)] == D0[at:at + len(b)], ('red-card patch overlaps another change', hex(at))
        D[at:at + len(b)] = b
    report.append(line)
    import r3_pause                                  # the fight pause caption 一時的停止 -> PAUSE
    pz, line = r3_pause.build(D0)
    for at, b in pz:
        assert D[at:at + len(b)] == D0[at:at + len(b)], ('pause patch overlaps another change', hex(at))
        D[at:at + len(b)] = b
    report.append(line)
    import r3_eyelogo                                # chapter-card logo らんま -> "Ranma" (user, 2026-12-23)
    ey, line = r3_eyelogo.build(D0)
    for at, b in ey:
        assert D[at:at + len(b)] == D0[at:at + len(b)], ('chapter-logo patch overlaps another change', hex(at))
        D[at:at + len(b)] = b
    report.append(line)
    code, L, bcode, BL = r3_engine.engine(scenes)
    for k in ('PLAY0', 'PLAY1', 'PLAY2', 'PLAY3', 'FRAME', 'SPRD', 'FADEV'): assert L[k] == E[k], k
    es = r3_engine.ENGINE_SECTOR
    assert not any(D0[es * 2048:]), 'free sectors not empty'
    RL_ = r3_engine.E.RES_SECS * 2048; BL_ = r3_engine.E.BNK_SECS * 2048
    assert len(code) <= RL_ and len(bcode) <= BL_, (len(code), len(bcode))
    D[es * 2048:es * 2048 + RL_] = bytes(code) + bytes(RL_ - len(code))
    D[es * 2048 + RL_:es * 2048 + RL_ + BL_] = bytes(bcode) + bytes(BL_ - len(bcode))
    os.makedirs(outdir, exist_ok=True)
    json.dump(dict(resident={k: v for k, v in L.items() if isinstance(v, int)}, banked=BL,
                   banked_scenes=[s['sector'] for s in scenes]),
              open(os.path.join(outdir, 'engine_labels.json'), 'w'))
    report.append('scenes with subtitles: %d, sectors used up to %d' % (len(scenes), next_sec))
    # ---- System Card 3.0 check (boot record -> tools/r1_cardcheck.py, game 3 sector and load) ----
    import r1_cardcheck
    cs = r3_engine.T3_SECTOR + r3_engine.T3_SECS + r3_engine.T3_TILE_SECS       # right after the title tiles
    ff = os.environ.get('RANMA_FORCE_NOCARD') == '1'
    # the opening (4994) is loaded by the boot program, not the game's loader: after reading it the check reads the
    # engine image and enters BOOT past its first instruction (JSR REST: the loader is not installed yet)
    E_ = r3_engine.E
    assert code[E_.ENGINE - E_.IMG] == 0x20, 'BOOT does not start with JSR REST'
    cargs = [E_.IMG_LEN & 0xFF, E_.IMG_LEN >> 8, E_.IMG & 0xFF, E_.IMG >> 8, es >> 16, (es >> 8) & 0xFF, es & 0xFF, 0]
    ck, boot, ci = r1_cardcheck.build(force_fail=ff, check_sector=cs, ipl=(4994, 17),
                                      then=dict(args=cargs, entry=E_.ENGINE + 3))
    assert cs * 2048 + len(ck) <= len(D0) and not any(D0[cs * 2048:cs * 2048 + len(ck)])
    assert bytes(D0[2048:2052]) == bytes([0x00, 0x13, 0x82, 17]), D0[2048:2052].hex()
    D[cs * 2048:cs * 2048 + len(ck)] = ck
    import r3_captions; assert cs * 2048 + len(ck) <= r3_captions.SECTOR * 2048, 'card check overlaps the caption table'
    D[2048:2052] = boot
    report.append('card check: %d code bytes, %d tiles, sector %d%s' % (ci['code'], ci['tiles'], cs,
                  ' (TEST VARIANT: always shows the message)' if ff else ''))
    # ---- write image ----
    out = os.path.join(outdir, NAME + '.bin')
    shutil.copyfile(ORIG, out)
    changed = [i for i in range(len(D) // 2048) if D[i * 2048:(i + 1) * 2048] != D0[i * 2048:(i + 1) * 2048]]
    with open(out, 'r+b') as f:
        for i in changed:
            off = (DATA0 + i) * 2352
            f.seek(off); raw = bytearray(f.read(2352))
            raw[16:16 + 2048] = D[i * 2048:(i + 1) * 2048]
            f.seek(off); f.write(cdsector.fix_mode1(raw))
    shutil.copyfile(CUE, os.path.join(outdir, NAME + '.cue'))
    report.append('sectors changed: %d' % len(changed))
    open(os.path.join(outdir, 'build_report.txt'), 'w', encoding='utf-8').write('\n'.join(report))
    print('\n'.join(report[-60:]).encode('ascii', 'replace').decode())


if __name__ == '__main__':
    main(sys.argv[1], [int(x) for x in sys.argv[2:]] or None)
