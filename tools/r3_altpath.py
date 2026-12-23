"""Game 3: survey ONE alternative path of a scene (ORIGINAL disc, jump exactly like tools/vsurvey.py) with button
presses, e.g. 9250's answers (No -> t63) and the Old Maid game's results (t64 win / t65 lose), which the plain
surveys (no input) never reach. One run collects, on one frame clock counted from the jump:
  * the VRAM survey samples of tools/vsurvey.py (every STEP frames),
  * the sprite-table snapshots of tools/satsurvey.py (same samples),
  * every CD_PLAY (with its ZP args), CD_READ and ADPCM call (tools/adsurvey.py's call log),
  * a screenshot every SHOT frames, to find blacks (mean brightness).
-> work/r3alt/s<sec>_<name>.npz / .json; merged into the scene's surveys by tools/r3_altmerge.py.
usage: r3_altpath.py <sec> <name> <max frames> "<frame:button,...>"   (buttons: I, II, run, select, up, down, left, right)"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from gg import GG, BIOS, text, frames, mem, shot, press
import rgame
from vsurvey_sc import SC
NAMES = {0xE030: 'AD_RESET', 0xE033: 'AD_TRANS', 0xE036: 'AD_READ', 0xE039: 'AD_WRITE', 0xE03C: 'AD_PLAY',
         0xE03F: 'AD_CPLAY', 0xE042: 'AD_STOP', 0xE045: 'AD_STAT'}     # as tools/adsurvey.py
STEP, SHOT = 15, 5
OUT = os.path.join(rgame.W, 'r3alt')


def run(sec, name, maxf, presses):
    os.makedirs(OUT, exist_ok=True)
    pr = {}
    for kv in filter(None, presses.split(',')):
        f_, b = kv.split(':'); pr.setdefault(int(f_), []).append(b)
    prog = open(rgame.DATA, 'rb').read()[sec * 2048:(sec + 1) * 2048]
    shots = os.path.join(OUT, 's%d_%s_shots' % (sec, name)); os.makedirs(shots, exist_ok=True)
    g = GG(); g.call('load_bios', file_path=BIOS, type='syscard'); g.call('load_media', file_path=rgame.CUE)
    st = lambda: json.loads(text(g.call('debug_get_status')))
    try:
        cnt = SC[sec]
        g.call('debug_pause'); g.call('load_state_file', file_path=rgame.JUMP)
        b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
        g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
        g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
        g.call('remove_breakpoint', address='E009')
        for a in [0xE009, 0xE012] + list(NAMES): g.call('set_breakpoint', address='%04X' % a, execute=True)
        nz = np.zeros(32768, bool); chg = np.zeros(32768, bool); ref = np.zeros(2048, np.int32); sref = np.zeros(512, np.int32)
        slots = np.zeros(64, np.int32); spal = np.zeros(16, np.int32)
        smask = []; sfr = []; crefs = []; cchgs = []; lines = []; geom = []
        FR = []; SAT = []; VT = []; SB = []
        calls = []; plays = []; bright = []
        prev = prev0 = None; f = 0; loaded = False; end = False; nexts = 0
        while f < maxf and not end:
            def bps():
                # a breakpoint stops frames(): log it, step past it (a press's own frames would resume it unlogged)
                nonlocal f
                s = st()
                while s.get('at_breakpoint'):
                    pc = int(s['pc'], 16); z = mem(g, 1, 0xF8, 8)
                    if pc == 0xE009:
                        if z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec: return True
                        calls.append((f, 'CD_READ', z.hex()))
                    elif pc == 0xE012: plays.append((f, z.hex()))
                    else: calls.append((f, NAMES[pc], z.hex()))
                    g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
                return False
            n = min(SHOT, (min(pr) - f) if pr and min(pr) > f else SHOT)
            frames(g, n); f += n
            if bps(): end = True; break
            for k in [k for k in pr if k <= f]:
                for bt in pr.pop(k):
                    g.call('controller_button', player=1, button=bt, action='press')
                    for _ in range(6):
                        frames(g, 1); f += 1
                        if bps(): end = True; break
                    g.call('controller_button', player=1, button=bt, action='release')
                    if end: break
                    frames(g, 1); f += 1
                    if bps(): end = True; break
                if end: break
            if end: break
            if os.environ.get('DUMPAT') and f >= int(os.environ['DUMPAT']) and not os.path.exists(os.path.join(shots, 'vram.bin')):
                open(os.path.join(shots, 'vram.bin'), 'wb').write(mem(g, 4, 0, 0x10000))
                open(os.path.join(shots, 'pal.bin'), 'wb').write(mem(g, 8, 0, 0x400))
                print('dumped at', f, flush=True)
            p = os.path.abspath(os.path.join(shots, 'f%05d.png' % f)); shot(g, p)
            from PIL import Image
            im = Image.open(p).convert('L')
            au = json.loads(text(g.call('get_cdrom_audio_status')))
            bright.append((f, sum(im.getdata()) / (im.width * im.height), au.get('current_track'), bool(au.get('audible')),
                           au.get('current_track_position_lba')))
            if f < nexts: continue
            nexts = f + STEP
            c = np.frombuffer(mem(g, 2, 0, 2048), np.uint8)
            if int((c == np.frombuffer(prog, np.uint8)).sum()) >= 1024: loaded = True
            if not loaded: continue
            v = np.frombuffer(mem(g, 4, 0, 0x10000), '<u2')
            r = {str(k): x for k, x in json.loads(text(g.call('get_huc6270_registers', vdc=1)))['registers']}
            nz |= v != 0
            if prev is not None and plays: chg |= v != prev
            prev = v.copy()
            mwr = int(r['9'], 16)
            geom.append(((int(r['11'], 16) & 0x7F) + 1, (int(r['11'], 16) >> 8) & 0x7F, (int(r['13'], 16) & 0x1FF) + 1,
                         (int(r['12'], 16) >> 8) & 0xFF, [32, 64, 128, 128][(mwr >> 4) & 3] * (32 if not (mwr >> 6) & 1 else 64),
                         int(r['19'], 16)))
            w = [32, 64, 128, 128][(mwr >> 4) & 3]; h = 32 if not (mwr >> 6) & 1 else 64
            bat = v[:w * h]; np.add.at(ref, bat & 0x7FF, 1)
            cr = np.zeros(2048, bool); cr[bat & 0x7FF] = True
            cchgs.append(((v != prev0).reshape(2048, 16).any(axis=1)) if prev0 is not None else np.zeros(2048, bool))
            prev0 = v.copy()
            sat = np.frombuffer(mem(g, 6, 0, 0x200), '<u2').reshape(64, 4)
            mrow = np.zeros(64, bool); smask.append(mrow); sfr.append(f)
            lrow = np.zeros(240, np.uint8); lines.append(lrow)
            for i, e in enumerate(sat):
                if e[0] or e[1]:
                    y = int(e[0]) & 0x3FF; x = int(e[1]) & 0x3FF
                    hgt = {0: 16, 1: 32, 2: 64, 3: 64}[(int(e[3]) >> 12) & 3]; wid = 32 if int(e[3]) & 0x100 else 16
                    if y + hgt > 64 and y < 64 + 242 and x + wid > 32 and x < 32 + 256: slots[i] += 1; mrow[i] = True
                    if y + hgt > 64 and y < 64 + 240: lrow[max(0, y - 64):min(240, y - 64 + hgt)] += wid // 16
                    spal[int(e[3]) & 15] += 1
                    pat = (int(e[2]) >> 1) & 0x3FF; cw = 2 if int(e[3]) & 0x100 else 1; ch = {0: 1, 1: 2, 2: 4, 3: 4}[(int(e[3]) >> 12) & 3]
                    base = pat & ~((cw - 1) | ((ch - 1) * 2)) & 0x1FF
                    cells = [(base + x + 2 * y) & 0x1FF for y in range(ch) for x in range(cw)]   # VDC: cells 2 wide
                    for c_ in cells: sref[c_] += 1; cr[c_ * 4:c_ * 4 + 4] = True
            crefs.append(cr)
            sb = int(r['19'], 16); FR.append(f); SB.append(sb)
            SAT.append(np.frombuffer(mem(g, 6, 0, 512), '<u2').copy())
            vt = mem(g, 4, sb, 512); VT.append(np.frombuffer(vt, '<u2').copy() if len(vt) == 512 else np.zeros(256, np.uint16))
        after = []
        if os.environ.get('AFTER'):              # keep running past the load: CD audio status + screenshots
            g.call('debug_continue')
            for a_ in ('E009', 'E012'): g.call('remove_breakpoint', address=a_)
            for a_ in NAMES: g.call('remove_breakpoint', address='%04X' % a_)
            g.call('debug_continue')
            for k in range(int(os.environ['AFTER']) // 10):
                frames(g, 10); f += 10
                au = json.loads(text(g.call('get_cdrom_audio_status')))
                after.append((f, au.get('current_track'), au.get('audible'), au.get('current_track_position_lba')))
                shot(g, os.path.abspath(os.path.join(shots, 'a%05d.png' % f)))
            print('after', after[::6], flush=True)
        out = os.path.join(OUT, 's%d_%s' % (sec, name))
        np.savez_compressed(out + '.npz', nz=nz, chg=chg, ref=ref, sref=sref, slots=slots, spal=spal,
                            smask=np.array(smask), sfr=np.array(sfr), cref=np.array(crefs), lines=np.array(lines),
                            geom=np.array(geom), cchg=np.array(cchgs), sat_fr=np.array(FR), sat=np.array(SAT),
                            vt=np.array(VT), satb=np.array(SB))
        json.dump(dict(sector=sec, name=name, presses=presses, frames=f, ended=end, plays=plays, calls=calls,
                       bright=bright), open(out + '.json', 'w'))
        print(sec, name, 'frames', f, 'ended' if end else 'TIMEOUT', 'plays', plays, flush=True)
    finally:
        g.close()


if __name__ == '__main__':
    run(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else '')
