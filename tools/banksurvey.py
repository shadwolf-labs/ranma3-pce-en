"""Which CD RAM banks a cutscene READS (ORIGINAL disc, own Geargrafx instance; jump like vsurvey.py): read-range
breakpoints over banks 1-7 (CD RAM), from the scene's own load to the next program load. A bank the scene never
reads (and never loads into: adsurvey.py) is safe for subtitle data. -> work/banksurvey.json {sec: {read: [banks], ...}}
usage: banksurvey.py [sector ...]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
from gg import GG, BIOS, text, frames, mem
from vsurvey_sc import SC
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT = os.path.join(P, 'work', 'banksurvey.json')
res = json.load(open(OUT)) if os.path.exists(OUT) else {}
g = GG(); g.call('load_bios', file_path=BIOS, type='syscard')
g.call('load_media', file_path=os.path.join(P, r'work\orig\Ranma 1-2 (Japan).cue'))
import re
def effective(line, mpr):
    """banks (MPR values) the traced instruction reads; None if unknown"""
    m = re.search(r'A:(\w\w) X:(\w\w) Y:(\w\w) S:\w\w\s+\S+\s+(\w+)\s*([^ ]*)', line)
    if not m: return None
    X = int(m.group(2), 16); Y = int(m.group(3), 16); op = m.group(4); arg = m.group(5)
    def zpw(z):
        b = mem(g, 1, z, 2); return b[0] | b[1] << 8
    def bank(a): return mpr[(a & 0xFFFF) >> 13]
    try:
        if op in ('TII', 'TIN', 'TDD', 'TIA', 'TAI'):
            return [bank(int(arg.split(',')[0].lstrip('$'), 16))]
        mm = re.fullmatch(r'\(\$(\w\w)\),Y', arg)
        if mm: return [bank(zpw(int(mm.group(1), 16)) + Y)]
        mm = re.fullmatch(r'\(\$(\w\w)\)', arg)
        if mm: return [bank(zpw(int(mm.group(1), 16)))]
        mm = re.fullmatch(r'\(\$(\w\w),X\)', arg)
        if mm: return [bank(zpw((int(mm.group(1), 16) + X) & 0xFF))]
        mm = re.fullmatch(r'\$(\w\w\w\w)(,X|,Y)?', arg)
        if mm:
            a = int(mm.group(1), 16) + (X if mm.group(2) == ',X' else Y if mm.group(2) == ',Y' else 0)
            return [bank(a)]
    except Exception:
        return None
    return None
def st(): return json.loads(text(g.call('debug_get_status')))
for sec in [int(a) for a in sys.argv[1:]] or sorted(SC):
    if str(sec) in res: continue
    cnt = SC[sec]
    g.call('debug_pause')
    g.call('load_state_file', file_path=os.path.join(P, r'captures\jump_base.state'))
    b = [cnt, 0, 0x80, 0x62, 0, (sec >> 8) & 255, sec & 255, 2]
    g.call('write_memory', area=1, offset='F8', bytes=' '.join('%02X' % x for x in b))
    g.call('write_memory', area=0, offset='69D', bytes='00 %02X %02X %02X' % ((sec >> 8) & 255, sec & 255, cnt))
    g.call('set_breakpoint', address='E009', execute=True)
    prog = set(range((cnt * 2048 + 8191) // 8192))
    armed = [k for k in range(1, 8) if k not in prog]
    for k in armed:
        g.call('set_breakpoint_range', start_address='%X' % (k * 8192), end_address='%X' % (k * 8192 + 8191), memory_area='cd_ram', read=True)
    g.call('set_trace_log', enabled=True, filters=['cpu.instructions'], memory_size='100K')
    f = 0; read = {}; end = False; unknown = []
    while f < 60 * 300 and not end and armed:
        frames(g, 30); f += 30
        s = st()
        while s.get('at_breakpoint'):
            pc = int(s['pc'], 16)
            if pc == 0xE009:
                z = mem(g, 1, 0xF8, 8)
                if z[7] == 2 and z[2] == 0x80 and (z[4] << 16 | z[5] << 8 | z[6]) != sec: end = True; break
            else:
                c = json.loads(text(g.call('get_huc6280_status')))
                mpr = [int(m['value'], 16) for m in c['MPR']]
                lines = json.loads(text(g.call('get_trace_log', count=10)))['lines']
                banks = None; used = ''
                for ln in reversed(lines):
                    ea = effective(ln, mpr)
                    if ea and any(0x81 + 0 <= b <= 0x87 and (b - 0x80) in armed for b in ea):
                        banks = [b - 0x80 for b in ea if 0x81 <= b <= 0x87]; used = ln; break
                if banks is None:                     # can't tell: every armed bank mapped right now counts as read
                    banks = [m - 0x80 for m in mpr if 0x81 <= m <= 0x87]; unknown.append((f, ' || '.join(l[40:].strip() for l in lines[-10:])))
                for k in banks:
                    if k in armed:
                        armed.remove(k); read[k] = (f, used or (lines[-1] if lines else ''))
                        g.call('remove_breakpoint', address='%X' % (k * 8192), end_address='%X' % (k * 8192 + 8191), memory_area='cd_ram')
                        print(sec, 'bank %d read at frame %d:' % (k, f), read[k][1][40:].strip(), flush=True)
            g.call('debug_step_into'); frames(g, 1); f += 1; s = st()
    g.call('set_trace_log', enabled=False)
    res[str(sec)] = dict(read=sorted(read), detail={str(k): v for k, v in read.items()}, unknown=unknown[:10], frames=f, ended=end or not armed)
    json.dump(res, open(OUT, 'w'))
    g.call('remove_breakpoint', address='E009')
    for k in armed:
        g.call('remove_breakpoint', address='%X' % (k * 8192), end_address='%X' % (k * 8192 + 8191), memory_area='cd_ram')
g.close()
