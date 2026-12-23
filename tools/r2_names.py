"""Game 2: the list-window strings (targets of Look/Talk/..., places, topics): 0-terminated Shift-JIS strings in
each script block's command section (before the messages, header word 1). The list builder ($565F) copies them
to $330D separated by code 0C. -> {string: count} and their positions."""
import os, re, sys, collections
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def blocks(D):
    out = []
    for s in range(len(D) // 2048):
        h = D[s * 2048:s * 2048 + 6]; w = [h[0] | h[1] << 8, h[2] | h[3] << 8, h[4] | h[5] << 8]
        o = s * 2048 + w[1] - 0xA000
        if 0xA006 < w[1] < 0xC000 and D[o:o + 1] == b'#' and w[0] < w[1]: out.append((s, w))
    return out


def strings(D):
    found = collections.OrderedDict()
    for s, w in blocks(D):
        a, e = s * 2048 + 6, s * 2048 + w[1] - 0xA000
        for m in re.finditer(rb'(?<=[\x00\xff])((?:[\x81-\x84\x88-\x9f][\x40-\xfc]){1,12})\x00', D[a:e]):
            try: t = m.group(1).decode('shift_jis')
            except UnicodeDecodeError: continue
            found.setdefault(t, []).append(a + m.start())
    return found


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    F = strings(D)
    print(len(blocks(D)), 'blocks,', len(F), 'strings')
    print(' / '.join('%s(%d)' % (k, len(v)) for k, v in F.items()))
