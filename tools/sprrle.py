"""Plane RLE used for sprite patterns (resident decompressor $496F/$49E7).
For each plane p (0..planes-1): the stream fills 16 words (32 bytes, low/high alternating) of plane p of
each of `cells` consecutive 64-word sprite cells. Control byte c: c < $80 -> c literal bytes;
c >= $80 -> next byte repeated (c & $7F) times. Runs continue across cells."""
def decode(src, pos, cells, planes=4):
    words = [0] * (cells * 64); start = pos
    for p in range(planes):
        out = bytearray(); n = cells * 32
        while len(out) < n:
            c = src[pos]; pos += 1
            if c & 0x80: out += bytes([src[pos]]) * (c & 0x7F); pos += 1
            else: out += src[pos:pos + c]; pos += c
        out = out[:n]
        for cell in range(cells):
            for k in range(16):
                words[cell * 64 + p * 16 + k] = out[cell * 32 + 2 * k] | out[cell * 32 + 2 * k + 1] << 8
    return words, pos - start

def encode(words, cells, planes=4):
    from rlecore import encode_stream
    res = bytearray()
    for p in range(planes):
        data = bytearray()
        for cell in range(cells):
            for k in range(16):
                w = words[cell * 64 + p * 16 + k]; data += bytes([w & 0xFF, w >> 8])
        res += encode_stream(bytes(data))
    return bytes(res)
