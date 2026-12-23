"""Boot a built disc (JP 3.0 BIOS), skip the opening with RUN, screenshot the title: <out>/title_<frame>.png"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, frames, press, shot
JPBIOS = r'C:\Users\you\Downloads\Geargrafx-1.8.7-desktop-windows-x64\[BIOS] Super CD-ROM System (Japan) (v3.0).pce'
built, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); os.makedirs(out, exist_ok=True)
g = GG()
try:
    g.call('load_bios', file_path=JPBIOS, type='syscard')
    g.call('load_media', file_path=os.path.join(built, 'Ranma 1-2 (Japan).cue')); g.call('debug_pause')
    f = 0
    while f < 10200:
        frames(g, 60); f += 60
        if f == 300: press(g, 'run', hold=6, after=1); f += 7
        if f > 9500 and f % 120 < 60: shot(g, os.path.join(out, 'title_%05d.png' % f))
finally:
    g.close()
