"""Where is a scene stuck? run a scene on a built disc for N frames, then sample PC / ZP / MPRs a few times.
  diag_pc.py <built dir> <sector> <frames>"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, shot
from r1_patch import SCENES
import test_scene
built, sec, nf = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    f = 0
    while f < nf: frames(g, 30); f += 30
    for i in range(2):
        st = test_scene.status(g)
        print(json.dumps(st)[:300])
        print(' zp F8:', mem(g, 1, 0xF8, 8).hex(), ' regs:', text(g.call('get_huc6280_status')).replace('\n', ' ')[:700], text(g.call('get_call_stack')).replace('\n', ' ')[:400])
        g.call('debug_step_into'); frames(g, 1)
    shot(g, os.path.join(os.path.dirname(__file__), '..', 'captures', 'diag_%d.png' % sec))
finally:
    g.close()
