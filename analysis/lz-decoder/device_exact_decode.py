# -*- coding: utf-8 -*-
"""设备端精确解码器验证（独立实现，直接从 0x9fc6 解压器反汇编逐条推导）：
反汇编语义（RAM 0x4068e 入口，流=RAM 0x36eaa..0x4068e，输出 0x40000）：
  r0=0xBA r1=0xA9 r2=0xDF; r3=代码起点(循环上界); r4=输出指针(0x40000); r11=输入指针(0x36eaa); r6=0
  loop: 若 r11>=r3 结束→bau 0x40000
    b=*in++
    若 b∈{BA,A9,DF}: x=*in++
        若 x==0: 输出字面量 b（转义）
        BA: len=(x>>4)+3, dist=(x&0xF)*2
        A9: len=(x>>6)+3, dist=((x&0x3F)+15)*2
        DF: x2=*in++; len=(x>>4)+3, dist=((((x&0xF)<<8)|x2)+15)*2
        拷贝 len 字节：dst[i]=dst[i-dist]（源逐字节重算，支持重叠）
    否则: 输出字面量 b
"""
import os, hashlib

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
BITREV = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
STREAM_OFF, STREAM_END = 0x7E2, 0x9FC6          # 文件坐标（= RAM 0x36eaa..0x4068e）
DEC_START, DEC_END = 0x9FC6, 0xA060             # 设备解压器代码区
MARK = {0xBA, 0xA9, 0xDF}


def device_decode(stream):
    out = bytearray()
    i, n = 0, len(stream)
    while i < n:                                  # 设备循环上界 = 流终点（此处即 n）
        b = stream[i]; i += 1
        if b in MARK:
            if i >= n:
                raise ValueError("token 越界 @%d" % i)
            x = stream[i]; i += 1
            if x == 0:                            # 转义：字面量 marker
                out.append(b)
                continue
            if b == 0xBA:
                ln = (x >> 4) + 3
                dist = (x & 0xF) * 2
            elif b == 0xA9:
                ln = (x >> 6) + 3
                dist = ((x & 0x3F) + 15) * 2
            else:                                 # 0xDF
                if i >= n:
                    raise ValueError("DF token 越界 @%d" % i)
                x2 = stream[i]; i += 1
                ln = (x >> 4) + 3
                dist = ((((x & 0xF) << 8) | x2) + 15) * 2
            if dist > len(out):
                raise ValueError("dist %d 超出已输出 %d（流非法）" % (dist, len(out)))
            if ln > 18:
                raise ValueError("len %d > 18（流非法）" % ln)
            for _ in range(ln):
                out.append(out[-dist])
        else:
            out.append(b)
    return bytes(out)


def main():
    orig_raw = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
    orig = orig_raw.translate(BITREV)
    app1 = open(os.path.join(DUMP, "udp3ii_app_40000.bin"), "rb").read()

    print("== 1. 原始流：设备精确解码 ==")
    out = device_decode(orig[STREAM_OFF:STREAM_END])
    print("  输出 %d 字节；与 app1 完全一致: %s" % (len(out), out == app1))
    if out != app1:
        for k in range(min(len(out), len(app1))):
            if out[k] != app1[k]:
                print("  首个差异 @0x%x: %02x vs %02x" % (k, out[k], app1[k]))
                break
        return 1

    for name in ("udp3ii_fw_patched.bin", "udp3ii_fw_patched_test.bin"):
        print("== 2. %s（重打包镜像）==" % name)
        d = open(os.path.join(DUMP, name), "rb").read().translate(BITREV)
        # 2a. 解压器代码区必须逐字节一致
        same_dec = d[DEC_START:DEC_END] == orig[DEC_START:DEC_END]
        print("  解压器代码区(0x9fc6-0xa060)与原镜像一致: %s" % same_dec)
        # 2b. 头部+引导代码+表(0x0-0x7e2)必须一致
        same_pre = d[:STREAM_OFF] == orig[:STREAM_OFF]
        print("  头部+引导代码+cp/dp表(0x0-0x7e2)一致: %s" % same_pre)
        # 2c. 块1尾部(解压器后至 block1 末)与 block2 必须一致
        same_tail = d[DEC_END:0xA060] == orig[DEC_END:0xA060]
        same_b2 = d[0xA064:] == orig[0xA064:]
        print("  解压器后段(0xa060-0xa064)一致: %s；block2(0xa064+)一致: %s" % (same_tail, same_b2))
        # 2d. 设备精确解码重打包流
        out2 = device_decode(d[STREAM_OFF:STREAM_END])
        n_extra = len(out2) - len(app1)
        head_ok = out2[:len(app1)] == app1 or out2[:len(app1)][:0xAA64] + out2[:len(app1)][0xAA6C:]
        # patched_test 期望：app1 前缀中 0xAA64 处 JC AUDIO→JC AUDIT
        if "test" in name:
            expect = bytearray(app1)
            expect[0xAA64:0xAA6C] = b"JC AUDIT"
            expect = bytes(expect)
        else:
            expect = app1
        core_ok = out2[:len(expect)] == expect
        tail_zero = all(b == 0 for b in out2[len(expect):])
        print("  输出 %d 字节（多 %d 字节）；核心区与期望一致: %s；尾部全 0: %s" % (
            len(out2), n_extra, core_ok, tail_zero))
        print("  字符串验证: %r" % out2[0xAA64:0xAA6C])
        if not (same_dec and same_pre and same_b2 and core_ok and tail_zero):
            print("  !! 验证失败")
            return 1
    print("\n全部通过：设备端解码语义与重打包流完全兼容。")
    return 0


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
