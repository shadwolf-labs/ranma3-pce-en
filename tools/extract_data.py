"""Extract the data track's 2048-byte user data (from INDEX 01, i.e. after the 224-frame pregap).
usage: extract_data.py <disc.bin> <track1 bytes> <track2 bytes> <out.bin>"""
import sys
binf, t1, t2, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
with open(binf, 'rb') as f:
    f.seek(t1 + 224 * 2352); raw = f.read(t2 - 224 * 2352)
n = len(raw) // 2352
data = b''.join(raw[k * 2352 + 16:k * 2352 + 2064] for k in range(n))
open(out, 'wb').write(data)
print(out, n, 'sectors; sector 0 mode', raw[15], '| IPL:', data[2048 + 0x20:2048 + 0x40])
