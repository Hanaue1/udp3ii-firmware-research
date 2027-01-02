# ARTIFACTS — 待命镜像与构建产物哈希登记

> 用途：任何时间点对工作区镜像/产物做完整性复核；**每次刷写前必验**。
> 登记日：2027-01-02（**rev-C″** 版）· 位置均为工作区（不入库文件，仓库不携带任何原厂二进制）

## 待命镜像（工作区 `UDP-3ii_DFU只读探测\`）

| 文件 | 位置 | 大小 | SHA256 |
|---|---|---|---|
| `udp3ii_revc3_dfu.bin`（**canonical = rev-C″**，待刷） | `.temp\` | 119808 | `84C8BB03BF647BAC6FB6640E0FAB7919F117786AA00E59FAAA5E207164B020E2` |
| `udp3ii_fw_patchtest_crc.bin`（canary，曾实机验证） | `dump\` | 119808 | `86E1BB22035A5B4E351934AD594A94F8788BC42E6BBCD4D55FE355A09AC231D2` |
| `udp3ii_fw_upload_20261231_212250.bin`（原厂升级镜像备份） | `dump\` | 119808 | `7B23C77815D772D6EC5D2F81E428E9A5DA5131C6391E90FE19FCE905699D4BC2` |

**已废弃（勿刷）**：`udp3ii_revc2_dfu.bin`（rev-C′，SHA256 `AD74834E…1C2E72`，缺 PORT_4F 家族选择驱动）；`udp3ii_revc_dfu.bin`（rev-C 原版，`9AAE8A1E…`，DFU 态 PID 缺陷）。两者均已移出 flash_and_watch.ps1 的 L0 闸门登记表。

## 构建锚点（rev-C″；复核用）

| 项 | 值 |
|---|---|
| 容器 w2（E2 CRC） | `8462ee4c` |
| tile0 可加载镜像 | 44568B → b1 压缩 31004 / 流区 38884 |
| tile1 可加载镜像 | 2474B → b2 压缩 1850 / 流区 78328 |
| 容器自检锚点 | `raw[0:4]==vendor[0:4]` 且 `raw[0x0C:0x7E2]==vendor[0x0C:0x7E2]` |
| 产线 .xe（rev-C″） | 2533816B，md5 `3d7595a5c3d0e5ed127e19becea3ace0` |
| rev-C″ 描述符对齐项（ELF 复读） | bcdUSB 0x0200 · bcdDevice 0x0212 · DFU 态 PID 0x88E2 · 无 Feature Unit · 无 BOS/MSOS · 字符串 JC AUDIO / "JC USB Audio 2.0" |
| rev-C″ 新增 | `hwctrl.xc`（AudioHwConfig 覆写 → PORT_4F：bit0=44.1 族 / bit1=48 族 / bit3=DSD）· XN 加 PORT_4F_CTRL · 符号 AudioHwConfig/AudioHwInit 在 ELF 中 |
| 产线 watchdog.xc / watchdog.c | md5 `ccf9199d…` / `b519ed57…`（未变） |
| 产线 user_main.h | md5 `401bef7e…`（未变） |
| 产线 udp3ii.xn（rev-C″） | md5 `d9fe94630e4c74099caa141ac0032664`（加了 PORT_4F_CTRL 行） |
| 产线 xua_conf.h | md5 `e50baf60d0445a646f3356e8095ec47e`（rev-C′ 已改，未再动） |
| 产线 hwctrl.xc | md5 `43f9986288797356307f839a2647493c` |

> 沿革：rev-C（w2 86ec4b09）→ parity 审计发现 DFU 态 PID 缺陷 → **rev-C′**（w2 a6e9c3f7，UD 描述符对齐）→ 阶段 XI 发现 4F 家族选择位未驱动 → **rev-C″**（w2 8462ee4c，+PORT_4F 驱动）。
> 4F 与 16B（MCLK_COUNT）pin 别名：XN 同声明，xcommon 无报错（按 pkg priority 4F=0 优先）；与厂商同时使用两口的实际配置一致。

## 服务器 /tmp 易失备份（重启丢失；IP 见本地 LOCAL-ACCESS.md）

| 路径 | 内容 |
|---|---|
| `/tmp/watchdog.xc.prod` | 产线 watchdog.xc 备份（md5 ccf9199d…） |
| `/tmp/udp3ii_revc_old.xe` | rev-C 原版 .xe（md5 a1ba2f6d…） |
| `/tmp/rsplit_revc_revcold/` | rev-C 原版 split ELF |
| `/tmp/rsplit_revc/` | 当前（rev-C″）split ELF |
| `/tmp/wdsim/` | xsim 仿真台 |

## 复核命令（PowerShell，工作区）

```powershell
Get-FileHash .temp\udp3ii_revc3_dfu.bin -Algorithm SHA256   # 应等于上表 canonical 行
Get-FileHash dump\udp3ii_fw_upload_20261231_212250.bin -Algorithm SHA256  # 刷写前必验
```
