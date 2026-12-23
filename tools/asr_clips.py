r"""Re-listen to short clips with large-v3 (beam 10, no VAD, names prompt). ONE ASR job at a time (user rule).
usage: asr_clips.py track:start:end ..."""
import os, sys, glob, site, subprocess
for sp in site.getsitepackages():
    for b in glob.glob(os.path.join(sp, 'nvidia', '*', 'bin')): os.add_dll_directory(b); os.environ['PATH'] = b + os.pathsep + os.environ['PATH']
import numpy as np
from faster_whisper import WhisperModel
P = 'らんま1/2。早乙女乱馬、早乙女玄馬、天道あかね、天道なびき、天道かすみ、天道早雲、響良牙、九能帯刀、シャンプー、おばば、東風先生、呪泉郷、女傑族、風林館高校、許婚、婿殿、道場破り。'
D = os.environ.get('CLIPDIR') or os.path.join(os.path.dirname(__file__), '..', 'voice_clips', 'r1')
PRE = os.environ.get('CLIPPRE', 'track')
if os.environ.get('CLIPPROMPT'): P = os.environ['CLIPPROMPT']
m = WhisperModel('large-v3', device='cuda', compute_type='float16')
for arg in sys.argv[1:]:
    t, a, b = arg.split(':'); a = float(a); b = float(b)
    au = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(a), '-t', str(b - a), '-i', os.path.join(D, PRE + '%02d.mp3' % int(t)),
                                       '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout, np.float32)
    for temp in (0.0, 0.4):
        s, _ = m.transcribe(au, language='ja', beam_size=10, vad_filter=False, condition_on_previous_text=False,
                            initial_prompt=P, temperature=temp)
        print(arg, 'T%.1f' % temp, ' | '.join('%.2f %s' % (x.start + a, x.text.strip()) for x in s), flush=True)
