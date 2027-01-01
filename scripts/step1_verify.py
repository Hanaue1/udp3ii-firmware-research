# -*- coding: utf-8 -*-
"""第①步补做：只读回读机内升级镜像并与本地原始 dump 比对哈希（不写设备）"""
import hashlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dfu_flash as F

DUMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dump")
TARGET = os.path.join(DUMP, "step1_readback.bin")
EXPECT = os.path.join(DUMP, "udp3ii_fw_upload_20261231_212250.bin")

expect = open(EXPECT, "rb").read()
api = F.load_api()
print("API version:", hex(api.TUSBAUDIO_GetApiVersion()))
api.TUSBAUDIO_EnumerateDevices()
print("设备数:", api.TUSBAUDIO_GetDeviceCount())
print("回读开始...")
data = F.do_upload(api)
if data is None:
    print("回读失败")
    sys.exit(1)
open(TARGET, "wb").write(data)
hs, he = hashlib.sha256(data).hexdigest(), hashlib.sha256(expect).hexdigest()
print("回读 %d 字节，sha256=%s" % (len(data), hs))
print("期望 %d 字节，sha256=%s" % (len(expect), he))
if data == expect:
    print("== 第①步写入校验通过：机内镜像与原始 dump 逐字节一致 ==")
    sys.exit(0)
else:
    n = sum(1 for a, b in zip(data, expect) if a != b)
    print("!! 不一致，%d 字节差异" % n)
    sys.exit(1)
