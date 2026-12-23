"""ADPCM RAM use of game 1's cutscenes (ORIGINAL disc, own Geargrafx instance; jump like vsurvey.py).
ADPCM RAM is filled with a marker before the scene; at the next program load: which 512-byte blocks changed,
plus every ADPCM BIOS call (E030-E047) and CD_READ (E009) with its ZP args (CD_READ: which CD RAM banks get loaded). -> work/adsurvey.json  {sec: {written:[blocks], calls:[...]}}
usage: adsurvey.py [sector ...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from gg import GG, BIOS, text, frames, mem
import rgame
from vsurvey_sc import SC
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = rgame.ADS
res = json.load(open(OUT)) if os.path.exists(OUT) else {}
g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
g.call('load_media', file_path=rgame.CUE)
def st(): return json.loads(text(g.call('debug_get_status')))
NAMES = {0xE030: 'AD_RESET', 0xE033: 'AD_TRANS', 0xE036: 'AD_READ', 0xE039: 'AD_WRITE', 0xE03C: 'AD_PLAY',
         0xE03F: 'AD_CPLAY', 0xE042: 'AD_STOP', 0xE045: 'AD_STAT'}
MARK = bytes([0xA5, 0x5A] * 2048)
for sec in [int(a) for a in sys.argv[1:]] or sorted(SC):
    if str(sec) in res: continue
    cnt = SC[sec]
    g.call('debug_pause')
    g.call('load_state_file', file_path=rgame.JUMP)
    for o in range(0, 0x10000, 4096):
        g.call('write_memory', area=11, offset='%X' % o, bytes=MARK.hex(' '))
    b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
    g.call('write_memory', area=0, offset=rgame.VAR, bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
    for a in [0xE009] + list(NAMES): g.call('set_breakpoint', address='%04X' % a, execute=True)
    f = 0; calls = []; loads = 0; end = False
    while f < 60 * 300 and not end:
        frames(g, 30); f += 30
        s = st()
        while s.get('at_breakpoint'):
            pc = int(s['pc'], 16); z = mem(g, 1, 0xF8, 8)
            if pc == 0xE009:
                if z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec: end = True; break
                calls.append((f, 'CD_READ', z.hex()))
            else:
                calls.append((f, NAMES[pc], z.hex()))
            g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
    a = np.frombuffer(mem(g, 11, 0, 0x10000), np.uint8)
    m = np.frombuffer(MARK * 16, np.uint8)
    blocks = [i for i in range(128) if (a[i * 512:(i + 1) * 512] != m[i * 512:(i + 1) * 512]).any()]
    res[str(sec)] = dict(written=blocks, calls=calls, frames=f, ended=end)
    print(sec, 'frames', f, 'ended' if end else 'TIMEOUT', 'written blocks', len(blocks),
          'free from $%04X' % ((max(blocks) + 1) * 512 if blocks else 0), set(c[1] for c in calls), flush=True)
    json.dump(res, open(OUT, 'w'))
g.close()
