# -*- coding: utf-8 -*-
"""LJ 容量实验 v2：填洞→repack→看压缩尺寸
实验1: 186B 高熵(随机) —— 压缩最差情形下限
实验2: 186B 结构化 DSP 代码形(重复模式) —— 贴近真实
实验3: 递增填充扫描，找到真实预算上限"""
import sys, os, importlib.util, shutil, subprocess, random
sys.stdout.reconfigure(encoding="utf-8")
WS = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间"
D = os.path.join(WS, "UDP-3ii_DFU只读探测")
spec = importlib.util.spec_from_file_location("repack", os.path.join(D, "repack_firmware.py"))
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)

base = bytearray(open(os.path.join(D, "dump", "udp3ii_app_40000.bin"), "rb").read())
HOLES = [(0x48aa2 - 0x40000, 94), (0x48c00 - 0x40000, 92), (0x48de0 - 0x40000, 28)]
CAP = rp.STREAM_LEN
orig_comp = rp.compress(bytes(base))
print("原始 app1 LZ 尺寸: %d / 上限 %d / 余量 %d" % (len(orig_comp), CAP, CAP - len(orig_comp)))

random.seed(0xC0FFEE)

def mkfill(kind, total):
    """kind: 'rand' 高熵 | 'dsp' 结构化(XCore 指令形：2/4字节短指令+重复 helper 调用形态)"""
    chunk = bytearray()
    while len(chunk) < total:
        if kind == "rand":
            chunk += bytes(random.randrange(256) for _ in range(min(64, total - len(chunk))))
        else:  # dsp 仿真：bl 指令(4B) + ldw/shl/mul 形态(2-4B) 交替 + 段间重复模式
            seg = bytearray()
            seg += bytes([0x0F, 0xF0, 0x40, 0x77])               # entsp 形态
            for k in range(12):
                seg += bytes([random.randrange(0, 4) | 0x0, 0x21, 0x0A, 0x10][0:2])  # ldw 形态
                seg += bytes([0xC5, random.randrange(256), 0x00, 0x44])              # 32bit op 形态
            seg += bytes([0x0A, 0x3B, 0x00, 0x6D])               # bl 形态
            chunk += seg[:total - len(chunk)]
    return bytes(chunk[:total])

# 原压缩校验基准可复现：compress(base)==orig_comp
for kind, total in [("rand", 186), ("dsp", 186), ("rand", 94), ("dsp", 214), ("rand", 214), ("dsp", 300), ("rand", 300), ("dsp", 500), ("dsp", 800), ("dsp", 1200)]:
    test = bytearray(base)
    off_in_holes = 0
    remaining = total
    for off, sz in HOLES:
        if remaining <= 0: break
        take = min(sz, remaining)
        start = off + (sz - min(sz, remaining))  # 简化：从头填
        test[off:off + take] = mkfill(kind, take)
        remaining -= take
    try:
        comp = rp.compress(bytes(test))
        ok = len(comp) <= CAP
        print("  [%s %4dB] LZ=%d  %s (净增 %+d, 余 %+d)" % (kind, total, len(comp), "OK" if ok else "OVER", len(comp) - len(orig_comp), CAP - len(comp)))
    except Exception as e:
        print("  [%s %4dB] ERROR %s" % (kind, total, e))
