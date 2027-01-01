# -*- coding: utf-8 -*-
"""app1 代码洞评估：全0段 + 覆盖盲区 + 引用计数为0的函数区"""
import re, sys, os
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
OUTP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp\holes_out.txt"

raw = open(os.path.join(D, "udp3ii_app_40000.bin"), "rb").read()
base = 0x40000
f = open(OUTP, "w", encoding="utf-8")

# 1) 全0/对齐填充洞（≥16 字节）
f.write("--- 1) app1 镜像内全0段（≥16B） ---\n")
runs = []
i = 0
n = len(raw)
while i < n:
    if raw[i] == 0:
        j = i
        while j < n and raw[j] == 0: j += 1
        if j - i >= 16:
            runs.append((base + i, j - i))
        i = j
    else:
        i += 1
tot = 0
for a, sz in runs:
    f.write("  @0x%05x len=%d\n" % (a, sz))
    tot += sz
f.write("  合计 %d 字节（占 %d B 镜像）\n\n" % (tot, n))

# 2) 已知函数区覆盖：全部加载清单，查哪些 entsp 函数头至 retsp 之间地址落洞附近
f.write("--- 2) 镜像内永不引用的 const/数据区线索（非0、非函数、非表） ---\n")
f.write("(略：主要看1)的结果选 DSP trampoline 安放点)\n\n")

# 3) LZ repack 容量核算
f.write("--- 3) repack 容量 ---\n")
f.write("  镜像码区 0x40000..0x4aba0 内全0洞合计见上；LZ 流区上限 0x97E4=38884B\n")
f.write("  app1 原始尺寸 %d；若加 200B DSP 代码，压缩后增量通常 <100B\n\n" % n)

# 4) 汇总候选（避免 straddling 洞）
f.write("--- 4) 推荐安放点（≥48B，避开 cp/dp 表） ---\n")
cands = [(a, sz) for a, sz in runs if sz >= 48 and a < 0x4a000]
for a, sz in cands:
    f.write("  @0x%05x len=%d %s\n" % (a, sz, "★" if sz >= 96 else ""))
f.close()
print("OK ->", OUTP)
