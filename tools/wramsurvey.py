"""Work RAM $3000-$3FFF use per program on the ORIGINAL disc, playing on from scene 1 (jump state of work/orig)
with random pad input, so fights and other non-cutscene programs are covered.
  wramsurvey.py <frames> -> work/survey/wram_play.json  {program sector: [first..last nonzero offsets, runs]}"""
import os, sys, json, random
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, press
import test_scene

P = os.path.join(os.path.dirname(__file__), '..')
built = os.path.abspath(os.path.join(P, 'work', 'orig'))
N = int(sys.argv[1])
g = test_scene.start(built)
use = {}; prog = 'jump'; seen = []
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('set_breakpoint', address='2616', execute=True)
    rnd = random.Random(1); f = 0
    while f < N:
        frames(g, 20); f += 20
        st = test_scene.status(g)
        while st.get('at_breakpoint'):
            z = mem(g, 1, 0xF8, 8); sec = z[4] << 16 | z[5] << 8 | z[6]
            if z[7] == 2 and z[2] == 0x80: prog = str(sec); seen.append((f, sec)); print(f, 'program', sec, flush=True)
            g.call('debug_step_into'); frames(g, 1); f += 1; st = test_scene.status(g)
        w = np.frombuffer(mem(g, 0, 0x1000, 0x1000), np.uint8)
        m = use.setdefault(prog, np.zeros(0x1000, bool)); m |= w != 0
        b = rnd.choice(['I', 'II', 'run', 'up', 'down', 'left', 'right', 'I', 'II', 'right', 'left'])
        try: press(g, b, hold=rnd.randint(2, 10), after=1); f += 3
        except Exception: pass
    out = {}
    for k, m in use.items():
        idx = np.where(m)[0]
        runs = []
        for i in idx:
            if runs and i == runs[-1][1] + 1: runs[-1][1] = int(i)
            else: runs.append([int(i), int(i)])
        out[k] = [['%04X' % (0x3000 + a), '%04X' % (0x3000 + b)] for a, b in runs]
    json.dump(dict(programs=seen, use=out), open(os.path.join(P, 'work', 'survey', 'wram_play.json'), 'w'), indent=0)
    print('done', f)
finally:
    g.close()
