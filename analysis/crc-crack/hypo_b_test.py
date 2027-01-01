# -*- coding: utf-8 -*-
"""假设排除：device-check = E2(data[0xc..END) + 额外 seed 词) == w1 ?
若原始镜像在某 END 下成立 → 单修 w2 不足；若全部不成立 → 单修 w2 方案成立
"""
import struct, os

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
dec = raw.translate(BR)
POLY = 0xEDB88320

def byterev32(w):
    return ((w & 0xff) << 24) | (((w >> 8) & 0xff) << 16) | (((w >> 16) & 0xff) << 8) | ((w >> 24) & 0xff)

def e2_word(crc, w):
    for _ in range(32):
        inb = w & 1
        out = crc & 1
        crc = (crc >> 1) | (inb << 31)
        if out:
            crc ^= POLY
        w >>= 1
    return crc

W1 = struct.unpack_from("<I", dec, 0x04)[0]
W2 = struct.unpack_from("<I", dec, 0x08)[0]
W1L, W2L = byterev32(W1), byterev32(W2)
print("w1=%08x (ldr %08x)  w2=%08x (ldr %08x)" % (W1, W1L, W2, W2L))

ends = [0x1D330, 0x1D334, 0x1D400, 0x1D348, 0x1D338]
found = []
for end in ends:
    for dom, tf in (("dec", lambda w: w), ("ldr", byterev32)):
        for seedname, seed in (("w2", W2), ("w2L", W2L), ("zero", 0), ("~0", 0xFFFFFFFF)):
            for tname, tv in (("w1", W1), ("w1L", W1L), ("w2", W2), ("w2L", W2L)):
                for notflag in (True, False):
                    c = 0xFFFFFFFF
                    n = (end - 0x0C) // 4
                    for i in range(n):
                        w = struct.unpack_from("<I", dec, 0x0C + i * 4)[0]
                        c = e2_word(c, tf(w))
                    c = e2_word(c, tf(seed))   # 额外 seed 步
                    ret = (~c & 0xFFFFFFFF) if notflag else (c & 0xFFFFFFFF)
                    if ret == tv:
                        found.append((hex(end), dom, seedname, tname, notflag))
                        print("B-HIT:", found[-1])
print("假设B（seed步==w1/w2）命中:", found if found else "无 —— 设备端不可能按此校验，单修 w2 方案成立")
