"""Build the release patches for one game from the original and the translated disc image.
usage: make_release.py <original .bin> <translated .bin> <outdir> [game 1|2|3, default 1]
  game 1 = Ranma 1/2 (Redump 31785), 2 = Toraware no Hanayome (31786), 3 = Datou, Ganso Musabetsu Kakutou-ryuu (33546)
Both .bin files are single-file images (chdman extract of the Redump-verified .chd; same size as the Redump set).
Writes: <outdir>/<disc name> (Track 02).xdelta   for the Redump set's Track 02 .bin (pregap included)
        <outdir>/<disc name> (single bin).xdelta  for a single .bin made from the CHD (chdman extractcd)
Checks: only track 2 changes; each patch applied to its source gives the target (round trip); prints CRC32/MD5."""
import sys, os, re, zlib, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vcdiff
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
orig, new, out = sys.argv[1:4]
GAME = int(sys.argv[4]) if len(sys.argv) > 4 else 1
REDUMP, NAME = {1: ('31785', 'Ranma 1-2 (Japan)'), 2: ('31786', 'Ranma 1-2 - Toraware no Hanayome (Japan)'),
                3: ('33546', 'Ranma 1-2 - Datou Ganso Musabetsu Kakutou-ryuu (Japan)')}[GAME]
page = open(os.path.join(P, 'work', 'redump', REDUMP + '.html'), encoding='utf-8').read()
sizes = []
for num, row in re.findall(r'<tr><td>(\d+)</td>(.*?)</tr>', page, re.S):
    c = [re.sub('<[^>]+>', '', x) for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
    if len(c) >= 7 and c[4].isdigit(): sizes.append((int(num), int(c[4]), c[5]))
o = open(orig, 'rb').read(); n = open(new, 'rb').read()
assert len(o) == len(n) == sum(s for _, s, _ in sizes), 'image size differs from the Redump set'
pos, tr = 0, {}
for num, s, crc in sizes:
    tr[num] = (pos, s, crc); pos += s
a, s, crc = tr[2]
assert '%08x' % zlib.crc32(o[a:a + s]) == crc, 'original Track 02 is not the Redump one'
d = [i for i in range(0, len(o), 2352) if o[i:i + 2352] != n[i:i + 2352]]
assert d and a <= d[0] and d[-1] < a + s, 'changes outside track 2'
t_o, t_n = o[a:a + s], n[a:a + s]
def ck(b): return 'CRC32 %08x  MD5 %s  %d bytes' % (zlib.crc32(b), hashlib.md5(b).hexdigest(), len(b))
print('changed sectors', len(d))
print('Track 02 original', ck(t_o)); print('Track 02 patched ', ck(t_n))
print('single bin original', ck(o)); print('single bin patched ', ck(n))
os.makedirs(out, exist_ok=True)
for name, src, tgt in (('Track 02', t_o, t_n), ('single bin', o, n)):
    p = vcdiff.make(src, tgt); fn = os.path.join(out, '%s (%s).xdelta' % (NAME, name))
    open(fn, 'wb').write(p)
    assert vcdiff.apply(src, p) == tgt
    print(name, 'patch', len(p), 'bytes, round trip ok')
