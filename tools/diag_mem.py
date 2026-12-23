"""Dump work RAM $3000-$3FFF of a scene on a built disc at several frames; print nonzero summary of the engine area.
  diag_mem.py <built dir> <sector> <frame> [<frame>...]"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem
from r1_patch import SCENES
import test_scene, r1_engine
built, sec = os.path.abspath(sys.argv[1]), int(sys.argv[2])
marks = [int(x) for x in sys.argv[3:]]
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    f = 0
    for m in marks:
        while f < m: frames(g, 5); f += 5
        w = np.frombuffer(mem(g, 0, 0x1000, 0x1000), np.uint8)
        eng = w[r1_engine.ENGINE - 0x3000:]
        print(f, 'engine nonzero bytes', int((eng != 0).sum()), 'of', len(eng), ' $3080-$363F nonzero', int((w[0x80:0x640] != 0).sum()),
              ' first bytes at ENGINE', bytes(eng[:8]).hex(), flush=True)
finally:
    g.close()
