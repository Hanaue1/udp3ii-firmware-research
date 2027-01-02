# -*- coding: utf-8 -*-
"""rev-C‴ 复现验证：拉取/使用 rebuild 版 split ELF → 走与 canonical 相同的移植流水线
→ 对比 DFU bin SHA256。

审核 r2 P1-1 修正：
  * 基准改为显式 --baseline（默认 <temp>/udp3ii_revc4_dfu.bin）与 --baseline-sha256
    （默认 rev-C‴ canonical DDF698FF…）；基准 SHA 不符 → exit 2；重建不一致 → exit 1；一致 → exit 0
  * 输入路径统一由 udp3ii_paths 解析（原机工作区布局 / 交接包布局），缺文件直接报错 exit 2
  * --pull 才连服务器拉取 rebuild ELF（默认用 <temp> 里已有的）
"""
import argparse
import base64
import hashlib
import importlib.util
import os
import struct
import subprocess
import sys
import types

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import udp3ii_paths

T, PRJ, DUMP = udp3ii_paths.resolve()
HOST = os.environ.get("UDP3II_SERVER", "ubuntu@SERVER_IP")
BR = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
CANON_SHA = "DDF698FFC391A7BA423C8E0E1DE0230EB1D28C38443D343FF9D14A06B1F80D95"

ap = argparse.ArgumentParser(description="rev-C‴ 构建复现验证")
ap.add_argument("--baseline", default=os.path.join(T, "udp3ii_revc4_dfu.bin"),
                help="canonical rev-C‴ 基准 DFU bin（默认 <temp>/udp3ii_revc4_dfu.bin）")
ap.add_argument("--baseline-sha256", default=CANON_SHA,
                help="基准文件的期望 SHA256（默认 rev-C‴ canonical）")
ap.add_argument("--pull", action="store_true", help="从服务器拉取 rebuild split ELF（需 ssh + UDP3II_SERVER）")
ap.add_argument("--out", default=os.path.join(T, "udp3ii_revc4_dfu_rebuild.bin"), help="输出 DFU bin")
a = ap.parse_args()

if a.pull:
    for src, dst in [("/tmp/rsplit_revc2/image_n0c0_2.elf", os.path.join(T, "revc2_image_n0c0_2.elf")),
                     ("/tmp/rsplit_revc2/image_n0c1_2.elf", os.path.join(T, "revc2_image_n0c1_2.elf"))]:
        r = subprocess.run(["ssh", HOST, "base64 -w0 " + src], capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            sys.stderr.write("拉取失败：%s  (%s)\n" % (src, r.stderr[-200:]))
            raise SystemExit(2)
        open(dst, "wb").write(base64.b64decode(r.stdout))
        print("pulled:", os.path.basename(dst), os.path.getsize(dst))

for f in ("revc2_image_n0c0_2.elf", "revc2_image_n0c1_2.elf"):
    udp3ii_paths.need(os.path.join(T, f), "rebuild split ELF（可用 --pull 拉取）")
udp3ii_paths.need(os.path.join(PRJ, "repack_firmware.py"), "repack_firmware.py")
udp3ii_paths.need(os.path.join(T, "port7.py"), "port7.py")
udp3ii_paths.need(os.path.join(DUMP, "udp3ii_fw_decoded.bin"), "udp3ii_fw_decoded.bin")
udp3ii_paths.need(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "原厂镜像")
udp3ii_paths.need(a.baseline, "canonical 基准 DFU bin (--baseline)")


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


t0 = extract(os.path.join(T, "revc2_image_n0c0_2.elf"))
t1 = extract(os.path.join(T, "revc2_image_n0c1_2.elf"))
print("rebuild tile0 %dB (rev-C‴ canonical 45604) | tile1 %dB" % (len(t0), len(t1)))
assert len(t0) <= 65536 and len(t1) <= 114688

spec = importlib.util.spec_from_file_location("rp", os.path.join(PRJ, "repack_firmware.py"))
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)
src7 = open(os.path.join(T, "port7.py"), encoding="utf-8").read().split('if True and __')[0]
p7 = types.ModuleType("p7")
exec(src7, p7.__dict__)
compress_b2, dec_b2 = p7.compress_b2, p7.dec_b2

c0 = rp.compress(t0)
c1 = compress_b2(t1)
print("b1: %d→%d / 38884 | b2: %d→%d / 78328" % (len(t0), len(c0), len(t1), len(c1)))
assert len(c0) <= 38884 and len(c1) <= 78328
_dd = dec_b2(c1)
assert _dd == t1, "b2 回环失败"
print("b2 回环 OK")

dec = bytearray(open(os.path.join(DUMP, "udp3ii_fw_decoded.bin"), "rb").read())
S1_OFF, S1_LEN = 0x7E2, 0x97E4
S2_OFF, S2_LEN = 0xA0A0, 0x131F8
dec[S1_OFF:S1_OFF + S1_LEN] = c0 + b"\x00" * (S1_LEN - len(c0))
dec[S2_OFF:S2_OFF + S2_LEN] = c1 + b"\x00" * (S2_LEN - len(c1))


def e2_word(crc, w):
    for _ in range(32):
        inb = w & 1
        out = crc & 1
        crc = (crc >> 1) | (inb << 31)
        if out:
            crc ^= 0xEDB88320
        w >>= 1
    return crc


def image_crc_calc(buf):
    c = 0xFFFFFFFF
    for off in range(0x0C, 0x1D334, 4):
        c = e2_word(c, struct.unpack_from("<I", buf, off)[0])
    return (~c) & 0xFFFFFFFF


w2 = image_crc_calc(bytes(dec))
struct.pack_into("<I", dec, 0x08, w2)
print("w2 = %08x (rev-C‴ canonical 3d17942e)" % w2)

raw = bytes(dec).translate(BR)
out = a.out
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
open(out, "wb").write(raw)
print("rebuild DFU bin:", out, len(raw))

# 2) 锚点自检（引导段与魔数必须与原厂一致）
ven = open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read()
anchor_magic = raw[:4] == ven[:4]
anchor_boot = raw[0x0C:0x7E2] == ven[0x0C:0x7E2]
print("magic(0-4)=same:%s | bootcode(0xC-0x7E2)=same:%s" % (anchor_magic, anchor_boot))
assert anchor_magic and anchor_boot

# 3) 终裁：与明确指定的 rev-C‴ 基准对比
can_path = a.baseline
can = open(can_path, "rb").read()
h_can = hashlib.sha256(can).hexdigest().upper()
want = a.baseline_sha256.upper()
print("baseline       :", can_path)
print("baseline sha256:", h_can, "(期望 %s)" % want)
if h_can != want:
    print("!! 基准文件 SHA256 与 --baseline-sha256 不一致 —— 拿错基准/文件损坏；中止。")
    sys.exit(2)

h_new = hashlib.sha256(raw).hexdigest().upper()
print("rebuild  sha256:", h_new)
diff = sum(1 for x, y in zip(raw, can) if x != y)
print("byte diff vs baseline:", diff, "/", len(raw))
if h_new == h_can:
    print("VERDICT: IDENTICAL — 构建可复现（对 rev-C‴ 基准）")
    sys.exit(0)
print("VERDICT: MISMATCH — 可加载内容不同，需用 build216.sh 复检")
sys.exit(1)