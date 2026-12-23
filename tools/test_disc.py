"""Play scene 1 (program 5154) from a BUILT disc in its own Geargrafx instance and record it.
Starts from the title-screen state of the original disc (captures/r1_op200.state), writes the new
title-variant loader into RAM at $2616 (exactly what the patched title program installs at boot), presses
RUN (= START) and lets the game load scene 1 through the hook. Logs: was BOOT reached, what the engine read,
PLAY/SHOW/HIDE calls with frame numbers; saves a video and screenshots at every card's middle.
usage: test_disc.py <built dir> <out dir> [frames]"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, shot, press
import r1_engine

P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
JPBIOS = r'C:\Users\you\Downloads\Geargrafx-1.8.7-desktop-windows-x64\[BIOS] Super CD-ROM System (Japan) (v3.0).pce'


def main(built, out, nframes=4200):
    out = os.path.abspath(out); built = os.path.abspath(built)
    os.makedirs(out, exist_ok=True)
    _, L, _ = r1_engine.engine([])
    code, _ = r1_engine.loader('title')
    g = GG()
    try:
        g.call('load_bios', file_path=JPBIOS, type='syscard')
        g.call('load_media', file_path=os.path.join(built, 'Ranma 1-2 (Japan).cue'))
        g.call('debug_pause')
        for a in (L['BOOT'], L['SHOW'], L['HIDE'], L['PLY']):
            g.call('set_breakpoint', address='%04X' % a, execute=True)
        # boot: RUN on the System Card screen, then RUN every 4 s (skips the opening, START on the title)
        # until the engine's BOOT runs for scene 1 (sector 5154 = $1422)
        f = 0; started = False
        while f < 60 * 240 and not started:
            frames(g, 60); f += 60
            st = json.loads(text(g.call('debug_get_status')))
            while st.get('at_breakpoint'):
                zp = mem(g, 1, 0xF8, 8)
                print('boot phase: breakpoint', st['pc'], 'ZP', zp.hex(), 'frame', f, flush=True)
                if int(st['pc'], 16) == L['BOOT']:
                    sv = mem(g, 0, 0x6A5, 3) + mem(g, 0, 0xFEC, 3) + mem(g, 0, 0xE39, 3)   # loaded sector (3 variants)
                    print('   loaded sector candidates', sv.hex(), flush=True)
                    if b'\x00\x14\x22' in (sv[0:3], sv[3:6], sv[6:9]): started = True
                g.call('debug_step_into'); frames(g, 1); f += 1
                st = json.loads(text(g.call('debug_get_status')))
                if started: break
            if not started and f % 240 < 60: press(g, 'run', hold=6, after=1); f += 7
        print('scene 1 started' if started else 'scene 1 NOT reached', 'after', f, 'frames', flush=True)
        if not started:
            shot(g, os.path.join(out, 'stuck.png')); return
        g.call('start_video_recording', file_path=os.path.join(out, 'scene1.mp4'))
        f = 0; log = []
        while f < nframes:
            frames(g, 30); f += 30
            st = json.loads(text(g.call('debug_get_status')))
            while st.get('at_breakpoint'):
                pc = int(st['pc'], 16)
                name = {0x2616: 'LOADER', L['BOOT']: 'BOOT', L['SHOW']: 'SHOW', L['HIDE']: 'HIDE', L['PLY']: 'PLAY'}.get(pc, hex(pc))
                v = mem(g, 0, L['ELL'] - 0x2000, 2); el = v[0] | v[1] << 8
                zp = mem(g, 1, 0xF8, 8).hex()
                log.append((f, name, el, zp)); print(f, name, 'EL', el, 'ZP F8-FF', zp, flush=True)
                if name == 'SHOW': shot(g, os.path.join(out, 'show_%05d.png' % f))
                g.call('debug_step_into'); frames(g, 1); f += 1
                if name == 'SHOW':
                    frames(g, 3); f += 3; shot(g, os.path.join(out, 'shown_%05d.png' % f))
                    import numpy as np
                    sat = np.frombuffer(mem(g, 6, 0, 0x200), '<u2').reshape(64, 4)
                    ours = [i for i in range(64) if (sat[i, 3] & 0x18F) == 0x18F]
                    vr = dict((str(k), v) for k, v in json.loads(text(g.call('get_huc6270_registers', vdc=1)))['registers'])
                    pal = np.frombuffer(mem(g, 8, 0, 0x400), '<u2')
                    print('   VCE sprite pal 15:', [hex(x) for x in pal[0x1F0:0x1F4]], flush=True)
                    v = np.frombuffer(mem(g, 4, 0, 0x10000), '<u2')
                    for i in ours[:3]:
                        e = sat[i]; pa = (int(e[2]) >> 1) << 6
                        print('     slot %d y %d x %d pat-vram %04X attr %04X cell nonzero words %d/%d' % (
                            i, int(e[0]) - 64, int(e[1]) - 32, pa, e[3], int((v[pa:pa + 128] != 0).sum()), 128), flush=True)
                    print('   after SHOW: our SAT entries', ours, 'VDC', vr, 'vars', mem(g, 0, L['VIS'] - 0x2000, 1).hex(),
                          'slot', mem(g, 0, L['SLOT'] - 0x2000, 1).hex(), flush=True)
                st = json.loads(text(g.call('debug_get_status')))
            if f % 600 < 30:
                try: shot(g, os.path.join(out, 'f_%05d.png' % f))
                except RuntimeError: print('no screenshot at', f)
        g.call('stop_video_recording')
        json.dump(log, open(os.path.join(out, 'log.json'), 'w'))
    finally:
        g.close()


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 4200)
