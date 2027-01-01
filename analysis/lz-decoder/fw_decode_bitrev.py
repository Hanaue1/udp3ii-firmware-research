import sys, os, struct, hashlib, re, collections, math
sys.stdout.reconfigure(encoding="utf-8")
src = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump\udp3ii_fw_upload_20261231_212250.bin"
out = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump\udp3ii_fw_decoded.bin"
b = open(src, "rb").read()
tbl = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))
d = bytes(tbl[x] for x in b)
open(out, "wb").write(d)
print("wrote", out, len(d), hashlib.sha256(d).hexdigest())
print("first 0x60 hex:")
for i in range(0, 0x60, 16):
    print(f"{i:04x}: {d[i:i+16].hex(' ')}")
print("dwords 0..19 (logical):")
for i in range(20):
    print(i, hex(struct.unpack_from('<I', d, 4*i)[0]))
# strings
ss = [(m.start(), m.group().decode('latin1')) for m in re.finditer(rb'[ -~]{5,}', d)]
print("ascii strings >=5:", len(ss))
for off, s in ss[:80]:
    print(f"{off:#07x} {s[:100]}")
for kw in [b"DFU", b"JC AUDIO", b"JC USB", b"XMOS", b"xmos", b"USB", b"Audio", b"filter"]:
    offs = [m.start() for m in re.finditer(re.escape(kw), d)]
    print("kw", kw, len(offs), [hex(x) for x in offs[:8]])