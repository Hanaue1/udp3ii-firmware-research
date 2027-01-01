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
| VII | **rev-C 交付**：端口表逐口对齐厂商 + 60s 看门狗自救 + 四重验证（xsim 行为/Ghidra 静态/构建复现 SHA256 逐位一致）+ HANDOVER 交接 | ✅ |

详细过程（全部七阶段、含坑清单）见 [`notes/`](notes/)。

## 仓库结构

```
notes/                 全程研究笔记（I~V 阶段，含所有破解与修正记录）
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
6. **厂商端口表（对账①②）**：USB FLAG=1E/1F/1G、MCLK_IN=1M、BCLK/DSD_CLK=1P、LRCLK/DSD_DAC1=1N、数据=1O、MCLK_COUNT=16B（CRT 24-init 表 + 反编译同型匹配双证据）；rev-C 据此逐口对齐并内置 60s 看门狗自救，四重验证全过（见 `firmware-rev-c/`）。

## English summary

Reverse-engineering study of the J.C Acoustics UDP-3ii USB-DAC/headphone amp (XMOS XU216-512 dual-tile), plus a rebuild of the firmware from the open-source `lib_xua` stack. Milestones: DFU channel unlock, LZ container decode, E2 CRC algorithm recovered from `libstage2loader`, full audio-path identification (I2S master loop, DoP/DSD modes), and a green cross-compile environment (XTC 15.3.0 on a build server, 5 build configs). The **rev-C** firmware aligns every port with the vendor map and adds a 60-second boot watchdog (self-rescue back to the factory image); it passed four-fold verification (xsim behavioral, Ghidra static, bit-exact build reproduction). **For research and personal study only — no vendor binaries are redistributed here.**

## License / 声明

本仓库原创内容（脚本、工具、文档、笔记）以 **MIT License** 发布，见 [LICENSE](LICENSE)。
**原厂固件相关内容（地址、结构描述）仅为研究记录，不构成任何再分发授权**；仓库不分发任何厂商二进制。再次强调：仅供研究使用（research use only）。
