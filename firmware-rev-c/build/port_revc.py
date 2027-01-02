# -*- coding: utf-8 -*-
"""rev-C 移植第一步：服务器 xobjdump 拆分 → 本地"""
import base64, os, subprocess, sys
sys.stdout.reconfigure(encoding="utf-8")
_WS = os.environ.get("UDP3II_WORKSPACE", "")
if not _WS:
    sys.stderr.write("请设置环境变量 UDP3II_WORKSPACE=<工作空间根目录>（含 .temp 与 UDP-3ii_DFU只读探测）\n")
    sys.exit(2)
T = os.path.join(_WS, ".temp")
HOST = os.environ.get("UDP3II_SERVER", "ubuntu@SERVER_IP")

PIPE = """#!/bin/bash
set -e
cd ~/udp3ii_build/toolchain
. ./SetEnv >/dev/null 2>&1
export PATH=/home/ubuntu/udp3ii_build/toolchain/bin:/usr/bin:/bin
rm -rf /tmp/rsplit_revc
mkdir -p /tmp/rsplit_revc
xobjdump --split /home/ubuntu/udp3ii_build/work/app_usb_aud_xk_216_mc/bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe --split-dir /tmp/rsplit_revc >/dev/null 2>&1
ls -la /tmp/rsplit_revc
echo REVCSPLIT_OK
"""
b = base64.b64encode(PIPE.encode()).decode()
r = subprocess.run(["ssh", HOST, "echo %s | base64 -d > /tmp/pipe_revc.sh; bash /tmp/pipe_revc.sh" % b], capture_output=True, text=True)
print(r.stdout[-400:])
assert "REVCSPLIT_OK" in r.stdout, r.stderr[-300:]
r0 = subprocess.run(["ssh", HOST, "base64 -w0 /tmp/rsplit_revc/image_n0c0_2.elf"], capture_output=True, text=True)
r1 = subprocess.run(["ssh", HOST, "base64 -w0 /tmp/rsplit_revc/image_n0c1_2.elf"], capture_output=True, text=True)
open(T + r"\revc_image_n0c0_2.elf", "wb").write(base64.b64decode(r0.stdout))
open(T + r"\revc_image_n0c1_2.elf", "wb").write(base64.b64decode(r1.stdout))
print("pulled:", os.path.getsize(T + r"\revc_image_n0c0_2.elf"), os.path.getsize(T + r"\revc_image_n0c1_2.elf"))
