"""Build the English game-1 disc image (never touches the original).
  * every copy of the CD loader (32 programs) -> compact loader + subtitle hook (tools/r1_engine.loader)
  * ENGINE sector + one cue blob per subtitled scene in the empty sectors at the end of the data track
  * scene programs: CD_PLAY / vsync / SAT-DMA call sites redirected (work/r1_patchplan.json)
usage: r1_build.py <out dir> [scene sector ...]   (default: every scene that has subtitles)
Scene parameters (VRAM pools, SAT slots, palette, CD RAM bank) come from work/r1_sceneparams.json
(tools/r1_params.py, from the memory survey)."""
import os, sys, json, shutil, re
sys.path.insert(0, os.path.dirname(__file__))
import cdsector, r1_engine, r1_blob, r1_script, r1_timing, r1_params, r1_captions

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ORIG = os.path.join(P, 'work', 'orig', 'Ranma 1-2 (Japan).bin')
CUE = os.path.join(P, 'work', 'orig', 'Ranma 1-2 (Japan).cue')
DATA0 = 2594                     # disc frame of data-track sector 0 (INDEX 01 at 00:34:44)
LOADER_VARIANT = {1087: 'other', 5888: 'other', 5952: 'other', 4994: 'title'}
PB_ALT = {10050, 10082, 10754, 10914}       # palette buffers $20 higher in these programs
# credits rolls: the credit names are sprites scrolling through every line, so moving a card to spare their cells
# (sprite line limit) can't avoid them and only puts our text over the names: keep the usual bottom/top places
NO_RELAYOUT = {10050, 10754}
RELAYOUT_ONLY = {8514: {"I'll be the one to save Akane!"}}


def y_for(sec, tl):
    f = r1_params.y_chooser(sec, tl)
    # Option 2 (user, 2026-12-18): every card stays at its usual place. On screen the simulated "lost" cells at the
    # usual place were see-through, while moved cards could cut real art (10178 "Amazons? What's that?"). Moving
    # is now opt-in per test build (env RANMA_RELAYOUT=1); a card that visibly loses art gets a per-card fix.
    if sec in NO_RELAYOUT:
        g = lambda *a, **k: f(*a, **k)
        return g                                  # (no .scan: the blob builder doesn't re-lay cards)
    if not os.environ.get('RANMA_RELAYOUT'):
        # per-card exceptions, each seen losing art on screen at its usual place (t26 screenshots):
        # 8514 "I'll be the one to save Akane!" in one line cut a light-blue gap into Ranma's shirt; as 2 lines nothing is lost
        f.only = RELAYOUT_ONLY.get(sec, set())
        return f
    # cards checked on screen where the default place is better than the simulation thinks (its lost cells there
    # are see-through sky; mid-screen they are not): 8514 "Wait!" moved to y 111 showed a light-blue gap (t25)
    f.keep = {'Wait!'} if sec == 8514 else set()
    return f


def site_tracks(sec):
    st = json.load(open(os.path.join(P, 'work', 'r1_scene_tracks.json')))
    return {int(e[3], 16): e[2] - 1 for e in st[str(sec)]}


def cut_for(sec, track):
    f = os.path.join(P, 'work', 'cuts', 's%d_t%d.json' % (sec, track))
    return json.load(open(f)) if os.path.exists(f) else None


SUPER = 0x68


def main(outdir, only=None):
    import r1_shifts
    r1_script.S = r1_shifts.apply(r1_script.S)        # lines nudged in time to where VRAM is free
    D = bytearray(open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read())
    D0 = bytes(D)
    plan = {int(k): v for k, v in json.load(open(os.path.join(P, 'work', 'r1_patchplan.json'))).items()}
    params = {int(k): v for k, v in json.load(open(os.path.join(P, 'work', 'r1_sceneparams.json'))).items()}
    report = []
    # ---- loaders ----
    pat = bytes.fromhex('730a4016267900')
    nload = 0
    for m in re.finditer(re.escape(pat), D0):
        if m.start() % 2048: continue
        sec = m.start() // 2048
        code, _ = r1_engine.loader(LOADER_VARIANT.get(sec, 'stage'))
        D[sec * 2048 + 10:sec * 2048 + 10 + 0x79] = code; nload += 1
    report.append('loaders rewritten: %d' % nload)
    # ---- blobs ----
    next_sec = r1_engine.ENGINE_SECTOR + r1_engine.ENGINE_SECS
    scenes = []
    E = r1_engine.engine([dict(sector=0, blob_sector=0, blob_count=1, bank=0)])[1]   # labels (layout independent of table)
    def patch(sec, pl):
        """the program's CD_PLAY / vsync / SAT DMA calls -> the stub hooks"""
        base = sec * 2048 - 0x4000
        for n, a in enumerate(pl['play']):
            assert D0[base + a:base + a + 3] == b'\x20\x12\xe0'
            t = E['PLAY%d' % n]; D[base + a + 1:base + a + 3] = bytes([t & 0xFF, t >> 8])
        for a in pl['frame']:
            assert D0[base + a:base + a + 3] == b'\x20\x7b\xe0'
            D[base + a + 1:base + a + 3] = bytes([E['FRAME'] & 0xFF, E['FRAME'] >> 8])
        for a, why in pl.get('frame_rej', []):
            if why != 'palette': continue
            assert D0[base + a:base + a + 3] == b'\x20\x7b\xe0'
            D[base + a + 1:base + a + 3] = bytes([E['FADEV'] & 0xFF, E['FADEV'] >> 8])
        for a in pl['sprd']:
            assert D0[base + a:base + a + 3] == b'\x20\x9f\xe0'
            D[base + a + 1:base + a + 3] = bytes([E['SPRD'] & 0xFF, E['SPRD'] >> 8])
    for sec in sorted(plan):
        if only and sec not in only: continue
        pl = plan[sec]; tr = site_tracks(sec)
        trks = [tr.get(a) for a in pl['play']]
        if not any(t in r1_script.S for t in trks): continue
        if sec not in params: report.append('%d: no survey parameters yet - skipped' % sec); continue
        pr = params[sec]
        tracks = []; missing = False
        for t in trks:
            cues = []
            if t in r1_script.S:
                cut = cut_for(sec, t)
                if cut is None: missing = True; break
                cues, log = r1_timing.fit(r1_script.S[t], r1_timing.blacks_of(cut))
                report += ['%d track %d: %s' % (sec, t, l) for l in log]
            tracks.append((t or 0, cues))
        if missing: report.append('%d: no black-screen list yet - skipped' % sec); continue
        pb1, pb2 = (0x2ABD, 0x26BD) if sec in PB_ALT else (0x2A9D, 0x269D)
        tl = [t for t, _ in tracks]
        mk0 = lambda adpcm, h=0, room=0x2000: r1_blob.build(tracks, pr['pal'], 0, pb1, pb2, pr['pools'], adpcm=adpcm, save_slots=h, room=room,
                                               slot_for=r1_params.slot_chooser(sec, tl), vram_for=r1_params.vram_chooser(sec, tl),
                                               y_for=y_for(sec, tl), geom_for=r1_params.geom_chooser(sec, tl))
        def mk(adpcm, room=0x2000):
            """bank mode: as many VRAM save slots per card (<= 7; <= 15 in Super RAM's two banks) as there is room for
            after the blob (buffers below $E000, or below $10000 in Super RAM)"""
            if adpcm is not None: return mk0(adpcm)
            for h in range(7 if room == 0x2000 else 15, 0, -1):
                try:
                    b = mk0(None, h, room)
                    return b
                except AssertionError as ex:
                    if 'save buffers' not in str(ex): raise
            return mk0(None)
        adpcm = None
        if r1_params.uses_engine_ram(sec):
            # the program puts its own code over the resident engine ($3080-$3EFF): banked mode, which needs the
            # System Card 3.0 (engine body + subtitle data in Super RAM)
            try:
                blob, rep = mk(None, 0x4000)
                assert len(blob) <= 16384, len(blob)
            except Exception as ex:
                report.append('%d: FAILED %s: %s - skipped' % (sec, type(ex).__name__, ex)); continue
            pr = dict(pr, bank=SUPER); adpcm = None
            cnt = (len(blob) + 2047) // 2048
            assert next_sec + cnt <= r1_engine.XDATA_SECTOR
            D[next_sec * 2048:(next_sec + cnt) * 2048] = blob + bytes(cnt * 2048 - len(blob))
            scenes.append(dict(sector=sec, blob_sector=next_sec, blob_count=cnt, bank=0x88))
            nd = sum(1 for r in rep if 'CARD DROPPED' in r); ns = sum(1 for r in rep if 'saved+restored' in r)
            report.append('%d tracks %s: blob %d bytes at %d, SUPER RAM $68 + engine in Super RAM (program uses $2F00-$3EFF; '
                          'System Card 3.0 only), pal %d%s%s' % (sec, trks, len(blob), next_sec, pr['pal'],
                          ', %d cards borrow+restore VRAM' % ns if ns else '', ', %d CARDS DROPPED' % nd if nd else ''))
            report += ['    ' + r for r in rep]
            next_sec += cnt
            patch(sec, pl)
            continue
        try:
            mk(None)
        except Exception as ex:
            report.append('%d: FAILED %s: %s - skipped' % (sec, type(ex).__name__, ex)); continue
        if pr['bank'] is not None:
            blob, rep = mk(None)
            if len(blob) > 8192: adpcm = 0x10000          # too big for one bank: try ADPCM mode
            elif any('CARD DROPPED' in r for r in rep):
                # cards dropped for want of VRAM save buffers: Super RAM ($68/$69, 3.0 card) has room for more
                b2, rep2 = mk(None, 0x4000)
                drops = lambda rr: sum(1 for r in rr if 'CARD DROPPED' in r)
                if len(b2) <= 16384 and drops(rep2) < drops(rep):
                    blob, rep = b2, rep2; pr = dict(pr, bank=SUPER)
        if pr['bank'] is None or adpcm:
            b0, _ = mk(0)                                  # ADPCM layout size (address-independent)
            adpcm = r1_params.adpcm_area(sec, len(b0))
            if adpcm is None:
                blob, rep = mk(None, 0x4000)               # System Card 3.0 Super RAM banks $68/$69 (engine checks they are there)
                if len(blob) > 16384:                      # Super RAM: two banks ($68/$69) are mapped together
                    report.append('%d: blob %d > 16 KB, no free CD RAM bank or ADPCM area of %d bytes - skipped'
                                  % (sec, len(blob), len(b0))); continue
                pr = dict(pr, bank=SUPER)
            else:
                blob, rep = mk(adpcm)
                if any('CARD DROPPED' in r for r in rep):
                    # ADPCM mode cannot save/restore VRAM: Super RAM (3.0 card) can, if that drops fewer cards
                    b2, rep2 = mk(None, 0x4000)
                    drops = lambda rr: sum(1 for r in rr if 'CARD DROPPED' in r)
                    if len(b2) <= 16384 and drops(rep2) < drops(rep):
                        blob, rep = b2, rep2; pr = dict(pr, bank=SUPER)
        cnt = (len(blob) + 2047) // 2048
        assert next_sec + cnt <= r1_engine.XDATA_SECTOR
        D[next_sec * 2048:(next_sec + cnt) * 2048] = blob + bytes(cnt * 2048 - len(blob))
        if pr['bank'] == SUPER: adpcm = None
        scenes.append(dict(sector=sec, blob_sector=next_sec, blob_count=cnt,
                           bank=(0x88 if pr['bank'] == SUPER else pr['bank']) if adpcm is None else adpcm >> 9))
        where = ('SUPER RAM $68 (System Card 3.0 only)' if pr['bank'] == SUPER else 'bank %02X' % pr['bank']) if adpcm is None \
            else 'ADPCM $%04X' % adpcm
        nd = sum(1 for r in rep if 'CARD DROPPED' in r); ns = sum(1 for r in rep if 'saved+restored' in r)
        report.append('%d tracks %s: blob %d bytes at %d, %s, pal %d%s%s' % (sec, trks, len(blob), next_sec, where, pr['pal'],
                      ', %d cards borrow+restore VRAM' % ns if ns else '', ', %d CARDS DROPPED' % nd if nd else ''))
        report += ['    ' + r for r in rep]
        next_sec += cnt
        patch(sec, pl)
    code, L, bcode, BL = r1_engine.engine(scenes)
    BLALL = r1_engine.LAST_BL
    for k in ('PLAY0', 'PLAY1', 'PLAY2', 'PLAY3', 'FRAME', 'SPRD', 'FADEV'): assert L[k] == E[k], k
    es = r1_engine.ENGINE_SECTOR
    assert not any(D0[es * 2048:11384 * 2048]), 'free sectors not empty'
    RL_ = r1_engine.RES_SECS * 2048; BL_ = r1_engine.BNK_SECS * 2048
    assert len(code) <= RL_ and len(bcode) <= BL_, (len(code), len(bcode))
    D[es * 2048:es * 2048 + RL_] = bytes(code) + bytes(RL_ - len(code))
    D[es * 2048 + RL_:es * 2048 + RL_ + BL_] = bytes(bcode) + bytes(BL_ - len(bcode))
    os.makedirs(outdir, exist_ok=True)
    json.dump(dict(resident={k: v for k, v in L.items() if isinstance(v, int)}, banked=BL, banked_all={k: v for k, v in BLALL.items() if isinstance(v, int)},
                   banked_scenes=[s['sector'] for s in scenes if 0x88 <= s['bank'] <= 0x9F]),
              open(os.path.join(outdir, 'engine_labels.json'), 'w'))
    # ---- opening captions (program 4994) ----
    import r1_credits
    crp, ctab, crep = r1_credits.build(D0, r1_engine.XDATA_BANK + 2)
    img, cpatches, cb, xdata = r1_captions.image(extra=ctab)
    cs = r1_engine.CAPTION_SECTOR
    D[cs * 2048:cs * 2048 + len(img)] = img
    xs = r1_engine.XDATA_SECTOR
    import r1_cardcheck
    assert not any(D0[xs * 2048:(xs + r1_engine.XDATA_SECS) * 2048]) and len(xdata) <= r1_engine.XDATA_SECS * 2048
    assert xs + r1_engine.XDATA_SECS <= r1_cardcheck.CHECK_SECTOR
    D[xs * 2048:xs * 2048 + len(xdata)] = xdata
    for off, data in cpatches:
        D[4994 * 2048 + off:4994 * 2048 + off + len(data)] = data
    report.append('opening captions: %d chunks, image %d bytes at sector %d, %d program patches' % (
        cb['nchunks'], len(img), cs, len(cpatches)))
    report += ['    ' + r for r in cb['report']]
    # ---- ending credits (tools/r1_credits.py: English rows, font hook; chunk table rides in XDATA) ----
    for o, data in crp:
        assert D[o:o + len(data)] == D0[o:o + len(data)], 'credits patch overlaps another change at %d' % o
        D[o:o + len(data)] = data
    report += crep
    # ---- PART title cards (tools/r1_parts.py: English titles, card maps + text tiles) ----
    import r1_parts
    pp, prep, _ = r1_parts.build(D0)
    for o, data in pp:
        assert D[o:o + len(data)] == D0[o:o + len(data)] or all(
            D[o + k] == data[k] for k in range(len(data))), 'PART card patch overlaps another change at %d' % o
        D[o:o + len(data)] = data
    report.append('PART title cards: %d patches' % len(pp))
    report += ['    ' + r for r in prep]
    # ---- battle-mode and password screens' Japanese art (tools/r1_menus.py) ----
    import r1_menus
    mp, mrep = r1_menus.build(D0)
    for o, data in mp:
        assert D[o:o + len(data)] == D0[o:o + len(data)] or D[o:o + len(data)] == data, 'menu art patch overlaps another change at %d' % o
        D[o:o + len(data)] = data
    report.append('menu art: %d patches' % len(mp))
    report += ['    ' + r for r in mrep]
    # ---- bonus picture screens' small logo (tools/r1_eyelogo.py) ----
    import r1_eyelogo
    ep, erep, _ = r1_eyelogo.build(D0)
    for o, data in ep:
        assert D[o:o + len(data)] == D0[o:o + len(data)], 'bonus logo patch overlaps another change at %d' % o
        D[o:o + len(data)] = data
    report += erep
    # ---- System Card 3.0 check (boot record -> tools/r1_cardcheck.py) ----
    import r1_cardcheck
    assert next_sec <= r1_cardcheck.CHECK_SECTOR, next_sec
    ck, boot, ci = r1_cardcheck.build(force_fail=os.environ.get('RANMA_FORCE_NOCARD') == '1')
    c0 = r1_cardcheck.CHECK_SECTOR * 2048
    assert not any(D0[c0:c0 + len(ck)])
    assert bytes(D0[2048:2052]) == bytes([0x00, 0x13, 0x82, 16]), D0[2048:2052].hex()
    D[c0:c0 + len(ck)] = ck
    D[2048:2052] = boot
    report.append('card check: %d code bytes, %d tiles, sector %d%s' % (ci['code'], ci['tiles'], r1_cardcheck.CHECK_SECTOR,
                  ' (TEST VARIANT: always shows the message)' if os.environ.get('RANMA_FORCE_NOCARD') == '1' else ''))
    # ---- write image ----
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, 'Ranma 1-2 (Japan).bin')
    shutil.copyfile(ORIG, out)
    changed = [i for i in range(len(D) // 2048) if D[i * 2048:(i + 1) * 2048] != D0[i * 2048:(i + 1) * 2048]]
    with open(out, 'r+b') as f:
        for i in changed:
            off = (DATA0 + i) * 2352
            f.seek(off); raw = bytearray(f.read(2352))
            raw[16:16 + 2048] = D[i * 2048:(i + 1) * 2048]
            f.seek(off); f.write(cdsector.fix_mode1(raw))
    shutil.copyfile(CUE, os.path.join(outdir, 'Ranma 1-2 (Japan).cue'))
    report.append('sectors changed: %d' % len(changed))
    open(os.path.join(outdir, 'build_report.txt'), 'w', encoding='utf-8').write('\n'.join(report))
    print('\n'.join(report[-60:]).encode('ascii', 'replace').decode())


if __name__ == '__main__':
    main(sys.argv[1], [int(x) for x in sys.argv[2:]] or None)
