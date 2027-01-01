import ctypes, os, sys
from ctypes import c_uint, c_void_p, c_ubyte, POINTER, byref
sys.stdout.reconfigure(encoding="utf-8")
d = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64"
os.add_dll_directory(d)
api = ctypes.WinDLL(d + r"\JCAUDIOUsbAudioapi_x64.dll")
u, vp, ub, P = ctypes.c_uint, ctypes.c_void_p, ctypes.c_ubyte, ctypes.POINTER
api.TUSBAUDIO_EnumerateDevices.restype = u
api.TUSBAUDIO_GetDeviceCount.restype = u
api.TUSBAUDIO_OpenDeviceByIndex.restype = u
api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [u, P(vp)]
api.TUSBAUDIO_CloseDevice.restype = u
api.TUSBAUDIO_CloseDevice.argtypes = [vp]
print("enum", hex(api.TUSBAUDIO_EnumerateDevices()), "count", api.TUSBAUDIO_GetDeviceCount())
h = vp()
st = api.TUSBAUDIO_OpenDeviceByIndex(0, byref(h))
print("open", hex(st), h.value)

f = api.TUSBAUDIO_ClassVendorRequestIn
f.restype = u
f.argtypes = [c_uint, c_uint, c_uint, c_uint, c_uint, ctypes.c_uint16, ctypes.c_uint16, P(ub), P(c_ubyte), c_uint]

buf = (c_ubyte * 256)()
br = (c_ubyte * 64)()
for req in [0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x20, 0xF1]:
    for i in range(64):
        br[i] = 0
    for i in range(256):
        buf[i] = 0
    st = f(h.value, 1, 0, req, 0, 0, 4, buf, br, 64)
    got = int.from_bytes(bytes(br[:4]), "little")
    print("req %#04x -> status %#010x bytesReturned=%d data=%s" % (req, st, got, bytes(buf[:8]).hex()))
api.TUSBAUDIO_CloseDevice(h)
