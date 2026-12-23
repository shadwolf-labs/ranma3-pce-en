"""Quick survey of a PCE CD data track: System Card calls and Shift-JIS text runs.
usage: survey.py <data.bin> [show N text samples]"""
import sys, re
d = open(sys.argv[1], 'rb').read(); show = int(sys.argv[2]) if len(sys.argv) > 2 else 0
CALLS = {0xE009: 'CD_READ', 0xE012: 'CD_PLAY', 0xE03C: 'AD_PLAY', 0xE03F: 'AD_CPLAY', 0xE036: 'AD_READ',
         0xE033: 'AD_TRANS', 0xE060: 'EX_GETFNT', 0xE02D: 'CD_PCMRD?', 0xE0F3: 'MA_?'}
for a, n in CALLS.items():
    c = len(re.findall(re.escape(bytes([0x20, a & 255, a >> 8])), d))
    if c: print('JSR %s %-10s %d' % (hex(a), n, c))
ipl = d[0x800:0x800 + 0x20]
print('IPL load: sector %d, count %d, addr $%04X, exec $%04X, MPR %s' % (
    ipl[0] << 16 | ipl[1] << 8 | ipl[2], ipl[3], ipl[4] | ipl[5] << 8, ipl[6] | ipl[7] << 8, ipl[8:13].hex()))
def lead(b): return 0x81 <= b <= 0x9f or 0xe0 <= b <= 0xea
runs = []; i = 0; n = len(d)
while i < n - 1:
    j = i; ch = 0; kana = 0
    while j < n - 1 and lead(d[j]) and 0x40 <= d[j+1] <= 0xfc and d[j+1] != 0x7f:
        kana += d[j] in (0x81, 0x82, 0x83); ch += 1; j += 2
    if ch >= 3 and kana / ch >= 0.4: runs.append((i, j)); i = j
    else: i += 1
chars = sum((b - a) // 2 for a, b in runs)
secs = sorted(set(a // 2048 for a, b in runs))
print('SJIS runs %d, chars %d, in %d sectors (first %s, last %s)' % (len(runs), chars, len(secs), secs[:1], secs[-1:]))
hw = len(re.findall(rb'[\xa6-\xdf]{4,}', d)); print('half-width kana runs(4+):', hw)
step = max(1, len(runs) // show) if show else 0
for k in range(0, len(runs), step or len(runs) + 1)[:show]:
    a, b = runs[k]; ctx = d[a:min(b, a + 80)]
    print('  %07x s%-5d %s | after: %s' % (a, a // 2048, ctx.decode('cp932', 'replace'), d[b:b + 6].hex()))
