"""Who writes an address in a scene on a built disc? write breakpoint (cpu address) armed after frame A.
  diag_wbp.py <built dir> <sector> <arm frame> <hex addr>"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem
from r1_patch import SCENES
import test_scene
built, sec, arm, adr = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    f = 0
    while f < arm: frames(g, 5); f += 5
    g.call('set_breakpoint', address=adr, write=True)
    for i in range(80):
        frames(g, 1); f += 1
        st = test_scene.status(g)
        if st.get('at_breakpoint'):
            print('frame', f, json.dumps(st))
            print('zp F8', mem(g, 1, 0xF8, 8).hex())
            print(text(g.call('get_huc6280_status')).replace('\n', ' ')[:900])
            print(text(g.call('get_call_stack')).replace('\n', ' ')[:900])
            print(text(g.call('get_disassembly', start_address=st['pc'], count=1))[:300] if 0 else '')
            break
finally:
    g.close()
