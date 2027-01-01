# -*- coding: utf-8 -*-
"""E2 镜像LFSR引擎（xflash CalcCRC 位循环精确语义）全矩阵验证
E2 per word w: for k in 0..31: inb=(w>>k)&1; out=crc&1; crc=(crc>>1)|(inb<<31); if out: crc^=POLY
词序: dec 域 <I 读取（= 内存序）; 也可选 loader 域(byterev32)
target 候选: w1/w2 × dec/ldr 域; final not; start=0x0c; end 变体
"""
import struct, os, zlib

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
dec = raw.translate(BR)
POLY = 0xEDB88320

def byterev32(w):
    return ((w & 0xff) << 24) | (((w >> 8) & 0xff) << 16) | (((w >> 16) & 0xff) << 8) | ((w >> 24) & 0xff)

def E2(crc, w):
    for _ in range(32):
        inb = w & 1
        out = crc & 1
        crc = (crc >> 1) | (inb << 31)
        if out:
            crc ^= POLY
        w >>= 1
    return crc

def zlibLE(c, w):
    for i in range(4):
        c ^= (w >> (8 * i)) & 0xFF
        for _ in range(8):
            c = (c >> 1) ^ (POLY if c & 1 else 0)
    return c

def zlibBE(c, w):
    for i in range(3, -1, -1):
        c ^= (w >> (8 * i)) & 0xFF
        for _ in range(8):
            c = (c >> 1) ^ (POLY if c & 1 else 0)
    return c

# sanity: E2 vs zlib on "123456789"
tv = b"123456789"
c1, c2, c3 = 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF
for i in range(0, len(tv), 4):
    w = struct.unpack_from("<I", tv + b"\0\0\0\0", i)[0]
    c1 = E2(c1, w)
    c2 = zlibLE(c2, w)
    c3 = zlibBE(c3, w)
print("vector 123456789: E2=%08x(zlib=%08x) zLE=%08x zBE=%08x" % (
    (~c1) & 0xFFFFFFFF, zlib.crc32(tv) & 0xFFFFFFFF, (~c2) & 0xFFFFFFFF, (~c3) & 0xFFFFFFFF))
print("(参考: zlib crc32('123456789') = %08x)" % (zlib.crc32(tv) & 0xFFFFFFFF))

ends = (0x1D330, 0x1D334, 0x1D400, 0x1D408, 0x1D348)
hws = (("E2", E2), ("zLE", zlibLE), ("zBE", zlibBE))
domains = ("dec", "ldr")
targets = (("w1dec", 0x0AED1E8A), ("w1ldr", 0x8A1EED0A), ("w2dec", 0x6077EED7), ("w2ldr", 0xD7EE7760))
nots = ("withnot", "nonot")

hits = []
for end in ends:
    nw = (end - 0x0C) // 4
    for hn, hw in hws:
        for dom in domains:
            c = 0xFFFFFFFF
            for i in range(nw):
                w = struct.unpack_from("<I", dec, 0x0C + i * 4)[0]
                if dom == "ldr":
                    w = byterev32(w)
                c = hw(c, w)
            for nt in nots:
                ret = (~c & 0xFFFFFFFF) if nt == "withnot" else (c & 0xFFFFFFFF)
                for tn, tvv in targets:
                    if ret == tvv:
                        hits.append((hex(end), hn, dom, nt, tn))
                        print("HIT!!! end=%s engine=%s dom=%s %s == %s" % (hex(end), hn, dom, nt, tn))
print("hits:", hits if hits else "none")
