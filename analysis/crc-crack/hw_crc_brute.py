# -*- coding: utf-8 -*-
"""XS2 硬件 crc32 指令语义暴力验证
CalcCRC(words, nwords, r2):
  crc = 0xFFFFFFFF
  for w in words: crc = HW(crc, w, 0xEDB88320)
  crc = HW(crc, r2, poly)
  return ~crc
候选: 字节序语义(LE/BE/镜像/位串) × r2 值 × region → 比对 0x38cef399 / 0xed1b3c8c / 0x0aed1e8a
"""
import struct, zlib

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read() if False else None
import os
raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
dec = raw.translate(BR)
POLY = 0xEDB88320

def crc_byte_reflect(crc, b):
    crc ^= b
    for _ in range(8):
        crc = (crc >> 1) ^ (POLY if crc & 1 else 0)
    return crc

def hw_vLE(crc, w, n=4):
    """假设指令把 word 的字节按小端顺序（内存序）逐字节喂标准反射CRC"""
    for i in range(n):
        crc = crc_byte_reflect(crc, (w >> (8 * i)) & 0xFF)
    return crc

def hw_vBE(crc, w, n=4):
    for i in range(n - 1, -1, -1):
        crc = crc_byte_reflect(crc, (w >> (8 * i)) & 0xFF)
    return crc

def calc(data, nwords, r2, hw, off=0):
    crc = 0xFFFFFFFF
    for i in range(nwords):
        w = struct.unpack_from("<I", data, off + i * 4)[0]
        crc = hw(crc, w)
    crc = hw(crc, r2)
    return (~crc) & 0xFFFFFFFF

regions = {
    "b1_full_7ac_a060": (dec, 0x7AC, (0xA060-0x7AC)//4),
    "b1_streamonly_7e2_a060": (dec, 0x7E2, (0xA060-0x7E2)//4),
    "b1_7ac_9fc6": (dec, 0x7AC, (0x9FC6-0x7AC)//4),
    "b1_7ac_a064": (dec, 0x7AC, (0xA064-0x7AC)//4),
    "boot_54_7ac": (dec, 0x54, (0x7AC-0x54)//4),
    "b2_full_a064_1d32c": (dec, 0xA064, (0x1D32C-0xA064)//4),
    "b2_a09a_1d32c": (dec, 0xA09A, (0x1D32C-0xA09A)//4),  # 注意没对齐，需对齐
    "b2_a064_1d330": (dec, 0xA064, (0x1D330-0xA064)//4),
    "whole_0_a060": (dec, 0x0, 0xA060//4),
    "whole_54_a060": (dec, 0x54, (0xA060-0x54)//4),
    "whole_0_1d330": (dec, 0x0, 0x1D330//4),
    "whole_54_1d330": (dec, 0x54, (0x1D330-0x54)//4),
    "whole_54_1d32c": (dec, 0x54, (0x1D32C-0x54)//4),
    "hdr_0_54": (dec, 0x0, 0x54//4),
    "app_data_only_7ac_1d32c": (dec, 0x7AC, (0x1D32C-0x7AC)//4),
}
regions_fixed = {}
for k, (buf, off, nw) in regions.items():
    if off % 4:  # 对齐
        off = (off + 3) & ~3
        # 让其余对齐；数据不变
    regions_fixed[k] = (buf, off, nw)

hws = {"LE": hw_vLE, "BE": hw_vBE}
r2s = [0x00000000, 0xFFFFFFFF, 0x38cef399, 0xed1b3c8c, 0x0aed1e8a, 0x6077eed7]

targets = {
    "T_b1trailer": 0x38CEF399,
    "T_b2trailer": 0xED1B3C8C,
    "T_w1": 0x0AED1E8A,
}
hits = []
n = 0
for rn, (buf, off, nw) in regions_fixed.items():
    for hn, hw in hws.items():
        for r2v in r2s:
            v = calc(buf, nw, r2v, hw, off)
            n += 1
            for tn, tv in targets.items():
                if v == tv:
                    hits.append((tn, rn, hn, hex(r2v)))
print("combos:", n)
for h in hits:
    print("HIT!!!", h)
if not hits:
    print("none")
    # 打印几个参考值帮助分析
    for rn in ("b1_full_7ac_a060", "b2_full_a064_1d32c", "whole_54_1d330"):
        buf, off, nw = regions_fixed[rn]
        for hn, hw in hws.items():
            for r2v in (0, 0xFFFFFFFF):
                print("  %-22s %s r2=%08x -> %08x" % (rn, hn, r2v, calc(buf, nw, r2v, hw, off)))
