"""Game 3: merge alternative-path surveys (tools/r3_altpath.py) into a scene's surveys, so the build can place the
cards of tracks that only those paths play (9250: t63 'No', t64 win, t65 lose).
Each path's samples go after the main survey's on the same clock, shifted by OFF (a gap of 10000 frames between
paths, so no sample window of one path reaches another). Main files are backed up once to work/r3alt/*_main and
the merge always starts from them (re-runnable):
  work/r3survey/s<sec>.npz      per-sample arrays appended, per-word aggregates OR-ed / summed
  work/r3satsurvey/s<sec>.npz   snapshots appended (moved onto the main SAT survey's clock)
  work/r3_adsurvey.json         CD/ADPCM calls appended (VRAM transfers, loaded banks)
  work/r3cuts/s<sec>_t<t>.json  audio_start chosen so the build's time map (audio_start + t) * fps - rplay + splay
                                lands on the path's own samples: alt frame = audio start + t * fps, the audio start
                                measured from the CD position the path logged with each screenshot; blacks from the
                                path's screenshots (mean brightness < 3), in track time.
usage: r3_altmerge.py <sec> <name>:<track>[,<track>] ...      e.g. 9250 no:63 win:64 lose:65"""
import sys, os, json, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import rgame
ALT = os.path.join(rgame.W, 'r3alt')
# CD_PLAY end MSF (ZP $FC-$FE) of each track's play site in 9250
END_MSF = {62: '552967', 63: '553406', 64: '554111', 65: '554864'}
DARK = 3.0
PER_SAMPLE = ('smask', 'sfr', 'cref', 'lines', 'geom', 'cchg')


def backup(src, dst):
    if not os.path.exists(dst): shutil.copyfile(src, dst)
    return dst


def merge(sec, paths):
    sv = os.path.join(rgame.SURVEY, 's%d.npz' % sec); sa = os.path.join(rgame.SATS, 's%d.npz' % sec)
    Z = dict(np.load(backup(sv, os.path.join(ALT, 's%d_main.npz' % sec))))
    Q = dict(np.load(backup(sa, os.path.join(ALT, 'sat_s%d_main.npz' % sec))))
    adsf = os.path.join(ALT, 'ads_%d_main.json' % sec)
    if not os.path.exists(adsf): json.dump(json.load(open(rgame.ADS))[str(sec)], open(adsf, 'w'))
    A = json.load(open(adsf))
    splay = int(Z['played']); qd = splay - int(Q['played'])
    idx = json.load(open(rgame.RECIDX))[str(sec)]
    rplay = [e[1] for e in idx['events'] if e[0] == 'play'][0]
    c62 = json.load(open(os.path.join(rgame.CUTS, 's%d_t62.json' % sec)))
    fps = c62['fps']
    off = int(Z['sfr'].max()) + 10000; rep = []
    for spec in paths:
        name, trs = spec.split(':'); trs = [int(t) for t in trs.split(',')]
        d = np.load(os.path.join(ALT, 's%d_%s.npz' % (sec, name))); j = json.load(open(os.path.join(ALT, 's%d_%s.json' % (sec, name))))
        assert len(d['sfr']), name
        # up to its first button press the path is the main timeline over again: its VRAM writes there (the scene's
        # start-up loads, e.g. the King's faces at frame 158 that show again only after Old Maid) happened BEFORE the
        # main timeline's cards, not after them, so they must not count as rewrites (else the cards take that VRAM)
        pr = j['presses'] if isinstance(j['presses'], str) else ','.join(j['presses'])
        branch = min(int(x.split(':')[0]) for x in pr.split(',') if x)
        cc = d['cchg'].copy(); cc[d['sfr'] < branch] = False
        for k in PER_SAMPLE:
            x = d[k] + off if k == 'sfr' else (cc if k == 'cchg' else d[k])
            Z[k] = np.concatenate([Z[k], x]) if len(Z[k]) else x
        for k in ('nz', 'chg'): Z[k] = Z[k] | d[k]
        for k in ('ref', 'sref', 'slots', 'spal'): Z[k] = Z[k] + d[k]
        Q['fr'] = np.concatenate([Q['fr'], d['sat_fr'] + off - qd])
        for k, dk in (('sat', 'sat'), ('vt', 'vt'), ('satb', 'satb')):
            Q[k] = np.concatenate([Q[k].reshape(len(Q[k]), -1), d[dk].reshape(len(d[dk]), -1)])
        A['calls'] = A['calls'] + [[c[0] + off, c[1], c[2]] for c in j['calls'] if c[0] >= branch]   # same reason
        for t in trs:
            pl = [p for p in j['plays'] if p[1][8:14] == END_MSF[t]]
            assert pl, ('path %s never plays track %d' % (name, t), j['plays'])
            P = pl[0][0]
            # the audio's real start on the path's clock: from the CD position logged with each screenshot
            # (75 sectors a second); the play call's seek time differs per track (t62: 120 frames, t63: ~36)
            au = [(x[0] - x[4] * fps / 75) for x in j['bright'] if len(x) > 4 and x[2] == t and x[3] and x[4]]
            assert au, ('no audible samples of track %d on path %s' % (t, name))
            S0 = sorted(au)[len(au) // 2]                        # path frame of track time 0
            aud = (off + S0 - splay + rplay) / fps                # the build's map: (aud + t) * fps - rplay + splay
            tt = lambda F: (F - S0) / fps                        # path frame -> track time
            dark = [x[0] for x in j['bright'] if x[1] < DARK]
            ev = []; i = 0
            while i < len(dark):
                k = i
                while k + 1 < len(dark) and dark[k + 1] - dark[k] <= 6: k += 1
                s0, s1 = tt(dark[i]), tt(dark[k] + 5)
                ev.append(dict(kind='black', start=round(s0, 3), end=round(s1, 3), frames=dark[k] + 5 - dark[i], full=[round(s0, 3), round(s1, 3)]))
                i = k + 1
            e0 = tt(j['frames'])                                 # the path ends at the next program's load: from
            ev.append(dict(kind='black', start=round(e0, 3), end=round(e0 + 10, 3), frames=600, full=[round(e0, 3), round(e0 + 10, 3)]))
            cut = dict(file=None, fps=fps, frames=0, audio_start=aud, events=ev, events_base=aud,
                       synthetic='surveyed path %r (tools/r3_altpath.py, presses %s), merged at +%d frames by '
                                 'tools/r3_altmerge.py; blacks from its screenshots' % (name, j['presses'], off))
            json.dump(cut, open(os.path.join(rgame.CUTS, 's%d_t%d.json' % (sec, t)), 'w'), indent=0)
            rep.append('%s: track %d played at path frame %d, audio from %.0f -> audio_start %.2f s; blacks %s' % (
                name, t, P, S0, aud, [(e['start'], e['end']) for e in ev if -2 < e['end'] and e['start'] < 15]))
        off = int(Z['sfr'].max()) + 10000
    np.savez_compressed(sv, **Z)
    np.savez_compressed(sa, **Q)
    R = json.load(open(rgame.ADS)); R[str(sec)] = A; json.dump(R, open(rgame.ADS, 'w'))
    return rep


if __name__ == '__main__':
    print('\n'.join(merge(int(sys.argv[1]), sys.argv[2:])))
