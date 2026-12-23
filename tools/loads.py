"""Game 1: every call of the program loader (JMP/JSR $2616) with the sector, count and mode it passes.
usage: loads.py [json out]"""
import re, sys, json
d = open('work/r1_data.bin', 'rb').read()
out = []
for m in re.finditer(rb'[\x4c\x20]\x16\x26', d):
    o = m.start(); w = d[max(0, o - 40):o]; regs = {}
    for k in re.finditer(rb'(?:\xa9(.)\x85([\xf8-\xff]))|(?:\x64([\xf8-\xff]))', w, re.S):
        if k.group(3): regs[k.group(3)[0]] = 0
        else: regs[k.group(2)[0]] = k.group(1)[0]
    if 0xFD in regs and 0xFE in regs:
        sec = regs.get(0xFC, 0) << 16 | regs[0xFD] << 8 | regs[0xFE]
        out.append(dict(from_sector=o // 2048, at=o % 2048, sector=sec, count=regs.get(0xF8), mode=regs.get(0xFF)))
tgt = {}
for e in out: tgt.setdefault(e['sector'], set()).add((e['count'], e['mode']))
for s in sorted(tgt): print(s, sorted(tgt[s]), 'from', sorted(set(e['from_sector'] for e in out if e['sector'] == s))[:12])
if len(sys.argv) > 1: json.dump(out, open(sys.argv[1], 'w'), indent=0)
