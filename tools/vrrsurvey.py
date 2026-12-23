"""VRAM READ-BACK survey of game 1's cutscenes (ORIGINAL disc, own Geargrafx instance; jump like adsurvey.py).
The scene programs keep packed graphics in VRAM and later copy them back to RAM with  TAI $0002,dst,len  (VRAM
read port, address set in MARR just before).  Such VRAM looks unused on screen but must not be overwritten before
the read.  Breakpoints on every TAI/TII-from-$0002 site of the program; at each hit: frame (same count as
adsurvey.py), MARR (VDC reg 1) and the byte length from the instruction.  The frame the track starts (first
CD_PLAY) is kept too, so the times can be moved onto the VRAM survey's clock.
-> work/vrrsurvey.json  {sec: {reads: [[frame, marr, words], ...], played: frame, frames, ended}}
usage: vrrsurvey.py [sector ...]"""
import sys, os, json, re
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, BIOS, text, frames, mem
import rgame
from vsurvey_sc import SC
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.environ.get('VRR_OUT') or rgame.VRR
DATA = open(rgame.DATA, 'rb').read()
STEP = 10


def sites(sec):
    p = DATA[sec * 2048:(sec + SC[sec]) * 2048]
    out = {}
    for op in (0xF3, 0x73, 0xD3, 0xC3):                 # TAI, TII, TIN, TDD with source $0002 (VRAM read port)
        for m in re.finditer(re.escape(bytes([op, 0x02, 0x00])), p):
            o = m.start()
            if o + 7 <= len(p): out[0x4000 + o] = p[o + 5] | p[o + 6] << 8
    return out


if __name__ == '__main__':
    res = json.load(open(OUT)) if os.path.exists(OUT) else {}
    g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
    if os.environ.get('WALL'):                         # wall-clock cap: the debugger can hang; close OUR emulator and quit
        import threading
        def _cap(): 
            print('WALL TIMEOUT - closing the emulator', flush=True)
            try: g.p.kill()
            finally: os._exit(3)
        threading.Timer(float(os.environ['WALL']), _cap).start()
    g.call('load_media', file_path=rgame.CUE)
    def st(): return json.loads(text(g.call('debug_get_status')))
    for sec in [int(a) for a in sys.argv[1:]] or sorted(SC):
        if str(sec) in res: continue
        cnt = SC[sec]; S = sites(sec)
        g.call('debug_pause')
        g.call('load_state_file', file_path=rgame.JUMP)
        b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
        g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
        g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
        for a in [0xE009, 0xE012] + list(S): g.call('set_breakpoint', address='%04X' % a, execute=True)
        f = 0; reads = []; played = None; end = False
        while f < int(os.environ.get('MAXF', 60 * 300)) and not end:
            frames(g, STEP); f += STEP
            s = st()
            while s.get('at_breakpoint'):
                pc = int(s['pc'], 16)
                if pc == 0xE009:
                    z = mem(g, 1, 0xF8, 8)
                    if z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec: end = True; break
                elif pc == 0xE012:
                    if played is None: played = f
                elif pc in S:
                    r = json.loads(text(g.call('get_huc6270_registers')))['registers']
                    marr = int(r[1][1], 16)
                    reads.append((f, marr, (S[pc] + 1) // 2, '%04X' % pc))
                    # stepping over a long block transfer hangs the debugger: run past it without the breakpoint
                    g.call('remove_breakpoint', address='%04X' % pc); frames(g, 1); f += 1
                    g.call('set_breakpoint', address='%04X' % pc, execute=True); s = st(); continue
                g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
        for a in [0xE009, 0xE012] + list(S): g.call('remove_breakpoint', address='%04X' % a)
        res[str(sec)] = dict(reads=reads, played=played if played is not None else -1, frames=f, ended=end)
        print(sec, 'frames', f, 'ended' if end else 'TIMEOUT', 'played', played, 'reads',
              [(r[0], '%04X+%X' % (r[1], r[2])) for r in reads], flush=True)
        json.dump(res, open(OUT, 'w'))
    g.close()
