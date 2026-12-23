r"""Line-level pass: silero speech regions, each transcribed alone with large-v3 (beam 5, no VAD, names prompt).
Gives a timed line list per track (region start/end are the speech edges). ONE ASR job at a time (user rule).
Run with D:\claude\Uchuu Senkan Yamato\work\asr_env\Scripts\python.exe
usage: asr_regions.py <mp3 folder> <out.json> [track names ...]"""
import os, sys, glob, json, site, subprocess
for sp in site.getsitepackages():
    for b in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')): os.add_dll_directory(b); os.environ['PATH'] = b + os.pathsep + os.environ['PATH']
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.vad import get_speech_timestamps, VadOptions
P = ('らんま1/2。早乙女乱馬、早乙女玄馬、天道あかね、天道なびき、天道かすみ、天道早雲、響良牙、九能帯刀、九能小太刀、'
     '久遠寺右京、うっちゃん、シャンプー、ムース、おばば、八宝斉、校長、博打王キング、猫飯店、呪泉郷、許婚、婿殿、'
     '飛竜昇天破、惚れ薬、風林館高校、格闘新体操。')
src, outf = sys.argv[1], sys.argv[2]
only = set(sys.argv[3:])
m = WhisperModel('large-v3', device='cuda', compute_type='float16')
out = json.load(open(outf, encoding='utf-8')) if os.path.exists(outf) else {}
for f in sorted(glob.glob(os.path.join(src, '*.mp3'))):
    k = os.path.basename(f)[:-4]
    if k in out or (only and k not in only): continue
    au = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'],
                                      capture_output=True, check=True).stdout, np.float32)
    sp = get_speech_timestamps(au, VadOptions(threshold=0.45, min_silence_duration_ms=350, speech_pad_ms=100))
    res = []
    for s in sp:
        a, b = s['start'] / 16000, s['end'] / 16000
        t0 = max(0, a - 0.3); t1 = min(len(au) / 16000, b + 0.3)
        segs, _ = m.transcribe(au[int(t0 * 16000):int(t1 * 16000)], language='ja', beam_size=5, vad_filter=False,
                               condition_on_previous_text=False, initial_prompt=P)
        txt = ''.join(x.text.strip() for x in segs if x.no_speech_prob < 0.8)
        res.append([round(a, 2), round(b, 2), txt])
    out[k] = res
    json.dump(out, open(outf, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(k, len(res), flush=True)
