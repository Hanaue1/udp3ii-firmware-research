# -*- coding: utf-8 -*-
"""w1=0x0aed1e8a 破解：CRC 引擎变体 × 镜像区间穷举
已排除：整像/分区常见 zlib CRC32/adler32/sum32/xor32（上一轮）
本轮新增：init/xorout 组合、非反射 poly 0x04C11DB7、raw 平面、细分区段
"""
import os, struct, zlib

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
bitrev_tab = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
dec = raw.translate(bitrev_tab)
TARGET = 0x0AED1E8A
SZ, TOTAL = 119600, 119808

def crc_reflected(data, poly, init, xorout):
    crc = init
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (poly if crc & 1 else 0)
    return (crc ^ xorout)

def crc_direct(data, poly, init, xorout):
    crc = init
    for b in data:
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return (crc ^ xorout)

def bytewise_words(data):  # 每 4 字节当小端 word 再反转字节序（word 大端进给反射引擎）
    out = bytearray()
    for i in range(0, len(data) - 3, 4):
        w = struct.unpack_from("<I", data, i)[0]
        out += struct.pack(">I", w)
    return bytes(out)

regions = {
    "dec_whole": dec,
    "dec_hdr_data": dec[:0x54 + SZ],
    "dec_data": dec[0x54:0x54 + SZ],
    "dec_to_fileend": dec[0x54:TOTAL],
    "dec_boot_54_7ac": dec[0x54:0x7AC],
    "dec_b1hdr_7ac_7e2": dec[0x7AC:0x7E2],
    "dec_stream1_7e2_9fc6": dec[0x7E2:0x9FC6],
    "dec_dec1_9fc6_a060": dec[0x9FC6:0xA060],
    "dec_block1_all_7ac_a064": dec[0x7AC:0xA064],
    "dec_b1hdr_stream_7ac_9fc6": dec[0x7AC:0x9FC6],
    "dec_block2_a064_end": dec[0xA064:0x54 + SZ],
    "dec_block2_fileend": dec[0xA064:TOTAL],
    "dec_boot_b1": dec[0x54:0xA064],
    "raw_whole": raw,
    "raw_data": raw[0x54:0x54 + SZ],
    "raw_stream1": raw[0x7E2:0x9FC6],
    "raw_b1hdr_stream": raw[0x7AC:0x9FC6],
    "raw_block2": raw[0xA064:0x54 + SZ],
}
# 反转词序平面
regions["dec_whole_wrev"] = bytewise_words(dec)
regions["dec_data_wrev"] = bytewise_words(dec[0x54:0x54 + SZ])
regions["dec_stream1_wrev"] = bytewise_words(dec[0x7E2:0x9FC6])

engines = {}
for init in (0x00000000, 0xFFFFFFFF):
    for xo in (0x00000000, 0xFFFFFFFF):
        engines["refl_edb88320_i%x_x%x" % (init, xo)] = (crc_reflected, 0xEDB88320, init, xo)
        engines["direct_04c11db7_i%x_x%x" % (init, xo)] = (crc_direct, 0x04C11DB7, init, xo)

hits = []
tested = 0
for rname, rdata in regions.items():
    pre = {}
    for ename, (fn, poly, init, xo) in engines.items():
        v = fn(rdata, poly, init, xo)
        tested += 1
        pre[ename] = v
        if v == TARGET:
            hits.append((rname, ename))
    # zlib 标准及其派生
    z = zlib.crc32(rdata) & 0xFFFFFFFF
    tested += 2
    if z == TARGET: hits.append((rname, "zlib_crc32"))
    if (z ^ 0xFFFFFFFF) == TARGET: hits.append((rname, "zlib_crc32_notfinalxor"))
    if (z ^ 0xFFFFFFFF) & 0xFFFF == TARGET & 0xFFFF: pass

print("tested combos:", tested)
print("HITS:", hits if hits else "none")

# 参考打印：几个关键结果的 w1 距离
r = dec[0x54:0x54 + SZ]
z = zlib.crc32(r) & 0xFFFFFFFF
print("data region zlib crc32 = 0x%08x (w1=0x%08x, xor=%08x)" % (z, TARGET, z ^ TARGET))
for ename, (fn, poly, init, xo) in engines.items():
    v = fn(r, poly, init, xo)
    if v == TARGET:
        print("MATCH data:", ename)
