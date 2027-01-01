# -*- coding: utf-8 -*-
"""
UDP-3ii 固件二级解码：block1 里带 LZ 解压器（0x4068e / 文件 0x9fc6），
解压 0x36eaa–0x4068e 的压缩流 → 输出到 RAM 0x40000 的应用程序镜像。

从反汇编复原的算法（源 0x36eaa..0x4068e，目标 0x40000）：
  MARK = {0xBA, 0xA9, 0xDF}
  byte not in MARK            -> literal
  b in MARK, next==0          -> literal b
  0xBA: len=(x>>4)+3,  dist=(x&0x0F)*2
  0xA9: len=(x>>6)+3,  dist=((x&0x3F)+15)*2
  0xDF: len=(x>>4)+3,  dist=(((x&0x0F)<<8)|next)+15)*2
  然后从输出末尾回拷 dist 个字节前的 len 个字节

输入：dump/udp3ii_fw_decoded.bin（逐字节 bitrev 后的逻辑镜像）
输出：dump/udp3ii_app_40000.bin
"""
import os, sys, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
FILE_OFF = 0x7ac          # block1 文件偏移
RAM_BASE = 0x36e74        # block1 运行地址
SRC_REL = 0x36            # 0x36eaa - 0x36e74
SRC_END_REL = 0x981a      # 0x4068e - 0x36e74（解压器入口）

def decompress(src: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(src)
    while i < n:
        b = src[i]; i += 1
        if b not in (0xBA, 0xA9, 0xDF):
            out.append(b); continue
        x = src[i]; i += 1
        if x == 0:
            out.append(b); continue
        if b == 0xBA:
            ln, dist = (x >> 4) + 3, (x & 0x0F) * 2
        elif b == 0xA9:
            ln, dist = (x >> 6) + 3, ((x & 0x3F) + 15) * 2
        else:
            y = src[i]; i += 1
            ln, dist = (x >> 4) + 3, ((((x & 0x0F) << 8) | y) + 15) * 2
        if dist == 0 or dist > len(out):
            raise ValueError("bad dist %#x at %#x" % (dist, i))
        for _ in range(ln):
            out.append(out[-dist])
    return bytes(out)

if __name__ == '__main__':
    d = open(os.path.join(HERE, 'dump', 'udp3ii_fw_decoded.bin'), 'rb').read()
    block1 = d[FILE_OFF:FILE_OFF + 0x262d * 4]
    app = decompress(block1[SRC_REL:SRC_END_REL])
    out = os.path.join(HERE, 'dump', 'udp3ii_app_40000.bin')
    open(out, 'wb').write(app)
    print('wrote', out, len(app), hashlib.sha256(app).hexdigest())
    print('strings: JC AUDIO', app.count(b'JC AUDIO'), 'DFU', app.count(b'DFU'), 'USB', app.count(b'USB'))
