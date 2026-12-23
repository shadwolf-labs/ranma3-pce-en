"""Which call sites of each cutscene program get redirected to the subtitle engine.
  JSR $E012 (CD_PLAY)   -> PLAYn   (n = order of the site in the program; blob track n)
  JSR $E07B (vsync)     -> FRAME   except when the next instruction is a palette upload (TIA ...,$0404):
                                   those are the fade loops, where the engine must stay out (black-screen rule)
  JSR $E09F (SAT DMA)   -> SPRD
A site is code if the recursive-descent trace reaches it, or (shared library code the trace can't reach
through the script interpreter) if the instruction before or after it is also a JSR.
usage: r1_patch.py  (prints the plan; work/r1_patchplan.json)"""
import os, sys, re, json
sys.path.insert(0, os.path.dirname(__file__))
from r1_trace import trace, calls

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SCENES = dict([(5154, 4), (5282, 4), (5410, 13), (5570, 4), (5698, 4), (5794, 13), (5922, 17), (6018, 11), (6338, 16),
               (6498, 16), (6658, 2), (6754, 6), (6914, 3), (7042, 3), (7170, 3), (7298, 4), (7426, 3), (7554, 3),
               (7682, 4), (7810, 4), (7938, 4), (8098, 4), (8258, 3), (8386, 3), (8514, 4), (8674, 4), (8802, 4),
               (8962, 4), (9122, 4), (9250, 4), (9378, 19), (9474, 18), (9538, 11), (9634, 19), (9698, 10),
               (9762, 14), (9826, 20), (9890, 2), (10050, 7), (10082, 7), (10178, 6), (10338, 22), (10530, 5),
               (10754, 7), (10914, 7), (11074, 32)])


def is_palette_upload(p, o):
    """TIA src,$0404,len right after the call (o = offset of the JSR)"""
    n = p[o + 3:o + 10]
    return len(n) == 7 and n[0] == 0xE3 and n[3] == 0x04 and n[4] == 0x04


def plan(D, sec, cnt):
    p = D[sec * 2048:(sec + cnt) * 2048]
    code, _ = trace(p)
    res = {}
    for name, t in (('play', 0xE012), ('frame', 0xE07B), ('sprd', 0xE09F)):
        tr = set(calls(p, code, t)); acc = []; rej = []
        for m in re.finditer(re.escape(bytes([0x20, t & 255, t >> 8])), p):
            o = m.start(); a = 0x4000 + o
            ok = a in tr or (o >= 3 and p[o - 3] == 0x20) or (p[o + 3:o + 4] == b'\x20')
            if name == 'play' and p[o - 2] == 0x85 and p[o - 1] == 0xFF: ok = True     # after STA <$FF (CD_PLAY mode)
            if name == 'frame' and is_palette_upload(p, o): rej.append((a, 'palette')); continue
            (acc if ok else rej).append(a if ok else (a, 'not code?'))
        res[name] = acc; res[name + '_rej'] = rej
    return res


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r1_data.bin'), 'rb').read()
    out = {}
    for s, c in SCENES.items():
        r = plan(D, s, c); out[s] = r
        nr = [x for x in r['frame_rej'] + r['sprd_rej'] + r['play_rej'] if x[1] != 'palette']
        print(s, 'play', [hex(x) for x in r['play']], 'frame', len(r['frame']), 'sprd', len(r['sprd']),
              'palette-skipped', sum(1 for x in r['frame_rej'] if x[1] == 'palette'), 'REJECTED', [(hex(a), w) for a, w in nr])
    json.dump(out, open(os.path.join(P, 'work', 'r1_patchplan.json'), 'w'))
