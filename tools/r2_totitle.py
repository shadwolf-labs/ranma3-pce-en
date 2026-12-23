"""Boot a game 2 disc to the title menu (pink screen) and save a screenshot + state. usage: r2_totitle.py <disc dir> <out prefix>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gg import GG, frames, press, shot
from test_scene import JPBIOS
from PIL import Image
NAME = 'Ranma 1-2 - Toraware no Hanayome (Japan)'
d, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
g = GG()
try:
    g.call('load_bios', file_path=JPBIOS, type='syscard')
    g.call('load_media', file_path=os.path.join(d, NAME + '.cue'))
    frames(g, 600)
    def pink():
        shot(g, out + '.png'); im = Image.open(out + '.png').convert('RGB')
        r, gg_, b = im.getpixel((8, 8)); return r > 200 and b > 200 and gg_ > 100
    for k in range(40):
        if pink(): break
        press(g, 'run', 6, 120)
    else: raise SystemExit('no title')
    frames(g, 200); shot(g, out + '.png')
    g.call('save_state_file', file_path=out + '.state')
finally:
    g.close()
