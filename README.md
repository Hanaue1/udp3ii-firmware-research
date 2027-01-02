# UDP-3ii (XMOS XU216) 固件逆向与重建研究

[English summary below 中文部分]

对 J.C Acoustics UDP-3ii 台式解码耳放（实为 XMOS XU216-512-TQ128 双 tile 方案）的
固件逆向研究，以及基于 `lib_xua` 开源栈的**自研固件重建**。

> **本项目仅供技术研究与个人学习使用。**
> - 所有逆向结论仅描述原厂固件的地址与结构，**本仓库不分发任何原厂固件二进制、dump 或反汇编清单**
> - 原厂固件及其商标、品牌归各自厂商所有；研究成果不以任何商业形式使用
> - 刷写自有设备有变砖风险，风险自负；本人不对任何人依照本仓库内容操作产生的损失负责

## 研究里程碑

| 阶段 | 内容 | 状态 |
|---|---|---|
| I | Thesycon DFU 通道打通、原厂镜像回读、LZ 容器解码、改机链路实机验证 | ✅ |
| II | 双 tile 全面审计：端口资源字格式破译、cp/dp 表静态解引用 | ✅ |
| III | **音频通路钉死**：输出主循环 0x40dac 定案、I2S 口=1N/1O、DSP 挂点锁定 | ✅ |
| IV | 升级镜像 CRC（E2）算法破解；容量红线判定 → 转向源码重建路线 | ✅ |
| V | **lib_xua 源码重建：云服务器构建环境全绿**（XTC 15.3.0 + 15 模块依赖树，5 配置 .xe 产出） | ✅ |
| VI | 定制 XN 板文件（rev-A/rev-B）+ 实机验证 | ⚠️ rev-A 刷后 USB 静默（根因：TQ128 的 tile1 无引脚）；rev-B 对账发现端口错位，未刷 |
| VII | **rev-C 交付**：端口表逐口对齐厂商 + 60s 看门狗自救 + 四重验证（xsim 行为/Ghidra 静态/构建复现 SHA256 逐位一致；☞ 这些验证属**旧 rev-C**，对 rev-C‴ 的适用性见 [`notes/verification-matrix.md`](notes/verification-matrix.md)）+ HANDOVER 交接 | ✅ |
| VIII | 事无巨细 git 交接 + 历史脱敏（filter-repo 全历史重写，IP 零残留）+ 刷写保险栈硬化（L0 哈希闸门 / L2.5 回读 / 双 VID 判读） | ✅ |
| IX~XII | parity 审计（DFU 态 PID 高危→修复）→ rev-C′；4F 控制位语义钉死 → rev-C″；F12 定案（ES9038 自由运行=原设计） | ✅ |
| XIII | EP0 vendor 注入图谱（lib_xua VendorRequests weak 钩子，P4 前置） | ✅ |
| XIV | **rev-C‴（当前 canonical）**：调试腿（UART 115200@1D + vendor 0xE0 状态块）+ 全链路审核 11/11 零不一致 | ✅ 待实刷 |
| XV | 等待期离线研究 7 项：datasheet 证 4F 非 DAC 配置线、DSP 桩构建实测（b1 +247B）、通道协议 opcode 清单、SPDIF RX / 768k 审计、0xE1 预览 | ✅ |
| XVI | 等待期离线研究 6 项：tile0 侧 RPC 调用者定位、CRT 表无余槽、DSP 资源账、PEQ 定点原型（SNR 126.5/118.7 dB）、dbg_status 0xE1 写命令、工厂区对比（无 dump 关闭） | ✅ |
| XVII | 剩余 5 项：tile1 服务 = UAC 时钟控制面代理（entity 0x28/0x29）、SPDIF RX 线程 0x41208 + 三档数据通路、F1 施工图、768k 补丁点清单、INF 无 bcdDevice（驱动无风险）+ 验收日速查 | ✅ |
| XVIII | 降险研究：引导段反编译（无镜像级 fallback）+ flash 扫描机制文档级确认 → 看门狗自愈终点**推定**为工厂区 Gustard（依据=静态+文档+1 次观察；条件/待验证见 verification-matrix）；v2 擦头设计排 rev-D | ✅ |
| 审核 | 外部审核（GPT6LUNA）记录与逐项核实：9 项发现 → 7 成立 / 2 部分成立 / 0 不成立 → **需要整改**；已按用户选定 **A+B 整改**（文档级 + 主机脚本级，固件/canonical 未动）：风险登记 v2、版本×验证矩阵、证据标签、watcher 重写 + `-SelfTest`、dfu_flash 默认不自动恢复/回读失败码 3/`--paths` 自检 → [`notes/audit-review-20270102.md`](notes/audit-review-20270102.md) | ✅ A+B 完成 · C 排 rev-D |
| 审核 r2 | 第二轮审核（GPT6LUNA，对象 r2 可分享包）核实全部成立 → 整改 r3（仍 A+B）：监视 v3（ContainerId 身份/目标绑定/退出码分相/超时未知/`-WatchOnly`/`-SelfTest` 18 例）、dfu_flash 设备绑定/`--list-devices`/回读不一致=4、复现基准参数化+路径统一、去保证性措辞、risk-register §六停止条件、r3 可分享包去 `.git` 并复扫 → [`notes/audit-review-r2-20270102.md`](notes/audit-review-r2-20270102.md) | ✅ 已整改 |
| 📋 | 功能移植路线图（参考 JC 产品线；**电脑控台机 M-UI 里程碑立项**） | 规划中 |

详细过程（全部七阶段、含坑清单）见 [`notes/`](notes/)。

## 仓库结构

```
notes/                 全程研究笔记（I~XIV 阶段，含所有破解与修正记录）+ feature-porting-roadmap.md 功能移植路线图
scripts/               可复用工具链
  ├─ dfu_flash.py      DFU 刷写+自动恢复+CRC 自检（Thesycon API，jc/gust 双驱动）
  ├─ image_crc.py      升级镜像 E2 校验和验算 / --fix 重算（w2 字段）
  ├─ repack_firmware.py  LZ 容器重打包（0xBA/0xA9/0xDF token 格式）
  ├─ step1_verify.py   回读对账
  └─ probe_baseline.py USB hub 级只读探测基线
analysis/              逆向过程脚本（按方法论分组）
  ├─ lz-decoder/       bitrev/LZ 容器解码
  ├─ crc-crack/        E2 CRC 破解（LFSR 矩阵、假设检验、w1/w2 字段甄别）
  ├─ audio-path/       双 tile 端口审计、音频主循环猎手（pcm_hunt 系列）
   ├─ ghidra/           Ghidra headless 批量反编译目标定位
   ├─ port-audit/       对账①②：厂商 CRT 端口表提取与槽位审计
   ├─ dfu-probe/        vendor 通道黑盒探测
   └─ capacity/         LZ 容量红线评估（46B 结论的来源）
server/                阶段 V 构建环境搭建指南（云服务器 + XTC 15.3.0）
firmware-rev-c/        rev-C 自研固件：源码（XN/watchdog/user_main.h）+ build/ 构建移植流水线 + sim/ xsim 验证台 + ARTIFACTS 指纹登记
HANDOVER.md            完整交接手册（新接手者必读）
```

## 关键发现摘要

1. **设备双身份**：芯片出厂工厂镜像为 Gustard 变体（VID 20B1:3033），JC AUDIO 仅是升级镜像贴牌；跨 VID 双恢复通道由此建立。
2. **升级镜像 E2 CRC**（`image_crc.py` 可复现）：`CRC = ~E2(0xFFFFFFFF, words[0x0C..0x1D334))`，词按 `<I` 读自 bitrev 解码域——来自 xcore_builder `Stage2Loader_CalcCRC` 反汇编。
3. **设备端 LZ 解压器**（0x9fc6）：三 token 0xBA/0xA9/0xDF + `marker+0x00` 转义；输出基址 0x40000。
4. **音频输出主循环**（tile0 0x40dac）：样本 `in(chanend)` → dp+0x3a54/0x3a58 双声道缓存 → 软件位反转 → PORT_1N/1O 位敲 I2S；模式机含 DoP 拼装（0x05/0xFA marker、32 帧切换）与 DSD native。
5. **容量红线**：升级区 LZ 流上限 38884B，原厂已用 38838B——余量 46B，装不下任何 vendor case + DSP，故转向源码重建。
6. **厂商端口表（对账①②）**：USB FLAG=1E/1F/1G、MCLK_IN=1M、BCLK/DSD_CLK=1P、LRCLK/DSD_DAC1=1N、数据=1O、MCLK_COUNT=16B（CRT 24-init 表 + 反编译同型匹配双证据）；rev-C 据此逐口对齐并内置 60s 看门狗自救（四重验证属旧 rev-C 时代；rev-C‴ 的待重跑项见 [`notes/verification-matrix.md`](notes/verification-matrix.md)）。

## 功能移植路线图（P4 / rev-D / rev-E）

参考 J.C Acoustics 全产品线（UDP-2iii/3iii、UDP-5/6P、UDP-ZERO）的功能谱，对照本机硬件底子（tile1 即 vendor SPDIF RX、4F DAC 控制线、0x40dac DSP 挂点、0xE0 通道）判定的移植矩阵——完整版（F1~F11、证据等级、前置实验清单）见 [`notes/feature-porting-roadmap.md`](notes/feature-porting-roadmap.md)：

| 功能 | 判定 | 归入 |
|---|---|---|
| 同轴/光纤输入集成 + 输入源软件切换 | 高可行 · tile1 自建 SPDIF RX 线程（lib_xua 开关须在 tile0） | rev-E |
| 滤波器命令化（含 3iii 冷暖音色 A/B） | 中 · 4F 非 DAC 配置线 → 走面板 RPC / I2C 路径 | rev-D |
| 低频增强 / PEQ（最小切入点 = 单段 bass shelf） | 中高可行 · 代码 +247B 实测，瓶颈在 MIPS/RAM | rev-E |
| PCM 768k / DSD512 | 需实机实验 · lib_xua 上限 384k | rev-D |
| 一机四用（数字域输出模式） | 中高可行 | rev-D/E |
| **电脑控台机 M-UI**（PC/手机当遥控，全系都没有的反超点） | **架构已实证**（0xE0） | P4 里程碑 |
| 高低增益（模拟域）/ 红外遥控 / 蓝牙 | 不搬（硬件缺口，数字域替代可选） | — |

## 风险与安全边界（首刷 rev-C‴）

完整场景登记与验收日判读对照表见 [`notes/risk-register.md`](notes/risk-register.md)（**v2 · 2027-01-02 审核修订**：撤回 v1 的精确概率与 90% 区间——历史样本仅 1 次、无法校准；改为定性登记）。核心边界——**失败是否可恢复（不砖）与是否送修（砖）分开看**：

| 类别 | 场景 | 失败后的出口 |
|---|---|---|
| **可恢复（不砖）** | S 完全成功 / S′ 枚举成功有缺陷 / A 主机不配置 / B DFU 刷写失败 | S′ 活着可诊断（0xE0 + UART）→ rev-D 修；A / B 走 60s 看门狗自愈 → 擦升级区 → boot loader 扇区扫描 → 工厂区 Gustard 启动重刷（该回退 2026-12-31 实机实证过一次） |
| **不可恢复（砖 → 送修）** | C1 应用中期死亡（configured 之后）/ C2 CRT 极早期死亡 / D 硬件级故障 | 无软件出口；C1 无自动出口（看门狗在 configured 后已 `return`，见 `watchdog.xc:53-54` 与 HANDOVER §8.1「单向解除，之后永不干预」）；C2 已被 xsim 指令级仿真 + 端口逐口对齐 + 引导段逐字节一致压缩；用户已接受（2027-01-02 决策：不购 CH341A/XTAG） |

**已知缺陷（审核 P0-2b/c，未修，排 rev-D）**：`flash_init()` 失败时擦除直接返回、随后仍会复位（`watchdog.xc:24-25 → :58`）；擦除轮询结束后未检查终态（`:28-29`）。
**风险随刷写次数变化（定性）**：首刷是唯一涉及引导/CRT 的刷写；之后增量刷写不改 CRT/引导，残余风险主要来自硬件级（D）与极端偶发。

## English summary

Reverse-engineering study of the J.C Acoustics UDP-3ii USB-DAC/headphone amp (XMOS XU216-512 dual-tile), plus a rebuild of the firmware from the open-source `lib_xua` stack. Milestones: DFU channel unlock, LZ container decode, E2 CRC algorithm recovered from `libstage2loader`, full audio-path identification (I2S master loop, DoP/DSD modes), and a green cross-compile environment (XTC 15.3.0 on a build server, 5 build configs). The **rev-C** firmware aligns every port with the vendor map and adds a 60-second boot watchdog (self-rescue back to the factory image); it passed four-fold verification (xsim behavioral, Ghidra static, bit-exact build reproduction). A feature-porting roadmap surveyed against the vendor's full product line — including the M-UI milestone (PC/phone control of the DAC, transport already proven via the 0xE0 vendor channel) — is in [`notes/feature-porting-roadmap.md`](notes/feature-porting-roadmap.md). A pre-flash risk register (qualitative scenario register — recoverable vs RMA-level failures, known defects, unknowns, acceptance-day triage; replaced the earlier uncalibrated probability estimates after external audit) is in [`notes/risk-register.md`](notes/risk-register.md). **For research and personal study only — no vendor binaries are redistributed here.**

## License / 声明

本仓库原创内容（脚本、工具、文档、笔记）以 **MIT License** 发布，见 [LICENSE](LICENSE)。
**原厂固件相关内容（地址、结构描述）仅为研究记录，不构成任何再分发授权**；仓库不分发任何厂商二进制。再次强调：仅供研究使用（research use only）。
