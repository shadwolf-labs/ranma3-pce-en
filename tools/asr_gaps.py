r"""Second large-v3 pass: speech regions (silero VAD) that the first pass left without text, transcribed
again without VAD and with a names prompt. ONE ASR job at a time (user rule).
usage: asr_gaps.py <mp3 folder> <first-pass json folder> <out.json>"""
import os, sys, glob, json, site, subprocess
for sp in site.getsitepackages():
    for b in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')): os.add_dll_directory(b); os.environ['PATH'] = b + os.pathsep + os.environ['PATH']
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.vad import get_speech_timestamps, VadOptions
P = 'らんま1/2。早乙女乱馬、早乙女玄馬、天道あかね、天道なびき、天道かすみ、天道早雲、響良牙、九能帯刀、シャンプー、おばば、東風先生、呪泉郷、女傑族、風林館高校、許婚、婿殿。'
src, first, outf = sys.argv[1:4]
m = WhisperModel('large-v3', device='cuda', compute_type='float16')
out = json.load(open(outf, encoding='utf-8')) if os.path.exists(outf) else {}
for f in sorted(glob.glob(os.path.join(src, '*.mp3'))):
    k = os.path.basename(f)[:-4]
    if k in out: continue
    au = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout, np.float32)
    segs = json.load(open(os.path.join(first, k + '.json'), encoding='utf-8'))
    sp = get_speech_timestamps(au, VadOptions(threshold=0.4, min_silence_duration_ms=400, speech_pad_ms=150))
    regions = [(s['start'] / 16000, s['end'] / 16000) for s in sp]
    gaps = []
    for a, b in regions:
        cov = sum(max(0, min(b, s['end']) - max(a, s['start'])) for s in segs)
        if (b - a) - cov > 0.6: gaps.append((a, b))
    res = []
    for a, b in gaps:
        t0 = max(0, a - 1.0); t1 = min(len(au) / 16000, b + 1.0)
        s, _ = m.transcribe(au[int(t0 * 16000):int(t1 * 16000)], language='ja', beam_size=5, vad_filter=False,
                            condition_on_previous_text=False, initial_prompt=P)
        res.append(dict(region='%.2f-%.2f' % (a, b), text=' | '.join('%.2f %s' % (x.start + t0, x.text.strip()) for x in s)))
    out[k] = dict(speech=['%.2f-%.2f' % r for r in regions], gaps=res)
    json.dump(out, open(outf, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(k, len(regions), len(gaps), flush=True)
