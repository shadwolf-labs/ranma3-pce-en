"""Lines that found no free VRAM at their own time: nudge them in time (at most MAX_SHIFT s) to where the build's
diagnostic found room ("room at shifts ..."), keeping neighbours from overlapping.
  python tools/r1_shifts.py <build dir>   -> work/r1_shifts.json  (read by r1_build: applied to r1_script.S before
                                              r1_timing.fit, which still keeps every card clear of black screens)
Run a build, this, then build again. Each entry: track, index into S[track], new start, new end (+ neighbours)."""
import os, sys, re, json
sys.path.insert(0, os.path.dirname(__file__))
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
import rgame
OUT = os.path.join(P, 'work', 'r3_shifts.json' if rgame.G == '3' else 'r1_shifts.json')   # RGAME=3: game 3
MAX_SHIFT = 2.0
MIN_LEN = 0.8


def norm(x): return ' '.join(x.replace('|', ' ').split())


def plan(build):
    import importlib
    r1_script = importlib.import_module('r3_script' if rgame.G == '3' else 'r1_script')
    rep = open(os.path.join(build, 'build_report.txt'), encoding='utf8').read().split('\n')
    tried = {}
    dropped = set()
    trks = ()
    for ln in rep:
        h = re.match(r'^\d+ tracks \[([\d, ]+)\]', ln)
        if h: trks = tuple(int(x) for x in h.group(1).split(','))
        m = re.search(r"\(no VRAM for (['\"])(.*)\1 at its time \[room at shifts ([^\]]*)\]", ln)
        if m: tried[(trks, m.group(2))] = [float(x) for x in m.group(3).split(',') if x and x != 'none']
        m = re.search(r'CARD DROPPED \(no free VRAM[^)]*\)(?:: [^:]*)?: (.*?)(  \[room.*)?$', ln)
        if m: dropped.add((trks, m.group(1).strip()))
    old = json.load(open(OUT)) if os.path.exists(OUT) else []
    done = {(e['track'], e['index']) for e in old}
    out = list(old)
    for (trks, txt), shifts in tried.items():
        if (trks, txt) not in dropped: continue
        cand = sorted((s for s in shifts if abs(s) <= MAX_SHIFT), key=abs)
        if not cand: print('no room within %.1f s: %s' % (MAX_SHIFT, txt)); continue
        dt = cand[0]
        hit = [(t, i) for t, cs in r1_script.S.items() if t in trks for i, c in enumerate(cs) if norm(txt) in norm(c[3])]
        if not hit: print('not found in script:', txt); continue
        for t, i in hit:
            if (t, i) in done: continue
            cs = r1_script.S[t]; s, e = cs[i][0], cs[i][1]
            whole = norm(txt) == norm(cs[i][3])
            if whole: ns, ne = s + dt, e + dt
            elif norm(cs[i][3]).endswith(norm(txt)) and dt < 0: ns, ne = s, e + dt          # tail piece: end sooner
            elif norm(cs[i][3]).startswith(norm(txt)) and dt > 0: ns, ne = s + dt, e        # head piece: start later
            else: print('cannot move a middle piece:', txt); continue
            ent = dict(track=t, index=i, start=round(ns, 2), end=round(ne, 2), text=txt, shift=dt, nb=[])
            if i > 0 and cs[i - 1][1] > ns - 0.05:
                pe = round(ns - 0.05, 2)
                if pe - cs[i - 1][0] < MIN_LEN: print('previous line would get too short:', txt); continue
                ent['nb'].append(dict(index=i - 1, start=cs[i - 1][0], end=pe))
            if i + 1 < len(cs) and cs[i + 1][0] < ne + 0.05:
                if ne - ns > MIN_LEN + (ne - cs[i + 1][0] + 0.05): ne = round(cs[i + 1][0] - 0.05, 2); ent['end'] = ne
                else: print('next line in the way:', txt); continue
            if ent['end'] - ent['start'] < MIN_LEN: print('too short after the move:', txt); continue
            out.append(ent); print('%d #%d %+.2f s: %s -> %.2f-%.2f' % (t, i, dt, txt, ent['start'], ent['end']))
    json.dump(out, open(OUT, 'w', encoding='utf8'), indent=1, ensure_ascii=False)


def apply(S):
    """S with the shifts of work/r1_shifts.json applied (a copy)"""
    if not os.path.exists(OUT): return S
    S = {t: list(c) for t, c in S.items()}
    for e in json.load(open(OUT, encoding='utf8')):
        c = S[e['track']]
        c[e['index']] = (e['start'], e['end']) + tuple(c[e['index']][2:])
        for n in e['nb']: c[n['index']] = (n['start'], n['end']) + tuple(c[n['index']][2:])
    return S


if __name__ == '__main__':
    plan(sys.argv[1])
