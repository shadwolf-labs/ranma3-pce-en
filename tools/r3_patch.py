"""Game 3: which call sites of each cutscene program get redirected to the subtitle engine (as tools/r1_patch.py).
Game 3's programs reach many routines through jump tables the trace can't follow, so a site is also taken when it
starts a routine (the byte before is RTS), follows a JMP abs (the byte 3 before is $4C: a branch skipped over that
JMP lands here), or directly follows a conditional branch. Palette-fade loops stay excluded (-> FADEV).
usage: r3_patch.py  (prints the plan; work/r3_patchplan.json)"""
import os, sys, re, json
sys.path.insert(0, os.path.dirname(__file__))
os.environ['RGAME'] = '3'
import r1_patch, rgame
P = rgame.P
BR = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0, 0x80}


def plan(D, sec, cnt):
    r = r1_patch.plan(D, sec, cnt)
    p = D[sec * 2048:(sec + cnt) * 2048]
    for name in ('frame', 'sprd', 'play'):
        keep = []
        for x in r[name + '_rej']:
            a, why = x
            o = a - 0x4000
            if why != 'palette' and (p[o - 1] in (0x60, 0x58, 0x78) or p[o - 3] in (0x4C, 0xEE, 0x8D, 0x9C) or p[o - 2] in BR):
                r[name].append(a)
            else: keep.append(x)
        r[name + '_rej'] = keep; r[name].sort()
    return r


if __name__ == '__main__':
    D = open(rgame.DATA, 'rb').read()
    out = {}
    for s, c in sorted(rgame.SC.items()):
        r = plan(D, s, c); out[s] = r
        nr = [x for x in r['frame_rej'] + r['sprd_rej'] + r['play_rej'] if x[1] != 'palette']
        print(s, 'play', [hex(x) for x in r['play']], 'frame', len(r['frame']), 'sprd', len(r['sprd']),
              'palette', sum(1 for x in r['frame_rej'] if x[1] == 'palette'), 'REJECTED', [(hex(a), w) for a, w in nr])
    json.dump(out, open(os.path.join(P, 'work', 'r3_patchplan.json'), 'w'))
