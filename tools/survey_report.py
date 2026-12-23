"""Summarise work/survey/s*.npz: free VRAM (unreferenced+unchanged after the CD_PLAY, 64-word cells), sprite slots
and palettes used, work RAM / CD RAM bytes that stay zero the whole scene. usage: survey_report.py [sector...]"""
import sys, glob, os, json
import numpy as np
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
def runs(mask, base=0, minlen=1):
    out = []; i = 0; n = len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]: j += 1
            if j - i >= minlen: out.append((base + i, j - i))
            i = j
        else: i += 1
    return out
def analyse(f):
    z = np.load(f)
    unref = (z['ref'] == 0).repeat(16) & (z['sref'] == 0).repeat(64)
    unref[:0x900] = False
    cand = unref & ~z['chg']
    cells = cand.reshape(512, 64).all(axis=1)
    pairs = sum(1 for i in range(0, 512, 2) if cells[i] and cells[i + 1])
    d = dict(cells=int(cells.sum()), pairs=pairs,
             slots=[i for i in range(64) if z['slots'][i]], spal=[i for i in range(16) if z['spal'][i]],
             wram=[(hex(0x2000 + a), n) for a, n in runs(z['wz'], 0, 64)],
             cdram=[(hex(a), n) for a, n in runs(z['cz'], 0, 512)])
    return d, cells
if __name__ == '__main__':
    fs = sorted(glob.glob(os.path.join(P, 'work', 'survey', 's*.npz')))
    if len(sys.argv) > 1: fs = [os.path.join(P, 'work', 'survey', 's%s.npz' % a) for a in sys.argv[1:]]
    for f in fs:
        d, cells = analyse(f)
        print(os.path.basename(f), 'free cells', d['cells'], 'aligned pairs', d['pairs'], 'max slot used', max(d['slots'] or [-1]), 'sprite pals', d['spal'])
        print('   wram zero runs>=64:', d['wram'])
        print('   cdram zero runs>=512:', d['cdram'], 'total', sum(n for a, n in d['cdram']))
