"""render the sprite layer of a VRAM/SAT/palette dump (game 3 cast pictures): returns rgb, mask, owner (sprite, cell, x, y)"""
import struct
import numpy as np


def spr_px(v, cell, cx, cy):
    """16x16 pixel indices of sprite cell (64 words: 4 planes x 16 rows)"""
    b = v[cell * 64:cell * 64 + 64]; out = np.zeros((16, 16), np.uint8)
    for r in range(16):
        p = [int(b[k * 16 + r]) for k in range(4)]
        for x in range(16):
            s = 15 - x
            out[r, x] = sum(((p[k] >> s) & 1) << k for k in range(4))
    return out


def render(v, sat, Pl, only=None):
    rgb = np.zeros((256, 256, 3), np.int32); mask = np.zeros((256, 256), bool)
    owner = {}
    for i in reversed(range(64)):
        if only is not None and i not in only: continue
        y, x, pt, at = struct.unpack('<4H', sat[i * 8:i * 8 + 8])
        if (y & 0x3FF) == 0: continue
        cw = 2 if at & 0x100 else 1; ch = {0: 1, 1: 2, 2: 4, 3: 4}[(at >> 12) & 3]
        base = (pt >> 1) & 0x3FF; pal = at & 15; fx = (at >> 11) & 1; fy = (at >> 15) & 1
        sx, sy = (x & 0x3FF) - 32, (y & 0x3FF) - 64
        for r in range(ch):
            for c in range(cw):
                cell = (base & ~(cw - 1) & ~((ch - 1) * 2)) + r * 2 + c
                px = spr_px(v, cell, 0, 0)
                if fx: px = px[:, ::-1]
                if fy: px = px[::-1]
                rr = (ch - 1 - r) if fy else r; cc = (cw - 1 - c) if fx else c
                for yy in range(16):
                    for xx in range(16):
                        k = int(px[yy, xx])
                        X, Y = sx + cc * 16 + xx, sy + rr * 16 + yy
                        if k and 0 <= X < 256 and 0 <= Y < 256:
                            rgb[Y, X] = Pl[256 + pal * 16 + k]; mask[Y, X] = True
                            owner[(X, Y)] = (i, cell, xx if not fx else 15 - xx, yy if not fy else 15 - yy)
    return rgb, mask, owner
