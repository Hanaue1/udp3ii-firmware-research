import ctypes, sys
from ctypes import c_uint, c_void_p, byref, POINTER, c_ubyte, c_char_p
sys.stdout.reconfigure(encoding="utf-8")
dll_path = r"C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudioapi_x64.dll"
# prepend dll dir so it finds custom.ini etc.
import os
os.add_dll_directory(os.path.dirname(dll_path))
api = ctypes.WinDLL(dll_path)

api.TUSBAUDIO_GetApiVersion.restype = c_uint
api.TUSBAUDIO_GetApiVersion.argtypes = []
print("GetApiVersion:", hex(api.TUSBAUDIO_GetApiVersion()))

api.TUSBAUDIO_EnumerateDevices.restype = c_uint
api.TUSBAUDIO_EnumerateDevices.argtypes = []
api.TUSBAUDIO_GetDeviceCount.restype = c_uint
api.TUSBAUDIO_GetDeviceCount.argtypes = []
api.TUSBAUDIO_OpenDeviceByIndex.restype = c_uint
api.TUSBAUDIO_OpenDeviceByIndex.argtypes = [c_uint, POINTER(c_void_p)]
api.TUSBAUDIO_CloseDevice.restype = c_uint
api.TUSBAUDIO_CloseDevice.argtypes = [c_void_p]

st = api.TUSBAUDIO_EnumerateDevices()
cnt = api.TUSBAUDIO_GetDeviceCount()
print("EnumerateDevices status", hex(st), "count", cnt)
h = c_void_p()
st = api.TUSBAUDIO_OpenDeviceByIndex(0, byref(h))
print("OpenDeviceByIndex(0) status", hex(st), "handle", h)
if h:
    api.TUSBAUDIO_GetCurrentSampleRate.restype = c_uint
    api.TUSBAUDIO_GetCurrentSampleRate.argtypes = [c_void_p, POINTER(c_uint)]
    sr = c_uint(0); st = api.TUSBAUDIO_GetCurrentSampleRate(h, byref(sr)); print("GetCurrentSampleRate status", hex(st), sr.value)

    api.TUSBAUDIO_GetSupportedSampleRates.restype = c_uint
    api.TUSBAUDIO_GetSupportedSampleRates.argtypes = [c_void_p, c_uint, POINTER(c_uint), POINTER(c_uint)]
    arr = (c_uint * 64)(); n = c_uint(0)
    st = api.TUSBAUDIO_GetSupportedSampleRates(h, 64, arr, byref(n))
    print("GetSupportedSampleRates status", hex(st), "n", n.value, list(arr)[:n.value])

    api.TUSBAUDIO_GetSupportedClockSources.restype = c_uint
    arr2 = (c_uint * 16)(); n2 = c_uint(0)
    api.TUSBAUDIO_GetSupportedClockSources.argtypes = [c_void_p, c_uint, POINTER(c_uint), POINTER(c_uint)]
    st = api.TUSBAUDIO_GetSupportedClockSources(h, 16, arr2, byref(n2))
    print("GetSupportedClockSources status", hex(st), "n", n2.value, list(arr2)[:n2.value])

    api.TUSBAUDIO_GetUsbConfigDescriptor.restype = c_uint
    api.TUSBAUDIO_GetUsbConfigDescriptor.argtypes = [c_void_p, POINTER(c_ubyte), c_uint, POINTER(c_uint)]
    buf = (c_ubyte * 1024)(); nb = c_uint(0)
    st = api.TUSBAUDIO_GetUsbConfigDescriptor(h, buf, 1024, byref(nb))
    print("GetUsbConfigDescriptor status", hex(st), "bytes", nb.value, "first", bytes(buf[:8]).hex())

    api.TUSBAUDIO_CloseDevice.argtypes = [c_void_p]; api.TUSBAUDIO_CloseDevice.restype = c_uint
    print("CloseDevice status", hex(api.TUSBAUDIO_CloseDevice(h)))

# DFU status (no operation started)
try:
    api.TUSBAUDIO_GetDfuStatus.restype = c_uint
    api.TUSBAUDIO_GetDfuStatus.argtypes = [POINTER(c_uint), POINTER(c_uint), POINTER(c_uint), POINTER(c_uint)]
    ds, cb, tb, cs = c_uint(0), c_uint(0), c_uint(0), c_uint(0)
    st = api.TUSBAUDIO_GetDfuStatus(byref(ds), byref(cb), byref(tb), byref(cs))
    print("GetDfuStatus status", hex(st), "state", ds.value, "cur", cb.value, "total", tb.value, "completion", hex(cs.value))
except Exception as e:
    print("GetDfuStatus error", e)