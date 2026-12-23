"""Print first-pass segments (with word-level splits at long pauses) and gap re-transcriptions for tracks.
usage: asr_view.py <first tr> <last tr>"""
import json, sys
g = json.load(open('work/asr/r1_gaps.json', encoding='utf-8'))
for t in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
    k = 'track%02d' % t
    s = json.load(open('work/asr/r1/%s.json' % k, encoding='utf-8'))
    print('==', k, 'speech:', ' '.join(g[k]['speech']))
    for x in s:
        w = x['words']; parts = []; cur = [w[0]] if w else []
        for a, b in zip(w, w[1:]):
            if b[0] - a[1] > 0.45: parts.append(cur); cur = [b]
            else: cur.append(b)
        if cur: parts.append(cur)
        for p in parts: print('  %6.2f-%6.2f %s' % (p[0][0], p[-1][1], ''.join(q[2] for q in p)))
    for x in g[k]['gaps']: print('  GAP', x['region'], x['text'])
