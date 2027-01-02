# 验收日速查（P1 → P3，一页版）

> 配合 HANDOVER §7（刷写流程与保险层）使用。命令均在 PowerShell（工作区根目录）执行。
> 前提：机器寄回、JC AUDIO 驱动已装（`C:\Program Files\JC AUDIO\…`）、电量充足、直插主机口、系统不睡眠。

## 0. 待命物（先核对三件）

```powershell
Get-FileHash .temp\udp3ii_revc4_dfu.bin -Algorithm SHA256   # 应 = DDF698FF…
Get-FileHash UDP-3ii_DFU只读探测\dump\udp3ii_fw_patchtest_crc.bin -Algorithm SHA256   # 86E1BB22…
Get-FileHash UDP-3ii_DFU只读探测\dump\udp3ii_fw_upload_20261231_212250.bin -Algorithm SHA256 # 7B23C778…
```

## 1. P1 验机（枚举 + 出声）

```powershell
Get-PnpDevice | Where-Object { $_.InstanceId -match 'VID_152A' }   # 应见 USB\VID_152A&PID_88E2
# foobar 播放 44.1k 歌曲 → 确认出声
```
判定：枚举+出声 = 机器状态健康 → 可进 P2；失败 → 停，与售后交涉。

## 2. L1 canary（原厂+1 字符串，曾实机验证）

```powershell
python scripts\dfu_flash.py UDP-3ii_DFU只读探测\dump\udp3ii_fw_patchtest_crc.bin --execute --yes
```
→ 枚举+出声 = DFU/容器/boot 链路健康。**失败即停**。

## 3. L2 监视刷写 rev-C‴

```powershell
powershell -ExecutionPolicy Bypass -File scripts\flash_and_watch.ps1 -Image .temp\udp3ii_revc4_dfu.bin
```
- 刷前绑定：默认自动绑定**唯一**的 VID_152A 设备；多台 → 加 `-TargetInstanceId <USB\VID_152A&PID_88E2\…>`；零台 → 停（除非显式 `-AllowUnbound`，判读一律待人工确认）。
- 判读（退出码）：0=SUCCESS / FACTORY；1=参数或绑定拒绝；2=FLASH_FAILED / ARG_REFUSED / START_FAILED / FLASH_ERROR；3=READBACK_UNVERIFIED / CYCLING / WATCHDOG? / UNCLEAR；4=READBACK_MISMATCH；5=TIMEOUT_UNKNOWN（子进程可能仍在跑，**不要**再启动刷写；用 `Get-Process -Id <pid>` 看，或 `-WatchOnly` 继续观察）。
- `-SelfTest` 离线自测判读逻辑（18 用例，不碰设备）；日志落盘 `flash_watch_*.log`；`-NoVerifyDump` 关闭回读对账；`-WatchOnly` 只观察。

## 4. SUCCESS 之后（P3 bring-up）

```powershell
python scripts\dbg_status.py          # 读 0xE0 状态块：magic RC3D / samfreq / dsdmode / reg4f / wdticks
```
- 串口 UART（1D，115200 8N1）看 `SR= D= HW= F= H= W=` 日志行
- usbview 抓描述符存档
- 示波器：1P（BCLK）/1N（LRCLK）/1M（MCLK）/4F 控制线
- 前置实验（roadmap §五）：切滤波看 4F 是否变化；1M 量时钟档；播 768k 测原厂；vendor 下切输入看 RPC；听继电器咔嗒声

## 5. rev-D 预览件测试（仅当刷了 /tmp/revd_preview_0xe1.xe）

```powershell
python scripts\dbg_status.py --write 0x1234
# → 0xE1 写 → 0xE2 读回 应打印 MATCH
```

## 6. 回滚通道

```powershell
python scripts\dfu_flash.py --revert-factory --execute --yes    # 原厂固件活着时（缺 --execute 会被拒）
```
- 深砖（CYCLING 不敛）：L6 CH341A + SOIC8 夹（需预先采购）离线救。

## 7. 刷写日纪律

台式机/交流电、系统不睡眠、设备直插主机口、刷写期间不动 USB；**一次失败即停看日志，不连续重试**——dfu_flash.py **默认不自动恢复**（需显式 `--auto-recover` 才刷回原厂 dump）；回读失败返回 3（未确认）、回读不一致返回 4，均需人工判读。
