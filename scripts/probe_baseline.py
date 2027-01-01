# -*- coding: utf-8 -*-
"""
UDP-3ii DFU 只读基线探测 —— 第 1 步（零风险，不改设备状态）

做三件事：
  1) 经 USB 根集线器 IOCTL 读取设备描述符 / 配置描述符 / 字符串描述符（纯 GET_DESCRIPTOR）
  2) 调 JC AUDIO 的 Thesycon TUSBAudio API 做只读查询（版本、采样率、DFU 状态等）
  3) 结果写入 baseline/baseline.json 与 baseline/udp3ii_config.bin

本脚本不会发送 DFU_DETACH、DFU_DNLOAD、ERASE、Program、RevertToFactoryImage 等任何
会改变设备状态或写 flash 的请求。若换过 USB 口，请先改 HUB_PATH / PORT。
"""
import ctypes
import ctypes.wintypes as wt
import datetime
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "baseline")
# 当前实测值：根集线器 USB#ROOT_HUB30#5&2bce96aa&0&0，端口 7（换口后请更新）
HUB_PATH = r"\\.\USB#ROOT_HUB30#5&2bce96aa&0&0#{f18a0e88-c30c-11d0-8815-00a0c906bed8}"
PORT = 7
API_DLL = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudioapi_x64.dll"

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
k32.DeviceIoControl.argtypes = [wt.HANDLE, wt.DWORD, ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, wt.DWORD,
                                ctypes.POINTER(wt.DWORD), ctypes.c_void_p]

IOCTL_GET_DESC = 0x220410


def hub_ctrl(hub, port, setup, length):
    buf = ctypes.create_string_buffer(12 + length)
    struct.pack_into("<I", buf, 0, port)
    buf[4:12] = setup
    out = ctypes.create_string_buffer(12 + length)
    n = wt.DWORD(0)
    ok = k32.DeviceIoControl(hub, IOCTL_GET_DESC, buf, 12 + length, out, 12 + length, ctypes.byref(n), None)
    return bool(ok), ctypes.get_last_error(), out.raw[12:n.value]


def read_usb():
    hub = k32.CreateFileW(HUB_PATH, 0xC0000000, 3, None, 3, 0, None)
    if hub in (None, -1, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
        raise RuntimeError("cannot open hub, err=%d" % ctypes.get_last_error())
    res = {"device_descriptor": {}, "strings": {}, "config_hex": "", "config": []}
    try:
        ok, err, d = hub_ctrl(hub, PORT, struct.pack("<BBHHH", 0x80, 6, 0x0100, 0, 18), 18)
        if ok and len(d) >= 18:
            (bl, bt, bcd_usb, cls, sub, proto, maxpkt0, vid, pid, bcd_dev,
             im, ip, iser, ncfg) = struct.unpack_from("<BBHBBBBHHHBBBB", d, 0)
            res["device_descriptor"] = dict(
                bcdUSB="0x%04x" % bcd_usb, bDeviceClass="%02x/%02x/%02x" % (cls, sub, proto),
                bMaxPacketSize0=maxpkt0, idVendor="0x%04x" % vid, idProduct="0x%04x" % pid,
                bcdDevice="0x%04x" % bcd_dev, iManufacturer=im, iProduct=ip, iSerialNumber=iser,
                bNumConfigurations=ncfg)
        # 字符串描述符 0..15
        for idx in range(0, 16):
            ok, err, s = hub_ctrl(hub, PORT, struct.pack("<BBHHH", 0x80, 6, 0x0300 | idx, 0x0409, 255), 255)
            if ok and s and len(s) >= 2 and s[1] == 3:
                try:
                    res["strings"][idx] = s[2:2 + s[0]].decode("utf-16-le", errors="replace")
                except Exception:
                    res["strings"][idx] = None
        # 配置描述符 1
        ok, err, d = hub_ctrl(hub, PORT, struct.pack("<BBHHH", 0x80, 6, 0x0200, 0, 9), 9)
        if ok and len(d) >= 9:
            total = struct.unpack_from("<H", d, 2)[0]
            ok, err, full = hub_ctrl(hub, PORT, struct.pack("<BBHHH", 0x80, 6, 0x0200, 0, total), total)
            if ok:
                res["config_hex"] = full.hex()
                i = 0
                while i < len(full):
                    bl = full[i]
                    bt = full[i + 1]
                    seg = full[i:i + bl]
                    if bt == 4:
                        res["config"].append(dict(type="interface", num=seg[2], alt=seg[3], nEP=seg[4],
                                                  cls="%02x/%02x/%02x" % (seg[5], seg[6], seg[7]), iStr=seg[8]))
                    elif bt == 5:
                        res["config"].append(dict(type="endpoint", addr="0x%02x" % seg[2], attr="0x%02x" % seg[3],
                                                  maxpkt=struct.unpack_from("<H", seg, 4)[0]))
                    elif bt == 0x21:
                        res["config"].append(dict(type="dfu_functional", hex=seg.hex(),
                                                  bmAttributes="0x%02x" % seg[2],
                                                  detach_timeout_ms=struct.unpack_from("<H", seg, 3)[0],
                                                  transfer_size=struct.unpack_from("<H", seg, 5)[0],
                                                  bcdDFU="0x%04x" % struct.unpack_from("<H", seg, 7)[0]))
                    i += bl if bl else 1
    finally:
        k32.CloseHandle(hub)
    return res


def call_api():
    res = {}
    if not os.path.exists(API_DLL):
        return {"error": "API DLL not found: " + API_DLL}
    d = os.path.dirname(API_DLL)
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(d)
    api = ctypes.WinDLL(API_DLL)
    c_uint, c_void_p, c_ubyte = ctypes.c_uint, ctypes.c_void_p, ctypes.c_ubyte
    P = ctypes.POINTER

    f = api.TUSBAUDIO_GetApiVersion; f.restype = c_uint; f.argtypes = []
    res["api_version"] = "0x%x" % f()

    for name in ("TUSBAUDIO_EnumerateDevices", "TUSBAUDIO_GetDeviceCount"):
        getattr(api, name).restype = c_uint
    res["enumerate_status"] = "0x%08x" % api.TUSBAUDIO_EnumerateDevices()
    res["device_count"] = api.TUSBAUDIO_GetDeviceCount()

    # 以下调用都只读
    openf = api.TUSBAUDIO_OpenDeviceByIndex; openf.restype = c_uint; openf.argtypes = [c_uint, P(c_void_p)]
    h = c_void_p()
    st = openf(0, ctypes.byref(h))
    res["open_status"] = "0x%08x" % st
    if st == 0 and h:
        f = api.TUSBAUDIO_GetCurrentSampleRate; f.restype = c_uint; f.argtypes = [c_void_p, P(c_uint)]
        sr = c_uint(0); f(h, ctypes.byref(sr)); res["current_sample_rate"] = sr.value

        f = api.TUSBAUDIO_GetSupportedSampleRates; f.restype = c_uint
        f.argtypes = [c_void_p, c_uint, P(c_uint), P(c_uint)]
        arr = (c_uint * 64)(); n = c_uint(0)
        f(h, 64, arr, ctypes.byref(n)); res["supported_sample_rates"] = list(arr)[:n.value]

        f = api.TUSBAUDIO_GetUsbConfigDescriptor; f.restype = c_uint
        f.argtypes = [c_void_p, P(c_ubyte), c_uint, P(c_uint)]
        buf = (c_ubyte * 1024)(); nb = c_uint(0)
        f(h, buf, 1024, ctypes.byref(nb)); res["api_config_desc_bytes"] = nb.value

        close = api.TUSBAUDIO_CloseDevice; close.restype = c_uint; close.argtypes = [c_void_p]
        close(h)

    f = api.TUSBAUDIO_GetDfuStatus; f.restype = c_uint
    f.argtypes = [P(c_uint), P(c_uint), P(c_uint), P(c_uint)]
    ds, cb, tb, cs = c_uint(0), c_uint(0), c_uint(0), c_uint(0)
    st = f(ctypes.byref(ds), ctypes.byref(cb), ctypes.byref(tb), ctypes.byref(cs))
    states = ["Idle", "Initializing", "EnteringDfuMode", "InProgress", "EnteringAppMode", "Finished", "Failed"]
    res["dfu_status"] = dict(status="0x%08x" % st,
                             state=states[ds.value] if ds.value < len(states) else ds.value,
                             current=cb.value, total=tb.value, completion="0x%08x" % cs.value)

    f = api.TUSBAUDIO_GetFirmwareImageSize; f.restype = c_uint; f.argtypes = [P(c_uint), c_uint]
    sz = c_uint(0); st = f(ctypes.byref(sz), 0)
    res["firmware_image_size_status"] = "0x%08x" % st
    res["firmware_image_size"] = sz.value
    return res


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    data = {"timestamp": datetime.datetime.now().isoformat(timespec="seconds")}
    data["usb"] = read_usb()
    data["api"] = call_api()
    cfg = bytes.fromhex(data["usb"]["config_hex"])
    out_bin = os.path.join(OUT_DIR, "udp3ii_config.bin")
    open(out_bin, "wb").write(cfg)
    data["config_sha256"] = hashlib.sha256(cfg).hexdigest()

    out_json = os.path.join(OUT_DIR, "baseline.json")
    with open(out_json, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)
    print(json.dumps(data, ensure_ascii=False, indent=2))
    print("written:", out_json, out_bin)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()