# -*- coding: utf-8 -*-
"""打印 app1 tile0 音频输出循环代码窗（0x471c0..0x474a0），找样本装载点"""
import re, sys, os
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"

def window(fn, lo, hi):
    out = []
    for ln in open(os.path.join(D, fn), encoding="utf-8", errors="replace"):
        m = re.match(r"^([0-9a-f]{8})\s+(.*)$", ln)
        if m:
            a = int(m.group(1), 16)
            if lo <= a <= hi:
                out.append("%05x  %s" % (a, m.group(2)))
    return out

# app1 输出循环全景
w = window("ghidra_listing_app_full.txt", 0x471c0, 0x474a0)
print("== app1 (tile0) 0x471c0..0x474a0 共 %d 行 ==" % len(w))
for l in w:
    print(l)
