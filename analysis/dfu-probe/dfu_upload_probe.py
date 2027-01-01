# -*- coding: utf-8 -*-
"""
UDP-3ii DFU 固件回读 —— 第 2 步（会切换设备到 DFU 模式！）

⚠ 只有满足下面两条才运行本脚本：
   G1 已拿到 UDP-3ii 原厂固件镜像 + 原厂升级工具（作为失败后刷回的底牌）
   G2 已确认接受失保 / 卡在 DFU 模式的风险
本脚本只调用 Thesycon TUSBAudio API 的 Upload（读取）系列函数：
   TUSBAUDIO_StartDfuUpload(0, 0, 0)
   TUSBAUDIO_GetDfuStatus(...)
   TUSBAUDIO_GetFirmwareImageSize(...) / TUSBAUDIO_GetFirmwareImage(...)
   TUSBAUDIO_EndDfuProc()
它不会调用 StartDfuDownload / StartDfuRevertToFactoryImage / LoadFirmwareImageFromFile。
"""
import ctypes
import datetime
import hashlib
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "dump")
API_DLL = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudioapi_x64.dll"
STATES = ["Idle", "Initializing", "EnteringDfuMode", "InProgress", "EnteringAppMode", "Finished", "Failed"]


def load_api():
    d = os.path.dirname(API_DLL)
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(d)
    api = ctypes.WinDLL(API_DLL)
    u, vp, ub, P = ctypes.c_uint, ctypes.c_void_p, ctypes.c_ubyte, ctypes.POINTER
    api.TUSBAUDIO_GetApiVersion.restype = u
    api.TUSBAUDIO_EnumerateDevices.restype = u
    api.TUSBAUDIO_GetDeviceCount.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [u, P(vp)]
    api.TUSBAUDIO_CloseDevice.restype = u
    api.TUSBAUDIO_CloseDevice.argtypes = [vp]
    api.TUSBAUDIO_GetDfuStatus.restype = u
    api.TUSBAUDIO_GetDfuStatus.argtypes = [P(u), P(u), P(u), P(u)]
    api.TUSBAUDIO_StartDfuUpload.restype = u
    api.TUSBAUDIO_StartDfuUpload.argtypes = [u, u, u]
    api.TUSBAUDIO_EndDfuProc.restype = u
    api.TUSBAUDIO_GetFirmwareImageSize.restype = u
    api.TUSBAUDIO_GetFirmwareImageSize.argtypes = [P(u), u]
    api.TUSBAUDIO_GetFirmwareImage.restype = u
    api.TUSBAUDIO_GetFirmwareImage.restype = u
    api.TUSBAUDIO_GetFirmwareImage.argtypes = [P(ub), u, P(u), u]
    return api


def dfu_status(api):
    ds, cb, tb, cs = ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint(0)
    st = api.TUSBAUDIO_GetDfuStatus(ctypes.byref(ds), ctypes.byref(cb), ctypes.byref(tb), ctypes.byref(cs))
    name = STATES[ds.value] if ds.value < len(STATES) else str(ds.value)
    return st, ds.value, name, cb.value, tb.value, cs.value


def main():
    print(__doc__)
    if os.environ.get("UDP3II_DFU_CONFIRM") != "YES":
        ans = input("确认已过两道闸门（原厂镜像+升级工具在手，且接受风险）？输入 YES 继续：").strip()
        if ans != "YES":
            print("已取消，未做任何事。")
            return

    api = load_api()
    print("API version:", hex(api.TUSBAUDIO_GetApiVersion()))
    print("Enumerate:", hex(api.TUSBAUDIO_EnumerateDevices()), "count:", api.TUSBAUDIO_GetDeviceCount())

    st, s, name, cur, tot, comp = dfu_status(api)
    print("DFU before: status=%08x state=%s cur=%d total=%d comp=%08x" % (st, name, cur, tot, comp))
    if st != 0 or s != 0:
        print("DFU 状态不是 Idle，中止。")
        return

    print(">>> TUSBAUDIO_StartDfuUpload(deviceIndex=0, targetIndex=0, flags=0)")
    st = api.TUSBAUDIO_StartDfuUpload(0, 0, 0)
    print("StartDfuUpload -> status=%08x" % st)
    if st != 0:
        print("启动失败，设备未进入 DFU，结束。")
        return

    deadline = time.time() + 120
    last = None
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
            st2 = api.TUSBAUDIO_GetFirmwareImageSize(ctypes.byref(n), flag)
            print("GetFirmwareImageSize(flag=%d): status=%08x size=%d" % (flag, st2, n.value))
            if st2 == 0 and n.value > 0:
                size = n.value
                break
        if size:
            buf = (ctypes.c_ubyte * size)()
            got = ctypes.c_uint(0)
            st3 = api.TUSBAUDIO_GetFirmwareImage(buf, size, ctypes.byref(got), 0)
            print("GetFirmwareImage: status=%08x bytesReturned=%d" % (st3, got.value))
            if st3 == 0 and got.value:
                os.makedirs(OUT_DIR, exist_ok=True)
                fn = os.path.join(OUT_DIR, "udp3ii_fw_upload_%s.bin" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
                data = bytes(buf[:got.value])
                open(fn, "wb").write(data)
                print("saved:", fn, len(data), "sha256:", hashlib.sha256(data).hexdigest())
                print("head:", data[:64].hex())
        else:
            print("没有拿到上传镜像（可能固件禁止回读）。")
    else:
        print("DFU 未成功完成：state=%s comp=%08x" % (name, comp))

    st = api.TUSBAUDIO_EndDfuProc()
    print("EndDfuProc -> status=%08x" % st)
    time.sleep(1.0)
    st, s, name, cur, tot, comp = dfu_status(api)
    print("DFU after: status=%08x state=%s comp=%08x" % (st, name, comp))
    print("请核对设备是否回到 JC USB Audio 2.0；若停在 DFU，先断电 5 秒重启，仍不行则用原厂工具刷回。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()