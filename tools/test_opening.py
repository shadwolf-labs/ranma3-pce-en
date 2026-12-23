"""Boot a built disc (JP 3.0 BIOS), press RUN once, record the opening; screenshots every 30 frames while the
caption sprites are up are too many - instead: a screenshot every 60 frames into <out>/op_<frame>.png, plus video."""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, shot, press
JPBIOS = r'C:\Users\you\Downloads\Geargrafx-1.8.7-desktop-windows-x64\[BIOS] Super CD-ROM System (Japan) (v3.0).pce'
built, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 7200
os.makedirs(out, exist_ok=True)
g = GG()
try:
    g.call('load_bios', file_path=JPBIOS, type='syscard')
    g.call('load_media', file_path=os.path.join(built, 'Ranma 1-2 (Japan).cue'))
    g.call('debug_pause')
    f = 0
    while f < n:
        frames(g, 60); f += 60
        if f == 300: press(g, 'run', hold=6, after=1); f += 7
        if f > 400:
            try: shot(g, os.path.join(out, 'op_%05d.png' % f))
            except RuntimeError: pass
    print('work RAM $3080:', mem(g, 0, 0x1080, 16).hex(), ' $3EA0:', mem(g, 0, 0x1EA0, 16).hex())
finally:
    g.close()
