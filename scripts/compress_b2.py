# -*- coding: utf-8 -*-
"""v7：修正块2压缩器（find 阶段按 token 可编码性收缩 + emit 分桶）"""

def enc2_fit(ln, dist):
    if dist < 3 or dist % 2: return False
    if dist <= 62 and 3 <= ln <= 10: return True                       # 0xF6
    if 62 < dist <= 188 and 3 <= ln <= 6: return True                  # 0xDF
    if 62 < dist <= 8190 and 3 <= ln <= 18:
        v = dist // 2 - 31
        if ((ln - 3) << 4) | (v >> 8): return True                     # 0xDE, x!=0
    return False

M2 = {0xF6, 0xDF, 0xDE}
from collections import defaultdict

def compress_b2(data):
    n = len(data); out = bytearray(); head = defaultdict(list)
    def add(i):
        if i + 2 < n: head[data[i:i+3]].append(i)
    def find(i):
        bl = bd = 0
        if i + 3 <= n:
            for j in reversed(head.get(data[i:i+3], [])):
                dist = i - j
                if dist > 8190 or dist % 2: continue
                l = 0
                while l < 18 and i + l < n and data[j + l] == data[i + l]: l += 1
                ll = l
                while ll >= 3 and not enc2_fit(ll, dist): ll -= 1
                if ll > bl: bl, bd = ll, dist
                if ll == 18: break
        return bl, bd
    i = 0
    while i < n:
        bl, bd = find(i)
        if 3 <= bl < 18 and i + 1 < n:
            bl2, _ = find(i + 1)
            if bl2 > bl + 1:
                b = data[i]; out.append(b)
                if b in M2: out.append(0)
                add(i); i += 1; continue
        if bl >= 3:
            d2 = bd // 2
            if bd <= 62 and bl <= 10:
                out += bytes([0xF6, ((bl - 3) << 5) | d2])
            elif bd <= 188 and bl <= 6:
                out += bytes([0xDF, ((bl - 3) << 6) | (d2 - 31)])
            else:
                v = d2 - 31
                x = ((bl - 3) << 4) | (v >> 8)
                assert x != 0, "enc2_fit guard"
                out += bytes([0xDE, x, v & 0xff])
            for k in range(bl): add(i + k)
            i += bl
        else:
            b = data[i]; out.append(b)
            if b in M2: out.append(0)
            add(i); i += 1
    return bytes(out)

def dec_b2(src):
    out = bytearray(); i = 0
    while i < len(src):
        b = src[i]; i += 1
        if b not in M2: out.append(b); continue
        x = src[i]; i += 1
        if x == 0: out.append(b); continue
        if b == 0xF6: ln, dist = (x >> 5) + 3, (x & 0x1F) * 2
        elif b == 0xDF: ln, dist = (x >> 6) + 3, ((x & 0x3F) + 31) * 2
        else:
            y = src[i]; i += 1
            ln, dist = (x >> 4) + 3, ((((x & 0x0F) << 8) | y) + 31) * 2
        for _ in range(ln): out.append(out[-dist])
    return bytes(out)

import sys
sys.stdout.reconfigure(encoding="utf-8")
T = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp"
t1 = open(T + r"\reva_t1.bin", "rb").read()
c1 = compress_b2(t1)
print("tile1 %d → comp %d (流区 0x131F8=%d, 占用 %.1f%%)" % (len(t1), len(c1), 0x131F8, 100.0 * len(c1) / 0x131F8))
assert dec_b2(c1) == t1
print("b2 回环 OK")
open(T + r"\reva_c1.b2", "wb").write(c1)
