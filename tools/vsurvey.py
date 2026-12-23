"""VRAM survey of game 1's cutscenes on the ORIGINAL disc, in its own Geargrafx instance.
For each scene (jump from captures/jump_base.state): every STEP frames until the next program load, read
VRAM (64 KB), the SAT and the VDC registers; accumulate per VRAM word: ever non-zero / ever changed after
the start of the track, and the 16-word (sprite 16x16 cell) and 16-word (BG tile) ranges referenced by the
visible BAT and by the SAT. -> work/survey/s<sector>.npz + .json
usage: vsurvey.py [sector ...]"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from gg import GG, BIOS, text, frames, mem
import rgame
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SC = dict([(5154,4)])
from vsurvey_sc import SC
STEP = 15
DATA = open(rgame.DATA, 'rb').read()
PROG = {k: DATA[k * 2048:(k + 1) * 2048] for k in SC}
os.makedirs(rgame.SURVEY, exist_ok=True)
g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
g.call('load_media', file_path=rgame.CUE)
def st(): return json.loads(text(g.call('debug_get_status')))
def regs():
    r = json.loads(text(g.call('get_huc6270_registers', vdc=1)))
    return r
for sec in [int(a) for a in sys.argv[1:]] or sorted(SC):
    out = os.path.join(rgame.SURVEY, 's%d' % sec)
    if os.path.exists(out + '.json'): continue
    cnt = SC[sec]
    g.call('debug_pause')
    g.call('load_state_file', file_path=rgame.JUMP)
    b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
    g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
    g.call('remove_breakpoint', address='E009')
    g.call('set_breakpoint', address='E009', execute=True); g.call('set_breakpoint', address='E012', execute=True)
    r = {}; loaded = False; nz = np.zeros(32768, bool); chg = np.zeros(32768, bool); ref = np.zeros(32768 // 16, np.int32); sref = np.zeros(512, np.int32); slots = np.zeros(64, np.int32); wz = np.ones(0x2000, bool); cz = np.ones(0x10000, bool); wc = np.zeros(0x2000, bool); cc = np.zeros(0x10000, bool); pw = pcd = None; smask = []; sfr = []; crefs = []; cchgs = []; lines = []; geom = []; spal = np.zeros(16, np.int32); maxy = 0
    prev = None; prev0 = None; f = 0; played = None; snaps = []; satb = set(); dsp = []
    while f < 60 * 240:
        frames(g, STEP); f += STEP
        s = st(); end = False
        while s.get('at_breakpoint'):
            pc = int(s['pc'], 16)
            if pc == 0xE012 and played is None: played = f
            if pc == 0xE009:
                z = mem(g, 1, 0xF8, 8)       # a program load = CD_READ mode 2 into bank $80 (not $269D: palette buffer)
                if z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec: end = True; break
            g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
        if end: break
        c = np.frombuffer(mem(g, 2, 0, 0x10000), np.uint8)
        same = int((c[:2048] == np.frombuffer(PROG[sec], np.uint8)).sum())
        if same >= 1024: loaded = True
        elif loaded: print(sec, 'next program loaded at', f, 'match', same, flush=True); break   # discard sample
        else: continue                                   # still loading this scene
        v = np.frombuffer(mem(g, 4, 0, 0x10000), '<u2')
        if len(v) != 32768: print('short vram read', len(v)); break
        r = regs()
        w = np.frombuffer(mem(g, 0, 0, 0x2000), np.uint8)
        wz &= w == 0; cz &= c == 0
        if pw is not None: wc |= w != pw; cc |= c != pcd
        pw, pcd = w.copy(), c.copy()
        nz |= v != 0
        if prev is not None and played is not None: chg |= v != prev
        prev = v.copy()
        # BAT: size from MWR, visible window from scroll (count all of the BAT - conservative)
        rg = {str(k): v for k, v in r['registers']}
        mwr = int(rg['9'], 16)                    # MWR: BAT size
        # display window: width (HDW+1)*8, height VDW+1, start offsets HDS / VDS (for sprite coordinates)
        geom.append(((int(rg['11'], 16) & 0x7F) + 1, (int(rg['11'], 16) >> 8) & 0x7F, (int(rg['13'], 16) & 0x1FF) + 1,
                     (int(rg['12'], 16) >> 8) & 0xFF, [32, 64, 128, 128][(mwr >> 4) & 3] * (32 if not (mwr >> 6) & 1 else 64),
                     int(rg['19'], 16)))                  # + BAT words, SATB address
        w = [32, 64, 128, 128][(mwr >> 4) & 3]; h = 32 if not (mwr >> 6) & 1 else 64
        bat = v[:w * h]; np.add.at(ref, bat & 0x7FF, 1)
        cr = np.zeros(2048, bool); cr[bat & 0x7FF] = True     # per-sample: 16-word tiles in use (BG + sprite cells)
        cchgs.append(((v != prev0).reshape(2048, 16).any(axis=1)) if prev0 is not None else np.zeros(2048, bool))
        prev0 = v.copy()
        sat = np.frombuffer(mem(g, 6, 0, 0x200), '<u2').reshape(64, 4)
        mrow = np.zeros(64, bool); smask.append(mrow); sfr.append(f)
        lrow = np.zeros(240, np.uint8); lines.append(lrow)        # game sprite cells (16 px units) per screen line
        for i, e in enumerate(sat):
            if e[0] or e[1]:
                y = int(e[0]) & 0x3FF; x = int(e[1]) & 0x3FF
                hgt = {0: 16, 1: 32, 2: 64, 3: 64}[(int(e[3]) >> 12) & 3]; wid = 32 if int(e[3]) & 0x100 else 16
                if y + hgt > 64 and y < 64 + 242 and x + wid > 32 and x < 32 + 256: slots[i] += 1; mrow[i] = True   # on screen
                if y + hgt > 64 and y < 64 + 240:
                    lrow[max(0, y - 64):min(240, y - 64 + hgt)] += wid // 16          # the 16-cells-per-line limit counts all x
                spal[int(e[3]) & 15] += 1
                pat = (int(e[2]) >> 1) & 0x3FF; cw = 2 if int(e[3]) & 0x100 else 1; ch = {0: 1, 1: 2, 2: 4, 3: 4}[(int(e[3]) >> 12) & 3]
                base = pat & ~((cw - 1) | ((ch - 1) * 2)) & 0x1FF
                cells = [(base + x + 2 * y) & 0x1FF for y in range(ch) for x in range(cw)]   # VDC: cells 2 wide
                for c_ in cells: sref[c_] += 1          # 16x16 cells of 64 words
                for c_ in cells: cr[c_ * 4:c_ * 4 + 4] = True
        crefs.append(cr)
        dsp.append(dict(f=f, cr=str(r.get('CR', r.get('R05', '?'))) if isinstance(r, dict) else '?'))
    np.savez_compressed(out + '.npz', nz=nz, chg=chg, ref=ref, sref=sref, slots=slots, spal=spal, smask=np.array(smask) if smask else np.zeros((0, 64), bool), sfr=np.array(sfr), cref=np.array(crefs), lines=np.array(lines), geom=np.array(geom), cchg=np.array(cchgs), played=played if played is not None else -1, wz=wz, cz=cz, wc=wc, cc=cc, last=prev if prev is not None else np.zeros(1))
    json.dump(dict(sector=sec, frames=f, played=played, regs=r if isinstance(r, dict) else str(r), dsp=dsp[:400]), open(out + '.json', 'w'), indent=0)
    free = ~nz & (ref == 0).repeat(16) & (sref == 0).repeat(64)
    print(sec, 'frames', f, 'never-used words', int(free.sum()), flush=True)
g.close()
