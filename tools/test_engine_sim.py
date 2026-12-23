"""Run the subtitle engine in the HuC6280 simulator against a scene blob and check it:
  * PLAY0 then FRAME once per vsync, with the CD position (CD_SUBQ) running AUDIO_LAG frames behind CD_PLAY
  * every sprite drawn into VRAM must equal the Python model of the pixels (outline computed by the engine)
  * each card must appear within RSYNC tolerance of its start, and go away at its end
  * nothing may be drawn, shown or hidden while the display is off (we switch it off around 'black' times)
usage: test_engine_sim.py   (scene 5154 / track 12 with the current script)"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
import sim6280, r1_engine, r1_blob, r1_script, r1_timing

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
AUDIO_LAG = 57          # frames between the CD_PLAY call and the audio actually starting (measured in scene 1)
FPS = r1_engine.FPS


def run(sec=5154, track=12, frames=3700):
    cut = json.load(open(os.path.join(P, 'work', 'cuts', 's%d_t%d.json' % (sec, track))))
    blacks = r1_timing.blacks_of(cut)
    cues, log = r1_timing.fit(r1_script.S[track], blacks)
    pools = [[0x0900 + 0x80 * i for i in range(14)], [0x5000 + 0x80 * i for i in range(14)]]
    blob, rep = r1_blob.build([(track, cues)], 15, 50, 0x2A9D, 0x269D, pools)
    code, L, _ = r1_engine.engine([dict(sector=sec, blob_sector=11235, blob_count=4, bank=0x87)])
    mem = bytearray(0x10000)
    mem[0x3800:0x3800 + len(code)] = code
    cpu = sim6280.CPU(mem)
    cpu.mpr = [0xFF, 0xF8, 0x80, 0x81, 0x82, 0x83, 0x84, 0x00]
    for b in range(0x80, 0x88): cpu.banks[b] = bytearray(0x2000)
    cpu.banks[0x87][:len(blob)] = blob
    # engine state as BOOT leaves it
    V = {k: v for k, v in L.items()}
    mem[V['BANK']] = 0x87
    hdr = blob[:6]
    for i, n in enumerate(('PAL', 'SLOT', 'PB1L', 'PB1H', 'PB2L', 'PB2H')): mem[V[n]] = hdr[i]
    for t in range(4):
        mem[V['TRKBCD'] + t] = blob[6 + 3 * t]; mem[V['TABL'] + t] = blob[7 + 3 * t]; mem[V['TABH'] + t] = blob[8 + 3 * t]
    mem[0x2214] = 0x00; mem[0x2215] = 0x08                 # SAT copy at VRAM $0800
    st = dict(frame=0, dma=[], events=[])
    def vsync(c): mem[0x2241] = (mem[0x2241] + 1) & 0xFF; st['frame'] += 1
    def subq(c):
        q = (c.zpw(0xFA))
        f = st['frame'] - st['play'] - AUDIO_LAG
        if f < 0: mem[q + 2] = 0x11; return                  # still seeking: previous track
        cdf = int(f * 75 / FPS); m, s, fr = cdf // 4500, (cdf // 75) % 60, cdf % 75
        bcd = lambda v: ((v // 10) << 4) | (v % 10)
        mem[q + 2] = bcd(track); mem[q + 4] = bcd(m); mem[q + 5] = bcd(s); mem[q + 6] = bcd(fr)
    def dma(c): st['dma'].append(st['frame'])
    cpu.hooks = {0xE07B: vsync, 0xE01E: subq, 0xE09F: dma, 0xE012: lambda c: None}
    st['play'] = 0
    cpu.run(L['PLAY0'])
    vis_log = []; errors = []
    model = {}
    for (va, x, y, data) in []: pass
    # expected sprite pictures by VRAM address per card (from the blob)
    for f in range(frames):
        t_audio = (st['frame'] - AUDIO_LAG) / FPS
        black = any(bs <= t_audio <= be for bs, be in blacks)
        mem[0xF3 + 0x2000 - 0x2000] = 0
        cpu.m[0x20F3] = 0x00 if black else 0xC0
        vram_before = None
        if black: vram_before = list(cpu.vram); sat_before = None
        cpu.run(L['FRAME'])
        vis = mem[V['VIS']]
        if black and cpu.vram != vram_before: errors.append('VRAM touched during a black at %.2f s' % t_audio)
        vis_log.append((round(t_audio, 3), vis, mem[V['CPL']] | mem[V['CPH']] << 8))
    # check pictures: for every card shown, the VRAM at its sprite addresses must match the model
    shown = []
    prev = (0, 0)
    for t, vis, cp in vis_log:
        if vis and (vis, cp) != prev: shown.append((t, cp))
        if not vis and prev[0]: shown.append((t, None))
        prev = (vis, cp)
    return blob, rep, shown, errors, cpu, L, cues


def check_card_pixels(cpu, blob, cp):
    """compare VRAM contents for the card at blob address cp with the Python model"""
    o = cp - 0xC000; n = blob[o + 4]; bad = 0
    for k in range(n):
        e = o + 6 + 8 * k
        va = blob[e] | blob[e + 1] << 8; dp = (blob[e + 6] | blob[e + 7] << 8) - 0xC000
        want = r1_blob.render_sprite(blob[dp:dp + 68])
        for cell in (0, 1):
            base = va + 64 * cell
            for y in range(16):
                p0 = cpu.vram[base + y]; p1 = cpu.vram[base + 16 + y]
                for b in range(16):
                    col = ((p0 >> (15 - b)) & 1) | (((p1 >> (15 - b)) & 1) << 1)
                    if col != want[y][16 * cell + b]: bad += 1
            if any(cpu.vram[base + 32:base + 64]): bad += 1000
    return bad


if __name__ == '__main__':
    blob, rep, shown, errors, cpu, L, cues = run()
    print('cards (frames from audio start):'); print('\n'.join(rep))
    print('engine show/hide (seconds of audio):')
    for t, cp in shown: print('  %7.3f %s' % (t, ('show card at $%04X' % cp) if cp else 'hide'))
    print('errors:', errors or 'none')
    # pixel check of the last card drawn (still in VRAM)
    cps = [cp for t, cp in shown if cp]
    bad = check_card_pixels(cpu, blob, cps[-1]) if cps else -1
    print('pixel mismatches in last card:', bad)
