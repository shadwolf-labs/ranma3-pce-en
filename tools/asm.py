"""Tiny two-pass assembler helper for HuC6280 patches (only the opcodes we need)."""
class Asm:
    OPS = {  # (mnemonic, mode) -> opcode
        ('LDA','imm'):0xA9, ('LDA','zp'):0xA5, ('LDA','abs'):0xAD, ('LDA','izp'):0xB2, ('ORA','izp'):0x12, ('ROL','acc'):0x2A, ('CMP','zp'):0xC5, ('CMP','izy'):0xD1, ('CMP','izp'):0xD2, ('LDA','izy'):0xB1, ('LDA','abx'):0xBD,
        ('STA','zp'):0x85, ('STA','abs'):0x8D, ('STA','izy'):0x91, ('STA','abx'):0x9D,
        ('STZ','zp'):0x64, ('STZ','abs'):0x9C,
        ('LDX','imm'):0xA2, ('LDY','imm'):0xA0,
        ('ADC','imm'):0x69, ('ADC','zp'):0x65, ('SBC','imm'):0xE9,
        ('CMP','imm'):0xC9, ('CPY','imm'):0xC0, ('CPX','imm'):0xE0, ('CPX','abs'):0xEC, ('CPY','abs'):0xCC,
        ('ORA','zp'):0x05, ('ASL','acc'):0x0A, ('ASL','zp'):0x06, ('ROL','zp'):0x26,
        ('LSR','zp'):0x46, ('ROR','zp'):0x66,
        ('INC','abs'):0xEE, ('INC','zp'):0xE6, ('INX','imp'):0xE8, ('INY','imp'):0xC8, ('DEX','imp'):0xCA,
        ('TAX','imp'):0xAA, ('CLA','imp'):0x62, ('CLY','imp'):0xC2, ('CLC','imp'):0x18, ('SEC','imp'):0x38,
        ('PHA','imp'):0x48, ('PLA','imp'):0x68, ('PHX','imp'):0xDA, ('PLX','imp'):0xFA,
        ('JSR','abs'):0x20, ('JMP','abs'):0x4C, ('RTS','imp'):0x60,
        ('BEQ','rel'):0xF0, ('BNE','rel'):0xD0, ('BCC','rel'):0x90, ('BCS','rel'):0xB0,
        ('BMI','rel'):0x30, ('BPL','rel'):0x10, ('BRA','rel'):0x80,
        ('TMA','imm'):0x43, ('TAM','imm'):0x53, ('SEI','imp'):0x78, ('PHP','imp'):0x08, ('PLP','imp'):0x28,
        ('TXA','imp'):0x8A, ('TAY','imp'):0xA8, ('TYA','imp'):0x98, ('LSR','acc'):0x4A, ('DEY','imp'):0x88,
        ('LDY','zp'):0xA4, ('STY','zp'):0x84, ('LDX','zp'):0xA6, ('STX','zp'):0x86, ('AND','imm'):0x29,
        ('ORA','imm'):0x09, ('ORA','abs'):0x0D, ('STA','izp'):0x92, ('CLX','imp'):0x82, ('DEC','zp'):0xC6,
        ('JMP','ind'):0x6C, ('LDA','aby'):0xB9, ('ORA','abx'):0x1D, ('ASL','abx'):0x1E, ('ROL','abx'):0x3E,
        ('STZ','abx'):0x9E, ('CMP','abs'):0xCD, ('LDA','zpx'):0xB5, ('BIT','zp'):0x24, ('TSX','imp'):0xBA,
        ('LDY','abs'):0xAC, ('STY','abs'):0x8C, ('INC','abx'):0xFE, ('DEC','abs'):0xCE, ('SBC','abs'):0xED,
        ('STX','abs'):0x86 + 0x08, ('LDX','abs'):0xAE, ('INC','acc'):0x1A, ('ORA','aby'):0x19, ('EOR','abs'):0x4D, ('LSR','abs'):0x4E, ('EOR','aby'):0x59, ('AND','aby'):0x39, ('AND','abx'):0x3D, ('LDY','abx'):0xBC,
        ('ASL','abs'):0x0E, ('ROL','abs'):0x2E, ('CMP','abx'):0xDD, ('CLI','imp'):0x58, ('AND','abs'):0x2D,
        ('BIT','abs'):0x2C, ('BVS','rel'):0x70, ('BVC','rel'):0x50,
        ('ORA','izy'):0x11, ('SBC','izy'):0xF1, ('ADC','izy'):0x71, ('AND','izy'):0x31, ('LDA','zp'):0xA5,
        ('PHY','imp'):0x5A, ('PLY','imp'):0x7A, ('ADC','abs'):0x6D, ('SBC','zp'):0xE5, ('STA','aby'):0x99,
    }
    SIZE = dict(ind=3, zpx=2, imm=2, zp=2, izp=2, izy=2, rel=2, abs=3, abx=3, aby=3, acc=1, imp=1)
    def __init__(self, org): self.org = org; self.items = []; self.labels = {}
    def label(self, n): self.items.append(('L', n))
    def equ(self, n, v): self.items.append(('E', n, v))
    def seg(self, v): self.items.append(('O', v))
    def __getattr__(self, mn):
        def f(mode='imp', arg=None): self.items.append(('I', mn.upper().rstrip('_'), mode, arg))
        return f
    def tii(self, src, dst, n): self.items.append(('B', 0x73, src, dst, n))
    def tai(self, src, dst, n): self.items.append(('B', 0xF3, src, dst, n))
    def tia(self, src, dst, n): self.items.append(('B', 0xE3, src, dst, n))
    def _val(self, arg, pass_):
        if not isinstance(arg, str): return arg
        lo = arg.startswith('<'); hi = arg.startswith('>'); nm = arg.lstrip('<>'); off = 0
        if '+' in nm: nm, o = nm.split('+'); off = int(o, 0)
        elif '-' in nm: nm, o = nm.split('-'); off = -int(o, 0)
        v = (self.labels.get(nm, 0) + off) if pass_ else 0
        if pass_: assert nm in self.labels, nm
        if lo: v &= 0xFF
        if hi: v >>= 8
        return v
    def db(self, data): self.items.append(('D', bytes(data)))
    def dlh(self, labels, hi):                                     # lo or hi bytes of labels (None = 0)
        self.items.append(('H', list(labels), hi))
    def dw(self, words): self.items.append(('W', list(words)))       # 16-bit words (numbers or labels)
    def assemble(self):
        self.labels = {}
        for pass_ in (0, 1):
            pc = self.org; out = bytearray(); self.segments = [[self.org, 0]]
            for it in self.items:
                if it[0] == 'O':
                    pc = it[1]; self.segments.append([pc, len(out)]); continue
                if it[0] == 'L':
                    if pass_ == 0: assert it[1] not in self.labels, it[1]; self.labels[it[1]] = pc
                    continue
                if it[0] == 'E':
                    if pass_ == 0: self.labels[it[1]] = it[2]
                    continue
                if it[0] == 'D': out += it[1]; pc += len(it[1]); continue
                if it[0] == 'W':
                    for w in it[1]:
                        v = self._val(w, pass_); out += bytes([v & 0xFF, (v >> 8) & 0xFF]); pc += 2
                    continue
                if it[0] == 'H':
                    for v in it[1]:
                        v = self._val(v, pass_) if v is not None else 0
                        out.append((v >> 8) & 0xFF if it[2] else v & 0xFF); pc += 1
                    continue
                if it[0] == 'B':
                    _, opc, *vs = it; vs = [self._val(v, pass_) for v in vs]
                    out += bytes([opc] + [b for v in vs for b in (v & 0xFF, (v >> 8) & 0xFF)]); pc += 7; continue
                _, mn, mode, arg = it
                opc = self.OPS[(mn, mode)]; n = self.SIZE[mode]
                v = self._val(arg, pass_)
                if mode == 'rel':
                    off = v - (pc + 2) if pass_ else 0
                    assert -128 <= off <= 127, (mn, arg, off)
                    out += bytes([opc, off & 0xFF])
                elif n == 1: out += bytes([opc])
                elif n == 2: assert 0 <= v <= 0xFF, (mn, arg, v); out += bytes([opc, v])
                else: out += bytes([opc, v & 0xFF, v >> 8])
                pc += n
        segs = []
        for k, (addr, start) in enumerate(self.segments):
            end = self.segments[k + 1][1] if k + 1 < len(self.segments) else len(out)
            segs.append((addr, bytes(out[start:end])))
        self.segs = segs
        return bytes(out)
