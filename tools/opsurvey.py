"""Survey of the opening (program 4994 from power-on) on the ORIGINAL disc: which work RAM / CD RAM bytes are
ever non-zero or changed after 4994 has loaded. -> work/survey/op4994.npz"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from gg import GG, BIOS, text, frames, mem, press
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA = open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read()
PROG = np.frombuffer(DATA[4994 * 2048:4994 * 2048 + 2048], np.uint8)
g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
g.call('load_media', file_path=os.path.join(P, r'work\orig\Ranma 1-2 (Japan).cue'))
g.call('debug_pause')
f = 0; loaded = None; pw = pc = None
az = np.ones(0x10000, bool); ac = np.zeros(0x10000, bool); pa = None
wz = np.ones(0x2000, bool); cz = np.ones(0x10000, bool); wc = np.zeros(0x2000, bool); cc = np.zeros(0x10000, bool)
while f < 60 * 200:
    frames(g, 30); f += 30
    if f == 300: press(g, 'run', hold=6, after=1); f += 7
    c = np.frombuffer(mem(g, 2, 0, 0x10000), np.uint8)
    if loaded is None:
        if (c[:2048] == PROG).sum() >= 2000: loaded = f; print('4994 loaded by frame', f, flush=True)
        else: continue
    w = np.frombuffer(mem(g, 0, 0, 0x2000), np.uint8)
    a = np.frombuffer(mem(g, 11, 0, 0x10000), np.uint8); az &= a == 0
    if pa is not None: ac |= a != pa
    pa = a.copy()
    wz &= w == 0; cz &= c == 0
    if pw is not None: wc |= w != pw; cc |= c != pc
    pw, pc = w.copy(), c.copy()
    if f % 1800 < 30:
        g.call('save_screenshot', file_path=os.path.join(P, 'work', 'survey', 'op_%05d.png' % f)) if False else None
        print('frame', f, 'work RAM changed', int(wc.sum()), 'adpcm nonzero', int((~az).sum()), 'changed', int(ac.sum()), flush=True)
np.savez_compressed(os.path.join(P, 'work', 'survey', 'op4994.npz'), wz=wz, cz=cz, wc=wc, cc=cc, az=az, ac=ac, loaded=loaded)
for name, z, ch, base in (('work', wz, wc, 0x2000), ('cdram', cz, cc, 0), ('adpcm', az, ac, 0)):
    free = z & ~ch
    runs = []; i = 0
    while i < len(free):
        if free[i]:
            j = i
            while j < len(free) and free[j]: j += 1
            if j - i >= 256: runs.append((base + i, j - i))
            i = j
        else: i += 1
    print(name, 'free runs >=256:', ', '.join('%05X+%X' % r for r in runs))
g.close()
