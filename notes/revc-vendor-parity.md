# rev-C ↔ 厂商固件 USB 描述符 parity 审计

> 日期：2027-01-02 · 场景：送修等待期的离线固件侧降风险研究
> 方法：厂商 app1 描述符区（0x4ac60/0x4ac78、DFU 态 0x4ada0）解析 × rev-C canonical ELF 静态描述符结构体（0xa680/0xa698/0xa778）对照 × lib_xua 源码 × xua_conf.h/Makefile × J.C 驱动 INF。
> 结论：**发现 10 项差异，其中 1 项高危（DFU 态 PID）——首刷前必须修（rev-C′）。**

## 结论速览

| # | 项 | 厂商 | rev-C | 影响 | 处置 |
|---|---|---|---|---|---|
| **P1** | **DFU 态 PID** | **0x88E2**（与运行时相同） | **0x58E2**（`DFU_PID=0xD000+0x88E2` 截断 16 位） | **高**：DFU 模式设备硬件 ID = 152A:58E2，J.C 驱动 INF 无此条 → 无驱动绑定 → 主机侧 DFU 通道（L4 revert-factory、重刷、--verify-dump 回读）失效 | **rev-C′ 必改**：`#define DFU_PID PID_AUDIO_2` |
| P2 | BOS / MSOS 描述符 | 无（bcdUSB 0x0200） | 有（bcdUSB 0x0201；MSOS 2.0 声明 DFU/控制接口为 WinUSB，GUID {89C14132-…} 等） | 中：Windows 可能给接口绑 WinUSB，与 Thesycon 驱动交互未知（厂商无此物） | rev-C′：关闭 BOS（`xua_endpoint0.c` 的 `_XUA_ENABLE_BOS_DESC` 判定） |
| P3 | Feature Unit | 无（IT 2 → OT 20 直连） | 有 FU(10)：IT 2 → FU 10 → OT 20（`OUTPUT_VOLUME_CONTROL=1` 默认） | 中：Windows 出现设备音量滑条 + lib_xua 软件音量（破坏 bit-perfect、行为与厂商不同） | rev-C′：`#define OUTPUT_VOLUME_CONTROL 0` |
| P4 | 位深/DSD altset | alt1 32bit、alt2 24bit、alt3 **DSD**（bmFormats 0x80000000） | alt1 24bit、alt2 16bit，**无 DSD** | 中低：32bit/DSD 能力缺失 | 可留 rev-D（`DSD_CHANS_DAC=2`） |
| P5 | 最高采样率 | wMaxPk 776 → 约 **768k** | wMaxPk 200（`MAX_FREQ=192000`） | 低：>192k 不可用 | 可留 rev-D |
| P6 | bcdDevice | 0x0212 | 0x0920 | 低（INF 不校验 REV） | rev-C′ 对齐：`BCD_DEVICE_J/M/N = 2/1/2` |
| P7 | 字符串 | "JC AUDIO" / "JC USB Audio 2.0" / "JC AUDIO …" 前缀 | "XMOS" 前缀 + 产品串 `JC AUDIO UDP-3ii (rev-A)` | 低（显示名） | rev-C′ 清掉 rev-A 字样（可选对齐厂商） |
| P8 | bNumConfigurations | 2 | 1（DFU 配置仅 DFU 态用） | 低 | 接受（现代 lib_xua 设计） |
| P9 | DFU bmAttributes | 0x07 | 0x0F（多 willDetach 位） | 低 | 接受 |
| P10 | iSerialNumber | 2（空串） | 0 | 极低 | 接受 |
| ✓ | VID/PID、UAC2 结构、时钟源 41 / 选择器 40、IT 2 / OT 20 编号、异步反馈 EP 0x81（4B,bInt4）、DFU runtime IF2（FE/01/01）、DFU func（250/64/0x0110）、2ch out / 0 in、自供电（0xC0, 0mW） | | | **一致** | — |

## 证据明细

### 厂商（app1 dump，`udp3ii_app_40000.bin`）
- 设备描述符 @0x4ac60：`12 01 00 02 ef 02 01 40 2a 15 e2 88 12 02 01 03 02 02`
  → bcdUSB 0x0200 · class EF/02/01 · VID 152A · PID 88E2 · **bcdDevice 0x0212** · iMan=1 iProd=3 iSer=2 · **nCfg=2**
- 配置 1 @0x4ac78（266B，3 接口）：IAD(音频×2) → AC(54B: CLOCK_SOURCE 41 · CLOCK_SELECTOR 40 · IT 2 (0x0101) · OT 20 (0x0301)，**无 FU**) → AS 三个 altset（alt1 subslot4/bitres 0x20=32bit；alt2 24bit；alt3 **bmFormats 0x80000000=DSD**，subslot4/32bit），EP 0x01 OUT iso-async **wMax 776** + EP 0x81 IN feedback 4B bInt4 → IF2 DFU runtime（FE/01/01）+ func desc `07 fa 00 40 00 10 01`（attr 0x07, detach 250, wTransfer 64, DFU 1.1）
- 配置 2（DFU 态，27B）：IF0 FE/01/02 + func desc
- **DFU 态设备描述符 @0x4ad88**：`12 01 00 02 00 00 00 40 2a 15 e2 88 12 02 01 03 02 01` → **PID 仍为 88E2**、bcdDevice 仍 0x0212
- 字符串表（指针表 @0x4ac28）：[1] "JC AUDIO" · [3] "JC USB Audio 2.0" · [8] "JC AUDIO Clock Selector" · [9] "JC AUDIO Internal Clock" · [10] "JC AUDIO DFU" · [11-12] "Analogue 1/SPDIF 1"…

### rev-C（canonical ELF `revc_image_n0c0_2.elf`，静态结构体）
- 设备描述符 @0xa680：`12 01 01 02 ef 02 01 40 2a 15 e2 88 20 09 01 03 00 01`
  → **bcdUSB 0x0201**（BOS 使能）· VID 152A · PID 88E2 · **bcdDevice 0x0920** · iSer=0 · nCfg=1
- 配置 @0xa698（231B）：AC 72B（CLOCK_SOURCE 41 ✓、CLOCK_SELECTOR 40 ✓、IT 2、**FEATURE_UNIT 10 (subtype 06, bmaControls 0x0F…)**: IT2→FU10→OT20）→ AS alt1 **24bit** wMax 200、alt2 **16bit** wMax 100（**无 DSD alt**）→ IF2 DFU runtime + func desc（**attr 0x0F**）
- **DFU 态设备描述符 @0xa778**：`12 01 01 02 00 00 00 40 2a 15 e2 58 20 09 01 03 00 01`
  → **PID 0x58E2**（`0xD000 + 0x88E2 = 0x158E2` 取低 16 位）· bcdDevice 0x0920
- MSOS 2.0 复合描述符 @0xa7b8 起（GUID {89C14132-D389-4FF7-944E-2E33379BB59D} 等）

### 驱动 INF（`C:\Program Files\JC AUDIO\USB Audio Device Driver\x64\JCAUDIOUsbAudio.inf`）
- `[_Models.ntamd64]` 仅一条：`USB\VID_152A&PID_88E2`（ks 驱动：`TUSBAUDIO_ENUM\VID_152A&PID_88E2&KS`）
- **无 0x58E2/0xD8E2 条目、无通配** → 只要 DFU 态 PID ≠ 0x88E2，Windows 无驱动绑定

### lib_xua 侧（dfu 文案）
- `dfu_usb_descriptors.h`：`DFUdevDesc.idProduct = DFU_PID`、`bcdDevice = DFU_BCD_DEVICE`（= `BCD_DEVICE`）
- `xua_endpoint0.c`：`dfu_is_mode_active()` 时 GET_DESCRIPTOR 走 `DFUdevDesc`/`DFUcfgDesc`（真实会发生）
- `xua_conf_default.h`：DFU_PID 默认 = `PID_AUDIO_2`（= 88E2，注："this is probably what we want"）；我们的 xua_conf.h 显式改了 `(0xD000 + PID_AUDIO_2)` → 这就是 P1 的来源
- `_XUA_ENABLE_BOS_DESC`：`XUA_DFU_EN` 时硬编码为 1（无法用宏关闭，需改 xua_endpoint0.c 判定）
- `OUTPUT_VOLUME_CONTROL` 默认 1（P3 的来源）

## 处置建议（rev-C′，首刷前）

改 **xua_conf.h**：
1. `#define DFU_PID PID_AUDIO_2`（去掉 `0xD000 +` 偏移）——**必改**
2. `#define OUTPUT_VOLUME_CONTROL 0`
3. `#define BCD_DEVICE_J 0x02 / BCD_DEVICE_M 0x1 / BCD_DEVICE_N 0x2`（= 0x0212）
4. `PRODUCT_STR_A2` 去掉 "(rev-A)"（可选改 "JC USB Audio 2.0"）

改 **xua_endpoint0.c**（lib_xua 本地副本）：
5. BOS 判定：`#if XUA_DFU_EN` 分支改 0（或加 `XUA_DISABLE_BOS` 开关）

可选（rev-D 功能 parity）：
6. `DSD_CHANS_DAC=2`（XN 的 DSD 口已就位）→ 打开 DSD alt
7. `MAX_FREQ` 提升（384k/768k）

重建后流程：build216.sh → port_revc.py → port_revc2.py → 新 DFU bin → 更新 `firmware-rev-c/ARTIFACTS.md` 与 HANDOVER 的 SHA256 引用（按惯例重跑一次 xsim 集成冒烟 + 确定性校验）。

## 对现有保险层的意义
- P1 修复前：rev-C 刷入后若主机发起 DFU（L4 revert-factory / 重刷 / 回读），设备会以 0x58E2 掉入「无驱动」DFU 态（需断电才回 rev-C 应用态）——**不会变砖，但救援链断一条**。
- P1 修复后：DFU 态与运行时同 PID（88E2），J.C 驱动全程绑定，与厂商行为一致。

## 实施记录（rev-C′，2027-01-02 已落地验证）

按上方「处置建议」执行并逐项复读 ELF 验证：
- ✅ bcdUSB 0x0200（BOS/MSOS 关）· bcdDevice **0x0212** · DFU 态 PID **0x88E2** · Feature Unit 消失（无 `12 24 06`）· 字符串 `JC AUDIO` / `JC USB Audio 2.0` / `JC AUDIO Clock Selector`（"rev-A" 已清）
- 新 .xe：2527360B，md5 `2fab2b627b9fd7545851e3c5dc489d33`；新镜像 `udp3ii_revc2_dfu.bin`：119808B，**w2 = a6e9c3f7**，**SHA256 = AD74834E81607E50D60E377FBB7449CA2E630583EA3209A870B70AE3431C2E72**；tile0 44372→b1 30885/38884；锚点（magic+引导段）过
- 踩坑：`BCD_DEVICE_J/M/N` 在 `work/shared/version.h` 里预定义为 9/2/0（=0x0920）且被 xua_conf.h 顶部 include 抢先——必须 `#undef` 后再 `#define`（第一轮重建因此白跑）
- 旧 rev-C（9AAE8A1E…）已废弃勿刷；备份：`.temp\revc_old_image_n0c*_2.elf`、`.temp\udp3ii_revc_dfu_old.bin`、服务器 `/tmp/udp3ii_revc_old.xe`、`/tmp/rsplit_revc_revcold/`
- 未动：watchdog.c/.xc、udp3ii.xn、user_main.h（xsim/Ghidra/复现性结论继续有效；看门狗符号仍在）
