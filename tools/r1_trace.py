"""Recursive-descent code finder for a game-1 program loaded at $4000 (bank $80 upward, linear).
Follows JSR/JMP/BSR/branches/BBR/BBS; JMP (tbl,X) tables are followed while their entries point into the
program. Returns the set of instruction start addresses.  usage: r1_trace.py <sector> <count>"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from dis6280 import T, dis1

SIZES = dict(imp=1, acc=1, imm=2, zp=2, zpx=2, zpy=2, izx=2, izy=2, izp=2, rel=2, abs=3, abx=3, aby=3,
             ind=3, iax=3, zpr=3, tzp=3, tzx=3, tab=4, tax=4, blk=7)
END = {'RTS', 'RTI', 'BRK'}


def trace(prog, base=0x4000, entries=(0x4000,)):
    lim = base + len(prog)
    code = set(); todo = list(entries); bad = []
    def rd(a): return prog[a - base]
    while todo:
        pc = todo.pop()
        while base <= pc < lim and pc not in code:
            c = rd(pc)
            if c not in T: bad.append(pc); break
            mn, md = T[c]; n = SIZES[md]
            if pc + n > lim: break
            code.add(pc)
            arg = prog[pc - base + 1:pc - base + n]
            if md == 'rel':
                off = arg[0] - 256 if arg[0] > 127 else arg[0]; todo.append(pc + 2 + off)
                if mn == 'BRA': break
            elif md == 'zpr':
                off = arg[1] - 256 if arg[1] > 127 else arg[1]; todo.append(pc + 3 + off)
            elif mn in ('JSR', 'JMP') and md == 'abs':
                t = arg[0] | arg[1] << 8
                if base <= t < lim: todo.append(t)
                if mn == 'JMP': break
            elif mn == 'JMP' and md == 'iax':
                t = arg[0] | arg[1] << 8; k = 0
                while base <= t + k + 1 < lim:
                    e = rd(t + k) | rd(t + k + 1) << 8
                    if not (base <= e < lim): break
                    todo.append(e); k += 2
                break
            elif mn == 'JMP' and md == 'ind':
                break
            if mn in END: break
            pc += n
    return code, bad


def calls(prog, code, target, base=0x4000):
    """addresses of JSR target (opcode $20) that are traced instructions"""
    return sorted(a for a in code if prog[a - base] == 0x20 and (prog[a - base + 1] | prog[a - base + 2] << 8) == target)


if __name__ == '__main__':
    D = open(os.path.join(os.path.dirname(__file__), '..', 'work', 'r1_data.bin'), 'rb').read()
    s, c = int(sys.argv[1]), int(sys.argv[2])
    prog = D[s * 2048:(s + c) * 2048]
    code, bad = trace(prog)
    print('instructions', len(code), 'bad', [hex(x) for x in bad[:10]])
    for t in (0xE012, 0xE07B, 0xE09F):
        print(hex(t), [hex(x) for x in calls(prog, code, t)])
