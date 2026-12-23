"""Keep one Geargrafx session open. Requests: python files dropped in captures/req/ (run with g + gg helpers in
scope, print() output goes to <name>.out). Started in the background; tools/ggrun.py sends a request and waits."""
import sys, os, time, io, traceback, contextlib
sys.path.insert(0, os.path.dirname(__file__))
import gg
from gg import *
REQ = os.path.join(os.path.dirname(__file__), '..', 'captures', 'req')
os.makedirs(REQ, exist_ok=True)
g = GG()
g.call('load_bios', file_path=BIOS, type='syscard')
ns = dict(g=g, **{k: v for k, v in vars(gg).items() if not k.startswith('_')})
while True:
    for f in sorted(os.listdir(REQ)):
        if not f.endswith('.py'): continue
        p = os.path.join(REQ, f); src = open(p, encoding='utf8').read(); os.remove(p)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try: exec(compile(src, f, 'exec'), ns)
            except SystemExit: g.close(); sys.exit()
            except Exception: traceback.print_exc(file=buf)
        open(p[:-3] + '.out', 'w', encoding='utf8').write(buf.getvalue())
    time.sleep(0.1)
