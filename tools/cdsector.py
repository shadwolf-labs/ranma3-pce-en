"""Mode 1 CD sector helpers: EDC/ECC regeneration for raw 2352-byte sectors."""
ecc_f=[0]*256; ecc_b=[0]*256; edc_lut=[0]*256
for i in range(256):
    j=((i<<1)^(0x11D if i&0x80 else 0))&0xff
    ecc_f[i]=j; ecc_b[i^j]=i
    e=i
    for _ in range(8): e=(e>>1)^(0xD8018001 if e&1 else 0)
    edc_lut[i]=e
def edc(buf):
    e=0
    for b in buf: e=(e>>8)^edc_lut[(e^b)&0xff]
    return e
def _block(s,major_count,minor_count,major_mult,minor_inc,out_off):
    size=major_count*minor_count
    src=s[0xC:0xC+size]
    for major in range(major_count):
        index=(major>>1)*major_mult+(major&1); a=b=0
        for _ in range(minor_count):
            t=src[index]; index+=minor_inc
            if index>=size: index-=size
            a^=t; b^=t; a=ecc_f[a]
        a=ecc_b[ecc_f[a]^b]
        s[out_off+major]=a; s[out_off+major+major_count]=a^b
def fix_mode1(sector):
    s=bytearray(sector)
    s[0x810:0x814]=edc(s[0:0x810]).to_bytes(4,'little')
    s[0x814:0x81C]=bytes(8)
    _block(s,86,24,2,86,0x81C)
    _block(s,52,43,86,88,0x8C8)
    return bytes(s)
