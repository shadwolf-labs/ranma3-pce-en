"""Cut / black-screen list of a recording (Geargrafx mp4, ~59.83 fps).
Per frame: mean luma and difference to the previous frame (64x56 grey thumbnails).
Black = mean luma < 6 for >= 1 frame; cut = difference > 25 between two non-black frames.
Times are in seconds from the first frame of the recording, and also relative to the audio start
(first audio sample louder than -50 dB) - that is the CD_PLAY start of the track.
usage: cutlist.py <rec.mp4> [json out] [track.mp3]   (with the track: times are track times, by audio alignment)"""
import sys, subprocess, json, numpy as np
f = sys.argv[1]
W, H = 64, 56
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-vf', 'scale=%d:%d,format=gray' % (W, H), '-f', 'rawvideo', '-'],
                     capture_output=True, check=True).stdout
v = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.int16)
rate = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=r_frame_rate', '-of', 'csv=p=0', f],
                      capture_output=True, text=True).stdout.strip().split('/')
fps = float(rate[0]) / float(rate[1])
au = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                                  capture_output=True).stdout, np.int16).astype(float)
env = np.sqrt(np.convolve(au ** 2, np.ones(80) / 80, 'same')) if len(au) else np.zeros(1)
loud = np.nonzero(env > 32768 * 10 ** (-50 / 20))[0]
a0 = loud[0] / 8000 if len(loud) else 0.0
corr = None
if len(sys.argv) > 3:   # align: offset of the track's start inside the recording (100 Hz envelopes, FFT xcorr)
    tr = np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', sys.argv[3], '-ac', '1', '-ar', '8000', '-f', 's16le', '-'],
                                      capture_output=True).stdout, np.int16).astype(float)
    def envl(x): n = len(x) // 80; return np.log1p(np.sqrt((x[:n * 80].reshape(n, 80) ** 2).mean(axis=1)))
    er, et = envl(au), envl(tr)[:3000]
    er = er - er.mean(); et = et - et.mean(); L = 1 << int(np.ceil(np.log2(len(er) + len(et))))
    c = np.fft.irfft(np.fft.rfft(er, L) * np.conj(np.fft.rfft(et, L)), L)[:len(er)]
    k = int(np.argmax(c)); a0 = k / 100; corr = float(c[k] / (np.linalg.norm(er) * np.linalg.norm(et) + 1e-9))
mean = v.mean(axis=(1, 2)); diff = np.r_[0, np.abs(np.diff(v, axis=0)).mean(axis=(1, 2))]
black = mean < 6
ev = []; i = 0; n = len(v)
while i < n:
    if black[i]:
        j = i
        while j < n and black[j]: j += 1
        # widen over a fade: frames before getting steadily darker, frames after getting steadily brighter
        fi = i
        while fi > 0 and not black[fi - 1] and mean[fi - 1] > mean[fi] + 0.5 and diff[fi] < 25: fi -= 1
        fj = j
        while fj < n - 1 and mean[fj + 1] > mean[fj] + 0.5 and diff[fj + 1] < 25: fj += 1
        ev.append(dict(kind='black', start=round(float(fi / fps - a0), 3), end=round(float(fj / fps - a0), 3), frames=fj - fi,
                       full=[round(float(i / fps - a0), 3), round(float(j / fps - a0), 3)])); i = j
    else:
        if i and not black[i - 1] and diff[i] > 25: ev.append(dict(kind='cut', at=round(float(i / fps - a0), 3), diff=round(float(diff[i]), 1)))
        i += 1
res = dict(file=f, fps=fps, frames=n, audio_start=round(a0, 3), corr=corr, events=ev)
for e in ev: print(e)
print('frames', n, 'fps %.3f' % fps, 'track starts at %.3f s in the recording' % a0, 'corr', corr)
if len(sys.argv) > 2: json.dump(res, open(sys.argv[2], 'w'), indent=0)
