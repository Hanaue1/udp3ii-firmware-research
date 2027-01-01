# -*- coding: utf-8 -*-
"""
UDP-3ii 固件改包（block1 / app1）工具链

流程（全部本地、离线）：
  app1(52232B, 运行于 0x40000)
    -> 用与固件等价 LZ 格式压回（标记 0xBA/0xA9/0xDF），≤ 0x97e4(38884) 字节
    -> 尾部用「字面量 0」令牌补满到 0x97e4（解压会多出几个 0，落在 app1 末尾之后，原 SRAM 本来也是 0）
    -> 填回 decoded 镜像的 block1 压缩流位置 0x36..0x981a（block1 文件偏移 0x7ac 起）
    -> 整镜像逐字节 bit-reverse 还原成 xflash 存储格式（与 DFU 回读的原始 dump 相同编码）
    -> 输出：dump/udp3ii_fw_patched.bin

用法：python repack_firmware.py [patch.bin|none] [out.bin]
  patch.bin 是 52232 字节的 app1 补丁后内容（或 "none" 表示重打包原样 app1 做自检）。
"""
import os, sys, struct, hashlib
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DUMP = os.path.join(HERE, "dump")
APP1_SIZE = 52232
STREAM_OFF_DECODED = 0x7AC + 0x36      # 0x7E2 in decoded image
STREAM_LEN = 0x97E4                     # 0x97e4 bytes

MARK = {0xBA, 0xA9, 0xDF}
BITREV = bytes(int("{:08b}".format(i)[::-1], 2) for i in range(256))

def enc_ok(ln, dist):
    if dist <= 30 and dist % 2 == 0: return True
    if ln <= 6 and 32 <= dist <= 156 and dist % 2 == 0: return True
    if 32 <= dist <= 8216 and dist % 2 == 0:
        v = dist // 2 - 15
        if ln >= 3 and (((ln - 3) << 4) | (v >> 8)) != 0: return True
    return False

def _find(data, i, n, head):
    bl = 0; bd = 0
    if i + 3 <= n:
        for j in reversed(head.get(data[i:i+3], [])):
            dist = i - j
            if dist > 8216 or dist % 2: continue
            l = 0
            while l < 18 and i + l < n and data[j + l] == data[i + l]: l += 1
            ll = l
            while ll >= 3 and not enc_ok(ll, dist): ll -= 1
            if ll > bl: bl, bd = ll, dist
            if ll == 18: break
    return bl, bd

def compress(data):
    n = len(data); out = bytearray(); head = defaultdict(list)
    def add(i):
        if i + 2 < n: head[data[i:i+3]].append(i)
    i = 0
    while i < n:
        bl, bd = _find(data, i, n, head)
        if 3 <= bl < 18 and i + 1 < n:
            bl2, _ = _find(data, i + 1, n, head)
            if bl2 > bl + 1:
                b = data[i]; out.append(b)
                if b in MARK: out.append(0)
                add(i); i += 1; continue
        if bl >= 3:
            d2 = bd // 2
            if bd <= 30: out += bytes([0xBA, ((bl - 3) << 4) | d2])
            elif bl <= 6 and bd <= 156: out += bytes([0xA9, ((bl - 3) << 6) | (d2 - 15)])
            else:
                v = d2 - 15; out += bytes([0xDF, ((bl - 3) << 4) | (v >> 8), v & 0xff])
            for k in range(bl): add(i + k)
            i += bl
        else:
            b = data[i]; out.append(b)
            if b in MARK: out.append(0)
            add(i); i += 1
    return bytes(out)

def pad_stream(comp):
    if len(comp) > STREAM_LEN:
        raise ValueError("compressed %d > %d (need better compression)" % (len(comp), STREAM_LEN))
    pad = STREAM_LEN - len(comp)
    # pad with literal 0 bytes (not a MARK byte, 1 byte each) -> decompress emits pad zero bytes
    return comp + b"\x00" * pad

def bitrev_bytes(b):
    return b.translate(BITREV)

def repack(app1_new, out_path):
    dec = bytearray(open(os.path.join(DUMP, "udp3ii_fw_decoded.bin"), "rb").read())
    comp = pad_stream(compress(app1_new))
    dec[STREAM_OFF_DECODED:STREAM_OFF_DECODED + STREAM_LEN] = comp
    raw = bytes(dec).translate(BITREV)          # same transform as decode (bitrev is involution)
    open(out_path, "wb").write(raw)
    print("wrote", out_path, len(raw), hashlib.sha256(raw).hexdigest())
    return raw

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "none"
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(DUMP, "udp3ii_fw_patched.bin")
    app1 = open(os.path.join(DUMP, "udp3ii_app_40000.bin"), "rb").read()
    if src != "none":
        app1 = open(src, "rb").read()
        assert len(app1) == APP1_SIZE
    raw = repack(app1, out)
    # self check
    dec2 = bitrev_bytes(raw)
    orig_dec = bitrev_bytes(open(os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin"), "rb").read())
    diff = [i for i in range(len(dec2)) if dec2[i] != orig_dec[i]]
    print("changed decoded bytes:", len(diff), "range:", hex(min(diff)) if diff else None, hex(max(diff)) if diff else None)
