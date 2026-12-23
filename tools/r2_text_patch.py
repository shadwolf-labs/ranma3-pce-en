"""Game 2: put English messages into the scene scripts (first version: in place, test lines only).
Message text syntax: plain ASCII; '\\n' = new line (code 06); {xx} = raw control byte; '...' -> one '…' char (7F).
English mode code 08 is put first. A message must not be longer than the Japanese one (in place): the rest is
filled with code 09 (a no-op in the game: its handler is an RTS)."""
import re

TEST = {
    '104_00': '{0a}{03}{01}{07}Ranma{01}{0f}: What\'s this\nassembly for?',
    '104_08': 'Up early, Ranma and Akane\nhurry off to school...',
}


def encode(s):
    out = bytearray([0x08])
    s = s.replace('...', '\x7f')
    i = 0
    while i < len(s):
        if s[i] == '{': out.append(int(s[i + 1:i + 3], 16)); i += 4; continue
        if s[i] == '\n': out.append(0x06); i += 1; continue
        c = ord(s[i]); assert 0x20 <= c <= 0x7F, s[i]; out.append(c); i += 1
    return bytes(out)


def body_end(D, i):
    """End (index of the 00 terminator) of the message body starting at i."""
    while D[i] != 0:
        b = D[i]
        if b in (0x01, 0x03, 0x0A, 0x0E): i += 2; continue
        if 0x81 <= b < 0xA0 or 0xE0 <= b < 0xF0: i += 2; continue
        i += 1
    return i


def apply(D, msgs=TEST):
    rep = []
    for name, en in msgs.items():
        hits = [m.end() for m in re.finditer(re.escape(b'#' + name.encode() + b'\x00'), D)]
        for s in hits:
            e = body_end(D, s)
            if D[e - 1] == 0x1F: e -= 1           # keep the closing bracket code? no: drop it (English quotes)
            new = encode(en)
            n = body_end(D, s) - s
            assert len(new) <= n, (name, len(new), n)
            D[s:s + n] = new + bytes([0x09]) * (n - len(new))
            rep.append('%s at %X: %d/%d bytes' % (name, s, len(new), n))
    return rep
