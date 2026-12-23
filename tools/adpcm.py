"""OKI MSM5205 (PC Engine ADPCM) decoder."""
import numpy as np, struct
STEP = [16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,
        337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552]
ADJ = [-1,-1,-1,-1,2,4,6,8]
def decode(data, high_first=True):
    out = np.empty(len(data) * 2, dtype=np.int16); sig = 0; idx = 0; k = 0
    for b in data:
        for n in ((b >> 4, b & 15) if high_first else (b & 15, b >> 4)):
            st = STEP[idx]; diff = st >> 3
            if n & 1: diff += st >> 2
            if n & 2: diff += st >> 1
            if n & 4: diff += st
            sig = sig - diff if n & 8 else sig + diff
            sig = max(-2048, min(2047, sig))
            idx = max(0, min(48, idx + ADJ[n & 7]))
            out[k] = sig << 4; k += 1
    return out
def wav(path, pcm, rate):
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', 36 + 2 * len(pcm)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, rate * 2, 2, 16)
                + b'data' + struct.pack('<I', 2 * len(pcm)) + pcm.tobytes())
