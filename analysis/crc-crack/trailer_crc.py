# -*- coding: utf-8 -*-
"""检验假设：每个 block 拷贝区末尾 4 字节 = 该节内容的 CRC（xflash 写入，repack 未更新 -> 被拒）
block1: file 0x7ac..0xa064 (0x262e words)，尾字 @0xa060
block2: file 0xa064..0xBD30 (0x4cb3 words)，尾字 @0xBD2C
"""
import os, struct, zlib

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
bitrev_tab = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
dec = raw.translate(bitrev_tab)
SZ, TOTAL = 119600, 119808

def w32(buf, off):
    return struct.unpack_from("<I", buf, off)[0]

print("== 0xa060 附近（block1 尾部，原始 decoded 平面）==")
for off in range(0xa040, 0xa064, 4):
    print("  0x%05x: %08x  raw-bytes: %s" % (off, w32(dec, off), dec[off:off+4].hex(" ")))
print("== 0xbd30 附近（block2 拷贝区结束处）==")
for off in range(0xbd10, 0xbd50, 4):
    print("  0x%05x: %08x  %s" % (off, w32(dec, off), dec[off:off+4].hex(" ")))
print("== 图像尾部逐词（0x1d2f0..0x1d340 decoded）==")
for off in range(0x1d2f0, 0x1d340, 4):
    print("  0x%05x: %08x" % (off, w32(dec, off)))
# 头部表已知字段重排：
print("== 已知边界 words ==")
for name, off in (("w1", 0x04), ("w2", 0x08), ("w3", 0x0c), ("w7", 0x1c), ("w11", 0x2c), ("w12", 0x30),
                  ("w19", 0x4c), ("last@0xa060", 0xa060), ("last2@0xbd2c", 0xbd2c)):
    print("  %-13s @0x%05x = 0x%08x" % (name, off, w32(dec, off)))

# ---- 假设检验：把候选“校验字”当作 target，对相关区域跑引擎库 ----
def crc_ref(d, poly, init, xo):
    crc = init
    for b in d:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (poly if crc & 1 else 0)
    return (crc ^ xo) & 0xFFFFFFFF

def crc_dir(d, poly, init, xo):
    crc = init
    for b in d:
        crc ^= b << 24
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return (crc ^ xo) & 0xFFFFFFFF

targets = {
    "T_a060": w32(dec, 0xa060),
    "T_bd2c": w32(dec, 0xbd2c),
}
regions = {
    "stream1(7e2-9fc6)": dec[0x7E2:0x9FC6],
    "b1hdr+stream(7ac-9fc6)": dec[0x7AC:0x9FC6],
    "block1去尾字(7ac-a060)": dec[0x7AC:0xA060],
    "block1全区(7ac-a064_去尾字)": dec[0x7AC:0xA060],
    "stub(9fc6-a060)": dec[0x9FC6:0xA060],
    "stream2(a09a-bd2c)": dec[0xA060:0xBD2C] if False else dec[0xA064:0xBD2C],
    "block2去尾字(a064-bd2c)": dec[0xA064:0xBD2C],
    "block2全区(a064-bd30_去尾字)": dec[0xA064:0xBD2C],
    "boot+b1hdr(54-7e2)": dec[0x54:0x7E2],
    "whole_img_after_hdr(54-1d330)": dec[0x54:0x54 + SZ],
    "whole_img_after_hdr_fileend": dec[0x54:TOTAL],
    "raw_stream1": raw[0x7E2:0x9FC6],
    "raw_b1hdr_stream": raw[0x7AC:0x9FC6],
    "raw_block1去尾字": raw[0x7AC:0xA060],
}
engines = {}
for init in (0, 0xFFFFFFFF):
    for xo in (0, 0xFFFFFFFF):
        engines["ref32_edb88320_i%x_x%x" % (init, xo)] = lambda d, i=init, x=xo: crc_ref(d, 0xEDB88320, i, x)
        engines["dir32_04c11db7_i%x_x%x" % (init, xo)] = lambda d, i=init, x=xo: crc_dir(d, 0x04C11DB7, i, x)
for init in (0, 0xFFFFFFFF):
    for xo in (0, 0xFFFFFFFF):
        engines["ref32c_i%x_x%x" % (init, xo)] = lambda d, i=init, x=xo: crc_ref(d, 0x82F63B78, i, x)
engines["zlib_crc32"] = lambda d: zlib.crc32(d) & 0xFFFFFFFF
engines["zlib_xored"] = lambda d: (zlib.crc32(d) & 0xFFFFFFFF) ^ 0xFFFFFFFF
engines["adler"] = lambda d: zlib.adler32(d) & 0xFFFFFFFF
def sum32(d):
    n = len(d) // 4 * 4
    return sum(struct.unpack("<%dI" % (n // 4), d[:n])) & 0xFFFFFFFF
engines["sum32"] = sum32
def xor32(d):
    n = len(d) // 4 * 4
    x = 0
    for v in struct.unpack("<%dI" % (n // 4), d[:n]):
        x ^= v
    return x
engines["xor32"] = xor32

print("\n== 假设检验 == ")
hits = []
for tname, tv in targets.items():
    if tv == 0:
        print("%s = 0（跳过，尾字为 0 则不构成校验）" % tname)
        continue
    for rname, rd in regions.items():
        for ename, fn in engines.items():
            try:
                v = fn(rd)
            except Exception:
                continue
            if v == tv:
                hits.append((tname, rname, ename))
print("HITS:", hits if hits else "none")
