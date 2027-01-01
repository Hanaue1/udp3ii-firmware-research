# 对账②：厂商 app1 crt0 表 24 槽原始值 + dp 池上下文
import struct
APP1 = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump\udp3ii_app_40000.bin"
BASE = 0x40000
img = open(APP1,'rb').read()
w = lambda a: struct.unpack_from('<I', img, a-BASE)[0]

print("=== 24 init-table dp 槽 0x4cbb0..0x4cc10 原始值 ===")
for i in range(24):
    a = 0x4CBB0 + 4*i
    v = w(a)
    tag = ""
    if (v>>16) in (1,4,8,16) and ((v>>8)&0xff)<=16: tag = "PORT"
    if (v>>16)==2: tag = "CLOCK#%d" % ((v>>8)&0xff)
    print(f"slot[{i:02d}] @0x{a:x} = 0x{v:08x}  {tag}")

print("\n=== 相邻上下文 0x4cc10..0x4cc60 ===")
for i in range(20):
    a = 0x4CC10 + 4*i
    if a-BASE+4 > len(img): break
    v = w(a); print(f"@0x{a:x} = 0x{v:08x}")

# 函数表 #7..#21 的指针对应体里的 dp 引用已无法从函数推——直接扫 0x4cbb0 区
# 另：从清单里抓 XUD 线程区（0x47xxx flash簇之外）— 输出 0x44000-0x45000 中含 'setc res' 的行数统计
import re
LIST = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump\ghidra_listing_app.txt"
hit=0
for ln in open(LIST, encoding='utf-8', errors='replace'):
    m = re.match(r'^([0-9a-f]{8})\s+(.*)$', ln)
    if not m: continue
    a = int(m.group(1),16); s = m.group(2)
    if 'res[' in s and ('setc' in s or 'settw' in s or 'setclk' in s):
        hit += 1
print(f"\n全清单 setc/settw/setclk res[] 指令数: {hit}")
