# -*- coding: utf-8 -*-
"""app1/app2 结构侦察：从现有 Ghidra 全量清单统计端口/通道/资源操作分布
判据：
  getr r,0x1   -> port 资源分配（外设按钮/I2S/SPDIF/I2C）
  getr r,0x2   -> chanend 分配（tile 内/跨核通信）
  getr r,0x3   -> lock 分配（跨核共享变量保护）
  setc res[..],0x8 / 0xf -> port_use_on / port_no_ready
  out res[..] / in res[..] -> 端口数据传输（I2S 音频流特征）
  ecallf/ecallt -> lock 操作
"""
import re, sys, os, collections

D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
sys.stdout.reconfigure(encoding="utf-8")

def scan(fn, tag):
    txt = open(os.path.join(D, fn), encoding="utf-8", errors="replace").read().splitlines()
    stats = collections.Counter()
    addrs = collections.defaultdict(list)
    pats = {
        "getr_port":  re.compile(r"^\s*([0-9a-f]{8})\s+getr r\d+,0x1"),
        "getr_chan":  re.compile(r"^\s*([0-9a-f]{8})\s+getr r\d+,0x2"),
        "getr_lock":  re.compile(r"^\s*([0-9a-f]{8})\s+getr r\d+,0x3"),
        "port_useon": re.compile(r"^\s*([0-9a-f]{8})\s+setc res\[r\d+\],0x8"),
        "port_noready": re.compile(r"^\s*([0-9a-f]{8})\s+setc res\[r\d+\],0xf"),
        "out_res":   re.compile(r"^\s*([0-9a-f]{8})\s+out res\[r\d+\]"),
        "out_res_imm": re.compile(r"^\s*([0-9a-f]{8})\s+out res\[r\d+\],r\d+"),
        "in_res":    re.compile(r"^\s*([0-9a-f]{8})\s+in r\d+,res\[r\d+\]"),
        "in_res_imm": re.compile(r"^\s*([0-9a-f]{8})\s+in r\d+,res\[r\d+\],r\d+"),
        "start_tile": re.compile(r"^\s*([0-9a-f]{8})\s+start tile"),
        "chan_out": re.compile(r"^\s*([0-9a-f]{8})\s+(out|outct) +res\[r\d+\]"),
        "ldaw_dp":  re.compile(r"^\s*([0-9a-f]{8})\s+ldaw r\d+,dp\[0x[0-9a-f]+\]"),
        "ecall":    re.compile(r"^\s*([0-9a-f]{8})\s+ecall[ft] r\d+"),
        "bl_call":  re.compile(r"^\s*([0-9a-f]{8})\s+bl 0x"),
    }
    for line in txt:
        for name, pat in pats.items():
            m = pat.match(line)
            if m:
                stats[name] += 1
                if len(addrs[name]) < 6:
                    addrs[name].append(m.group(1))
    print("== %s（%s）lines=%d ==" % (tag, fn, len(txt)))
    for name in ("getr_port", "getr_chan", "getr_lock", "port_useon", "port_noready",
                 "out_res", "out_res_imm", "in_res", "in_res_imm", "start_tile",
                 "chan_out", "ecall", "ldaw_dp", "bl_call"):
        if stats[name]:
            print("  %-12s : %6d  e.g. %s" % (name, stats[name], " ".join(addrs[name][:4])))
    return stats

a1 = scan("ghidra_listing_app_full.txt", "app1 tile0 (USB 52KB)")
print()
a2 = scan("ghidra_listing_app2_full.txt", "app2 tile1 (audio 114KB)")
