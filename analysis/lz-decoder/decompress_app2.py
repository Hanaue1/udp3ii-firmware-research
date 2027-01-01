# -*- coding: utf-8 -*-
"""
UDP-3ii block2 解压：block2（文件 0xa064 起 0x4cb3 words）复制到 RAM 0x36d18，
入口 0x49f46 为第二个 LZ 解压器（标记 0xF6/0xDF/0xDE），压缩流 0x36d4e..0x49f46，
解压输出到 0x40000，得到第二份应用镜像（116949 字节）。

  0xF6: len=(x>>5)+3, dist=(x&0x1F)*2
  0xDF: len=(x>>6)+3, dist=((x&0x3F)+31)*2
  0xDE: len=(x>>4)+3, dist=((((x&0x0F)<<8)|next)+31)*2
"""
import os, sys, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))

def decompress(src: bytes) -> bytes:
    out = bytearray(); i = 0; n = len(src)
    while i < n:
        b = src[i]; i += 1
        if b not in (0xF6, 0xDF, 0xDE):
            out.append(b); continue
        x = src[i]; i += 1
        if x == 0:
            out.append(b); continue
        if b == 0xF6:
            ln, dist = (x >> 5) + 3, (x & 0x1F) * 2
        elif b == 0xDF:
            ln, dist = (x >> 6) + 3, ((x & 0x3F) + 31) * 2
        else:
            y = src[i]; i += 1
            ln, dist = (x >> 4) + 3, ((((x & 0x0F) << 8) | y) + 31) * 2
        if dist == 0 or dist > len(out):
            raise ValueError("bad dist %#x at %#x" % (dist, i))
        for _ in range(ln):
            out.append(out[-dist])
    return bytes(out)

if __name__ == '__main__':
    d = open(os.path.join(HERE, 'dump', 'udp3ii_fw_decoded.bin'), 'rb').read()
    block2 = d[0xa064:0x1d330]
    app2 = decompress(block2[0x36:0x1322e])
    out = os.path.join(HERE, 'dump', 'udp3ii_app2_40000.bin')
    open(out, 'wb').write(app2)
    print('wrote', out, len(app2), hashlib.sha256(app2).hexdigest())
