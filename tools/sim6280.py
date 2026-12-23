"""Minimal HuC6280 interpreter + VDC VRAM capture, enough to run the briefing pre-render."""
class CPU:
    def __init__(self, mem):
        self.m = mem; self.a = self.x = self.y = 0; self.s = 0xFF; self.pc = 0
        self.c = self.z = self.n = self.v = 0
        self.vram = [0] * 0x10000; self.vreg = 0; self.mawr = 0; self.vlatch = 0
        self.hooks = {}; self.steps = 0; self.trace = None
        self.mpr = [0xFF, 0xF8, 0, 0, 0, 0, 0, 0]; self.banks = {}   # bank -> bytearray(0x2000)
    # memory
    def _bank(self, a):
        b = self.banks.get(self.mpr[(a >> 13) & 7]) if 0x4000 <= a < 0xE000 else None
        return b
    def rd(self, a):
        a &= 0xFFFF
        if a < 0x0400 and self.mpr[0] == 0xFF:
            r = a & 3; m = getattr(self, 'marr', 0)
            if r == 2: return self.vram[m & 0x7FFF] & 0xFF
            if r == 3: v = self.vram[m & 0x7FFF] >> 8; self.marr = (m + 1) & 0xFFFF; return v
            return 0
        b = self._bank(a)
        return b[a & 0x1FFF] if b is not None else self.m[a]
    def wr(self, a, v):
        a &= 0xFFFF; v &= 0xFF
        if a < 0x0400:              # VDC
            r = a & 3
            if r == 0: self.vreg = v & 0x1F
            elif r == 2:
                if self.vreg == 0: self.mawr = (self.mawr & 0xFF00) | v
                elif self.vreg == 1: self.marr = (getattr(self, 'marr', 0) & 0xFF00) | v
                elif self.vreg == 2: self.vlatch = v
            elif r == 3:
                if self.vreg == 0: self.mawr = (self.mawr & 0xFF) | (v << 8)
                elif self.vreg == 1: self.marr = (getattr(self, 'marr', 0) & 0xFF) | (v << 8)
                elif self.vreg == 2:
                    self.vram[self.mawr] = self.vlatch | (v << 8); self.mawr = (self.mawr + 1) & 0xFFFF
            return
        b = self._bank(a)
        if b is not None: b[a & 0x1FFF] = v
        else: self.m[a] = v
    def rw(self, a): return self.rd(a) | (self.rd(a + 1) << 8)
    def zpw(self, z): return self.rd(0x2000 + (z & 0xFF)) | (self.rd(0x2000 + ((z + 1) & 0xFF)) << 8)
    def push(self, v): self.wr(0x2100 + self.s, v); self.s = (self.s - 1) & 0xFF
    def pop(self): self.s = (self.s + 1) & 0xFF; return self.rd(0x2100 + self.s)
    def nz(self, v): v &= 0xFF; self.z = int(v == 0); self.n = v >> 7; return v
    def fetch(self): v = self.rd(self.pc); self.pc = (self.pc + 1) & 0xFFFF; return v
    def fw(self): lo = self.fetch(); return lo | (self.fetch() << 8)
    def ea(self, md):
        if md == 'zp': return 0x2000 + self.fetch()
        if md == 'zpx': return 0x2000 + ((self.fetch() + self.x) & 0xFF)
        if md == 'zpy': return 0x2000 + ((self.fetch() + self.y) & 0xFF)
        if md == 'abs': return self.fw()
        if md == 'abx': return (self.fw() + self.x) & 0xFFFF
        if md == 'aby': return (self.fw() + self.y) & 0xFFFF
        if md == 'izp': return self.zpw(self.fetch())
        if md == 'izy': return (self.zpw(self.fetch()) + self.y) & 0xFFFF
        if md == 'izx': return self.zpw(self.fetch() + self.x)
        raise ValueError(md)
    def adc(self, v):
        r = self.a + v + self.c; self.v = int(((self.a ^ r) & (v ^ r) & 0x80) != 0)
        self.c = int(r > 0xFF); self.a = self.nz(r)
    def cmp(self, reg, v): r = reg - v; self.c = int(reg >= v); self.nz(r)
    def run(self, entry, sentinel=0xFFF0, limit=5_000_000):
        self.pc = entry; self.push((sentinel - 1) >> 8); self.push((sentinel - 1) & 0xFF)
        from dis6280 import T
        while self.pc != sentinel:
            self.steps += 1
            if self.steps > limit: raise RuntimeError('step limit, pc=%04X' % self.pc)
            if self.pc in self.hooks:
                self.hooks[self.pc](self); self.pc = (self.pop() | (self.pop() << 8)) + 1; continue
            pc0 = self.pc
            if self.trace: self.trace(self)
            o = self.fetch()
            if o not in T: raise RuntimeError('bad opcode %02X at %04X' % (o, pc0))
            mn, md = T[o]
            if mn in ('LDA', 'LDX', 'LDY'):
                v = self.fetch() if md == 'imm' else self.rd(self.ea(md))
                setattr(self, mn[2].lower(), self.nz(v))
            elif mn in ('STA', 'STX', 'STY', 'STZ'):
                ad = self.ea(md); self.wr(ad, 0 if mn == 'STZ' else getattr(self, mn[2].lower()))
            elif mn in ('ADC', 'SBC', 'CMP', 'CPX', 'CPY', 'AND', 'ORA', 'EOR', 'BIT'):
                v = self.fetch() if md == 'imm' else self.rd(self.ea(md))
                if mn == 'ADC': self.adc(v)
                elif mn == 'SBC': self.adc(v ^ 0xFF)
                elif mn == 'CMP': self.cmp(self.a, v)
                elif mn == 'CPX': self.cmp(self.x, v)
                elif mn == 'CPY': self.cmp(self.y, v)
                elif mn == 'AND': self.a = self.nz(self.a & v)
                elif mn == 'ORA': self.a = self.nz(self.a | v)
                elif mn == 'EOR': self.a = self.nz(self.a ^ v)
                else: self.z = int((self.a & v) == 0); self.n = v >> 7; self.v = (v >> 6) & 1
            elif mn in ('ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC'):
                if md == 'acc': v = self.a; ad = None
                else: ad = self.ea(md); v = self.rd(ad)
                if mn == 'ASL': self.c = v >> 7; v = v << 1
                elif mn == 'LSR': self.c = v & 1; v = v >> 1
                elif mn == 'ROL': c = self.c; self.c = v >> 7; v = (v << 1) | c
                elif mn == 'ROR': c = self.c; self.c = v & 1; v = (v >> 1) | (c << 7)
                elif mn == 'INC': v += 1
                else: v -= 1
                v = self.nz(v)
                if ad is None: self.a = v
                else: self.wr(ad, v)
            elif mn in ('INX', 'INY', 'DEX', 'DEY'):
                r = mn[2].lower(); d = 1 if mn[0] == 'I' else -1
                setattr(self, r, self.nz(getattr(self, r) + d))
            elif mn in ('TAX', 'TAY', 'TXA', 'TYA'):
                setattr(self, mn[2].lower(), self.nz(getattr(self, mn[1].lower())))
            elif mn in ('CLA', 'CLX', 'CLY'): setattr(self, mn[2].lower(), 0)
            elif mn == 'CLC': self.c = 0
            elif mn == 'SEC': self.c = 1
            elif mn in ('PHA', 'PHX', 'PHY'): self.push(getattr(self, mn[2].lower()))
            elif mn in ('PLA', 'PLX', 'PLY'): setattr(self, mn[2].lower(), self.nz(self.pop()))
            elif mn == 'JSR':
                t = self.fw(); r = (self.pc - 1) & 0xFFFF; self.push(r >> 8); self.push(r & 0xFF); self.pc = t
            elif mn == 'RTS': self.pc = ((self.pop() | (self.pop() << 8)) + 1) & 0xFFFF
            elif mn == 'JMP' and md == 'abs': self.pc = self.fw()
            elif mn == 'JMP' and md == 'ind': t = self.fw(); self.pc = self.rw(t)
            elif mn == 'BSR':
                off = self.fetch(); off = off - 256 if off > 127 else off
                r = (self.pc - 1) & 0xFFFF; self.push(r >> 8); self.push(r & 0xFF); self.pc = (self.pc + off) & 0xFFFF
            elif md == 'rel':
                off = self.fetch(); off = off - 256 if off > 127 else off
                cond = {'BRA': True, 'BEQ': self.z, 'BNE': not self.z, 'BCC': not self.c, 'BCS': self.c,
                        'BMI': self.n, 'BPL': not self.n, 'BVC': not self.v, 'BVS': self.v}[mn]
                if cond: self.pc = (self.pc + off) & 0xFFFF
            elif mn == 'TAM':
                bits = self.fetch()
                for i in range(8):
                    if bits >> i & 1: self.mpr[i] = self.a
            elif mn == 'TMA':
                bits = self.fetch()
                for i in range(8):
                    if bits >> i & 1: self.a = self.mpr[i]
            elif mn in ('TAI', 'TII'):
                s = self.fw(); d = self.fw(); n = self.fw() or 0x10000
                for i in range(n):
                    src = s + (i & 1 if mn == 'TAI' else i)
                    self.wr(d + i, self.rd(src))
            elif mn == 'TIA':
                s = self.fw(); d = self.fw(); n = self.fw() or 0x10000
                for i in range(n): self.wr(d + (i & 1), self.rd(s + i))
            elif mn in ('ST0', 'ST1', 'ST2'):
                v = self.fetch(); self.wr({'ST0': 0, 'ST1': 2, 'ST2': 3}[mn], v)
            elif mn in ('SEI', 'CLI', 'NOP', 'CSH', 'CSL'): pass
            elif mn == 'PHP': self.push(self.c | self.z << 1 | self.v << 6 | self.n << 7)
            elif mn == 'PLP': p = self.pop(); self.c = p & 1; self.z = p >> 1 & 1; self.v = p >> 6 & 1; self.n = p >> 7
            elif mn[:3] in ('BBR', 'BBS'):
                zp = self.fetch(); off = self.fetch(); off = off - 256 if off > 127 else off
                bit = self.rd(0x2000 + zp) >> int(mn[3]) & 1
                if bit == (mn[2] == 'S'): self.pc = (self.pc + off) & 0xFFFF
            elif mn[:3] in ('RMB', 'SMB'):
                ad = 0x2000 + self.fetch(); v = self.rd(ad); k = int(mn[3])
                self.wr(ad, v | (1 << k) if mn[0] == 'S' else v & ~(1 << k))
            elif mn in ('TXS', 'TSX'):
                if mn == 'TXS': self.s = self.x
                else: self.x = self.nz(self.s)
            elif mn == 'SAX': self.a, self.x = self.x, self.a
            elif mn == 'SAY': self.a, self.y = self.y, self.a
            elif mn == 'SXY': self.x, self.y = self.y, self.x
            else: raise RuntimeError('unimplemented %s %s at %04X' % (mn, md, pc0))
