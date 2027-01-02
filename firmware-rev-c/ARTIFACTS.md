# ARTIFACTS — 待命镜像与构建产物哈希登记

> 用途：任何时间点对工作区镜像/产物做完整性复核；**每次刷写前必验**。
> 登记日：2027-01-02（**rev-C‴** 版）· 位置均为工作区（不入库文件，仓库不携带任何原厂二进制）

## 待命镜像（工作区 `UDP-3ii_DFU只读探测\`）

| 文件 | 位置 | 大小 | SHA256 |
|---|---|---|---|
| `udp3ii_revc4_dfu.bin`（**canonical = rev-C‴**，待刷） | `.temp\` | 119808 | `DDF698FFC391A7BA423C8E0E1DE0230EB1D28C38443D343FF9D14A06B1F80D95` |
| `udp3ii_fw_patchtest_crc.bin`（canary，曾实机验证） | `dump\` | 119808 | `86E1BB22035A5B4E351934AD594A94F8788BC42E6BBCD4D55FE355A09AC231D2` |
| `udp3ii_fw_upload_20261231_212250.bin`（原厂升级镜像备份） | `dump\` | 119808 | `7B23C77815D772D6EC5D2F81E428E9A5DA5131C6391E90FE19FCE905699D4BC2` |

**已废弃（勿刷）**：`udp3ii_revc3_dfu.bin`（rev-C″，`84C8BB03…`，无调试腿）；`udp3ii_revc2_dfu.bin`（rev-C′，`AD74834E…`，无 4F 驱动）；`udp3ii_revc_dfu.bin`（rev-C 原版，`9AAE8A1E…`，DFU PID 缺陷）。均已移出 flash_and_watch.ps1 的 L0 闸门登记表。

## 构建锚点（rev-C‴；复核用）

| 项 | 值 |
|---|---|
| 容器 w2（E2 CRC） | `3d17942e` |
| tile0 可加载镜像 | 45604B → b1 压缩 31811 / 流区 38884 |
| tile1 可加载镜像 | 2474B → b2 压缩 1850 / 流区 78328 |
| 容器自检锚点 | `raw[0:4]==vendor[0:4]` 且 `raw[0x0C:0x7E2]==vendor[0x0C:0x7E2]` |
| 产线 .xe（rev-C‴） | 2553612B，md5 `0fc3dc727ff90265a9b90505cc9491ea`（构建实例 md5，跨次 clean rebuild 可变：2027-01-02 复验得 b4e2f571…，同 size、loadable 镜像逐字节同）→ 内容锚只认 DFU bin SHA256 |
| 描述符对齐项（ELF 复读） | bcdUSB 0x0200 · bcdDevice 0x0212 · DFU 态 PID 0x88E2 · 无 Feature Unit · 无 BOS/MSOS · 字符串 JC AUDIO / "JC USB Audio 2.0" |
| rev-C‴ 新增 | `dbg.c`（VendorRequests 覆写：USB 0xE0 → 32B 状态）+ `dbg.xc`（UART 115200 @1D 日志任务）+ watchdog tick 计数 + hwctrl 状态发布；符号 DebugLoggerTask/VendorRequests/g_dbg_samfreq 在 ELF 中 |
| 源文件 md5 | xn `30386de3…` · hwctrl.xc `1a702bf0…` · watchdog.xc `60aebd2c…` · user_main.h `6c10b151…` · dbg.c `63c8f568…` · dbg.xc `e347844b…` · watchdog.c `b519ed57…` · xua_conf.h `e50baf60…` |

> 沿革：rev-C（w2 86ec4b09）→ parity 修复 rev-C′（a6e9c3f7）→ 4F 家族选择 rev-C″（8462ee4c）→ **rev-C‴（3d17942e，+调试腿）**。

## 服务器 /tmp 易失备份（重启丢失；IP 见本地 LOCAL-ACCESS.md）

| 路径 | 内容 |
|---|---|
| `/tmp/watchdog.xc.prod` | 产线 watchdog.xc 备份（md5 ccf9199d…） |
| `/tmp/udp3ii_revc_old.xe` | rev-C 原版 .xe（md5 a1ba2f6d…） |
| `/tmp/rsplit_revc_revcold/` | rev-C 原版 split ELF |
| `/tmp/rsplit_revc/` | 当前（rev-C‴）split ELF |
| `/tmp/wdsim/` | xsim 仿真台 |

## 复核命令（PowerShell，工作区）

```powershell
Get-FileHash .temp\udp3ii_revc4_dfu.bin -Algorithm SHA256   # 应等于上表 canonical 行
Get-FileHash dump\udp3ii_fw_upload_20261231_212250.bin -Algorithm SHA256  # 刷写前必验
```
