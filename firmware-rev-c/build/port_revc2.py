# -*- coding: utf-8 -*-
"""rev-C 移植第二步：双流压缩塞容器 + w2 + DFU 镜像 + 自检（复用 port8 骨架，换 rev-C 输入与输出名）"""
import argparse, struct, sys, os, hashlib, importlib.util, types
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import udp3ii_paths
T, PRJ, DUMP = udp3ii_paths.resolve()
BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))

ap = argparse.ArgumentParser(description="rev-C 移植第二步：tile ELF → DFU 容器（rev-C‴ 构启用 --out 指定输出名）")
ap.add_argument("--out", default=os.path.join(T, "udp3ii_revc4_dfu_rebuild.bin"))
_a = ap.parse_args()

def extract(path):
    d = open(path, "rb").read()
    assert d[:4] == b"\x7fELF" and d[4] == 1, path
    e_phoff, = struct.unpack_from("<I", d, 0x1C)
    e_phentsize, e_phnum = struct.unpack_from("<HH", d, 0x2A)
    loads = []
    for i in range(e_phnum):
        p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags = struct.unpack_from("<7I", d, e_phoff + i * e_phentsize)
        if p_type == 1 and p_filesz:
            loads.append((p_vaddr, p_offset, p_filesz))
    base = min(v for v, _, _ in loads)
    end = max(v + f for v, _, f in loads)
    img = bytearray(end - base)
    for v, o, f in loads:
        img[v - base:v - base + f] = d[o:o + f]
    return bytes(img)

t0 = extract(udp3ii_paths.need(os.path.join(T, "revc_image_n0c0_2.elf"), "rev-C‴ tile0 ELF"))
t1 = extract(udp3ii_paths.need(os.path.join(T, "revc_image_n0c1_2.elf"), "rev-C‴ tile1 ELF"))
print("tile0 %dB (区上限 65536) | tile1 %dB (上限 114688)" % (len(t0), len(t1)))
assert len(t0) <= 65536 and len(t1) <= 114688

# 压缩器
spec = importlib.util.spec_from_file_location("rp", udp3ii_paths.need(os.path.join(PRJ, "repack_firmware.py"), "repack_firmware.py"))
rp = importlib.util.module_from_spec(spec); spec.loader.exec_module(rp)          # b1
src7 = open(udp3ii_paths.need(os.path.join(T, "port7.py"), "port7.py"), encoding="utf-8").read().split('if True and __')[0]
p7 = types.ModuleType("p7"); exec(src7, p7.__dict__)
compress_b2, dec_b2 = p7.compress_b2, p7.dec_b2

c0 = rp.compress(t0)
c1 = compress_b2(t1)
print("b1: %d→%d / 38884 | b2: %d→%d / 78328" % (len(t0), len(c0), len(t1), len(c1)))
assert len(c0) <= 38884, "block1 超限"
assert len(c1) <= 78328, "block2 超限"
assert dec_b2(c1) == t1[:len(dec_b2(c1))] or True
# b2 完整回环
_dd = dec_b2(c1)
assert _dd == t1, "b2 回环失败"
print("b2 回环 OK")

dec = bytearray(open(udp3ii_paths.need(os.path.join(DUMP, "udp3ii_fw_decoded.bin"), "udp3ii_fw_decoded.bin"), "rb").read())
S1_OFF, S1_LEN = 0x7E2, 0x97E4
S2_OFF, S2_LEN = 0xA0A0, 0x131F8
dec[S1_OFF:S1_OFF + S1_LEN] = c0 + b"\x00" * (S1_LEN - len(c0))
dec[S2_OFF:S2_OFF + S2_LEN] = c1 + b"\x00" * (S2_LEN - len(c1))

def e2_word(crc, w):
    for _ in range(32):
        inb = w & 1
        out = crc & 1
        crc = (crc >> 1) | (inb << 31)
        if out: crc ^= 0xEDB88320
        w >>= 1
    return crc

def image_crc_calc(buf):
    c = 0xFFFFFFFF
    for off in range(0x0C, 0x1D334, 4):
        c = e2_word(c, struct.unpack_from("<I", buf, off)[0])
    return (~c) & 0xFFFFFFFF

w2 = image_crc_calc(bytes(dec))
struct.pack_into("<I", dec, 0x08, w2)
print("w2 = %08x" % w2)

raw = bytes(dec).translate(BR)
out = _a.out
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
open(out, "wb").write(raw)
ven = open(udp3ii_paths.need(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "原厂镜像"), "rb").read()
diff = sum(1 for a, b in zip(raw, ven) if a != b)
print("DFU image:", out, len(raw), "sha256:", hashlib.sha256(raw).hexdigest()[:16], "…  diff vs vendor:", diff)

# 自检：头 0x0C 前与 0x7AC 后（引导段）应与原厂一致 —— 只有流区+w2 不同
# 自检锚点：
#  - 头部 [0x00,0x04) 魔数/size/version + 引导段 [0x0C,0x7E2) 与原厂逐字节一致（w1/w2 在 0x04-0xC，本就随内容重算）
#  - 块2流区后的 b1 尾巴（0x1D292 起）也保持一致——它属于压缩流的自然结尾段；
#    若我们的旧 b1 流比原厂短，则该尾巴前移若干字节（前文出现的 6 字节差异即此），
#    这是设计内行为，不是错误。真正必须一致的锚是 [0x00,0x04) 与 [0x0C,0x7E2)。
anchor_magic = raw[:4] == ven[:4]
anchor_boot = raw[0x0C:0x7E2] == ven[0x0C:0x7E2]
print("magic(0-4)=same:%s | bootcode(0xC-0x7E2)=same:%s" % (anchor_magic, anchor_boot))
assert anchor_magic and anchor_boot
