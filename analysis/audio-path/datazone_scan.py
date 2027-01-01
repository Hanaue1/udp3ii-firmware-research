# -*- coding: utf-8 -*-
"""app1/app2 反汇编覆盖分析：找未反汇编的大块数据区（字体/系数表特征）
+ 在数据区里找 6 值滤波选择 / 5 值亮度 / 4 值输出模式的状态存储特征
"""
import re, sys, os

D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
sys.stdout.reconfigure(encoding="utf-8")
ADDR = re.compile(r"^([0-9a-f]{8})\s")

def coverage(fn, img_fn, base, tag):
    code_addrs = set()
    for line in open(os.path.join(D, fn), encoding="utf-8", errors="replace"):
        m = ADDR.match(line)
        if m:
            code_addrs.add(int(m.group(1), 16))
    img = open(os.path.join(D, img_fn), "rb").read()
    end = base + len(img)
    gaps = []
    prev = None
    a = base
    covered = sorted(code_addrs)
    # 用区间合并
    cur_s = None
    cur_e = None
    for c in covered:
        if cur_e is None:
            cur_s = cur_e = c
        elif c <= cur_e + 4:
            cur_e = c
        else:
            gaps.append((cur_s, cur_e))
            cur_s = cur_e = c
    if cur_s is not None:
        gaps.append((cur_s, cur_e))
    # 数据缺口 = 全范围中不在 code 区间的部分
    datagaps = []
    pos = base
    for s, e in gaps:
        if s > pos:
            datagaps.append((pos, s))
        pos = max(pos, e + 2)
    if pos < end:
        datagaps.append((pos, end))
    big = [(s, e) for s, e in datagaps if e - s >= 256]
    total_data = sum(e - s for s, e in datagaps)
    print("== %s: 代码指令数 %d；数据区 %.1f KB；>=256B 的大块 %d 个 ==" % (
        tag, len(covered), total_data / 1024, len(big)))
    big.sort(key=lambda se: se[1] - se[0], reverse=True)
    for s, e in big[:18]:
        off = s - base
        blob = img[off:off + (e - s)]
        # 统计特征：非零密度、是否 2/4 字节重复
        nz = sum(1 for b in blob if b) / max(1, len(blob))
        uniq16 = len(set(blob[i:i + 2] for i in range(0, len(blob) - 1, 2)))
        print("  data 0x%05x..0x%05x (%5d B) off=0x%05x 非零率=%.2f 16位去重=%d" % (
            s, e, e - s, off, nz, uniq16))
    return img, base, datagaps

i1, b1, g1 = coverage("ghidra_listing_app_full.txt", "udp3ii_app_40000.bin", 0x40000, "app1 tile0")
print()
i2, b2, g2 = coverage("ghidra_listing_app2_full.txt", "udp3ii_app2_40000.bin", 0x40000, "app2 tile1")
