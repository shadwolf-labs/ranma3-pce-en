# fixcrc.py <crc hex as Geargrafx shows it> <state files...>: set the media CRC a state file was saved with
# (Geargrafx refuses a state whose CRC differs from the loaded disc's; a change to the resident program changes it)
import sys
new = int(sys.argv[1], 16).to_bytes(4, 'little')
for f in sys.argv[2:]:
    d = bytearray(open(f, 'rb').read()); old = bytes(d[1:5])
    n = 0; i = d.find(old)
    while i >= 0: d[i:i+4] = new; n += 1; i = d.find(old, i+4)
    open(f, 'wb').write(d); print(f, old[::-1].hex(), '->', new[::-1].hex(), n)
