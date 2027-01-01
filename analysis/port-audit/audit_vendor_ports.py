# 对账①：厂商固件 tile0(app1) crt0 端口初始化表提取
# 依据 firmware_dump_notes.md 阶段II：dp base=0x4aba0; 24个init函数 0x44664 起 +0x30; 表@0x4aae8
import struct, re, sys

DUMP = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
LIST = DUMP + r"\ghidra_listing_app.txt"
APP1 = DUMP + r"\udp3ii_app_40000.bin"
BASE = 0x40000
DPB  = 0x4ABA0          # dp 池基址 (cp[0x106]=0x4aba0)
TAB  = 0x4AAE8          # cp[0x108] -> 24 函数指针表
FN0, STRIDE, NF = 0x44664, 0x30, 24

img = open(APP1, 'rb').read()
w = lambda a: struct.unpack_from('<I', img, a - BASE)[0]
assert len(img) >= (0x4CC00 - BASE), len(img)

W2P1 = {0:'A',1:'B',2:'C',3:'D',4:'E',5:'F',6:'G',7:'H',8:'I',9:'J',10:'K',11:'L',12:'M',13:'N',14:'O',15:'P',16:'Q'}
def portname(v):
    width = v >> 16
    if width not in (1,4,8,16): return None
    seq = (v >> 8) & 0xFF
    pfx = {1:'1',4:'4',8:'8',16:'16'}[width]
    n = W2P1.get(seq)
    if n is None: return None
    return f"{pfx}{n}"

# 1) 函数指针表
tbl = [w(TAB + 4*i) for i in range(NF)]
print("=== table @0x4aae8 (24 words) ===")
for i, p in enumerate(tbl):
    off = p - FN0
    ok = (FN0 <= p < FN0 + NF*STRIDE) and (off % STRIDE == 0)
    print(f"[{i:02d}] 0x{p:05x}  {'ok fn#%d' % (off//STRIDE) if ok else 'ANOMALY'}")

# 2) 函数体中的 dp 引用（取 Ghidra 清单）
lines = open(LIST, encoding='utf-8', errors='replace').read().splitlines()
insns = []
for ln in lines:
    m = re.match(r'^([0-9a-f]{8})\s+(.*)$', ln)
    if m:
        insns.append((int(m.group(1),16), m.group(2).strip()))
fmap = {}
for a, s in insns:
    fmap.setdefault(a, []).append(s)
# Ghidra 清单里同地址会有 FALL_THROUGH 等后缀；拼成一句
merge = {a: ' | '.join(v) for a, v in fmap.items()}

print("\n=== 24 init functions: dp slot -> port const -> ops ===")
result = {}
for i, p in enumerate(tbl):
    if not (FN0 <= p < FN0 + NF*STRIDE) or (p - FN0) % STRIDE:
        continue
    body = []
    for a in range(p, min(p + STRIDE, FN0 + NF*STRIDE), 2):   # xs2 大多为32位指令，但清单含16位半址；按地址聚合
        if a in merge: body.append(f"{a:05x} {merge[a]}")
    text = ' ; '.join(body)
    dps = re.findall(r'dp\[0x([0-9a-f]+)\]', text)
    slots, ports = [], []
    for d in dps:
        idx = int(d, 16)
        if idx == 0: continue
        addr = DPB + 4*idx
        if BASE + 8 <= addr <= BASE + len(img) - 4:
            v = w(addr)
            slots.append((idx, addr, v))
    line = f"fn#{i:02d}@0x{p:05x}: "
    for idx, addr, v in slots:
        pn = portname(v)
        ports.append(pn)
        line += f"dp[0x{idx:x}]@0x{addr:x}=0x{v:08x}{'->'+str(pn) if pn else ''}  "
    result[i] = (ports, text)
    print(line if line.strip() else f"fn#{i:02d}@0x{p:05x}: [no dp refs] body={text[:120]}")

print("\n=== 全表提取出的端口序列 ===")
allports = [p for i in sorted(result) for p in result[i][0]]
for i in sorted(result):
    print(f"fn#{i:02d}: {result[i][0]}")

# 3) 交叉验证：dp 池(0x4a000-0x4cc38)里所有匹配端口格式的常量
print("\n=== dp 池全部端口常量（交叉核验） ===")
pool = {}
for off in range((0x4A000 - BASE), len(img) - 3, 4):
    v = struct.unpack_from('<I', img, off)[0]
    pn = portname(v)
    if pn:
        pool.setdefault(pn, []).append(0x40000 + off)
for pn in sorted(pool, key=lambda x: (len(x), x)):
    print(f"{pn}: {len(pool[pn])} 处 @{[hex(a) for a in pool[pn][:4]]}")
