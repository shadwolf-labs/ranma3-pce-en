"""Game 2 (Toraware no Hanayome): script text encoding (from the window routine $59CB / $6038 / jump table $5A4B).
Bytes:
  00            end of message
  01 xx         colour (palette of following cells; names use 07 Ranma, 0B Akane ..., text 0F)
  02            toggle $3302          03 xx   wait xx*16 frames          04  wait for a key
  05            clear the window (new page, cursor home)                   06  new line (pages after the last line)
  07            draw $339D blanks     08/09   nothing (English mode switch in our engine: 08)
  0A xx         hanging indent of continuation lines (cells)               0B  wait for the voice (ADPCM) to end
  0C            (window reset)        0E xx   number from variable xx    0D/0F  never used (BRK)
  10-19         full-width digits    1A 、 1B 。 1C ？ 1D ！ 1E 「 1F 」
  20-72         hiragana (SJIS 829F + b - 20)          81-9F xx  SJIS 2 bytes (kanji, punctuation)
  A0-FF         katakana (SJIS 8340 + b - A0)
Labels: '#ggg_nn' 00 before each message body.
usage: r2_text.py <first sector> [sectors=1]"""
import os, sys
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARG = {0x01, 0x03, 0x0A, 0x0E}
PUNCT = {**{0x10 + k: '０１２３４５６７８９'[k] for k in range(10)},
         0x1A: '、', 0x1B: '。', 0x1C: '？', 0x1D: '！', 0x1E: '「', 0x1F: '」'}


def char(b, i):
    """-> (text, length) of the character at b[i] (>= 0x10)."""
    c = b[i]
    if c in PUNCT: return PUNCT[c], 1
    if 0x20 <= c <= 0x72: return bytes([0x82, 0x9F + c - 0x20]).decode('shift_jis'), 1
    if c >= 0xA0:
        try: return bytes([0x83, 0x40 + c - 0xA0]).decode('shift_jis'), 1
        except UnicodeDecodeError: return '{%02x}' % c, 1
    if 0x81 <= c < 0xA0:
        try: return bytes(b[i:i + 2]).decode('shift_jis'), 2
        except UnicodeDecodeError: return '{%02x%02x}' % (c, b[i + 1]), 2
    return '{%02x}' % c, 1


def tokens(b, i):
    """Tokens of the message body at b[i] up to its 00: ('c', code, arg) / ('t', text). Returns (list, end)."""
    out = []
    while b[i] != 0:
        c = b[i]
        if c < 0x10:
            if c in ARG: out.append(('c', c, b[i + 1])); i += 2
            else: out.append(('c', c, None)); i += 1
            continue
        t, n = char(b, i); out.append(('t', t)); i += n
    return out, i


def show(toks):
    s = []
    for t in toks:
        if t[0] == 't': s.append(t[1])
        elif t[1] == 0x06: s.append('\n    ')
        else: s.append('{%02x}' % t[1] + ('{%02x}' % t[2] if t[2] is not None else ''))
    return ''.join(s)


def decode(b, i=0, end=None):
    """Text of all labelled messages in b[i:end] (for browsing a sector)."""
    end = len(b) if end is None else end
    out = []
    while i < end:
        j = b.find(b'#', i, end)
        if j < 0: break
        k = b.find(b'\x00', j, end)
        if k < 0 or k - j > 9 or b'_' not in b[j:k]: i = j + 1; continue
        toks, e = tokens(b, k + 1)
        out.append(b[j:k].decode('ascii', 'replace') + ' ' + show(toks)); i = e + 1
    return '\n'.join(out)


if __name__ == '__main__':
    D = open(os.path.join(P, 'work', 'r2_data.bin'), 'rb').read()
    s = int(sys.argv[1]); n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    print(decode(D, s * 2048, (s + n) * 2048))
