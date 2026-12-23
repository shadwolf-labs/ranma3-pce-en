"""Game 1: list CD_PLAY sites (JSR $E012) with the MSF range they play, mapped to audio tracks.
usage: scenes.py [json out]"""
import re, sys, json
d = open('work/r1_data.bin', 'rb').read()
page = open('work/redump/31785.html', encoding='utf-8').read()
# track start LBAs (absolute, INDEX 01) from the redump sizes
rows = []
for num, row in re.findall(r'<tr><td>(\d+)</td>(.*?)</tr>', page, re.S):
    c = [re.sub('<[^>]+>', '', x) for x in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
    if len(c) >= 7 and c[4].isdigit():
        m, s, f = map(int, c[1].split(':')); rows.append((int(num), int(c[4]) // 2352, (m * 60 + s) * 75 + f))
starts = []; lba = 0
for num, n, pg in rows: starts.append((num, lba + pg, lba + n)); lba += n
def bcd(v): return (v >> 4) * 10 + (v & 15)
def track_of(l):
    for num, a, b in starts:
        if a <= l < b: return num, (l - a) / 75
    return None, None
out = []
for m in re.finditer(b'\x20\x12\xe0', d):
    o = m.start(); w = d[max(0, o - 48):o]; regs = {}
    for k in re.finditer(rb'\xa9(.)\x85([\xf8-\xff])', w, re.S): regs[k.group(2)[0]] = k.group(1)[0]
    e = dict(sector=o // 2048, off=o % 2048, regs={'%02X' % k: '%02X' % v for k, v in sorted(regs.items())})
    if regs.get(0xFB) == 0x40 and all(k in regs for k in (0xF8, 0xF9, 0xFA)):
        a = (bcd(regs[0xF8]) * 60 + bcd(regs[0xF9])) * 75 + bcd(regs[0xFA]) - 150
        e['start_track'], e['start_s'] = track_of(a)
    if regs.get(0xFF, 0) & 0xC0 == 0x40 and all(k in regs for k in (0xFC, 0xFD, 0xFE)):
        b = (bcd(regs[0xFC]) * 60 + bcd(regs[0xFD])) * 75 + bcd(regs[0xFE]) - 150
        e['end_track'], e['end_s'] = track_of(b)
    if regs.get(0xFB) == 0x80: e['start_track'] = bcd(regs.get(0xF8, 0))
    out.append(e)
for e in out: print(e)
if len(sys.argv) > 1: json.dump(out, open(sys.argv[1], 'w'), indent=0)
