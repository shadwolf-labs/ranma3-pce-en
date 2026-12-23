"""Re-align each cut file (work/cuts/s<sec>_t<track>.json): prior from the recording's CD_PLAY event
(play frame / fps + LAG - offset of the play start inside the track), then the best audio-envelope match within
+-WIN s of it. Event times (stored relative to audio_start) are shifted by the change.
Keeps the first correlation result as corr_audio_start. usage: fix_align.py"""
import os, json, re, glob, subprocess
import numpy as np
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
LAG = 57 / 59.826
WIN = 1.5
cue = open(os.path.join(P, 'work', 'orig', 'Ranma 1-2 (Japan).cue')).read()
starts = {}; cur = None
for line in cue.splitlines():
    m = re.match(r'\s*TRACK (\d+)', line)
    if m: cur = int(m.group(1))
    m = re.match(r'\s*INDEX 01 (\d+):(\d+):(\d+)', line)
    if m: starts[cur] = (int(m.group(1)) * 60 + int(m.group(2))) * 75 + int(m.group(3)) + 150
def bcd(b): return (b >> 4) * 10 + (b & 15)
def envl(path):
    x = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                                     capture_output=True).stdout, np.int16).astype(float)
    n = len(x) // 80; return np.log1p(np.sqrt((x[:n * 80].reshape(n, 80) ** 2).mean(axis=1)))     # 100 Hz
idx = json.load(open(os.path.join(P, 'captures', 'rec', 'index.json')))
cache = {}
for f in sorted(glob.glob(os.path.join(P, 'work', 'cuts', 's*_t*.json'))):
    sec, t = map(int, re.findall(r's(\d+)_t(\d+)', os.path.basename(f))[0])
    d = json.load(open(f))
    if 'corr_audio_start' not in d: d['corr_audio_start'] = d['audio_start']
    if 'events_base' not in d: d['events_base'] = d['corr_audio_start']     # audio_start the event times are relative to
    prior = None
    for ev in idx[str(sec)]['events']:
        if ev[0] != 'play': continue
        z = bytes.fromhex(ev[2])
        if z[3] != 0x40: continue
        a = (bcd(z[0]) * 60 + bcd(z[1])) * 75 + bcd(z[2])
        if starts[t] - 2 <= a < starts.get(t + 1, 10 ** 9):
            prior = ev[1] / d['fps'] + LAG - (a - starts[t]) / 75; play_at = ev[1] / d['fps']; break
    if prior is None: print(sec, t, 'no matching CD_PLAY - kept', d['audio_start']); continue
    rec = os.path.join(P, 'captures', 'rec', 's%d.mp4' % sec)
    if rec not in cache: cache[rec] = envl(rec)
    er = cache[rec]
    et = envl(os.path.join(P, 'voice_clips', 'r1', 'track%02d.mp3' % t))
    # compare 40 s of the recording from the play point with the track at the same time under each candidate
    r0 = int(play_at * 100) + 50; r1 = min(len(er), r0 + 4000)
    best = (-2, prior)
    for k in range(int((prior - WIN) * 100), int((prior + WIN) * 100) + 1):
        t0 = r0 - k; t1 = min(r1 - k, len(et)); e1 = t1 + k
        if t0 < 0 or e1 - r0 < 300: continue
        x = er[r0:e1] - er[r0:e1].mean(); y = et[t0:t1] - et[t0:t1].mean()
        c = float(x @ y / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9))
        if c > best[0]: best = (c, k / 100)
    c, a0 = best
    g = d['corr_audio_start']
    if c >= 0.6: note = 'match %.2f' % c
    elif (d.get('corr') or 0) >= 0.5 and abs(g - prior) < 1: a0 = g; note = 'weak local match %.2f - first correlation (%.2f) agrees with CD_PLAY' % (c, d['corr'])
    else: a0 = prior; note = 'weak match %.2f - using the CD_PLAY estimate' % c
    shift = d['events_base'] - a0
    for e in d['events']:
        for key in ('start', 'end', 'at'):
            if key in e: e[key] = round(e[key] + shift, 3)
        if 'full' in e: e['full'] = [round(v + shift, 3) for v in e['full']]
    d['events_base'] = a0; d['audio_start'] = round(a0, 3); d['align'] = note; d['prior'] = round(prior, 3)
    json.dump(d, open(f, 'w'))
    print(sec, t, 'audio_start %.2f (CD_PLAY estimate %.2f, first correlation %.2f) %s' % (a0, prior, d['corr_audio_start'], note), flush=True)
