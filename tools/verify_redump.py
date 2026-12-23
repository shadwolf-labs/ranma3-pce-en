"""Check a chdman-extracted single .bin against Redump per-track CRC32/MD5.
usage: verify_redump.py <disc.bin> <redump disc page .html>
Splits the .bin by the track sizes on the Redump page (Redump track files include their pregaps)."""
import sys, re, zlib, hashlib, os
binf, page = sys.argv[1], sys.argv[2]
t = open(page, encoding='utf-8').read()
rows = []
for num, row in re.findall(r'<tr><td>(\d+)</td>(.*?)</tr>', t, re.S):
    c = [re.sub('<[^>]+>', '', x) for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
    if len(c) >= 7 and c[4].isdigit(): rows.append((int(num), int(c[4]), c[5], c[6]))
size = os.path.getsize(binf); total = sum(r[1] for r in rows)
print('bin', size, 'redump total', total, 'OK' if size == total else 'SIZE MISMATCH')
bad = 0
with open(binf, 'rb') as f:
    for num, n, crc, md5 in rows:
        d = f.read(n); c = '%08x' % (zlib.crc32(d) & 0xffffffff); m = hashlib.md5(d).hexdigest()
        ok = c == crc and m == md5; bad += not ok
        if not ok or num <= 3: print('track %2d %10d %s %s %s' % (num, n, c, m, 'OK' if ok else 'MISMATCH (redump %s)' % crc))
print('tracks', len(rows), 'mismatches', bad)
