# -*- coding: utf-8 -*-
"""v4：端口I/O 寄存器回溯——区分真端口写（dp/cp来源）与 chanend 写（getr/sp来源），双 tile 并扫"""
import re, sys, os
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
OUTP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp\pcm_hunt4_out.txt"
ADDR = re.compile(r"^([0-9a-f]{8})\s+(.+?)\s*$")

GROUPS = {
    "app1_tile0": ["ghidra_listing_app3.txt", "ghidra_app1_v2.txt", "ghidra_listing_app_full.txt",
                   "ghidra_listing_app.txt", "ghidra_sweep_app.txt"],
    "app2_tile1": ["ghidra_listing_app2_full.txt", "ghidra_listing_app2_initial.txt"],
}

IO_RE = re.compile(
    r"""^(?:
        out\s+res\[(?P<oport>r\d+)\],(?P<oval>r\d+)
      | in\s+(?P<ival>r\d+),res\[(?P<iport>r\d+)\]
      | outpw\s+res\[(?P<pwport>r\d+)\],(?P<pwval>r\d+),(?P<pwn>\d+)
      | outshr\s+res\[(?P<osport>r\d+)\],(?P<osval>r\d+)
      | inshr\s+(?P<isval>r\d+),res\[(?P<isport>r\d+)\]
    )""", re.VERBOSE)

def load(fn):
    m = {}
    p = os.path.join(D, fn)
    if not os.path.exists(p): return m
    for ln in open(p, encoding="utf-8", errors="replace"):
        mm = ADDR.match(ln)
        if mm:
            m.setdefault(int(mm.group(1), 16), mm.group(2).strip())
    return m

TXT = {}

def trace_reg(addrs, i, reg, back=30):
    pat_ld = re.compile(r"^ldw\s+%s,(dp|cp)\[(0x[0-9a-f]+)\]" % re.escape(reg))
    pat_ldaw = re.compile(r"^ldaw\s+%s,(dp|cp)\[(0x[0-9a-f]+)\]" % re.escape(reg))
    pat_getr = re.compile(r"^getr\s+%s,(0x[0-9a-f]+)" % re.escape(reg))
    pat_sp = re.compile(r"^ldw\s+%s,sp\[" % re.escape(reg))
    pat_r = re.compile(r"^(ldw|ldaw|mov)\s+%s," % re.escape(reg))
    for j in range(i, max(-1, i-back), -1):
        t = TXT.get(addrs[j], "")
        m = pat_ld.match(t) or pat_ldaw.match(t)
        if m: return ("PORT", "%s[%s]" % (m.group(1), m.group(2)))
        m = pat_getr.match(t)
        if m: return ("GETR", m.group(1))
        if pat_sp.match(t): return ("SP", "")
        if pat_r.match(t): return ("REG", t[:40])
    return ("?", "")

f = open(OUTP, "w", encoding="utf-8")
for gname, files in GROUPS.items():
    TXT = {}
    for fn in files:
        for a, t in load(fn).items():
            TXT.setdefault(a, t)
    addrs = sorted(TXT)
    f.write("\n########## %s：合并 %d 条指令 0x%05x..0x%05x ##########\n" % (gname, len(addrs), addrs[0], addrs[-1]))
    portmap = {}
    sites = []
    for i, a in enumerate(addrs):
        t = TXT[a]
        m = IO_RE.match(t)
        if not m: continue
        if m.group("oport"):  kind, probe = "out", m.group("oport")
        elif m.group("iport"): kind, probe = "in", m.group("iport")
        elif m.group("pwport"): kind, probe = "outpw", m.group("pwport")
        elif m.group("osport"): kind, probe = "outshr", m.group("osport")
        else: kind, probe = "inshr", m.group("isport")
        k, det = trace_reg(addrs, i, probe)
        sites.append((a, kind, k, det, t))
        if k == "PORT":
            portmap.setdefault(det, []).append((a, kind))
    f.write("端口资源占用汇总:\n")
    for slot, lst in sorted(portmap.items(), key=lambda kv: -len(kv[1])):
        f.write("  %s : %d 处 (%s)\n" % (slot, len(lst), ",".join("0x%x:%s" % (x, kd) for x, kd in lst[:16])))
    f.write("\n真端口 I/O 位点明细（PORT 来源，含 ±6 上下文）:\n")
    for a, kind, k, det, t in sites:
        if k != "PORT": continue
        i = addrs.index(a)
        f.write("\n-- 0x%05x  [%s port %s]  %s\n" % (a, kind, det, t))
        for x in addrs[max(0, i-6):i+7]:
            f.write("     %05x  %s\n" % (x, TXT[x]))
    nport = sum(1 for s in sites if s[2] == "PORT")
    ngetr = sum(1 for s in sites if s[2] == "GETR")
    nsp = sum(1 for s in sites if s[2] == "SP")
    f.write("\n统计：总 I/O 位点 %d；PORT %d；GETR %d；SP %d；其他 %d\n"
            % (len(sites), nport, ngetr, nsp, len(sites)-nport-ngetr-nsp))
f.close()
print("OK ->", OUTP)
