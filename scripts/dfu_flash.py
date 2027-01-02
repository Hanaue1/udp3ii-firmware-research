# -*- coding: utf-8 -*-
"""
UDP-3ii 固件刷写（DFU Download）—— 安全刷写工具（2027-01-02 外部审核整改版）

用法：
  python dfu_flash.py <image.bin>                     # dry-run：只解析/自检镜像，完全不动设备
  python dfu_flash.py <image.bin> --execute --yes     # 真正刷写（--yes 跳过交互确认）
  python dfu_flash.py <image.bin> --execute --yes --verify-dump   # 刷完后再回读校验哈希（回读失败 → 退出码 3）
  python dfu_flash.py --revert-factory --execute --yes # 恢复出厂镜像（擦除升级镜像；缺 --execute 会被拒）
  python dfu_flash.py --paths                          # 只读自检：打印解析到的路径 / 依赖
  python dfu_flash.py --list-devices                    # 只读：枚举设备（VID/PID/serial）
  python dfu_flash.py <img> --execute --yes --target-serial <serial>   # 绑定具体设备（多设备时必须）

设备绑定（审核 r2 P0-1）：
  * 默认只接受**唯一**一台匹配设备（按 VID 过滤）；零台或多台 → 中止（退出码 2）
  * --target-serial 按 TUSBAUDIO_GetDeviceProperties 的 serialNumberString 匹配（= 监视器目标的 InstanceId 尾段）

环境变量：
  UDP3II_DUMP   dump 目录（含 udp3ii_fw_upload_20261231_212250.bin）；不设时按相对目录自动查找
  UDP3II_API    jc | gust（选 DLL 家族）；UDP3II_API_DLL  直接指定 DLL 路径

安全设计（2027-01-02 审核整改后）：
  * 不带 --execute 时只做本地解析，不加载 DLL、不碰设备
  * --execute 前强制镜像自检：IMAGETAG_13 头 + size 字段 + 总长 119808
  * **失败默认不自动恢复**（与刷写纪律「一次失败即停」一致）；确需刷回原厂 dump 时显式加 --auto-recover
    （加 --auto-recover 后最多尝试 2 次，见 main；--no-recover 可再显式关掉）
  * --verify-dump：回读一致 → 0；回读不一致 → 4；回读失败（无法进行）→ 3（结果未确认）
  * 刷写流程完全镜像已验证的 Upload 流程（Thesycon 高层 API 托管整个 DFU 状态机）

退出码：
  0 成功（刷写 + 若启用回读一致）
  1 刷写失败 / 设备未在 45s 内回 APP
  2 参数被拒 / 自检失败 / 找不到 dump / 设备无法绑定（零台或多台）
  3 回读失败（写已返回成功但结果未确认）
  4 回读不一致（回读内容与目标镜像不同）


API 签名（Ghidra 反编译 JCAUDIOUsbAudioapi_x64.dll 确认，2026-12-31）：
  TUSBAUDIO_LoadFirmwareImageFromBuffer(buf, size)
  TUSBAUDIO_StartDfuDownload(deviceIndex, targetIndex, flags)   # 与 StartDfuUpload(0,0,0) 同构
  TUSBAUDIO_StartDfuRevertToFactoryImage(deviceIndex, flags)
  TUSBAUDIO_UnloadFirmwareImage()
  TUSBAUDIO_GetDfuStatus(&state, &cur, &total, &comp) / EndDfuProc()
"""
import ctypes
import hashlib
import os
import shutil
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ORIG_NAME = "udp3ii_fw_upload_20261231_212250.bin"


def _dir_candidates(name, use_env=False):
    """按优先级列出可能的目录：$UDP3II_DUMP（仅 dump）→ 脚本同目录 → 交接包 early_dfu_probe/ → 向上 5 层"""
    env = os.environ.get("UDP3II_DUMP") if use_env else None
    out = []
    if env:
        out.append(env)
    out.append(os.path.join(HERE, name))
    out.append(os.path.join(HERE, "..", name))
    out.append(os.path.join(HERE, "..", "..", name))
    out.append(os.path.join(HERE, "..", "..", "early_dfu_probe", name))
    out.append(os.path.join(HERE, "..", "early_dfu_probe", name))
    cur = HERE
    for _ in range(6):
        out.append(os.path.join(cur, "early_dfu_probe", name))
        out.append(os.path.join(cur, "UDP-3ii_DFU只读探测", name))
        cur = os.path.dirname(cur)
    return out


def _find_dump_dir():
    for c in _dir_candidates("dump", use_env=True):
        if os.path.isfile(os.path.join(c, ORIG_NAME)):
            return os.path.normpath(c)
    return None


def _find_baseline_dir():
    for c in _dir_candidates("baseline"):
        if os.path.isdir(c):
            return os.path.normpath(c)
    return None


DUMP = _find_dump_dir()
ORIG_DUMP = os.path.join(DUMP, ORIG_NAME) if DUMP else None
BASELINE_DIR = _find_baseline_dir() or os.path.join(HERE, "baseline")
TCPAN = "C:\\Program Files\\{vendor}\\USB Audio Device Driver\\x64\\{fn}_x64.dll"
VENDORS = {
    "jc": ("JC AUDIO", "JCAUDIOUsbAudioapi"),     # VID 152A:88E2
    "gust": ("Gustard", "GustardUsbAudioapi"),    # VID 20B1:3033（工厂镜像态）
}


def api_dll():
    key = (os.environ.get("UDP3II_API") or "jc").lower()
    vendor, fn = VENDORS["gust"] if key.startswith(("gust", "20b1")) else VENDORS["jc"]
    return TCPAN.format(vendor=vendor, fn=fn)


API_DLL = os.environ.get("UDP3II_API_DLL") or api_dll()

TOTAL_LEN = 119808          # 字节，与机内升级镜像一致
SIZE_FIELD = 119600         # 头部 size 字段（两处）
BITREV = bytes(int(format(i, "08b")[::-1], 2) for i in range(256))
STATES = ["Idle", "Initializing", "EnteringDfuMode", "InProgress", "EnteringAppMode", "Finished", "Failed"]


# ---------- 镜像自检（纯本地） ----------

def decode_check(img):
    if len(img) != TOTAL_LEN:
        raise ValueError("镜像长度 %d != %d（必须是 DFU upload 同格式的 xflash 原始镜像）" % (len(img), TOTAL_LEN))
    dec = img.translate(BITREV)
    w = struct.unpack_from("<21I", dec, 0)
    if w[0] != 0x00FF51DE:
        raise ValueError("镜像头 tag 0x%08x 不是 IMAGETAG_13（不是合法 xflash 镜像）" % w[0])
    if w[4] != SIZE_FIELD or w[6] != SIZE_FIELD:
        raise ValueError("镜像头 size 字段 0x%x/0x%x 异常（应为 %d）" % (w[4], w[6], SIZE_FIELD))
    return dec


def diff_report(dec, orig_dec):
    n = sum(1 for a, b in zip(dec, orig_dec) if a != b)
    prefix = 0
    while prefix < len(dec) and dec[prefix] == orig_dec[prefix]:
        prefix += 1
    # 头部允许且仅允许 w2（dec 偏移 0x08..0x0c，镜像CRC）变更
    ok_boot = (dec[:0x08] == orig_dec[:0x08]
               and dec[0x0C:0x7AC] == orig_dec[0x0C:0x7AC])
    ok_block2 = dec[0xA064:] == orig_dec[0xA064:]
    return n, prefix, ok_boot, ok_block2


def image_crc_ok(dec):
    """XTC 镜像校验：w2 == E2镜像LFSR全像CRC（0x0C..0x1D334）"""
    try:
        import image_crc as IC
    except ImportError:
        import importlib.util
        spec = importlib.util.spec_from_file_location("image_crc", os.path.join(HERE, "image_crc.py"))
        IC = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(IC)
    stored = struct.unpack_from("<I", dec, 0x08)[0]
    calc = IC.image_crc(dec)
    if stored != calc:
        raise ValueError("镜像 CRC 错误：w2=%08x 应为 %08x（先运行 image_crc.py --fix）" % (stored, calc))
    return calc


# ---------- Thesycon API ----------

def load_api():
    d = os.path.dirname(API_DLL)
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(d)
    api = ctypes.WinDLL(API_DLL)
    u, vp, P = ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER
    for name in ("TUSBAUDIO_GetApiVersion", "TUSBAUDIO_EnumerateDevices", "TUSBAUDIO_GetDeviceCount",
                 "TUSBAUDIO_StartDfuUpload", "TUSBAUDIO_StartDfuDownload", "TUSBAUDIO_EndDfuProc",
                 "TUSBAUDIO_UnloadFirmwareImage"):
        getattr(api, name).restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [u, P(vp)]
    api.TUSBAUDIO_CloseDevice.restype = u
    api.TUSBAUDIO_CloseDevice.argtypes = [vp]
    api.TUSBAUDIO_GetDfuStatus.restype = u
    api.TUSBAUDIO_GetDfuStatus.argtypes = [P(u), P(u), P(u), P(u)]
    api.TUSBAUDIO_LoadFirmwareImageFromBuffer.restype = u
    api.TUSBAUDIO_LoadFirmwareImageFromBuffer.argtypes = [ctypes.c_char_p, u]
    api.TUSBAUDIO_StartDfuRevertToFactoryImage.restype = u
    api.TUSBAUDIO_StartDfuRevertToFactoryImage.argtypes = [u, u]
    api.TUSBAUDIO_GetFirmwareImageSize.restype = u
    api.TUSBAUDIO_GetFirmwareImageSize.argtypes = [P(u), u]
    api.TUSBAUDIO_GetFirmwareImage.restype = u
    api.TUSBAUDIO_GetFirmwareImage.argtypes = [P(ctypes.c_ubyte), u, P(u), u]
    api.TUSBAUDIO_GetUsbConfigDescriptor.restype = u
    api.TUSBAUDIO_GetUsbConfigDescriptor.argtypes = [vp, P(ctypes.c_ubyte), u, P(u)]
    api.TUSBAUDIO_StatusCodeStringA.restype = ctypes.c_char_p
    api.TUSBAUDIO_StatusCodeStringA.argtypes = [u]
    api.TUSBAUDIO_GetDeviceProperties.restype = u
    api.TUSBAUDIO_GetDeviceProperties.argtypes = [vp, vp]
    return api


# ---------- 设备枚举与绑定（审核 r2 P0-1） ----------

class TUsbAudioDeviceProperties(ctypes.Structure):
    _fields_ = [
        ("usbVendorId", ctypes.c_uint),
        ("usbProductId", ctypes.c_uint),
        ("usbRevisionId", ctypes.c_uint),
        ("serialNumberString", ctypes.c_wchar * 200),
        ("manufacturerString", ctypes.c_wchar * 200),
        ("productString", ctypes.c_wchar * 200),
        ("flags", ctypes.c_uint),
    ]


DEVICE_INDEX = None   # 本次操作的目标设备索引（select_device 设定；None → 0）


def get_device_props(api, index):
    """返回 (vid, pid, serial) 或 None"""
    h = ctypes.c_void_p()
    st = api.TUSBAUDIO_OpenDeviceByIndex(index, ctypes.byref(h))
    if st != 0 or not h.value:
        return None
    try:
        p = TUsbAudioDeviceProperties()
        st2 = api.TUSBAUDIO_GetDeviceProperties(h, ctypes.byref(p))
        if st2 != 0:
            return None
        return (p.usbVendorId, p.usbProductId, p.serialNumberString)
    finally:
        api.TUSBAUDIO_CloseDevice(h)


def enumerate_devices(api):
    api.TUSBAUDIO_EnumerateDevices()
    n = api.TUSBAUDIO_GetDeviceCount()
    rows = []
    for i in range(n):
        rows.append((i, get_device_props(api, i)))
    return rows


def print_devices(rows):
    for i, p in rows:
        if p is None:
            print("  [%d] (无法读取属性)" % i)
        else:
            print("  [%d] VID=%04X PID=%04X serial=%r" % (i, p[0], p[1], p[2]))


def target_vid():
    key = (os.environ.get("UDP3II_API") or "jc").lower()
    return 0x20B1 if key.startswith(("gust", "20b1")) else 0x152A


def select_device(api, target_serial):
    """选定设备索引；成功返回 int，失败返回 None（调用方 return 2）"""
    rows = enumerate_devices(api)
    print("设备枚举（TUSBAUDIO_GetDeviceProperties）:")
    print_devices(rows)
    if not rows:
        print("设备数 0 —— 设备不在线，中止。")
        return None
    if target_serial:
        tl = target_serial.lower()
        m = [(i, p) for i, p in rows if p is not None and p[2] and
             (p[2].lower() == tl or p[2].lower().endswith(tl) or tl.endswith(p[2].lower()))]
        if len(m) == 1:
            return m[0][0]
        print("!! 按 --target-serial=%r 匹配到 %d 个设备（应恰好 1 个）—— 无法确认目标，中止。" % (target_serial, len(m)))
        print("   请核对上面的设备表（--list-devices 可只读查看），或用监视器 -TargetInstanceId 指定目标。")
        return None
    want = target_vid()
    m = [(i, p) for i, p in rows if p is not None and p[0] == want]
    if len(m) == 1:
        return m[0][0]
    print("!! 匹配到 %d 个 VID %04X 设备（应恰好 1 个）；请用 --target-serial <serial> 明确指定设备。" % (len(m), want))
    return None


def dfu_status(api):
    ds, cb, tb, cs = ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint(0)
    st = api.TUSBAUDIO_GetDfuStatus(ctypes.byref(ds), ctypes.byref(cb), ctypes.byref(tb), ctypes.byref(cs))
    name = STATES[ds.value] if ds.value < len(STATES) else str(ds.value)
    return st, ds.value, name, cb.value, tb.value, cs.value


def sstr(api, st):
    try:
        return api.TUSBAUDIO_StatusCodeStringA(st).decode("ascii", "replace")
    except Exception:
        return ""


def config_hash(api, idx=None):
    """打开设备读配置描述符哈希；返回 (status, sha256 or None)"""
    if idx is None:
        idx = DEVICE_INDEX if DEVICE_INDEX is not None else 0
    h = ctypes.c_void_p()
    st = api.TUSBAUDIO_OpenDeviceByIndex(idx, ctypes.byref(h))
    if st != 0 or not h.value:
        return st, None
    try:
        buf = (ctypes.c_ubyte * 1024)()
        nb = ctypes.c_uint(0)
        st2 = api.TUSBAUDIO_GetUsbConfigDescriptor(h, buf, 1024, ctypes.byref(nb))
        if st2 == 0 and nb.value:
            return 0, hashlib.sha256(bytes(buf[:nb.value])).hexdigest()
        return st2, None
    finally:
        api.TUSBAUDIO_CloseDevice(h)


def run_dfu(api, start_fn, *args):
    """执行一次 DFU 过程（Start* → 轮询 → EndDfuProc）；返回 (ok, comp)"""
    st = start_fn(*args)
    print("  Start -> 0x%08x %s" % (st, sstr(api, st)))
    if st != 0:
        return False, st
    deadline = time.time() + 300
    last, name, comp = None, None, 0
    while time.time() < deadline:
        st, s, name, cur, tot, comp = dfu_status(api)
        line = "  state=%s cur=%d/%d comp=%08x" % (name, cur, tot, comp)
        if line != last:
            print(line, flush=True)
            last = line
        if name in ("Finished", "Failed"):
            break
        time.sleep(0.2)
    print("  EndDfuProc -> 0x%08x" % api.TUSBAUDIO_EndDfuProc())
    return name == "Finished" and comp == 0, comp


def do_download(api, img):
    st = api.TUSBAUDIO_LoadFirmwareImageFromBuffer(img, len(img))
    print("  LoadFirmwareImageFromBuffer(%d B) -> 0x%08x %s" % (len(img), st, sstr(api, st)))
    if st != 0:
        return False
    ok, comp = run_dfu(api, api.TUSBAUDIO_StartDfuDownload, DEVICE_INDEX or 0, 0, 0)
    api.TUSBAUDIO_UnloadFirmwareImage()
    return ok


def do_upload(api):
    """回读机内升级镜像；返回 bytes 或 None
    注意：GetFirmwareImageSize/GetFirmwareImage 必须在 EndDfuProc 之前调用
    （状态 Finished 后、EndDfuProc 前，图像仍驻留在 API 中）"""
    st = api.TUSBAUDIO_StartDfuUpload(DEVICE_INDEX or 0, 0, 0)
    if st != 0:
        return None
    deadline = time.time() + 300
    last, name, comp = None, None, 0
    data = None
    while time.time() < deadline:
        st, s, name, cur, tot, comp = dfu_status(api)
        line = "  state=%s cur=%d/%d comp=%08x" % (name, cur, tot, comp)
        if line != last:
            print(line, flush=True)
            last = line
        if name in ("Finished", "Failed"):
            break
        time.sleep(0.2)
    if name == "Finished" and comp == 0:
        size = None
        for flag in (0, 1, 2):
            n = ctypes.c_uint(0)
            st = api.TUSBAUDIO_GetFirmwareImageSize(ctypes.byref(n), flag)
            if st == 0 and n.value > 0:
                size = n.value
                break
        if size:
            buf = (ctypes.c_ubyte * size)()
            got = ctypes.c_uint(0)
            st = api.TUSBAUDIO_GetFirmwareImage(buf, size, ctypes.byref(got), 0)
            if st == 0 and got.value:
                data = bytes(buf[:got.value])
    print("  EndDfuProc -> 0x%08x" % api.TUSBAUDIO_EndDfuProc())
    return data


def wait_device(api, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        api.TUSBAUDIO_EnumerateDevices()
        n = api.TUSBAUDIO_GetDeviceCount()
        for i in range(n):
            st, h = config_hash(api, i)
            if st == 0 and h:
                return h
        time.sleep(1.0)
    return None


# ---------- 主流程 ----------

def show_paths():
    """--paths：只读自检（不加载 DLL、不碰设备）"""
    print("dfu_flash.py :", HERE)
    print("python       :", sys.version.split()[0])
    print("dump dir     :", DUMP or "NOT FOUND")
    print("orig dump    :", ORIG_DUMP or "NOT FOUND", "(存在)" if (ORIG_DUMP and os.path.isfile(ORIG_DUMP)) else "(缺失)")
    print("baseline dir :", BASELINE_DIR if os.path.isdir(BASELINE_DIR) else (BASELINE_DIR + " (缺失)"))
    print("API DLL      :", API_DLL, "(存在)" if os.path.exists(API_DLL) else "(缺失)")
    print("提示：dump 找不到时设 UDP3II_DUMP=<含 %s 的目录>；交接包里它在 early_dfu_probe/dump/。" % ORIG_NAME)
    return 0 if DUMP else 2


def main():
    global DEVICE_INDEX
    args = sys.argv[1:]
    opts = {"execute": False, "yes": False, "verify_dump": False, "no_recover": False,
            "auto_recover": False, "revert": False, "paths": False, "list_devices": False,
            "target_serial": None, "positional": []}
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--target-serial":
            if i + 1 < len(args):
                opts["target_serial"] = args[i + 1]
                i += 2
                continue
            i += 1
            continue
        if a == "--execute": opts["execute"] = True
        elif a == "--yes": opts["yes"] = True
        elif a == "--verify-dump": opts["verify_dump"] = True
        elif a == "--no-recover": opts["no_recover"] = True
        elif a == "--auto-recover": opts["auto_recover"] = True
        elif a == "--revert-factory": opts["revert"] = True
        elif a == "--paths": opts["paths"] = True
        elif a == "--list-devices": opts["list_devices"] = True
        elif a.startswith("--"):
            pass
        else:
            opts["positional"].append(a)
        i += 1

    execute = opts["execute"]
    yes = opts["yes"]
    verify_dump = opts["verify_dump"]
    no_recover = opts["no_recover"]
    auto_recover = opts["auto_recover"]
    revert = opts["revert"]
    paths = opts["positional"]

    if opts["paths"]:
        return show_paths()

    if opts["list_devices"]:
        api = load_api()
        print("设备枚举（TUSBAUDIO_GetDeviceProperties）:")
        print_devices(enumerate_devices(api))
        return 0

    if revert:
        if not (execute and yes):
            print("恢复出厂会擦除升级镜像（设备回工厂固件）。需要 --execute --yes。")
            return 2
        api = load_api()
        idx = select_device(api, opts["target_serial"])
        if idx is None:
            return 2
        DEVICE_INDEX = idx
        ok, _ = run_dfu(api, api.TUSBAUDIO_StartDfuRevertToFactoryImage, DEVICE_INDEX, 0)
        print("revert factory:", "OK" if ok else "FAILED")
        return 0 if ok else 1

    if not paths:
        print(__doc__)
        return 2
    img_path = paths[0]
    img = open(img_path, "rb").read()
    dec = decode_check(img)
    if not ORIG_DUMP or not os.path.isfile(ORIG_DUMP):
        print("!! 找不到原厂镜像 dump（%s）。" % ORIG_NAME)
        print("   请设环境变量 UDP3II_DUMP=<含该文件的目录>；交接包内它在 early_dfu_probe/dump/（可运行 --paths 自检）。")
        return 2
    orig = open(ORIG_DUMP, "rb").read()
    orig_dec = decode_check(orig)
    n, prefix, ok_boot, ok_block2 = diff_report(dec, orig_dec)
    crcv = image_crc_ok(dec)

    print("镜像自检通过：IMAGETAG_13 / size=%d / 总长 %d / CRC OK(w2=%08x)" % (SIZE_FIELD, len(img), crcv))
    print("  sha256      : %s" % hashlib.sha256(img).hexdigest())
    print("  与机内镜像差异: %d 字节（前 0x%x 字节完全相同）" % (n, prefix))
    print("  头部(除w2)+引导代码(0x0-0x7ac) 与原镜像一致: %s" % ok_boot)
    print("  block2(0xa064+) 与原镜像一致: %s" % ok_block2)
    if not ok_boot:
        print("!! 引导代码被改动，刷写风险显著升高，中止。")
        return 2

    if not execute:
        print("\n[dry-run] 未加 --execute，不加载 DLL、不碰设备。计划：")
        print("  1) LoadFirmwareImageFromBuffer(%d B)  2) StartDfuDownload(0,0,0)" % len(img))
        print("  3) 轮询 GetDfuStatus 至 Finished  4) EndDfuProc  5) 验证设备回到 APP 模式")
        return 0

    if not yes:
        ans = input("确认把该镜像刷入 UDP-3ii（风险与恢复方案已评估）？输入 YES 继续：").strip()
        if ans != "YES":
            print("已取消，未做任何事。")
            return 2

    # 备份基线
    try:
        if os.path.isdir(BASELINE_DIR):
            for fn in ("baseline.json", "udp3ii_config.bin"):
                src = os.path.join(BASELINE_DIR, fn)
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(BASELINE_DIR, "pre_flash_" + fn))
    except Exception as e:
        print("基线备份失败（不影响刷写）:", e)

    api = load_api()
    print("API version:", hex(api.TUSBAUDIO_GetApiVersion()))
    idx = select_device(api, opts["target_serial"])
    if idx is None:
        return 2
    DEVICE_INDEX = idx
    print("选用设备索引:", DEVICE_INDEX)
    st, pre_hash = config_hash(api)
    print("刷写前配置描述符 sha256:", pre_hash, "(status 0x%08x)" % st)

    ok = do_download(api, img)
    print("下载结果:", "OK" if ok else "FAILED")

    if not ok and auto_recover and not no_recover:
        print("\n!! 刷写失败 → 已显式请求 --auto-recover：尝试刷回原始 dump（最多 2 次）...")
        for attempt in range(1, 3):
            time.sleep(3)
            api.TUSBAUDIO_EnumerateDevices()
            ok2 = do_download(api, orig)
            print("恢复尝试 %d: %s" % (attempt, "OK" if ok2 else "FAILED"))
            if ok2:
                ok = True
                img = orig
                break
    elif not ok:
        print("\n!! 刷写失败。按刷写纪律：停下看日志分析（默认不自动重试；确需刷回原厂 dump，须显式加 --auto-recover 重新运行）。")

    post_hash = wait_device(api, 45)
    print("刷写后配置描述符 sha256:", post_hash)
    if post_hash is None:
        print("!! 设备未在 45 秒内回到 APP 模式。手动处置：断电 5 秒重插后再试；")
        print("   仍无设备时可运行 python dfu_flash.py --revert-factory --execute --yes")
        return 1
    if pre_hash and post_hash != pre_hash:
        print("注意：配置描述符哈希变化（预期外，但设备已回 APP）。")

    if ok and verify_dump:
        print("\n回读校验（DFU upload，只读）...")
        time.sleep(2)
        rd = do_upload(api)
        if rd is None:
            print("!! 回读失败：写操作返回成功但回读不可用 → 结果未确认（退出码 3）。")
            return 3
        same = hashlib.sha256(rd).hexdigest() == hashlib.sha256(img).hexdigest()
        print("回读 sha256 与目标镜像一致: %s" % same)
        if not same:
            print("!! 回读不一致：", hashlib.sha256(rd).hexdigest())
            return 4

    print("\n完成。" if ok else "\n失败。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
