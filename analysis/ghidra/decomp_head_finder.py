# -*- coding: utf-8 -*-
"""确定目标写口/簇的函数头（向上最近 entsp/dualentsp/ketsp），生成 headless 地址参数"""
import re, sys, os
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
TP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp"
ADDR = re.compile(r"^([0-9a-f]{8})\s+(.+?)\s*$")

def load(fn):
    m = {}
    p = os.path.join(D, fn)
    if not os.path.exists(p): return m
    for ln in open(p, encoding="utf-8", errors="replace"):
        mm = ADDR.match(ln)
        if mm:
            m.setdefault(int(mm.group(1), 16), mm.group(2).strip())
    return m

ENT = re.compile(r"^(dual)?entsp")

def find_heads(TXT, probes):
    addrs = sorted(TXT)
    heads = set()
    for p in probes:
        if p not in TXT:
            # 未覆盖点：向上扫 0x200 找最近的已知地址区，仍找不到就跳过
            cand = [a for a in addrs if p - 0x100 <= a <= p + 4]
            if not cand:
                continue
            p = cand[-1]
        i = addrs.index(p)
        for j in range(i, max(-1, i - 400), -1):
            if ENT.match(TXT[addrs[j]]):
                heads.add(addrs[j]); break
        else:
            heads.add(p)
    return sorted(heads)

# ---- app1 ----
T1 = {}
for fn in ["ghidra_listing_app3.txt", "ghidra_app1_v2.txt", "ghidra_listing_app_full.txt",
           "ghidra_listing_app.txt", "ghidra_sweep_app.txt"]:
    for a, t in load(fn).items():
        T1.setdefault(a, t)
p1 = [0x40a78, 0x40f28, 0x40f6c, 0x41064, 0x410ac, 0x40e0c, 0x40e44, 0x40e68, 0x40e8c,
      0x410e0, 0x41130, 0x41178, 0x41290, 0x4022e, 0x413a4, 0x41698,
      0x48880, 0x48d9c, 0x4917c, 0x49200, 0x48b74, 0x49efc, 0x49f2e, 0x48b6c, 0x4926c,
      0x4553c, 0x44bd4, 0x40102, 0x40720, 0x45a3c, 0x4601c]
p1 = [x for x in p1 if x]
h1 = find_heads(T1, p1)
open(os.path.join(TP, "decomp_targets_app1.txt"), "w").write("\n".join("0x%05x" % x for x in h1))
print("app1 heads:", ["0x%05x" % x for x in h1])

# ---- app2 ----
T2 = {}
for fn in ["ghidra_listing_app2_full.txt", "ghidra_listing_app2_initial.txt"]:
    for a, t in load(fn).items():
        T2.setdefault(a, t)
p2 = [0x416f8, 0x417a0, 0x41bd8, 0x4210c, 0x401e0, 0x401a8, 0x45550, 0x45588, 0x455a0,
      0x455b4, 0x44f8c, 0x41208, 0x454c4, 0x4562c, 0x456b0, 0x4532c, 0x4534c, 0x40130,
      0x40162, 0x40170, 0x41888, 0x41c24, 0x41d38, 0x42054, 0x42138, 0x4561c, 0x49766,
      0x49c68, 0x4a1a0, 0x47a30, 0x484bc, 0x40270, 0x5b9e4, 0x40126]
p2 = [x for x in p2 if x]
h2 = find_heads(T2, p2)
open(os.path.join(TP, "decomp_targets_app2.txt"), "w").write("\n".join("0x%05x" % x for x in h2))
print("app2 heads:", ["0x%05x" % x for x in h2])
