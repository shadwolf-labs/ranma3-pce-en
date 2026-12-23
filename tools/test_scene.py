"""Test subtitled scenes on a BUILT disc, each in a fresh run from a jump state made with that disc.
  test_scene.py <built dir> mkstate          boot the built disc, stop at the loader entry for scene 1, save
                                            <built dir>/jump.state (states only load with the same disc image)
  test_scene.py <built dir> <out dir> sec...  for each scene: load the state, point the loader at the scene,
                                            record until the next program load; log PLAY/SHOW/HIDE frames;
                                            a screenshot 4 frames after each SHOW; <out>/s<sec>.mp4, log json
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, text, frames, mem, shot, press
import r1_engine
from r1_patch import SCENES

JPBIOS = r'C:\Users\you\Downloads\Geargrafx-1.8.7-desktop-windows-x64\[BIOS] Super CD-ROM System (Japan) (v3.0).pce'


def status(g): return json.loads(text(g.call('debug_get_status')))


def start(built):
    g = GG()
    g.call('load_bios', file_path=JPBIOS, type='syscard')
    g.call('load_media', file_path=os.path.join(built, 'Ranma 1-2 (Japan).cue'))
    g.call('debug_pause')
    return g


def mkstate(built):
    g = start(built)
    try:
        g.call('set_breakpoint', address='2616', execute=True)
        f = 0
        while f < 60 * 300:
            frames(g, 60); f += 60
            st = status(g)
            if st.get('at_breakpoint'):
                zp = mem(g, 1, 0xF8, 8)
                print('loader call', zp.hex(), 'at frame', f, flush=True)
                if zp[5] == 0x14 and zp[6] == 0x22:
                    g.call('save_state_file', file_path=os.path.join(built, 'jump.state')); print('saved'); return True
                g.call('debug_step_into'); frames(g, 1); f += 1
                continue
            if f % 240 < 60: press(g, 'run', hold=6, after=1); f += 7
        print('scene 1 load not reached'); return False
    finally:
        g.close()


def run(built, out, secs, maxf=60 * 200):
    lf = os.path.join(built, 'engine_labels.json')       # the labels of the engine IN that build
    J = json.load(open(lf))
    os.makedirs(out, exist_ok=True)
    for sec in secs:
        L = J['resident']; B = J['banked'] if sec in J['banked_scenes'] else L   # banked body: SHOW/HIDE at $Axxx
        names = {L['BOOT']: 'BOOT', B['SHOW']: 'SHOW', B['HIDE']: 'HIDE', L['PLY']: 'PLAY', 0x2616: 'LOADER'}
        g = start(built)
        try:
            r = text(g.call('load_state_file', file_path=os.path.join(built, 'jump.state')))
            if 'error' in r: print(sec, 'state load failed', r); return
            cnt = SCENES[sec]
            g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in [cnt, 0, 0x80, 0x62, 0, sec >> 8, sec & 255, 2]))
            g.call('remove_breakpoint', address='2616')
            for a in names:
                if a != 0x2616: g.call('set_breakpoint', address='%04X' % a, execute=True)
            g.call('start_video_recording', file_path=os.path.join(out, 's%d.mp4' % sec))
            f = 0; log = []; armed = False; done = False
            while f < maxf and not done:
                frames(g, 30); f += 30
                if not armed and f > 120:
                    g.call('set_breakpoint', address='2616', execute=True); armed = True
                st = status(g)
                while st.get('at_breakpoint'):
                    pc = int(st['pc'], 16); name = names.get(pc, hex(pc))
                    if name == 'LOADER': done = True; break
                    v = mem(g, 0, L['ELL'] - 0x2000, 2); el = v[0] | v[1] << 8
                    if el & 0x8000: el -= 0x10000
                    log.append((f, name, el)); print(sec, f, name, 'EL', el, flush=True)
                    g.call('debug_step_into'); frames(g, 1); f += 1
                    if name == 'SHOW':
                        frames(g, 4); f += 4; shot(g, os.path.join(out, 's%d_%05d.png' % (sec, f)))
                    st = status(g)
            g.call('stop_video_recording')
            json.dump(log, open(os.path.join(out, 's%d.json' % sec), 'w'))
            print(sec, 'done after', f, 'frames,', sum(1 for x in log if x[1] == 'SHOW'), 'cards shown', flush=True)
        finally:
            g.close()


if __name__ == '__main__':
    built = os.path.abspath(sys.argv[1])
    if sys.argv[2] == 'mkstate': mkstate(built)
    else: run(built, os.path.abspath(sys.argv[2]), [int(x) for x in sys.argv[3:]])
