# -*- coding: utf-8 -*-
"""USB 描述符解析器：parity 审计 — 解析厂商 app1 描述符区 + 在 rev-C ELF 中定位我方描述符。"""
import struct, sys, re
sys.stdout.reconfigure(encoding="utf-8")

T = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\.temp"
D = r"C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dump"
BASE = 0x40000

DESC_TYPES = {1: "DEVICE", 2: "CONFIG", 3: "STRING", 4: "INTERFACE", 5: "ENDPOINT",
              6: "DEVICE_QUALIFIER", 7: "OTHER_SPEED", 8: "INTERFACE_POWER",
              0x0b: "IAD", 0x21: "DFU_FUNC", 0x24: "CS_INTERFACE", 0x25: "CS_ENDPOINT"}
UAC2_SUB = {0x01: "HEADER|AS_GENERAL", 0x02: "INPUT_TERMINAL|FORMAT_TYPE", 0x03: "OUTPUT_TERMINAL",
            0x04: "MIXER_UNIT", 0x05: "SELECTOR_UNIT", 0x06: "FEATURE_UNIT",
            0x0A: "CLOCK_SOURCE", 0x0B: "CLOCK_SELECTOR", 0x0C: "CLOCK_MULTIPLIER",
            0x0D: "CLOCK_SAMPLING_RATE_CONV", 0x0E: "CLOCK_CONSUMER"}

def hexs(b):
    return " ".join("%02x" % x for x in b)

def parse_config(d, cfg_addr, tag, flat=False, base=BASE):
    """flat=True 表示 d 是纯平铺镜像（无 vaddr 偏移）"""
    def rd(a, n):
        return d[a - base:a - base + n] if flat else d[a - base:a - base + n]

    total = struct.unpack("<H", rd(cfg_addr + 2, 2))[0]
    print(f"\n===== {tag} CONFIG @0x{cfg_addr:x} total={total} =====")
    off = cfg_addr
    end = cfg_addr + total
    while off < end:
        blen = rd(off, 1)[0]
        if blen == 0:
            print(f"  !! zero-length descriptor at 0x{off:x} — stop"); break
        dt = rd(off + 1, 1)[0]
        raw = rd(off, blen)
        name = DESC_TYPES.get(dt, f"0x{dt:02x}")
        print(f"  @0x{off:x} len={blen:3d} {name}  [{hexs(raw)}]")
        if dt == 2:
            print(f"      wTotalLength={raw[2]|raw[3]<<8} nIF={raw[4]} cfgVal={raw[5]} iCfg={raw[6]} attr=0x{raw[7]:02x} maxPwr={raw[8]}")
        elif dt == 4:
            print(f"      IF#{raw[2]} alt={raw[3]} nEP={raw[4]} class=0x{raw[5]:02x} sub=0x{raw[6]:02x} proto=0x{raw[7]:02x} iIF={raw[8]}")
        elif dt == 5:
            print(f"      EP=0x{raw[2]:02x} attr=0x{raw[3]:02x} wMaxPkt={raw[4]|raw[5]<<8} bInterval={raw[6]}")
        elif dt == 0x0b:
            print(f"      IAD first={raw[2]} count={raw[3]} class=0x{raw[4]:02x} sub=0x{raw[5]:02x} proto=0x{raw[6]:02x} iFunc={raw[7]}")
        elif dt == 1:
            print(f"      bcdUSB={raw[2]|raw[3]<<8:04x} cls=0x{raw[4]:02x} sub=0x{raw[5]:02x} proto=0x{raw[6]:02x} "
                  f"VID={raw[8]|raw[9]<<8:04x} PID={raw[10]|raw[11]<<8:04x} bcdDev={raw[12]|raw[13]<<8:04x} "
                  f"iMan={raw[14]} iProd={raw[15]} iSer={raw[16]} nCfg={raw[17]}")
        elif dt == 0x21:
            print(f"      DFU attr=0x{raw[2]:02x} wDetachTimeout={raw[3]|raw[4]<<8} wTransferSize={raw[5]|raw[6]<<8} bcdDFU={raw[7]|raw[8]<<8:04x}")
        elif dt == 0x24:
            sub = raw[2]
            print(f"      CS_IF subtype=0x{sub:02x} ({UAC2_SUB.get(sub,'?')})  data={hexs(raw[3:])}")
            if sub == 0x01 and blen == 9:  # AC HEADER
                print(f"        AC HEADER bcdADC={raw[3]|raw[4]<<8:04x} bCategory=0x{raw[5]:02x} wTotalLength={raw[6]|raw[7]<<8} bmControls=0x{raw[8]:02x}")
            elif sub == 0x01 and blen >= 15:  # AS_GENERAL
                print(f"        AS_GENERAL bTerminalLink={raw[3]} bmControls=0x{raw[4]:02x} bFormatType={raw[5]} bmFormats={hexs(raw[6:10])} bNrChannels={raw[10]} bmChannelConfig={hexs(raw[11:15])} iChNames={raw[15]}")
            elif sub == 0x02 and blen >= 12:  # FORMAT_TYPE (6) vs INPUT_TERMINAL (17)
                if blen == 6:
                    print(f"        FORMAT_TYPE bFormatType={raw[3]} bSubslotSize={raw[4]} bBitResolution={raw[5]}")
                else:
                    print(f"        INPUT_TERMINAL termID={raw[3]} termType={raw[4]|raw[5]<<8:04x} assoc={raw[6]} bCS={raw[7]} bmControls={hexs(raw[8:10])} iChNames={raw[10]} iTermName={raw[11]}")
            elif sub == 0x03 and blen >= 12:  # OUTPUT_TERMINAL (12)
                print(f"        OUTPUT_TERMINAL termID={raw[3]} termType={raw[4]|raw[5]<<8:04x} assoc={raw[6]} srcID={raw[7]} bCS={raw[8]} bmControls={raw[9]} iTermName={raw[10]}")
            elif sub == 0x0A and blen >= 8:  # CLOCK_SOURCE (8)
                print(f"        CLOCK_SOURCE clockID={raw[3]} attr=0x{raw[4]:02x} bmControls=0x{raw[5]:02x} assoc={raw[6]}")
            elif sub == 0x0B and blen >= 7:  # CLOCK_SELECTOR
                print(f"        CLOCK_SELECTOR clockID={raw[3]} nInPins={raw[4]} srcIDs={hexs(raw[5:5+raw[4]])} bmControls=0x{raw[5+raw[4]] if blen>5+raw[4] else '?'}")
        elif dt == 0x25:
            print(f"      CS_EP subtype=0x{raw[2]:02x}  data={hexs(raw[3:])}")
        off += blen
    print(f"  walk ends @0x{off:x} (expect 0x{end:x}) -> {'OK' if off == end else '!! MISMATCH'}")

def scan_configs(d, lo, hi, base=BASE):
    hits = []
    for a in range(lo, hi):
        bl = d[a - base] if base is not None else d[a]
        if bl == 9:
            b1 = d[a - base + 1] if base is not None else d[a + 1]
            if b1 == 2:
                tot = struct.unpack_from("<H", d, a - base + 2)[0]
                if 16 <= tot <= 0x400:
                    hits.append(a)
    return hits

def strings(d, lo, hi):
    print("\n=== string descriptors ===")
    a = lo
    while a < hi:
        bl = d[a - BASE]
        if 2 <= bl <= 66 and d[a - BASE + 1] == 3:
            s = d[a - BASE + 2:a - BASE + bl].decode("utf-16-le", "replace")
            print(f"  STR @0x{a:x} len={bl}: {s!r}")
            a += bl
        else:
            a += 1

def main():
    d = open(D + r"\udp3ii_app_40000.bin", "rb").read()
    print("VENDOR app1 image size:", len(d))
    cfgs = scan_configs(d, 0x4ac00, 0x4ae00)
    print("config candidates @", [hex(c) for c in cfgs])
    for i, c in enumerate(cfgs):
        parse_config(d, c, f"vendor cfg#{i}")
    strings(d, 0x4aa00, 0x4ac60)

    print("\n\n########## rev-C ELF descriptor search ##########")
    elf = open(T + r"\revc_image_n0c0_2.elf", "rb").read()
    print("ELF size:", len(elf))
    # device descriptor signature: 12 01 00 02 xx xx xx 40 2A 15 E2 88
    al = elf.find(bytes.fromhex("12010002"))
    hits = []
    pos = 0
    while True:
        i = elf.find(bytes.fromhex("12010002"), pos)
        if i < 0: break
        if len(elf) >= i + 12 and elf[i + 8:i + 12] == bytes.fromhex("2a15e288"):
            hits.append(i)
        pos = i + 1
    print("device-descriptor-like hits:", [hex(h) for h in hits])
    for h in hits:
        dbytes = elf[h:h + 18]
        print("  @file 0x%x: %s" % (h, hexs(dbytes)))
        vid = dbytes[8] | dbytes[9] << 8; pid = dbytes[10] | dbytes[11] << 8
        print(f"    VID={vid:04x} PID={pid:04x} bcdDev={dbytes[12]|dbytes[13]<<8:04x} iMan={dbytes[14]} iProd={dbytes[15]} iSer={dbytes[16]} nCfg={dbytes[17]}")
        # config desc follows at some offset: search forward for 09 02
        for off in range(h + 18, h + 18 + 64):
            if elf[off] == 9 and elf[off + 1] == 2:
                tot = struct.unpack_from("<H", elf, off + 2)[0]
                if 16 <= tot <= 0x400:
                    print("    config candidate after:", hex(off), "total", tot)
                    break
    # search UTF-16 strings
    for s in ("JC AUDIO", "UDP-3ii", "rev-A", "JC USB"):
        u = s.encode("utf-16-le")
        p = elf.find(u)
        print(f"  utf16 {s!r}: {hex(p) if p >= 0 else 'not found'}")

if __name__ == "__main__":
    main()
