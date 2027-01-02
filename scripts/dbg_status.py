# -*- coding: utf-8 -*-
"""dbg_status.py — 读 rev-C‴ 调试状态块（0xE0）+ rev-D 预览写命令（0xE1 / 0xE2）

用法：
  python scripts/dbg_status.py                 # 读 0xE0 状态块（32B）
  python scripts/dbg_status.py --write 0x1234  # 发 0xE1 写 scratch（wValue=1, wIndex=值）→ 0xE2 读回验证

0xE0（rev-C‴ 起）：D2H vendor device，32 字节 dbg_status_t
  magic | version | samfreq | dsdmode | hwcount | reg4f | hostconfigured | wdticks
0xE1（rev-D 预览）：H2D vendor device，wValue=cmd（1=写 scratch）、wIndex=值、wLength=0
0xE2（rev-D 预览）：D2H vendor device，返回 4 字节 scratch 读回
  → 0xE1/0xE2 仅在 rev-D 预览固件（/tmp/revd_preview_0xe1.xe）存在；rev-C‴ 上为 STALL（预期）

依赖：JCAUDIOUsbAudioapi_x64.dll（JC AUDIO 驱动已装）
"""
import ctypes, os, sys, struct

DLL = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudioapi_x64.dll"
MAGIC = 0x52433344


def _open(api):
    u, vp = ctypes.c_uint, ctypes.c_void_p
    api.TUSBAUDIO_EnumerateDevices.restype = u
    api.TUSBAUDIO_GetDeviceCount.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.restype = u
    api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [u, ctypes.POINTER(vp)]
    api.TUSBAUDIO_CloseDevice.restype = u
    api.TUSBAUDIO_CloseDevice.argtypes = [vp]
    api.TUSBAUDIO_StatusCodeStringA.restype = ctypes.c_char_p
    api.TUSBAUDIO_StatusCodeStringA.argtypes = [u]
    return None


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

    fin = api.TUSBAUDIO_ClassVendorRequestIn
    fin.restype = u
    fin.argtypes = [u, u, u, u, u, ctypes.c_uint16, ctypes.c_uint16, P(ub), P(ub), u]
    buf = (ub * 64)()
    br = (ub * 64)()

    # ---- 0xE0: status block (rev-C-ddd) ----
    st = fin(h.value, 1, 0, 0xE0, 0, 0, 32, buf, br, 64)
    print("bRequest 0xE0 -> 0x%08x %s" % (st, api.TUSBAUDIO_StatusCodeStringA(st).decode("ascii", "replace")))
    if st == 0 and bytes(buf[:4]) == struct.pack("<I", MAGIC):
        vals = struct.unpack("<8I", bytes(buf[:32]))
        print("magic=0x%08x version=%d samfreq=%d dsdmode=%d hwcount=%d reg4f=0x%x hostconfigured=%d wdticks=%d" % vals)
    elif st == 0:
        print("raw:", bytes(buf[:32]).hex())

    # ---- 0xE1 write / 0xE2 readback (rev-D preview only) ----
    if "--write" in sys.argv:
        val = int(sys.argv[sys.argv.index("--write") + 1], 0) & 0xFFFF
        fout = api.TUSBAUDIO_ClassVendorRequestOut
        fout.restype = u
        fout.argtypes = [u, u, u, u, u, ctypes.c_uint16, ctypes.c_uint16, P(ub), P(ub), u]
        stw = fout(h.value, 1, 0, 0xE1, 1, val, 0, buf, br, 64)
        print("bRequest 0xE1 (write scratch=%#x) -> 0x%08x %s" % (val, stw, api.TUSBAUDIO_StatusCodeStringA(stw).decode("ascii", "replace")))
        buf2 = (ub * 64)(); br2 = (ub * 64)()
        strd = fin(h.value, 1, 0, 0xE2, 0, 0, 4, buf2, br2, 64)
        print("bRequest 0xE2 (readback) -> 0x%08x %s" % (strd, api.TUSBAUDIO_StatusCodeStringA(strd).decode("ascii", "replace")))
        if strd == 0:
            got = struct.unpack("<I", bytes(buf2[:4]))[0]
            print("scratch readback = 0x%08x  %s" % (got, "MATCH" if (got & 0xFFFF) == val else "MISMATCH"))

    api.TUSBAUDIO_CloseDevice(h)
    return 0 if st == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
