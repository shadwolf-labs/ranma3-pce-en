"""VRAM right after the k-th AD_READ of a scene (+N frames).  diag_after_adread.py <dir> <sector> <k> <N> <out.npy>"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, shot
from r1_patch import SCENES
import test_scene
built, sec, k, N, out = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    g.call('set_breakpoint', address='E036', execute=True)
    f = 0; hits = 0
    while hits < k:
        frames(g, 1); f += 1
        if test_scene.status(g).get('at_breakpoint'):
            hits += 1; print('AD_READ', hits, 'at', f, mem(g, 1, 0xF8, 8).hex(), flush=True)
            g.call('debug_step_into')
    g.call('remove_breakpoint', address='E036')
    for i in range(N): frames(g, 1)
    np.save(out, np.frombuffer(mem(g, 4, 0, 0x10000), '<u2')); np.save(out.replace('.npy', '_ram.npy'), np.frombuffer(mem(g, 0, 0, 0x2000), np.uint8)); np.save(out.replace('.npy', '_ad.npy'), np.frombuffer(mem(g, 11, 0, 0x10000), np.uint8))
    shot(g, out.replace('.npy', '.png'))
finally:
    g.close()
