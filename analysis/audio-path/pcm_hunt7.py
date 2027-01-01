# -*- coding: utf-8 -*-
"""v7：cp 表静态解引用 + init t[] par 线程创建点 + app2 crt"""
import re, sys, os, struct
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
OUTP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp\pcm_hunt7_out.txt"
ADDR = re.compile(r"^([0-9a-f]{8})\s+(.+?)\s*$")

APPS = {
    "app1_tile0": {
        "img": "udp3ii_app_40000.bin", "cp": 0x4a4d0, "dp": 0x4aba0,
        "listings": ["ghidra_listing_app3.txt", "ghidra_app1_v2.txt", "ghidra_listing_app_full.txt",
                     "ghidra_listing_app.txt", "ghidra_sweep_app.txt"],
        "img_end": 0x4cc08,
    },
    "app2_tile1": {
        "img": "udp3ii_app2_40000.bin", "cp": 0x5b500, "dp": 0x5ba60,
        "listings": ["ghidra_listing_app2_full.txt", "ghidra_listing_app2_initial.txt"],
        "img_end": 0x5c8d5,
    },
}

def load(fn):
    m = {}
    p = os.path.join(D, fn)
    if not os.path.exists(p): return m
    for ln in open(p, encoding="utf-8", errors="replace"):
        mm = ADDR.match(ln)
        if mm:
            m.setdefault(int(mm.group(1), 16), mm.group(2).strip())
    return m

def rd(app, addr, n=1):
    raw = APPS[app]["raw"]
    off = addr - 0x40000
    if off < 0 or off + 4 * n > len(raw): return None
    return struct.unpack_from("<%dI" % n, raw, off)

f = open(OUTP, "w", encoding="utf-8")
for gname, cfg in APPS.items():
    cfg["raw"] = open(os.path.join(D, cfg["img"]), "rb").read()
    TXT = {}
    for fn in cfg["listings"]:
        for a, t in load(fn).items():
            TXT.setdefault(a, t)
    addrs = sorted(TXT)
    f.write("\n########## %s（cp=0x%05x） ##########\n" % (gname, cfg["cp"]))

    # 1) crt 头 dump（前 0x140）
    f.write("--- CRT 0x40000..0x40140 ---\n")
    for a in addrs:
        if 0x40000 <= a < 0x40140:
            f.write("   %05x  %s\n" % (a, TXT[a]))

    # 2) init t[] 线程创建点（par 线程）
    f.write("\n--- init t[] 线程创建点（par）---\n")
    for i, a in enumerate(addrs):
        t = TXT[a]
        if re.match(r"^init\s+t\[", t):
            ctx = [TXT.get(addrs[j], "?") for j in range(max(0, i-8), i+4)]
            f.write("  @0x%05x  %s\n     ctx: %s\n" % (a, t, " ; ".join(ctx)))

    # 3) ldap 指令汇总（线程入口地址线索）
    f.write("\n--- ldap 数值清单（去重） ---\n")
    ldaps = {}
    for a in addrs:
        m = re.match(r"^ldap\s+(r\d+),0x([0-9a-f]+)", TXT[a])
        if m:
            v = int(m.group(2), 16)
            ldaps.setdefault("0x%05x" % v, []).append("0x%05x" % a)
    for v, sites in sorted(ldaps.items()):
        f.write("  %s ← %s\n" % (v, ",".join(sites[:6])))

    # 4) cp 槽位解引用
    f.write("\n--- cp 关键槽位解引用 ---\n")
    cp = cfg["cp"]
    for slot in [0x1b, 0x106, 0x107, 0x108, 0x109, 0x10a, 0x10b, 0x10c, 0x10d, 0x10e, 0x111, 0x90]:
        v = rd(gname, cp + 4 * slot)
        if v is None:
            f.write("  cp[0x%x] = 超界\n" % slot); continue
        val = v[0]
        note = ""
        # 若 val 落在镜像内则继续解引用（数组）
        if 0x40000 <= val < cfg["img_end"]:
            note = " → 指向镜像内"
        f.write("  cp[0x%-4x] = 0x%08x%s\n" % (slot, val, note))
        # init 数组：读 16 项
        if slot in (0x108, 0x109) and 0x40000 <= val < cfg["img_end"]:
            arr = rd(gname, val, 16)
            if arr:
                f.write("      array@0x%05x: %s\n" % (val, ", ".join("0x%08x" % x for x in arr)))
        if slot == 0x107 and 0x40000 <= val < cfg["img_end"]:
            tgt = rd(gname, val, 1)
            if tgt: f.write("      *cp[0x107] = 0x%08x\n" % tgt[0])
    # cp[0x1b] 解引用两层
    v = rd(gname, cp + 4 * 0x1b)
    if v and 0x40000 <= v[0] < cfg["img_end"]:
        t2 = rd(gname, v[0], 1)
        if t2: f.write("  **cp[0x1b] = 0x%08x（thunk 目标）\n" % t2[0])
f.close()
print("OK ->", OUTP)
