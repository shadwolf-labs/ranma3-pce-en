"""SPRITE TABLE survey of game 1's cutscenes (ORIGINAL disc, own Geargrafx instance; jump like vrrsurvey.py).
The VDC shows sprites from its INTERNAL table, filled only by a SAT DMA from VRAM (reg 19). Some shots DMA once and
then reuse that VRAM for BG data: the internal table no longer matches VRAM, and any DMA we start (to add our
subtitle sprites) would replace the game's sprites with that BG data (10338: the mountains vanished).
Every STEP frames: the internal SAT (256 words), the VRAM words at SATB (reg 19), SATB.
-> work/satsurvey/s<sec>.npz  fr, sat[n,256], vt[n,256], satb[n], played (same frame clock as vrrsurvey.py)
usage: satsurvey.py [sector ...]"""
import sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, BIOS, text, frames, mem
import rgame
from vsurvey_sc import SC
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
STEP = 10

if __name__ == '__main__':
    g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
    g.call('load_media', file_path=rgame.CUE)
    def st(): return json.loads(text(g.call('debug_get_status')))
    for sec in [int(a) for a in sys.argv[1:]] or sorted(SC):
        out = os.path.join(rgame.SATS, 's%d.npz' % sec)
        if os.path.exists(out): continue
        cnt = SC[sec]
        g.call('debug_pause')
        g.call('load_state_file', file_path=rgame.JUMP)
        b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
        g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
        g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
        for a in (0xE009, 0xE012): g.call('set_breakpoint', address='%04X' % a, execute=True)
        f = 0; played = None; end = False; FR = []; SAT = []; VT = []; SB = []
        while f < 60 * 300 and not end:
            frames(g, STEP); f += STEP
            s = st()
            while s.get('at_breakpoint'):
                pc = int(s['pc'], 16)
                if pc == 0xE009:
                    z = mem(g, 1, 0xF8, 8)
                    if z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec: end = True; break
                elif pc == 0xE012 and played is None: played = f
                g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
            if end: break
            r = json.loads(text(g.call('get_huc6270_registers')))['registers']
            sb = int(r[19][1], 16)
            FR.append(f); SB.append(sb)
            SAT.append(np.frombuffer(mem(g, 6, 0, 512), '<u2').copy())
            v = mem(g, 4, sb, 512)
            VT.append(np.frombuffer(v, '<u2').copy() if len(v) == 512 else np.zeros(256, np.uint16))
        for a in (0xE009, 0xE012): g.call('remove_breakpoint', address='%04X' % a)
        np.savez_compressed(out, fr=np.array(FR), sat=np.array(SAT), vt=np.array(VT), satb=np.array(SB),
                            played=played if played is not None else -1, ended=end)
        print(sec, 'frames', f, 'ended' if end else 'TIMEOUT', 'played', played, flush=True)
    g.close()
