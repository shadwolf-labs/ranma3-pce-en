"""Black/fade lists for every recorded scene, aligned to each voice track it plays -> work/cuts/s<sec>_t<track>.json
usage: cuts_all.py   (skips existing files)"""
import os, sys, json, subprocess
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
st = json.load(open(os.path.join(P, 'work', 'r1_scene_tracks.json')))
os.makedirs(os.path.join(P, 'work', 'cuts'), exist_ok=True)
for sec, sites in st.items():
    rec = os.path.join(P, 'captures', 'rec', 's%s.mp4' % sec)
    if not os.path.exists(rec): continue
    for t in sorted({e[2] - 1 for e in sites}):
        out = os.path.join(P, 'work', 'cuts', 's%s_t%d.json' % (sec, t))
        mp3 = os.path.join(P, 'voice_clips', 'r1', 'track%02d.mp3' % t)
        if os.path.exists(out) or not os.path.exists(mp3): continue
        r = subprocess.run([sys.executable, '-X', 'utf8', os.path.join(P, 'tools', 'cutlist.py'), rec, out, mp3], capture_output=True, text=True)
        d = json.load(open(out)) if os.path.exists(out) else {}
        print(sec, t, 'corr %.2f' % (d.get('corr') or 0), 'track starts %.2f s into the recording' % d.get('audio_start', -1),
              'blacks', sum(1 for e in d.get('events', []) if e['kind'] == 'black'), r.stderr[-200:], flush=True)
