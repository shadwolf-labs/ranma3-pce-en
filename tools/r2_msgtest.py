"""Show any English message in the game: from a disc's newgame.state, stop at ENLOOK for the first message,
overwrite its label digits with the wanted name, then press I through the message, screenshotting.
usage: r2_msgtest.py <disc dir> <capture dir> <name> [name ...]   (capture dir holds enlook.state: the emulator stopped at ENLOOK)"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gg import GG, frames, press, shot, mem, text
from test_scene import JPBIOS
from PIL import Image
NAME = 'Ranma 1-2 - Toraware no Hanayome (Japan)'
d, cap = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
L = None
import r2_engine
_, L, _ = r2_engine.build()
out = os.path.join(cap, 'msg'); os.makedirs(out, exist_ok=True)
for name in sys.argv[3:]:
    g = GG()
    try:
        g.call('load_bios', file_path=JPBIOS, type='syscard')
        g.call('load_media', file_path=os.path.join(d, NAME + '.cue'))
        g.call('load_state_file', file_path=os.path.join(cap, 'enlook.state'))     # stopped at ENLOOK (first message)
        g.call('set_breakpoint', address='%04X' % L['ENLOOK'], execute=True)
        z = mem(g, 1, 0x10, 2); body = z[0] | z[1] << 8
        lab = body - 7                               # '#ggg_nn' 00 body: digits at body-7 .. body-2
        cur = mem(g, 14, lab - 1, 8)
        assert cur[0] == 0x23 and len(name) == 6, (cur, name)
        g.call('write_memory', area=14, offset='%X' % lab, bytes=' '.join('%02X' % c for c in name.encode()))
        g.call('remove_breakpoint', address='%04X' % L['ENLOOK'])
        g.call('debug_continue')
        ims = []
        for k in range(16):
            frames(g, 150); p = os.path.join(out, '%s_%02d.png' % (name, k)); shot(g, p)
            ims.append(Image.open(p).convert('RGB').crop((0, 150, 256, 242)))
            press(g, 'I', 4, 6)
        W = Image.new('RGB', (256 * 4, 92 * 4))
        for k, im in enumerate(ims): W.paste(im, ((k % 4) * 256, (k // 4) * 92))
        W.save(os.path.join(out, '%s.png' % name))
        for k in range(16): os.remove(os.path.join(out, '%s_%02d.png' % (name, k)))
        print(name, 'ok', flush=True)
    finally:
        g.close()
