# -*- coding: utf-8 -*-
"""PCM I2S 主循环猎手 v2：合并 app1 全部清单，端口I/O/bitrev/函数全景/调用者检索"""
import re, sys, os, struct
sys.stdout.reconfigure(encoding="utf-8")
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
APP1_BIN = os.path.join(D, "udp3ii_app_40000.bin")
FILES = ["ghidra_app1_v2.txt", "ghidra_listing_app3.txt", "ghidra_listing_app_full.txt", "ghidra_listing_app.txt"]
ADDR = re.compile(r"^([0-9a-f]{8})\s+(.+?)\s*$")

def load(fn):
    m = {}
    for ln in open(os.path.join(D, fn), encoding="utf-8", errors="replace"):
        mm = ADDR.match(ln)
        if mm:
            a = int(mm.group(1), 16)
            t = mm.group(2).strip()
            m.setdefault(a, t)
    return m

merged = {}
for fn in FILES:
    for a, t in load(fn).items():
        merged.setdefault(a, (t, fn))
addrs = sorted(merged)
apos = {a: i for i, a in enumerate(addrs)}
print("== 合并后 app1 指令数：%d，范围 0x%05x..0x%05x ==" % (len(addrs), addrs[0], addrs[-1]))

def text(a): return merged.get(a, ("??",))[0]
def src(a): return merged.get(a, ("", "?"))[1]

PORT_IO = re.compile(r"^(out\s+res\[|out\s+r\d+,res\[|in\s+res\[|in\s+r\d+,res\[|outshr|inshr|bitrev)")
CTRL   = re.compile(r"^(setc\s+res\[|setd\s+res\[|setev|getr|freer)")

# ---------- A. 端口 I/O 位点（带前导）----------
hits = [(a, text(a)) for a in addrs if PORT_IO.match(text(a))]
print("\n== A. 端口I/O 指令位点：共 %d 处 ==" % len(hits))
for a, t in hits:
    i = apos[a]
    pre = " ; ".join(text(x) for x in addrs[max(0, i-6):i])
    print("  0x%05x  %-38s | pre6: %s" % (a, t, pre[:130]))

# ---------- B. bitrev 上下文（±8）----------
brev = [a for a, t in hits if t.startswith("bitrev")]
print("\n== B. bitrev 位点 ±8 上下文（共 %d） ==" % len(brev))
for a in brev:
    i = apos[a]
    print("\n-- 0x%05x (src=%s) --" % (a, src(a)))
    for x in addrs[max(0, i-8):i+9]:
        print("   %05x  %s" % (x, text(x)))

# ---------- C. 函数全景 ----------
ENT = re.compile(r"^(dual)?entsp")
def func_window(target, name, back_lines=140):
    if target not in apos:
        print("\n== C. %s @0x%05x：不在清单中 ==" % (name, target)); return
    ti = apos[target]
    lo = 0
    for j in range(ti, max(-1, ti-back_lines), -1):
        if ENT.match(text(addrs[j])):
            lo = j; break
    else:
        lo = ti - 40 if ti > 40 else 0
    hi = ti
    for j in range(ti, min(len(addrs), ti+2000)):
        if re.match(r"^retsp", text(addrs[j])):
            hi = j; break
    n = hi - lo + 1
    print("\n== C. %s：函数窗 0x%05x..0x%05x（%d 行） ==" % (name, addrs[lo], addrs[hi], n))
    for x in addrs[lo:hi+1][:420]:
        print("   %05x  %s" % (x, text(x)))
    if n > 420: print("   ...（截断，共 %d 行）" % n)

func_window(0x44f18, "疑似PCM主循环")
func_window(0x471e4, "从机读循环")
func_window(0x4748c, "端口复位")

# ---------- E. 目标地址操作数搜索（调用者猎杀）----------
print("\n== E. 目标地址出现位置（全部清单 + 原始字节） ==")
targets = [0x44f18, 0x471e4, 0x472d4, 0x47460, 0x4748c, 0x4022e, 0x45526, 0x45abc, 0x413a4]
for tg in targets:
    word = "%08x" % tg
    word_w = "0x%08x" % tg
    short = "0x%x" % tg
    refs = []
    for a in addrs:
        t = text(a)
        if (word_w in t) or (short in t and re.search(r"\b(bu|bl|bt|bf|ldap|ldaw|ldc)\b", t)) or (("0x%05x" % tg) in t and re.match(r"^(bu|bl|bt|bf|ldap|ldaw)", t)):
            refs.append((a, t))
    if refs:
        print("  目标 0x%05x 被引用 %d 处：" % (tg, len(refs)))
        for a, t in refs:
            print("    0x%05x  %s   [ctx: %s]" % (a, t, " ; ".join(text(x) for x in addrs[max(0,apos[a]-3):apos[a]])[:120]))
    else:
        print("  目标 0x%05x：清单中无引用" % tg)

# ---------- F. 原始二进制词扫描 ----------
print("\n== F. app1 原始镜像中等于目标地址的 32 位词 ==")
raw = open(APP1_BIN, "rb").read()
for tg in targets:
    needle = struct.pack("<I", tg)
    offs = [i for i in range(0, len(raw)-3, 2) if raw[i:i+4] == needle]
    aligned = [i for i in range(0, len(raw)-3, 4) if raw[i:i+4] == needle]
    print("  0x%05x：2字节对齐命中 %s（词对齐 %s）" % (tg, [hex(0x40000+i) for i in offs][:8] or "-", [hex(0x40000+i) for i in aligned][:8] or "-"))

# ---------- G. getr/ldap 汇总（par 线程创建线索）----------
print("\n== G. getr 指令（资源分配）分布 ==")
for a in addrs:
    t = text(a)
    if t.startswith("getr"):
        i = apos[a]
        print("  0x%05x  %-24s pre: %s" % (a, t, " ; ".join(text(x) for x in addrs[max(0, i-2):i])[:90]))
