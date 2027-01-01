# -*- coding: utf-8 -*-
"""UDP-3ii 升级镜像 CRC 修复工具（XTC image checksum 破解版）

已验证算法（2026-01-01，对机内原始 dump 数值复现成功）：
  CRC = ~E2(0xFFFFFFFF, words[0x0C .. 0x1D334))    # 词按 <I 内存序取自 dec 域
  E2 per word: for 32: inb=w&1; out=crc&1; crc=(crc>>1)|(inb<<31); if out: crc^POLY
  POLY = 0xEDB88320（反射系数）
  结果写入 header w2（dec 偏移 0x08）；该值由设备 flash loader 启动时校验
用法：
  python image_crc.py dump\\xxx.bin            # 校验报告
  python image_crc.py dump\\xxx.bin --fix -o dump\\xxx_crc.bin   # 重算并写 w2
"""
import struct, sys, os

POLY = 0xEDB88320
START, END = 0x0C, 0x1D334


def e2_word(crc, w):
    for _ in range(32):
        inb = w & 1
        out = crc & 1
        crc = (crc >> 1) | (inb << 31)
        if out:
            crc ^= POLY
        w >>= 1
    return crc


def image_crc(dec):
    if len(dec) < END:
        raise ValueError("镜像过短")
    c = 0xFFFFFFFF
    for off in range(START, END, 4):
        c = e2_word(c, struct.unpack_from("<I", dec, off)[0])
    return (~c) & 0xFFFFFFFF


def check(dec, name):
    stored = struct.unpack_from("<I", dec, 0x08)[0]
    calc = image_crc(dec)
    ok = stored == calc
    print("%-46s w2=%08x calc=%08x %s" % (name, stored, calc, "OK" if ok else "MISMATCH→需修复"))
    return ok, calc


def fix(dec):
    d = bytearray(dec)
    c = image_crc(bytes(d))
    struct.pack_into("<I", d, 0x08, c)
    return bytes(d), c


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    dofix = "--fix" in sys.argv
    out = None
    if "-o" in sys.argv:
        out = sys.argv[sys.argv.index("-o") + 1]
    if not args:
        print(__doc__)
        return 2
    BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
    for p in args:
        raw = open(p, "rb").read()
        dec = raw.translate(BR)
        ok, _ = check(dec, os.path.basename(p))
        if dofix:
            dec2, c = fix(dec)
            raw2 = dec2.translate(BR)
            assert len(raw2) == len(raw)
            target = out if out else (p[:-4] + "_crc.bin" if p.endswith(".bin") else p + ".crc.bin")
            open(target, "wb").write(raw2)
            print("  -> 写 w2=%08x 至 %s (len %d)" % (c, target, len(raw2)))
            # 自校验
            dec3 = open(target, "rb").read().translate(BR)
            check(dec3, target + " [复检]")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
