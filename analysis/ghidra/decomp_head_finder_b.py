# -*- coding: utf-8 -*-
"""EP0/vendor + 0x40dac helper 簇函数头定位（第二批反编译目标）"""
import re, sys, os
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
TP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp"
ADDR = re.compile(r"^([0-9a-f]{8})\s+(.+?)\s*$")

def load(fn):
    m = {}
    for ln in open(os.path.join(D, fn), encoding="utf-8", errors="replace"):
        mm = ADDR.match(ln)
        if mm:
            m.setdefault(int(mm.group(1), 16), mm.group(2).strip())
    return m

ENT = re.compile(r"^(dual)?entsp")

def heads_for(TXT, probes):
    addrs = sorted(TXT)
    out = set()
    for p in probes:
        if p not in TXT:
            cand = [a for a in addrs if p - 0x80 <= a <= p + 4]
            if not cand: continue
            p = cand[-1]
        i = addrs.index(p)
        for j in range(i, max(-1, i - 500), -1):
            if ENT.match(TXT[addrs[j]]):
                out.add(addrs[j]); break
        else:
            out.add(p)
    return sorted(out)

# app1: EP0/描述符 + 0x40dac helper 链 + AudioHub 关联
T1 = {}
for fn in ["ghidra_listing_app3.txt", "ghidra_app1_v2.txt", "ghidra_listing_app_full.txt",
           "ghidra_listing_app.txt", "ghidra_sweep_app.txt"]:
    for a, t in load(fn).items():
        T1.setdefault(a, t)
p1 = [0x4021c, 0x40224, 0x40244, 0x4031c, 0x403b8, 0x403c0, 0x40600, 0x40618, 0x40698,
      0x40d94, 0x40d34, 0x437f8, 0x43910, 0x41ae0, 0x4a420, 0x435c4, 0x41788, 0x406b0,
      0x406c8, 0x40aa4, 0x40a8c, 0x461a4, 0x44340, 0x4175c, 0x454a8, 0x400c6]
h1 = heads_for(T1, p1)
open(os.path.join(TP, "decomp_targets_app1_b.txt"), "w").write("\n".join("0x%05x" % x for x in h1))
print("app1-b heads:", ["0x%05x" % x for x in h1])

# app2: SPDIF dispatch + I2C helper + 面板族
T2 = {}
for fn in ["ghidra_listing_app2_full.txt", "ghidra_listing_app2_initial.txt"]:
    for a, t in load(fn).items():
        T2.setdefault(a, t)
p2 = [0x407a0, 0x40a28, 0x40d70, 0x40264, 0x4574c, 0x457d8, 0x4e4c6, 0x4e65e, 0x4ff7c,
      0x4fdb4, 0x4fea4, 0x50274, 0x4f9d0, 0x4a39c, 0x401ec, 0x401e0, 0x44ee0, 0x45588]
h2 = heads_for(T2, p2)
open(os.path.join(TP, "decomp_targets_app2_b.txt"), "w").write("\n".join("0x%05x" % x for x in h2))
print("app2-b heads:", ["0x%05x" % x for x in h2])
