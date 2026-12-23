"""Send a code snippet (file or stdin) to the running ggserve.py and print its output."""
import sys, os, time
REQ = os.path.join(os.path.dirname(__file__), '..', 'captures', 'req')
src = open(sys.argv[1], encoding='utf8').read() if len(sys.argv) > 1 else sys.stdin.read()
name = f'r{time.time_ns()}'
tmp = os.path.join(REQ, name + '.tmp'); open(tmp, 'w', encoding='utf8').write(src)
os.replace(tmp, os.path.join(REQ, name + '.py'))
out = os.path.join(REQ, name + '.out')
while not os.path.exists(out): time.sleep(0.2)
time.sleep(0.1); print(open(out, encoding='utf8').read(), end=''); os.remove(out)
