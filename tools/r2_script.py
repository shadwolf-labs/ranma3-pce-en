"""Game 2: collect every labelled message of the data track. -> {name: [(offset, tokens), ...]} in disc order.
Writes work/r2_script_ja.txt (one entry per name; variants with other wording listed under it)."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r2_text
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def collect(D):
    out = {}
    for m in re.finditer(rb'#(\d{1,3})_(\d{1,3})\x00', D):
        toks, e = r2_text.tokens(D, m.end())
        out.setdefault(m.group(1).decode() + '_' + m.group(2).decode(), []).append((m.end(), toks))
    return out


def key(name):
    g, n = name.split('_'); return int(g), int(n)


def plain(toks): return ''.join(t[1] for t in toks if t[0] == 't')


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    S = collect(D)
    with open(os.path.join(P, 'work', 'r2_script_ja.txt'), 'w', encoding='utf8') as f:
        for name in sorted(S, key=key):
            vs = S[name]; seen = []
            for off, toks in vs:
                p = plain(toks)
                if p in seen: continue
                seen.append(p)
                f.write('%s%s @%X x%d\n    %s\n' % ('#' if len(seen) == 1 else '  variant ', name, off,
                        sum(1 for _, t in vs if plain(t) == p), r2_text.show(toks)))
    print(len(S), 'names,', sum(len(v) for v in S.values()), 'copies')
