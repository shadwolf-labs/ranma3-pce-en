"""Game 2: English message encoder.

Translations live in text/r2_en.txt:
    #104_00
    Hey, Akane. What's this special assembly about, anyway?
    #104_07
    Ah!
    Wait for me!           <- one line per window page of the Japanese (the game clears the window between them:
                              code 05, usually after a voice wait 0B); the speaker of each comes from the Japanese
Within a line: ' / ' forces a line break; '...' is drawn as one ellipsis character.

Encoding of one message: 08 (English mode) + for each Japanese page: [speaker: 01 <its colour> 'Name:' 01 0F]
text wrapped to 32 letters a line (06 between lines; the game turns the page itself after 4 lines) + the page's
trailing control codes (voice wait 0B, key wait 04); pages joined by 05. Mid-text waits (03) and the Japanese
brackets are dropped."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIDTH = 32
PAGE_LINES = 4

NAMES = {'乱馬': 'Ranma', 'あかね': 'Akane', 'らんま': 'Ranma', 'シャンプー': 'Shampoo', 'コロン': 'Cologne',
         '良牙': 'Ryoga', '校長': 'Principal', '仮面の男': 'Masked Man', 'つばさ': 'Tsubasa', '小太刀': 'Kodachi',
         '九能': 'Kuno', '門番': 'Gatekeeper', 'おやじ': 'Genma', '三白帝': 'Sanpakutei', '早雲': 'Soun',
         '八宝斉': 'Happosai', 'かすみ': 'Kasumi', 'なびき': 'Nabiki', 'チンドン屋': 'Chindon Man',
         'Ｐちゃん': 'P-chan', 'チャーシュー': 'Charsiu', 'ムース': 'Mousse', '乱馬たち': 'Ranma & co.',
         '男の声': "Man's voice", '女の子たち': 'Girls'}


def jp_pages(toks):
    """Split the Japanese message into segments: a new one at each window clear (05) and at each speaker tag
    (01 cc name 01 0F 「). -> [(separator before it: None / 'page' / 'line', speaker JP or None, colour,
    trailing control codes)]"""
    segs = []
    cur = dict(sep=None, spk=None, col=None, toks=[])
    def close(sep):
        nonlocal cur
        segs.append(cur); cur = dict(sep=sep, spk=None, col=None, toks=[])
    i = 0
    while i < len(toks):
        t = toks[i]
        if t[0] == 'c' and t[1] == 0x05: close('page'); i += 1; continue
        if t[0] == 'c' and t[1] == 0x01 and t[2] != 0x0F:
            j = i + 1; nm = ''
            while j < len(toks) and toks[j][0] == 't': nm += toks[j][1]; j += 1
            if j + 1 < len(toks) and toks[j] == ('c', 0x01, 0x0F) and toks[j + 1] == ('t', '「') and nm:
                if any(x[0] == 't' for x in cur['toks']):
                    body = [x for x in cur['toks'] if not (x[0] == 'c' and x[1] in (0x03, 0x0A))]
                    nl = bool(body) and body[-1] == ('c', 0x06, None)
                    close('line' if nl else 'line')
                cur['spk'] = nm.replace('\u3000', ''); cur['col'] = t[2]
                i = j + 2; continue
        cur['toks'].append(t); i += 1
    segs.append(cur)
    out = []
    for sg in segs:
        trail = []
        for t in reversed(sg['toks']):
            if t[0] == 't': break
            if t[0] == 'c' and t[1] in (0x0B, 0x04, 0x0C): trail.insert(0, t[1])
        out.append((sg['sep'], sg['spk'], sg['col'], trail))
    return out


def wrap(text, first, width=WIDTH):
    """Word-wrap to `width` letters; the first line has `first` letters already used."""
    lines = []
    for part in text.split(' / '):
        words = part.split(' '); cur = ''; used = first if not lines else 0
        for w in words:
            cand = (cur + ' ' + w) if cur else w
            if used + len(cand) <= width: cur = cand; continue
            assert cur, ('word too long', w)
            lines.append(cur); cur = w; used = 0
        lines.append(cur); first = 0
    return lines


def encode(name, pages_en, toks):
    jp = jp_pages(toks)
    assert len(pages_en) == len(jp), (name, 'pages', len(pages_en), 'Japanese', len(jp))
    # lay out all segments as lines first: the button icon at the end of each page (4th line, last line before
    # a clear, last line) covers the right half of the line's last cell, so such lines get a blank there
    lines_all = []                       # [prefix bytes, text, page_end flag, separator before]
    for k, ((sep, spk, col, trail), en) in enumerate(zip(jp, pages_en)):
        en = en.replace('...', '\x7f').replace('\u2026', '\x7f')
        pre = b''; used = 0; lead = ''
        if spk is not None:
            assert spk in NAMES, (name, spk)
            tag = NAMES[spk] + ':'
            pre = bytes([0x01, col]) + tag.encode('ascii') + bytes([0x01, 0x0F])
            even = len(tag) % 2 == 0           # odd: the game pairs the colon with a blank; even: we add one
            used = len(tag) + (len(tag) % 2) + (1 if even else 0); lead = ' ' if even else ''
        ls = wrap(en, used, WIDTH - 1)
        for i, l in enumerate(ls):
            lines_all.append([pre if i == 0 else b'', (lead if i == 0 else '') + l, (used - len(lead)) if i == 0 else 0,
                              (sep if i == 0 else 'wrap'), trail if i == len(ls) - 1 else []])
    out = bytearray([0x08]); n = 0
    for k, (pre, txt, used, sep, trail) in enumerate(lines_all):
        if sep == 'page': out.append(0x05); n = 0
        elif sep in ('line', 'wrap'): out.append(0x06)
        n += 1
        nxt = lines_all[k + 1][3] if k + 1 < len(lines_all) else 'page'
        if (n % PAGE_LINES == 0 or nxt == 'page') and (used + len(txt)) % 2 == 0: txt += ' '
        b = txt.encode('ascii'); assert all(0x20 <= c <= 0x7F for c in b), txt
        assert used + len(b) <= WIDTH, (name, txt)
        out += pre + b + bytes(trail)
    out.append(0)
    return bytes(out)


def load(path=None):
    """text/r2_en.txt -> {name: [page texts]}"""
    path = path or os.path.join(P, 'text', 'r2_en.txt')
    out = {}; cur = None
    for ln in open(path, encoding='utf8'):
        ln = ln.rstrip('\n')
        if not ln.strip() or ln.startswith(';'): continue
        if ln.startswith('#'): cur = ln[1:].split()[0]; out[cur] = []; continue
        out[cur].append(ln.strip())
    return out


def build_all(S, tr):
    """S: r2_script.collect(); tr: load() -> ({(group, n): body}, report lines). Uses the first copy's pages."""
    msgs, rep = {}, []
    for name, pages in tr.items():
        if name not in S: rep.append('unknown message ' + name); continue
        toks = S[name][0][1]
        g, n = name.split('_')
        msgs[(int(g), int(n))] = encode(name, pages, toks)
    return msgs, rep
