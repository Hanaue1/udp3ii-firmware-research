# 版本 × 验证证据矩阵（外部审核 P1-1 整改，2027-01-02）

> 目的：把「哪条验证证据属于哪个镜像版本」说清楚；对当前 canonical **rev-C‴** 的变更，哪些旧验证可继承、哪些需重跑；**未重跑项一律标「待重跑/待复核」**，不得当成已验证。
> 背景：`notes/watchdog-sim-report.md` 的 T1–T5 写于旧 rev-C 时代（其 T5 哈希 `9AAE8A1E…` 即旧 rev-C），不能直接套到 rev-C‴ 上（外部审核 P1-1）。

## 1. 版本哈希锚

| 版本 | DFU bin（工作区 .temp） | w2 (E2 CRC) | SHA256 | 状态 |
|---|---|---|---|---|
| rev-C | `udp3ii_revc_dfu_old.bin` | 86ec4b09 | `9AAE8A1E4502B04FCC2B447207E7D1C078BDBD94C7283544BE5AAA0E9CE49E8B` | 废弃（DFU PID 缺陷） |
| rev-C′ | `udp3ii_revc2_dfu.bin` | a6e9c3f7 | `AD74834E81607E50D60E377FBB7449CA2E630583EA3209A870B70AE3431C2E72` | 废弃 |
| rev-C″ | `udp3ii_revc3_dfu.bin` | 8462ee4c | `84C8BB03BF647BAC6FB6640E0FAB7919F117786AA00E59FAAA5E207164B020E2` | 废弃 |
| **rev-C‴** | **`udp3ii_revc4_dfu.bin`** | **3d17942e** | **`DDF698FFC391A7BA423C8E0E1DE0230EB1D28C38443D343FF9D14A06B1F80D95`** | **canonical 待刷** |

rev-C‴ 源文件 md5 见 `firmware-rev-c/ARTIFACTS.md`（xn 30386de3… / hwctrl.xc 1a702bf0… / watchdog.xc 60aebd2c… / user_main.h 6c10b151… / dbg.c 63c8f568… / dbg.xc e347844b… / watchdog.c b519ed57… / xua_conf.h e50baf60…）。
**注**：`watchdog-sim-report.md` T5 里引的 watchdog.xc md5 `ccf9199d…` 是**旧 rev-C** 的（rev-C‴ 加了 wdticks 计数 → `60aebd2c…`）。

## 2. 验证证据归属表

| 证据 | 内容摘要 | 载体 / 日志 | 报告位置 | 针对版本 | 对 rev-C‴ 的适用性 |
|---|---|---|---|---|---|
| T1 任务集成 | par 注入并启动，短窗口 0.15s tick×3 | 完整 .xe 短窗口变体 → xsim | `watchdog-sim-report.md` T1 | **rev-C（旧）** | **待重跑**（二进制不同） |
| T2a 无主机逻辑 | tick×3 → RESCUE → stub flash 擦除 → PLL 复位（5 轮重演） | `wd2_no_host.xe`（stub flash） | T2a | 逻辑同型（独立仿真，非 canonical 二进制） | **可继承（逻辑级）**：rev-C‴ 的 `watchdog.xc` 仅多一行 `stw g_dbg_wdticks`，不改判定/擦除/复位 |
| T2b 主机早置位 | configured → disarm，rc=0 干净退出 | `wd2_host.xe` | T2b | 逻辑同型 | 可继承（同上） |
| T3 全量上下文 | 全应用短窗口 → tick×3 → RESCUE entered → flash_init 失败 → xsim 抛 ILLEGAL_RESOURCE 终止 | `a2_full.xe` | T3 | **rev-C（旧）** | **待重跑**；覆盖边界止于「RESCUE 入口」（擦除+复位链由 T2a 覆盖） |
| T4 静态 | WatchdogTask@0x41478 / launcher@0x41810 / g_wd_host_configured@0x4d27c / 反编译逐句 | Ghidra，canonical ELF | T4 | **rev-C（旧）**（原文称 "canonical rev-C ELF"，当时 canonical=rev-C） | **待复核**：rev-C‴ 新增 dbg 代码，地址/符号需在 rev-C‴ ELF 上重取 |
| T5 构建复现 | rebuild → 移植流水线 → SHA256 与 canonical 一致（0/119808） | `wd_sim_v3.sh` / `port_revc2_rebuild.py` | T5 | **rev-C（旧）**：9AAE8A1E / w2 86ec4b09 | **待验证**：rev-C‴ 仅有「clean rebuild .xe 同 size、loadable 镜像逐字节同」（`ARTIFACTS.md`）的记载，非全流水线留档 |
| 全链路审核 11/11 | XIV 阶段一致性复核 | HANDOVER §12 | — | ✅ rev-C‴ | — |
| 实机 L1 canary / L2 rev-C‴ | — | — | `notes/acceptance-day-cheatsheet.md` | 未进行 | 待机器寄回 |

## 3. rev-C‴ 累计变更 → 可继承 / 需重跑

| 变更（rev-C → rev-C‴） | 影响面 | 可继承 | 需重跑/待验证 |
|---|---|---|---|
| rev-C′：描述符 parity（`xua_conf.h` + endpoint0.c 的 BOS 分支） | USB 描述符 | — | 描述符回归（`notes/revc-vendor-parity.md` 已记对齐项；实机 usbview 待） |
| rev-C″：`hwctrl.xc` 覆写 AudioHwConfig → PORT_4F 家族位 | 4F 控制线 | — | 4F 行为（实机示波器/状态块） |
| rev-C‴：`dbg.c` / `dbg.xc` + 状态发布 + wdticks | 新增任务与 EP0 分支 | 看门狗判定逻辑未变（T2 逻辑级） | T1/T3（xsim 全量）、T4（Ghidra 符号地址）、T5（全流水线复现） |

**一句话**：rev-C‴ 目前可主张的验证 = T2 逻辑级继承 + XIV 全链路审核；**T1/T3/T4/T5 对 rev-C‴ 是「待重跑/待复核」**。

## 4. 重跑方式（服务器/本地）

- **T4（只读，本地可做）**：用 `analysis/ghidra/sym_revc.py` 对 rev-C‴ 的 `revc_image_n0c0_2.elf`（`.temp`）重取 `WatchdogTask` / `UserHostActive` / launcher / `g_wd_host_configured` 符号地址并与报告比对。
- **T1 / T3（xsim）**：服务器 `/tmp/wdsim/` 台架 + `firmware-rev-c/sim/wd_sim_v3.sh`（依赖服务器端 XTC 15.3.0 + xsim；/tmp 易失，见 LOCAL-ACCESS.md）。
- **T5**：`firmware-rev-c/build/port_revc2_rebuild.py` 全流水线重建 → 与 canonical SHA256 比对。
- 均属「机器寄回前可做的离线项」，不影响文档级整改的完成态。