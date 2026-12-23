"""ADPCM RAM of a scene at frame N on a disc dir -> npy.  diag_adpcm.py <dir> <sector> <frame> <out.npy>"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem
from r1_patch import SCENES
import test_scene
built, sec, nf, out = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    f = 0
    while f < nf: frames(g, 10); f += 10
    np.save(out, np.frombuffer(mem(g, 11, 0, 0x10000), np.uint8))
    print('ok')
finally:
    g.close()
