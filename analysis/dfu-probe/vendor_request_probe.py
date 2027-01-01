# -*- coding: utf-8 -*-
"""
UDP-3ii vendor 请求黑盒探测（只发 IN 读请求）

签名来自 JCAUDIOUsbAudioapi_x64.dll 反编译 + GoXLR-utility 的 Rust 绑定：
  TUSBAUDIO_ClassVendorRequestIn(handle, 1, 0, bRequest, wValue, wIndex,
                                 wLength, buf, &bytesReturned, 64)

实测结论（2026-12-31）：所有 bRequest 均返回 0xEF000004 =
TSTATUS_USBD_STATUS_STALL_PID（设备 STALL，无 vendor handler）。
"""
import ctypes, os, sys
from ctypes import c_uint, c_void_p, c_ubyte, POINTER, byref

DLL = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudioapi_x64.dll"

def main():
    d = os.path.dirname(DLL)
    os.add_dll_directory(d)
    api = ctypes.WinDLL(DLL)
    u, vp, ub, P = c_uint, c_void_p, c_ubyte, POINTER
    api.TUSBAUDIO_EnumerateDevices.restype = u
    api.TUSBAUDIO_GetDeviceCount.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [u, P(vp)]
    api.TUSBAUDIO_CloseDevice.restype = u
    api.TUSBAUDIO_CloseDevice.argtypes = [vp]
    api.TUSBAUDIO_StatusCodeStringA.restype = ctypes.c_char_p
    api.TUSBAUDIO_StatusCodeStringA.argtypes = [u]

    print("enum", hex(api.TUSBAUDIO_EnumerateDevices()), "count", api.TUSBAUDIO_GetDeviceCount())
    h = vp()
    st = api.TUSBAUDIO_OpenDeviceByIndex(0, byref(h))
    print("open", hex(st), h.value); 
    if st: return
    f = api.TUSBAUDIO_ClassVendorRequestIn
    f.restype = u
    f.argtypes = [c_uint, c_uint, c_uint, c_uint, c_uint, ctypes.c_uint16, ctypes.c_uint16,
                  P(ub), P(c_ubyte), c_uint]
    buf = (c_ubyte * 256)()
    br = (c_ubyte * 64)()
    for req in (0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x20, 0xF1):
        st = f(h.value, 1, 0, req, 0, 0, 4, buf, br, 64)
        print("bRequest %#04x -> %#010x %s" % (req, st, api.TUSBAUDIO_StatusCodeStringA(st).decode()))
    api.TUSBAUDIO_CloseDevice(h)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
