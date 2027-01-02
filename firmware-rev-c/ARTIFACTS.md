# ARTIFACTS — 待命镜像与构建产物哈希登记

> 用途：任何时间点对工作区镜像/产物做完整性复核；**每次刷写前必验**。
> 登记日：2027-01-02（**rev-C′** 版）· 位置均为工作区（不入库文件，仓库不携带任何原厂二进制）

## 待命镜像（工作区 `UDP-3ii_DFU只读探测\`）

| 文件 | 位置 | 大小 | SHA256 |
|---|---|---|---|
| `udp3ii_revc2_dfu.bin`（**canonical = rev-C′**，待刷） | `.temp\` | 119808 | `AD74834E81607E50D60E377FBB7449CA2E630583EA3209A870B70AE3431C2E72` |
| `udp3ii_fw_patchtest_crc.bin`（canary，曾实机验证） | `dump\` | 119808 | `86E1BB22035A5B4E351934AD594A94F8788BC42E6BBCD4D55FE355A09AC231D2` |
| `udp3ii_fw_upload_20261231_212250.bin`（原厂升级镜像备份） | `dump\` | 119808 | `7B23C77815D772D6EC5D2F81E428E9A5DA5131C6391E90FE19FCE905699D4BC2` |

**已废弃（勿刷）**：`udp3ii_revc_dfu.bin`（rev-C 原版，SHA256 `9AAE8A1E…9CE49E8B`）——DFU 态 PID=0x58E2 不匹配驱动 INF（parity 审计 P1，见 `notes/revc-vendor-parity.md`）。文件已改名 `udp3ii_revc_dfu_old.bin`，并已移出 flash_and_watch.ps1 的 L0 闸门登记表。

## 构建锚点（rev-C′ = parity 修复后；复核用）

| 项 | 值 |
|---|---|
| 容器 w2（E2 CRC） | `a6e9c3f7` |
| tile0 可加载镜像 | 44372B → b1 压缩 30885 / 流区 38884 |
| tile1 可加载镜像 | 2474B → b2 压缩 1850 / 流区 78328 |
| 容器自检锚点 | `raw[0:4]==vendor[0:4]` 且 `raw[0x0C:0x7E2]==vendor[0x0C:0x7E2]` |
| 产线 .xe（rev-C′，2027-01-02） | 2527360B，md5 `2fab2b627b9fd7545851e3c5dc489d33` |
| rev-C′ 描述符对齐项（ELF 复读验证） | bcdUSB 0x0200 · bcdDevice 0x0212 · DFU 态 PID 0x88E2（同运行时）· 无 Feature Unit · 无 BOS/MSOS · 字符串 JC AUDIO / "JC USB Audio 2.0" |
| 产线 watchdog.xc / watchdog.c | md5 `ccf9199d…` / `b519ed57…`（未变） |
| 产线 udp3ii.xn / user_main.h | md5 `48004d4b…` / `401bef7e…`（未变） |
| 产线 xua_conf.h（rev-C′ 快照） | md5 `e50baf60d0445a646f3356e8095ec47e`（仓库 `firmware-rev-c/xua_conf.h`） |

> 沿革：原 rev-C（w2 86ec4b09 / SHA 9AAE8A1E…）经 parity 审计发现 DFU 态 PID 缺陷（P1）→ 修 4 处（DFU_PID / OUTPUT_VOLUME_CONTROL / BCD_DEVICE / 关 BOS）+ 字符串对齐 → 重建得 rev-C′。watchdog 与 XN 未动；xsim/Ghidra/复现性结论对 rev-C′ 继续有效（看门狗符号仍在 ELF 中）。

## 服务器 /tmp 易失备份（重启丢失；IP 见本地 LOCAL-ACCESS.md）

| 路径 | 内容 |
|---|---|
| `/tmp/watchdog.xc.prod` | 产线 watchdog.xc 备份（md5 ccf9199d…） |
| `/tmp/udp3ii_revc_old.xe` | rev-C 原版 .xe（md5 a1ba2f6d…） |
| `/tmp/rsplit_revc_revcold/` | rev-C 原版 split ELF（旧 canonical 锚） |
| `/tmp/rsplit_revc/` | rev-C′ split ELF（新，2027-01-02） |
| `/tmp/wdsim/` | xsim 仿真台 |

## 复核命令（PowerShell，工作区）

```powershell
Get-FileHash .temp\udp3ii_revc2_dfu.bin -Algorithm SHA256   # 应等于上表 canonical 行
Get-FileHash dump\udp3ii_fw_upload_20261231_212250.bin -Algorithm SHA256  # 刷写前必验
```
