r"""Whisper large-v3 (faster-whisper, GPU) over every mp3 in a folder -> <out>/<name>.json (segments + word times).
Run with D:\claude\Uchuu Senkan Yamato\work\asr_env\Scripts\python.exe. ONE job at a time (user rule).
usage: asr_tracks.py <mp3 folder> <out folder> [model]"""
import os, sys, glob, json, site
for sp in site.getsitepackages():
    for b in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')): os.add_dll_directory(b); os.environ['PATH'] = b + os.pathsep + os.environ['PATH']
from faster_whisper import WhisperModel
import subprocess, numpy as np
def load(f): return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','1','-ar','16000','-f','f32le','-'],capture_output=True,check=True).stdout, np.float32)
src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
m = WhisperModel(sys.argv[3] if len(sys.argv) > 3 else 'large-v3', device='cuda', compute_type='float16')
for f in sorted(glob.glob(os.path.join(src, '*.mp3'))):
    name = os.path.basename(f)[:-4]; dst = os.path.join(out, name + '.json')
    if os.path.exists(dst): continue
    segs, info = m.transcribe(load(f), language='ja', word_timestamps=not os.environ.get('NOWORDS'), beam_size=5, condition_on_previous_text=False,
                              vad_filter=True, vad_parameters=dict(min_silence_duration_ms=300, speech_pad_ms=200))
    res = [dict(start=round(s.start, 2), end=round(s.end, 2), text=s.text, nsp=round(s.no_speech_prob, 2),
                words=[[round(w.start, 2), round(w.end, 2), w.word, round(w.probability, 2)] for w in (s.words or [])]) for s in segs]
    json.dump(res, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(name, len(res), flush=True)
