# 解析 rev-C tile0 ELF 的符号表，定位看门狗符号
import struct
P = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp\revc_image_n0c0_2.elf"
d = open(P, "rb").read()
assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 1
e_shoff, = struct.unpack_from("<I", d, 0x20)
e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", d, 0x2E)
secs = []
for i in range(e_shnum):
    o = e_shoff + i * e_shentsize
    name, typ, flags, addr, off, size, link, info, align, entsize = struct.unpack_from("<10I", d, o)
    secs.append(dict(nameoff=name, typ=typ, addr=addr, off=off, size=size, link=link, entsize=entsize))
# shstrtab
sh = secs[e_shstrndx]
shstr = d[sh["off"]:sh["off"] + sh["size"]]
def sname(s):
    e = shstr.index(b"\0", s["nameoff"])
    return shstr[s["nameoff"]:e].decode()
for s in secs:
    s["name"] = sname(s)
want = ("WatchdogTask", "UserHostActive", "wd_read_flag", "wd_rescue", "g_wd_host_configured",
        "WatchdogTask", "HostSim")
found = {}
for s in secs:
    if s["typ"] == 2 or s["typ"] == 11:  # SYMTAB / DYNSYM
        strtab = secs[s["link"]]
        strt = d[strtab["off"]:strtab["off"] + strtab["size"]]
        n = s["size"] // 16
        for i in range(n):
            o = s["off"] + i * 16
            nm, val, sz, info, other, shndx = struct.unpack_from("<IIIBBH", d, o)
            e = strt.index(b"\0", nm)
            name = strt[nm:e].decode(errors="replace")
            for w in want:
                if w in name:
                    found.setdefault(name, (val, sz, s["name"]))
for k, v in sorted(found.items()):
    print(f"{k:40s} addr=0x{v[0]:08x} size={v[1]:5d} ({v[2]})")
