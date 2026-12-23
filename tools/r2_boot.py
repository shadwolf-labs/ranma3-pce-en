"""Boot a game 2 disc from power-on to a new game, press I through the text; screenshots + state.
usage: r2_boot.py <disc dir> <outdir> [steps=60]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gg import GG, frames, press, shot
from test_scene import JPBIOS
NAME = 'Ranma 1-2 - Toraware no Hanayome (Japan)'
d, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 60
os.makedirs(out, exist_ok=True)
g = GG()
try:
    g.call('load_bios', file_path=JPBIOS, type='syscard')
    g.call('load_media', file_path=os.path.join(d, NAME + '.cue'))
    frames(g, 900); press(g, 'run', 4, 700)         # skip the intro; the title menu is ready ~700 frames later
    from PIL import Image
    def pink():
        shot(g, os.path.join(out, 'title.png')); im = Image.open(os.path.join(out, 'title.png')).convert('RGB')
        r, gg_, b = im.getpixel((128, 200)); return r > 200 and b > 200 and gg_ > 100
    for k in range(30):                        # the title accepts input only after its fade-in
        press(g, 'left', 4, 10); press(g, 'run', 4, 60)
        if not pink(): break
    else: raise SystemExit('title did not start a new game')
    g.call('save_state_file', file_path=os.path.join(out, 'newgame.state'))
    for i in range(n):
        frames(g, 100); press(g, 'I', 4, 16)
        shot(g, os.path.join(out, '%03d.png' % i))
    g.call('save_state_file', file_path=os.path.join(out, 'end.state'))
finally:
    g.close()
