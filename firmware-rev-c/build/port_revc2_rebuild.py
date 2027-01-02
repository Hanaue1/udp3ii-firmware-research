# -*- coding: utf-8 -*-
"""rev-C 复现验证：拉取 rebuild 版 split ELF → 走与 canonical 完全相同的移植流水线
→ 对比最终 DFU bin 的 SHA256，判定产线构建是否可复现。"""
import base64, struct, sys, os, hashlib, subprocess, importlib.util, types
sys.stdout.reconfigure(encoding="utf-8")
_WS = os.environ.get("UDP3II_WORKSPACE", "")
if not _WS:
    sys.stderr.write("请设置环境变量 UDP3II_WORKSPACE=<工作空间根目录>（含 .temp 与 UDP-3ii_DFU只读探测）\n")
    sys.exit(2)
T = os.path.join(_WS, ".temp")
PRJ = os.path.join(_WS, "UDP-3ii_DFU只读探测")
DUMP = os.path.join(PRJ, "dump")
HOST = os.environ.get("UDP3II_SERVER", "ubuntu@SERVER_IP")
BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))

# 1) 拉取 rebuild split ELF（v3 step4 全量重建后 xobjdump 的产物）
for src, dst in [("/tmp/rsplit_revc2/image_n0c0_2.elf", T + r"\revc2_image_n0c0_2.elf"),
                 ("/tmp/rsplit_revc2/image_n0c1_2.elf", T + r"\revc2_image_n0c1_2.elf")]:
    r = subprocess.run(["ssh", HOST, "base64 -w0 " + src], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip(), (src, r.stderr[-200:])
    open(dst, "wb").write(base64.b64decode(r.stdout))
    print("pulled:", os.path.basename(dst), os.path.getsize(dst))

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

t0 = extract(T + r"\revc2_image_n0c0_2.elf")
t1 = extract(T + r"\revc2_image_n0c1_2.elf")
print("rebuild tile0 %dB (canonical 45628) | tile1 %dB" % (len(t0), len(t1)))
assert len(t0) <= 65536 and len(t1) <= 114688

spec = importlib.util.spec_from_file_location("rp", PRJ + r"\repack_firmware.py")
rp = importlib.util.module_from_spec(spec); spec.loader.exec_module(rp)
src7 = open(T + r"\port7.py", encoding="utf-8").read().split('if True and __')[0]
p7 = types.ModuleType("p7"); exec(src7, p7.__dict__)
compress_b2, dec_b2 = p7.compress_b2, p7.dec_b2

c0 = rp.compress(t0)
c1 = compress_b2(t1)
print("b1: %d→%d / 38884 | b2: %d→%d / 78328" % (len(t0), len(c0), len(t1), len(c1)))
assert len(c0) <= 38884 and len(c1) <= 78328
_dd = dec_b2(c1)
assert _dd == t1, "b2 回环失败"
print("b2 回环 OK")

dec = bytearray(open(DUMP + r"\udp3ii_fw_decoded.bin", "rb").read())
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
print("w2 = %08x (canonical 86ec4b09)" % w2)

raw = bytes(dec).translate(BR)
out = T + r"\udp3ii_revc_dfu_rebuild.bin"
open(out, "wb").write(raw)

# 2) 锚点自检（引导段与魔数必须与原厂一致）
ven = open(DUMP + r"\udp3ii_fw_upload_20261231_212250.bin", "rb").read()
anchor_magic = raw[:4] == ven[:4]
anchor_boot = raw[0x0C:0x7E2] == ven[0x0C:0x7E2]
print("magic(0-4)=same:%s | bootcode(0xC-0x7E2)=same:%s" % (anchor_magic, anchor_boot))
assert anchor_magic and anchor_boot

# 3) 终裁：与 canonical DFU bin 对比
can = open(T + r"\udp3ii_revc_dfu.bin", "rb").read()
h_can = hashlib.sha256(can).hexdigest()
h_new = hashlib.sha256(raw).hexdigest()
print("canonical sha256:", h_can)
print("rebuild   sha256:", h_new)
diff = sum(1 for a, b in zip(raw, can) if a != b)
print("byte diff vs canonical:", diff, "/", len(raw))
print("VERDICT:", "IDENTICAL — 构建可复现，ELF 差异仅为符号表元数据" if h_can == h_new
      else "MISMATCH — 可加载内容不同，需用 build216.sh 复检")
