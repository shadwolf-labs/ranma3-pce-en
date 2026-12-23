"""Instruction trace of a scene on a built disc after N frames: prints the PCs outside the BIOS, condensed.
  diag_trace.py <built dir> <sector> <frames> [count]"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem
from r1_patch import SCENES
import test_scene
built, sec, nf = os.path.abspath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
cnt = int(sys.argv[4]) if len(sys.argv) > 4 else 1000
g = test_scene.start(built)
try:
    text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [SCENES[sec], 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
    g.call('remove_breakpoint', address='2616')
    f = 0
    while f < nf: frames(g, 30); f += 30
    g.call('set_trace_log', enabled=True, filters=['cpu.instructions'])
    frames(g, 2)
    g.call('set_trace_log', enabled=False)
    t = text(g.call('get_trace_log', start=-cnt, count=cnt))
    open(os.path.join(os.path.dirname(__file__), '..', 'captures', 'trace_%d.txt' % sec), 'w').write(t)
    print(t[:3000])
finally:
    g.close()
