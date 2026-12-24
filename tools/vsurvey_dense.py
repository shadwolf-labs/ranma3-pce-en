"""Every-frame tile-use pass over game 1's (RGAME=3: game 3's) cutscenes on the ORIGINAL disc (supplements tools/vsurvey.py).
vsurvey samples VRAM every 15 frames; short animation frames (a mouth flap of ~8 frames, 9122) fall between samples,
so their tiles looked free and a subtitle overwrote them. This pass reads the BAT and SAT on EVERY frame and ORs the
16-word tiles they refer to into the vsurvey sample that follows (frames aligned on the track's PLAY call, $E012).
-> work/survey/s<sector>_dense.npy: bool (samples, 2048), same rows as s<sector>.npz cref
usage: vsurvey_dense.py [sector ...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from gg import GG, BIOS, text, frames, mem
import rgame                                  # RGAME=3: game 3 (its scene list, disc, jump state, survey folder)
SC = dict([(5154,4),(5282,4),(5410,13),(5570,4),(5698,4),(5794,13),(5922,17),(6018,11),(6338,16),(6498,16),(6658,2),(6754,6),
    (6914,3),(7042,3),(7170,3),(7298,4),(7426,3),(7554,3),(7682,4),(7810,4),(7938,4),(8098,4),(8258,3),(8386,3),(8514,4),
    (8674,4),(8802,4),(8962,4),(9122,4),(9250,4),(9378,19),(9474,18),(9538,11),(9634,19),(9698,10),(9762,14),(9826,20),
    (9890,2),(10050,7),(10082,7),(10178,6),(10338,22),(10530,5),(10754,7),(10914,7),(11074,32)])
if rgame.SC: SC = rgame.SC
STEP = int(os.environ.get('STEP', '1'))      # frames per read (mouth flaps last ~8)
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = open(rgame.DATA, 'rb').read()
g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
g.call('load_media', file_path=rgame.CUE)
def st(): return json.loads(text(g.call('debug_get_status')))
RG = {}
def refs(fresh=True):
    """16-word tiles referenced by the BAT (size from MWR) and the SAT right now (registers re-read when fresh)"""
    if fresh or not RG:
        r = json.loads(text(g.call('get_huc6270_registers', vdc=1)))
        RG.clear(); RG.update({str(k): v for k, v in r['registers']})
    rg = RG
    mwr = int(rg['9'], 16)
    w = [32, 64, 128, 128][(mwr >> 4) & 3]; h = 32 if not (mwr >> 6) & 1 else 64
    cr = np.zeros(2048, bool)
    bat = np.frombuffer(mem(g, 4, 0, w * h * 2), '<u2'); cr[bat & 0x7FF] = True
    satb = int(rg['19'], 16)
    for e in np.frombuffer(mem(g, 6, 0, 0x200), '<u2').reshape(64, 4):
        if e[0] or e[1]:
            pat = (int(e[2]) >> 1) & 0x3FF; cw = 2 if int(e[3]) & 0x100 else 1; ch = {0: 1, 1: 2, 2: 4, 3: 4}[(int(e[3]) >> 12) & 3]
            base = pat & ~((cw - 1) | ((ch - 1) * 2)) & 0x1FF
            cells = [(base + x + 2 * y) & 0x1FF for y in range(ch) for x in range(cw)]   # VDC: cells 2 wide
            for c_ in cells: cr[c_ * 4:c_ * 4 + 4] = True
    return cr
for sec in [int(a) for a in sys.argv[1:]]:
    out = os.path.join(rgame.SURVEY, 's%d_dense.npy' % sec)
    if os.path.exists(out): continue
    z = np.load(os.path.join(rgame.SURVEY, 's%d.npz' % sec))
    sfr = z['sfr']; splay = int(z['played'])
    if splay < 0: print(sec, 'no PLAY in survey - skipped'); continue
    cnt = SC[sec]; prog = DATA[sec * 2048:(sec + 1) * 2048]
    g.call('debug_pause')
    g.call('load_state_file', file_path=rgame.JUMP)
    b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
    g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
    g.call('remove_breakpoint', address='E009')
    g.call('set_breakpoint', address='E009', execute=True); g.call('set_breakpoint', address='E012', execute=True)
    D = np.zeros((len(sfr), 2048), bool)
    WIN = json.load(open(os.environ['WINDOWS'])) if os.environ.get('WINDOWS') else {}
    if str(sec) in WIN:
        # windowed mode (game 3): find the track's PLAY ($E012) by breakpoint, then go by frames since PLAY, like the
        # survey's samples (sfr - played; its absolute counts run ahead at every CD-read stop while loading). Only the
        # subtitle spans (+-1 s) are read; the rest runs 50 frames a call (every emulator call costs ~100 ms).
        for a_ in ('E009', '2616'): g.call('remove_breakpoint', address=a_)
        f = 0; played = None
        while played is None and f < 3000:
            frames(g, 2); f += 2
            if st().get('at_breakpoint'): played = f
        g.call('remove_breakpoint', address='E012')
        if played is None: print(sec, 'no PLAY'); continue
        g.call('debug_step_into')
        n = 0
        for w0, w1 in sorted(WIN[str(sec)]):
            f0 = played + w0 - splay; f1 = played + min(w1, int(sfr[-1])) - splay
            f0 = max(f0, f)
            while f < f0: k_ = min(50, f0 - f); frames(g, k_); f += k_
            while f < f1:
                frames(g, STEP); f += STEP
                k = int(np.searchsorted(sfr - splay, f - played))
                if k >= len(sfr): break
                D[k] |= refs(fresh=(f % 30) < STEP or n == 0); n += 1
        np.save(out, D)
        print(sec, 'windowed: %d reads, up to frame %d; tiles seen only between samples: %d' % (n, f, int((D & ~z['cref']).any(axis=0).sum())), flush=True)
        continue
    f = 0; played = None; loaded = False; end = False; last = sfr[-1] - splay + 20
    while f < 60 * 240 and not end:
        frames(g, STEP); f += STEP
        if os.environ.get('PROGRESS') and f % 300 == 0: print('  f', f, 'loaded', loaded, 'played', played, flush=True)
        s = st()
        while s.get('at_breakpoint'):
            pc = int(s['pc'], 16)
            if pc == 0xE012 and played is None: played = f
            if pc == 0xE009:
                zz = mem(g, 1, 0xF8, 8)
                if zz[7] == 2 and zz[2] == 0x80 and (zz[4] << 16 | zz[5] << 8 | zz[6]) != sec: end = True; break
            g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
        if end: break
        if not loaded:
            if (np.frombuffer(mem(g, 2, 0, 2048), np.uint8) == np.frombuffer(prog, np.uint8)).sum() >= 1024: loaded = True
            continue
        if played is None: continue
        rel = f - played
        if rel > last: break
        k = int(np.searchsorted(sfr - splay, rel))         # the survey sample at or after this frame
        if k >= len(sfr): break
        D[k] |= refs(fresh=(f % 30) < STEP)        # MWR/SATB rarely change: re-read every 30 frames
    np.save(out, D)
    extra = D & ~z['cref']
    print(sec, 'frames', f, 'played', played, 'tiles seen only between samples:', int(extra.any(axis=0).sum()), flush=True)
g.close()
