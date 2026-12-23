"""Export the audio tracks of a disc image as mp3 (times = from INDEX 01, pregaps dropped).
usage: export_cdda.py <disc.bin> <redump page .html> <outdir> [prefix]"""
import sys, re, os, subprocess
binf, page, outd = sys.argv[1:4]; pre = sys.argv[4] if len(sys.argv) > 4 else 'track'
t = open(page, encoding='utf-8').read(); rows = []
for num, row in re.findall(r'<tr><td>(\d+)</td>(.*?)</tr>', t, re.S):
    c = [re.sub('<[^>]+>', '', x) for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
    if len(c) >= 7 and c[4].isdigit():
        m, s, f = map(int, c[1].split(':')); rows.append((int(num), c[0], int(c[4]), (m * 60 + s) * 75 + f))
os.makedirs(outd, exist_ok=True)
with open(binf, 'rb') as fh:
    for num, typ, size, pregap in rows:
        d = fh.read(size)
        if typ != 'Audio' or num == 1: continue
        dst = os.path.join(outd, '%s%02d.mp3' % (pre, num))
        if os.path.exists(dst): continue
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', '44100', '-ac', '2', '-i', '-', '-b:a', '192k', dst],
                       input=d[pregap * 2352:], check=True)
        print(dst, round((size - pregap * 2352) / 176400, 2), 's', flush=True)
