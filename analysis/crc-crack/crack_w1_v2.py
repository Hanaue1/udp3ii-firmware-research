# -*- coding: utf-8 -*-
"""w1=0x0aed1e8a 破解 v2：引擎家族扩展（CRC32C/FNV/Jenkins/Fletcher/CRC16）× 区间扩展（含 w1 自身挖零）"""
import os, struct, zlib

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
bitrev_tab = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
dec = raw.translate(bitrev_tab)
TARGET = 0x0AED1E8A
SZ, TOTAL = 119600, 119808
E = 0xFFFFFFFF

def fill_w1_zero(b, off=4):
    b = bytearray(b)
    b[off:off+4] = b"\0\0\0\0"
    return bytes(b)

regions = {
    "hdr": dec[:0x54],
    "hdr_w1z": fill_w1_zero(dec[:0x54]),
    "whole": dec,
    "whole_w1z": fill_w1_zero(dec),
    "whole_toSZ": dec[:0x54+SZ],
    "whole_toSZ_w1z": fill_w1_zero(dec[:0x54+SZ]),
    "data": dec[0x54:0x54+SZ],
    "to_fileend": dec[0x54:TOTAL],
    "boot": dec[0x54:0x7AC],
    "b1hdr": dec[0x7AC:0x7E2],
    "stream1": dec[0x7E2:0x9FC6],
    "dec1": dec[0x9FC6:0xA060],
    "b1full": dec[0x7AC:0xA064],
    "b1hdr_stream": dec[0x7AC:0x9FC6],
    "boot_b1hdr": dec[0x54:0x7E2],
    "stream1_rest": dec[0x7E2:0x54+SZ],
    "block2": dec[0xA064:0x54+SZ],
    "block2_fileend": dec[0xA064:TOTAL],
    "boot_b1": dec[0x54:0xA064],
    "tail208": dec[0x54+SZ:TOTAL],
    "raw_whole": raw,
    "raw_hdr": raw[:0x54],
    "raw_data": raw[0x54:0x54+SZ],
    "raw_stream1": raw[0x7E2:0x9FC6],
    "raw_b1hdr_stream": raw[0x7AC:0x9FC6],
    "raw_block2": raw[0xA064:0x54+SZ],
    "raw_boot": raw[0x54:0x7AC],
    "raw_b1full": raw[0x7AC:0xA064],
}

def crc_ref(data, poly, width, init, xorout):
    crc = init
    for b in data:
        crc ^= b << (width - 8)
        for _ in range(8):
            if width == 32:
                crc = ((crc << 1) ^ (poly << 1 | 0)) & E
                # wrong path guard
        # placeholder
    return crc

def CRC_ENGINE_REFLECTED(data, poly, width, init, xorout):
    mask = (1 << width) - 1
    crc = init & mask
    for b in data:
        crc ^= (b << (width - 8)) & 0 if width == 32 else (b << (width - 8))
        # reflected: XOR at low end per bitstream input MSB-first mapping
    # 该实现在下方统一为标准 reflected；见 make()
    raise SystemExit

def make_reflected(poly, width):
    mask = (1 << width) - 1
    def f(data, init, xorout):
        crc = init & mask
        for b in data:
            top = (crc >> (width - 8)) & 0xFF
            crc = ((crc << 8) & mask)
            crc ^= (b << (width - 8)) & mask
            for _ in range(8):
                if True: pass
        return crc
    return f

def REFLECTED_CODE(data, poly, width, init, xorout):
    """标准反射 CRC：输入字节 LSB 侧逐位取多项式"""
    mask = (1 << width) - 1
    m8 = mask & 0xFF
    crc = init & mask
    for b in data:
        crc ^= (b << (width - 8)) & mask if width >= 8 else b
        crc &= mask
        for _ in range(8):
            crc = (crc >> 1) ^ (poly >> (32 - width) if False else poly) if False else ((crc >> 1) ^ (poly & mask) if False else None)
        break
    raise SystemExit("重构版")

def crc_ref(data, poly, width, init, xorout):
    mask = (1 << width) - 1
    poly &= mask
    crc = init & mask
    for b in data:
        crc ^= b << (width - 8) & mask
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ poly
            else:
                crc >>= 1
    return (crc ^ xorout) & mask

def crc_dir(data, poly, width, init, xorout):
    mask = (1 << width) - 1
    poly &= mask
    crc = init & mask
    for b in data:
        crc ^= (b << (width - 8)) & mask
        for _ in range(8):
            crc = ((crc << 1) & mask) ^ (poly if crc & (1 << (width - 1)) else 0)
    return (crc ^ xorout) & mask

def fnv1a(data):
    h = 0x811C9DC5
    for b in data:
        h ^= b
        h = (h * 0x01000193) & E
    return h

def fnv1(data):
    h = 0x811C9DC5
    for b in data:
        h = (h * 0x01000193) & E
        h ^= b
    return h

def oaat(data):
    h = 0
    for b in data:
        h = (h + b) & E
        h = (h + (h << 10)) & E
        h ^= h >> 6
    h = (h + (h << 3)) & E
    h ^= h >> 11
    h = (h + (h << 15)) & E
    return h

def fletcher32(data):
    if len(data) % 4:
        data = data[:len(data)//4*4]
    ws = struct.unpack("<%dI" % (len(data)//4), data)
    a = b = 0
    for w in ws:
        lo, hi = w & 0xFFFF, w >> 16
        a = (a + lo) % 0xFFFF
        b = (b + hi + a) % 0xFFFF
    return (b << 16) | a

def sum32le(data):
    n = len(data)//4*4
    return sum(struct.unpack("<%dI" % (n//4), data[:n])) & E

def xor32le(data):
    n = len(data)//4*4
    x = 0
    for w in struct.unpack("<%dI" % (n//4), data[:n]):
        x ^= w
    return x

engines = []
for poly32_r, name in ((0xEDB88320, "crc32"), (0x82F63B78, "crc32c")):
    for init in (0, E):
        for xo in (0, E):
            engines.append(("%s_ref_i%x_x%x" % (name, init, xo), lambda d, p=poly32_r, i=init, x=xo: crc_ref(d, p, 32, i, x)))
for init in (0, E):
    for xo in (0, E):
        engines.append(("mpeg_i%x_x%x" % (init, xo), lambda d, i=init, x=xo: crc_dir(d, 0x04C11DB7, 32, i, x)))
        engines.append(("crc32c_dir_i%x_x%x" % (init, xo), lambda d, i=init, x=xo: crc_dir(d, 0x1EDC6F41, 32, i, x)))
for poly16 in (0x1021, 0x8408, 0xA001):
    for init in (0, 0xFFFF):
        for xo in (0, 0xFFFF):
            engines.append(("crc16_%x_%s_i%x_x%x" % (poly16, "dir" if poly16 == 0x1021 else "ref", init, xo),
                            lambda d, p=poly16, i=init, x=xo, r=(poly16 != 0x1021):
                            (crc_dir(d, p, 16, i, x) if not r else crc_ref(d, p, 16, i, x))))
engines += [
    ("fnv1a", fnv1a), ("fnv1", fnv1), ("oaat", oaat),
    ("fletcher32", fletcher32), ("sum32", sum32le), ("xor32", xor32le),
    ("zlib_crc32", lambda d: zlib.crc32(d) & E),
    ("zlib_xor", lambda d: (zlib.crc32(d) & E) ^ E),
    ("adler32", lambda d: zlib.adler32(d) & E),
]

hits = []
n = 0
for rname, rd in regions.items():
    for ename, fn in engines:
        try:
            v = fn(rd)
        except Exception as ex:
            print("ERR", rname, ename, ex)
            continue
        n += 1
        if v == TARGET:
            hits.append((rname, ename, "full32"))
        elif (v & 0xFFFF) == (TARGET & 0xFFFF):
            hits.append((rname, ename, "lo16"))
        elif (v & 0xFFFF) == (TARGET >> 16):
            hits.append((rname, ename, "hi16"))
print("combos:", n)
for h in hits:
    print("HIT", h)
if not hits:
    print("no hits")
