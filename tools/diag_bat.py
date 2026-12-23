"""Diagnose stray graphics: run a scene on a built disc to frame N, dump the BAT tile numbers of the visible screen.
  diag_bat.py <built dir> <sector> <frames> <out.npz>"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, shot
from r1_patch import SCENES
import test_scene

built, sec, nf, out = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    f = 0
    while f < nf: frames(g, 30); f += 30
    v = np.frombuffer(mem(g, 4, 0, 0x10000), '<u2')
    sat = np.frombuffer(mem(g, 6, 0, 0x200), '<u2')
    open(out.replace('.npz', '_regs.txt'), 'w').write(text(g.call('get_huc6270_registers')) + '\n' + text(g.call('list_sprites')))
    shot(g, out.replace('.npz', '.png'))
    np.savez(out, v=v, sat=sat)
    print('ok', f)
finally:
    g.close()
