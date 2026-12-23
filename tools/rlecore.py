"""Smallest encoding of one plane stream for the game's RLE (literal block: 1+n bytes, n=1..127;
run: 2 bytes, 1..127 copies of one byte). Dynamic programming over the stream."""
def encode_stream(data):
    n = len(data); INF = 1 << 30
    cost = [INF] * (n + 1); cost[n] = 0; choice = [None] * (n + 1)
    run = [1] * n
    for i in range(n - 2, -1, -1):
        if data[i] == data[i + 1]: run[i] = min(127, run[i + 1] + 1)
    for i in range(n - 1, -1, -1):
        best = INF; ch = None
        r = run[i]
        for L in range(2, r + 1):                      # run of L (runs of 1 never beat literals)
            c = 2 + cost[i + L]
            if c < best: best = c; ch = ('R', L)
        for L in range(1, min(127, n - i) + 1):        # literal of L
            c = 1 + L + cost[i + L]
            if c < best: best = c; ch = ('L', L)
        cost[i] = best; choice[i] = ch
    out = bytearray(); i = 0
    while i < n:
        t, L = choice[i]
        if t == 'R': out += bytes([0x80 | L, data[i]])
        else: out += bytes([L]) + data[i:i + L]
        i += L
    return bytes(out)
