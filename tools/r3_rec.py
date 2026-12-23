"""Record game 3's cutscenes on the ORIGINAL disc (jump via the loader, like the surveys) until the next program
load -> captures/r3rec/s<sec>.mp4 + s<sec>.json (frame of each CD_PLAY with its ZP args, end frame).
usage: RGAME=3 r3_rec.py [sector ...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
os.environ['RGAME'] = '3'
from gg import GG, BIOS, text, frames, mem
import rgame
OUT = os.path.join(rgame.P, 'captures', 'r3rec')
os.makedirs(OUT, exist_ok=True)
g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
g.call('load_media', file_path=rgame.CUE)
def st(): return json.loads(text(g.call('debug_get_status')))
for sec in [int(a) for a in sys.argv[1:]] or sorted(rgame.SC):
    if os.path.exists(os.path.join(OUT, 's%d.json' % sec)): continue
    cnt = rgame.SC[sec]
    g.call('debug_pause')
    g.call('load_state_file', file_path=rgame.JUMP)
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [cnt, 0, 0x80, 0, 0, sec >> 8, sec & 255, 2]))
    g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
    g.call('remove_breakpoint', address='2616')
    for a in ('E009', 'E012'): g.call('set_breakpoint', address=a, execute=True)
    g.call('start_video_recording', file_path=os.path.join(OUT, 's%d.mp4' % sec))
    f = 0; plays = []; end = None
    while f < 60 * 300 and end is None:
        frames(g, 10); f += 10
        s = st()
        while s.get('at_breakpoint'):
            pc = int(s['pc'], 16); z = mem(g, 1, 0xF8, 8)
            if pc == 0xE009 and z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec:
                end = (f, z[4] << 16 | z[5] << 8 | z[6]); break
            if pc == 0xE012: plays.append((f, z.hex()))
            g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
    g.call('stop_video_recording')
    json.dump(dict(sector=sec, plays=plays, end=end, frames=f), open(os.path.join(OUT, 's%d.json' % sec), 'w'))
    print(sec, 'plays', [p[0] for p in plays], 'end', end, flush=True)
g.close()
