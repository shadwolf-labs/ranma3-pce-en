"""Game 3: the small "らんま½" logo of the between-chapter cards (programs 9474, 9634, 9762, ...) -> "Ranma½".
It is the same 4 sprites of 32x64 (4096 bytes, VRAM word $0800 in 9474) as game 1's bonus screens, byte for byte,
so the English block is the one tools/r1_eyelogo.py draws from game 1's 9474 dump.
Copies on game 3's disc: 8 exact; one older draft (25 bytes differ, inside the kana) at 9608+1683, replaced whole;
and one where only sprites 2-4 are the logo (sprite 1 is other data) ending in 9641: only those 3 sprites change.
build(D0) -> (patches [(disc offset, bytes)], report line)"""
import os, sys, re
sys.path.insert(0, os.path.dirname(__file__))
import r1_eyelogo as E

DRAFT = 9608 * 2048 + 1683
PART = 9640 * 2048 + 2024             # start of sprite 2 of the partial copy


def build(D0):
    old = open(E.SRCS[0], 'rb').read()[E.VADDR:E.VADDR + 4096]
    new = E.img_to_cells(E.draw(E.cells_to_img(old)))
    offs = [m.start() for m in re.finditer(re.escape(old), D0)]
    assert [o // 2048 for o in offs] == [7906, 8786, 9506, 9552, 9666, 9730, 9776, 9922], offs
    pt = [(o, new) for o in offs]
    d = D0[DRAFT:DRAFT + 4096]
    assert d[1024:] == old[1024:] and sum(a != b for a, b in zip(d, old)) == 25, 'draft copy changed'
    pt.append((DRAFT, new))
    assert D0[PART:PART + 3072] == old[1024:], 'partial copy changed'
    pt.append((PART, new[1024:]))
    return pt, 'chapter-card logo "Ranma": %d copies (8 exact, 1 draft, 1 partial)' % len(pt)


if __name__ == '__main__':
    import rgame
    pt, line = build(open(rgame.DATA, 'rb').read()); print(line)
