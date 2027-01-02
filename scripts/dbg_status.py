# -*- coding: utf-8 -*-
"""dbg_status.py — 读取 rev-C''' 调试状态块（USB vendor request 0xE0，D2H，32 字节）

用法：python scripts/dbg_status.py
依赖：JCAUDIOUsbAudioapi_x64.dll（JC AUDIO 驱动已装）

返回结构 dbg_status_t（<8I）:
  magic | version | samfreq | dsdmode | hwcount | reg4f | hostconfigured | wdticks
  magic = 0x52433344 ('RC3D'); reg4f = PORT_4F 影子值；hostconfigured = g_wd_host_configured；
  wdticks = 看门狗 10s 刻度计数（1..6，host configured 后停住）。
旧固件（rev-C′ 及更早）对 0xE0 回应 STALL（0xEF000004）→ 本脚本会显示 STALL。
"""
import ctypes, os, sys, struct

DLL = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudioapi_x64.dll"
MAGIC = 0x52433344


def main():
    d = os.path.dirname(DLL)
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(d)
    api = ctypes.WinDLL(DLL)
    u, vp, ub, P = ctypes.c_uint, ctypes.c_void_p, ctypes.c_ubyte, ctypes.POINTER
    api.TUSBAUDIO_EnumerateDevices.restype = u
    api.TUSBAUDIO_GetDeviceCount.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [u, P(vp)]
    api.TUSBAUDIO_CloseDevice.restype = u
    api.TUSBAUDIO_CloseDevice.argtypes = [vp]
    api.TUSBAUDIO_StatusCodeStringA.restype = ctypes.c_char_p
    api.TUSBAUDIO_StatusCodeStringA.argtypes = [u]

    print("enum", hex(api.TUSBAUDIO_EnumerateDevices()), "count", api.TUSBAUDIO_GetDeviceCount())
    if api.TUSBAUDIO_GetDeviceCount() == 0:
        print("no device")
        return 1
    h = vp()
    st = api.TUSBAUDIO_OpenDeviceByIndex(0, ctypes.byref(h))
    print("open", hex(st))
    if st:
        return 1
    f = api.TUSBAUDIO_ClassVendorRequestIn
    f.restype = u
    f.argtypes = [u, u, u, u, u, ctypes.c_uint16, ctypes.c_uint16, P(ub), P(ub), u]
    buf = (ub * 64)()
    br = (ub * 64)()
    st = f(h.value, 1, 0, 0xE0, 0, 0, 32, buf, br, 64)
    print("bRequest 0xE0 -> 0x%08x %s" % (st, api.TUSBAUDIO_StatusCodeStringA(st).decode("ascii", "replace")))
    if st == 0 and bytes(buf[:4]) == struct.pack("<I", MAGIC):
        vals = struct.unpack("<8I", bytes(buf[:32]))
        print("magic=0x%08x version=%d samfreq=%d dsdmode=%d hwcount=%d reg4f=0x%x hostconfigured=%d wdticks=%d" % vals)
    elif st == 0:
        print("raw:", bytes(buf[:32]).hex())
    api.TUSBAUDIO_CloseDevice(h)
    return 0 if st == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
