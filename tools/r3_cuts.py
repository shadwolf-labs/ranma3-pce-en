"""Game 3: black/cut lists for every recorded scene (captures/r3rec/s<sec>.mp4), aligned to each voice track it
plays -> work/r3cuts/s<sec>_t<track>.json (same format as game 1's work/cuts, incl. fix_align's fields).
Also writes captures/r3rec/index.json in game 1's rec index format ({sec: {frames, events: [['play', f, zp]], next}}).
Alignment: prior from the CD_PLAY frame (play frame / fps + LAG - start offset inside the track), then the best
match of the track's first 10 s (audio envelope) from prior-0.3 to prior+1.8 s (CD seek time varies).
usage: r3_cuts.py [sector ...]"""
import os, sys, json, re, glob, subprocess
import numpy as np
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
REC = os.path.join(P, 'captures', 'r3rec')
OUT = os.path.join(P, 'work', 'r3cuts')
MP3 = os.path.join(P, 'work', 'r3_mp3', 't%02d.mp3')
LAG = 57 / 59.826
WIN = 1.5
os.makedirs(OUT, exist_ok=True)
cue = open(os.path.join(P, 'work', 'orig', 'Ranma 1-2 - Datou Ganso Musabetsu Kakutou-ryuu (Japan).cue')).read()
starts = {}; cur = None
for line in cue.splitlines():
    m = re.match(r'\s*TRACK (\d+)', line)
    if m: cur = int(m.group(1))
    m = re.match(r'\s*INDEX 01 (\d+):(\d+):(\d+)', line)
    if m: starts[cur] = (int(m.group(1)) * 60 + int(m.group(2))) * 75 + int(m.group(3)) + 150
def bcd(b): return (b >> 4) * 10 + (b & 15)
def track_at(a):
    for t in sorted(starts):
        if starts[t] - 2 <= a < starts.get(t + 1, 10 ** 9): return t
def envl(path):
    x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                                     capture_output=True).stdout, np.int16).astype(float)
    n = len(x) // 80; return np.log1p(np.sqrt((x[:n * 80].reshape(n, 80) ** 2).mean(axis=1)))     # 100 Hz

idx = {}
for f in sorted(glob.glob(os.path.join(REC, 's*.json'))):
    if f.endswith('index.json'): continue
    r = json.load(open(f))
    idx[str(r['sector'])] = dict(frames=r['frames'], events=[['play', p[0], p[1]] for p in r['plays']], next=r['end'])
json.dump(idx, open(os.path.join(REC, 'index.json'), 'w'), indent=0)

only = {int(a) for a in sys.argv[1:]}
for sec in sorted(int(k) for k in idx):
    if only and sec not in only: continue
    rec = os.path.join(REC, 's%d.mp4' % sec)
    if not os.path.exists(rec): continue
    er = None
    for ev in idx[str(sec)]['events']:
        z = bytes.fromhex(ev[2])
        if z[3] != 0x40: continue
        a = (bcd(z[0]) * 60 + bcd(z[1])) * 75 + bcd(z[2])
        t = track_at(a)
        if t is None or not os.path.exists(MP3 % t): continue
        out = os.path.join(OUT, 's%d_t%d.json' % (sec, t))
        if os.path.exists(out): continue
        r = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(P, 'tools', 'cutlist.py'), rec, out, MP3 % t],
                           capture_output=True, text=True)
        if not os.path.exists(out): print(sec, t, 'cutlist failed', r.stderr[-300:]); continue
        d = json.load(open(out))
        d['corr_audio_start'] = d['audio_start']; d['events_base'] = d['audio_start']
        play_at = ev[1] / d['fps']
        prior = play_at + LAG - (a - starts[t]) / 75
        if er is None: er = envl(rec)
        et = envl(MP3 % t)
        # the track's first 10 s against the recording from the CD_PLAY estimate on (CD seek time adds 0-1.5 s)
        best = (-2, prior)
        for k in range(int((prior - 0.3) * 100), int((prior + 1.8) * 100)):
            n = min(1000, len(et), len(er) - k)
            if k < 0 or n < 200: continue
            x = er[k:k + n] - er[k:k + n].mean(); y = et[:n] - et[:n].mean()
            c = float(x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9))
            if c > best[0]: best = (c, k / 100)
        c, a0 = best
        g = d['corr_audio_start']
        if c >= 0.6: note = 'match %.2f' % c
        elif (d.get('corr') or 0) >= 0.5 and abs(g - prior) < 1: a0 = g; note = 'weak local match %.2f - first correlation agrees' % c
        else: a0 = prior; note = 'weak match %.2f - using the CD_PLAY estimate' % c
        shift = d['events_base'] - a0
        for e in d['events']:
            for key in ('start', 'end', 'at'):
                if key in e: e[key] = round(e[key] + shift, 3)
            if 'full' in e: e['full'] = [round(v + shift, 3) for v in e['full']]
        d['events_base'] = a0; d['audio_start'] = round(a0, 3); d['align'] = note; d['prior'] = round(prior, 3)
        json.dump(d, open(out, 'w'))
        print(sec, t, 'audio_start %.2f (CD_PLAY estimate %.2f) %s, blacks %d' % (
            a0, prior, note, sum(1 for e in d['events'] if e['kind'] == 'black')), flush=True)
