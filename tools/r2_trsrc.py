"""Game 2: translation worksheet work/r2_tr_src.txt - each message split into the segments r2_en expects
(one English line per segment), with the speaker (English name) and the Japanese text of the segment."""
import os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r2_script, r2_en, r2_text
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def segments_text(toks):
    """Japanese text of each segment (same split as r2_en.jp_pages)."""
    segs = r2_en.jp_pages(toks)
    texts = []; cur = []; i = 0; k = 0
    # re-walk: collect text between segment boundaries
    out = [''] * len(segs); si = 0
    while i < len(toks):
        t = toks[i]
        if t[0] == 'c' and t[1] == 0x05: si += 1; i += 1; continue
        if t[0] == 'c' and t[1] == 0x01 and t[2] != 0x0F:
            j = i + 1; nm = ''
            while j < len(toks) and toks[j][0] == 't': nm += toks[j][1]; j += 1
            if j + 1 < len(toks) and toks[j] == ('c', 0x01, 0x0F) and toks[j + 1] == ('t', '「') and nm:
                if out[si]: si += 1
                i = j + 2; continue
        if t[0] == 't' and t[1] != '」': out[si] += t[1]
        i += 1
    return segs, out


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    S = r2_script.collect(D)
    with open(os.path.join(P, 'work', 'r2_tr_src.txt'), 'w', encoding='utf8') as f:
        for name in sorted(S, key=r2_script.key):
            toks = S[name][0][1]
            segs, txt = segments_text(toks)
            f.write('#%s\n' % name)
            for (sep, spk, col, tr), t in zip(segs, txt):
                f.write('  %s%s: %s\n' % ('[page] ' if sep == 'page' else '', r2_en.NAMES.get(spk, spk) if spk else '-', t))
    print('ok')
