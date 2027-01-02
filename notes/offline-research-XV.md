# 阶段 XV — 等待期离线研究（7 项，2027-01-02）

> 背景：机器送修等待期，按用户指令执行「等待期可做离线研究清单」7 项（A~G）。
> 结论：3 项改写了规划（A 改道 F2、D 改写 F1 设计、B 解除 F3 代码空间顾虑），其余为落地证据或下一步输入。
> 状态：全部只读/构建实验，不涉及实机；canonical rev-C‴ 源码与产物未改动（见 §B/§G 恢复验证）。

## A. ES9038 datasheet 对照 4F 语义 → 证伪「DAC 硬件模式线」说

- 资料：ESS 官方 datasheet 下载至 `.temp\es9038q2m.pdf`（v1.4，2021-01-20，65 页）与 `.temp\es9038pro.pdf`（v3.7，2021-02-08，59 页）。
- **断言：ES9038Q2M / ES9038PRO 均无「硬件模式」引脚配置**——引脚表没有 HW0-2 / MODE 组；控制接口只有 I2C（SDA/SCL/ADDR/RESETB）+（PRO）SPI；**所有配置经 I2C 寄存器**（如 Register 1: Input selection、Register 3: 输入格式、Register 14: Soft Start；「7 组可编程 FIR 预设」也走寄存器）。
- 附注：ES9038Q2M 自带 SPDIF 输入复用（GPIO2~1 / DATA2~1 / DATA_CLK 共 5 路，Register 11 SPDIF Select）——F1 背景资料。
- **修正**：4F ≠ DAC 硬件模式引脚。结合阶段 XI（bit0/1 = 44.1/48 族、bit3 = DSD、bit2 未用）→ 4F 属**板级控制线**（时钟族选择 mux 等 + DSD 指示），不是 DAC 配置口。
- rev-C″ 的 4F 驱动**不受影响**（与 vendor 逐位一致，仍正确）。
- **对 F2（滤波/冷暖）的影响**：ES9038 滤波器只能经 I2C 寄存器切换 → 原厂旋钮切滤波的 I2C 执行者应为**面板 MCU**（vendor 固件无 I2C：F12 已证）→ F2 路径改道：**走面板 RPC 令 MCU 切**（依赖 §C 深挖）或自建 I2C 位敲（需先定位 DAC I2C 线）。

## B. DSP 桩构建实验 — tile0 代码空间实测

- 方法：备份服务器源码（`/tmp/src_revc4_backup.tgz`）→ 新增 `src/extensions/dsp_stub.c`（1 个 DF2T biquad 函数 + 8 段级联循环 + 触达函数）→ dbg.c 加永不触发分支调用保证链接可达 → `build216.sh` 全量 → `xobjdump --split` → 本地 `extract()` + 同款压缩器测增量 → 恢复源码。
- **实测：tile0 loadable 45604 → 45924 B（+320 B）；b1 流 31811 → 32058（+247 B），余量 7073 → 6826 B**；tile1 不变 2474；次 .xe md5 `d2f65ef1…`（2558892 B）。
- 解读：biquad 级联代码**极便宜**（循环结构：段数不影响代码量，数据才是增量）→ **代码空间不是约束**，真正约束是 MIPS/RAM（每段 state、双声道×采样）+ 缓冲。F3 判定上调。

## C. app2 通道协议（RPC）深挖 — opcode 清单

- 反编译对象 0x4175e（`decomp_app2_dac.txt`）＝ xcore channel 消息分发器（vendor 自有协议，与 lib_xua 控制接口 opcode 不匹配）。
- 框架：读首 4 字节 = opcode（LE，helper 0x4574c）；应答帧把 byte3 |= 0x80 作标记；**请求通道 dp+0xed0 / 应答通道 dp+0xecc**（out/outct/in/chkct token 协议）；回包用 0x457d8 打包。
- **opcode 清单（已见分支）**：`0x00–0x22`、`0x30`、`0x40/41/42`、`0x51/0x52`、`0x70`。
  - 读/回读类：0x00（按长度读块）、0x01、0x02/0x03（状态回读）、0x40/41/42（in 4B 回值）；
  - 写/参数类：0x10（u16）、0x14（u16）、0x15（u16+u32）、0x1E（2×u32）、0x20（u16）、0x21/0x22（u8）、0x30（u8）、0x51/0x52（4B 写）、0x70（≥12B 写）、0x12/0x13（u16 计数/会话）；
  - 空/未知分支：0x05–0x0D、0x11、0x16–0x1D、0x1F 等。
- 语义未定：需 tile0 侧调用者（app1 反编译找 out/outct+opcode 常量）或实机抓包。→ 下一步入口。

## D. lib_xua SPDIF RX 审计（F1 设计更新）

- 开关：`XUA_SPDIF_RX_EN`（当前 0）+ `SPDIF_RX_INDEX`；依赖 lib_spdif。
- 文档 `opt_spdif_rx.rst`：单立体声；需 XN 声明 1-bit 端口 `PORT_SPDIF_IN`；**with provided main()，SPDIF RX 在 USB tile（=我们的 tile0）** → 与 vendor 的 **tile1 1P/1N** 拓扑不同（tile0 无空脚、走线在 tile1）。
- 时钟同步：需外部 **CS2100**（PORT_PLL_REF 同步，I2C 配置「beyond scope」）或 **lib_sw_pll（仅 xcore.ai，XS2 不可用）**；我们 XN 有 PORT_PLL_REF=1A（模板沿用）。
- **XMOS SPDIF RX 上限 192 kHz**（feat_spdif_rx.rst）。
- 结论：F1 = 「tile1 自建 RX 线程（vendor 同款 0x40126/0x41208）+ channel 到 tile0」或改 main 绑定；另需 CS2100 同步（若板上有）。开 XUA_SPDIF_RX_EN 会改 NUM_USB_CHAN_IN（I2S_CHANS_ADC=0 + 2×1）。

## E. 4A/4B/4E init 函数体

- Ghidra 反编译 0x41544（`.temp\decomp_app2_e.txt`）：`uVar1 = *(dp+0xddc); setc(uVar1,8); setclk(uVar1,6); return`——**仅 setc/setclk**，无 I2C 位敲、无循环、无消费者（阶段 XI 已全库无调用者）。
- 结论：4A/4B/4E =「预留/遗留」端口 → 进一步否定 tile1 做 DAC I2C 假设 → 更支持「DAC I2C 在面板 MCU」。

## F. XS2 768k 能力审计

- lib_xua docs overview「Supported Sample Frequencies: 8, 11.025, 12, 16, 32, 44.1, 48, 88.2, 96, 176.4, 192, 352.8 and 384 kHz」→ **上限 384 kHz**；源码 grep 无 768k 引用。
- 当前构建：Makefile `-DMAX_FREQ=192000`；xua_conf.h 默认同。
- vendor 描述符 wMaxPk 776（≈768k，parity P5）；ES9038Q2M datasheet 支持 768k/DSD512。
- 结论：**768k 非改宏可得**（采样率表/包大小/反馈需源码级补丁），优先级放低；先实机确认原厂真跑 768k。

## G. 0xE1 写命令预览（rev-D 预研，不入 canonical）

- dbg.c 加：`volatile unsigned g_dbg_scratch`；VendorRequests 增 `H2D vendor device (0x40) bRequest=0xE1`（wValue=1 → g_dbg_scratch=wIndex → `XUD_DoSetRequestStatus(ep0_in)`）与 `D2H 0xE2`（返回 4B g_dbg_scratch，`XUD_DoGetRequest`）。
- 构建：.xe 2554124 B md5 `ee2fcbfd…`；tile0 ELF 1535007（vs canonical 1534545，+462 B）；存 `/tmp/revd_preview_0xe1.xe`。
- 验证：编译通过（API 对照官方 sample）；EP0 行为待实机。
- **恢复验证**：源码备份已全量还原并清理 .build 重建 → loadable 镜像与 rev-C‴ **逐字节相同**（tile0 45604B sha 8594b870… / tile1 2474B d09dc495…）。
- 附注：.xe 的 md5 含构建元数据，跨次 clean rebuild 不稳（本次得 b4e2f571…，size 相同 2553612）→ **唯一内容锚仍是 DFU bin SHA256（DDF698FF…）**；ARTIFACTS 的 .xe md5 行已加注。

## 服务器临时产物（易失）

`/tmp/src_revc4_backup.tgz`（canonical src 备份）、`/tmp/revd_preview_0xe1.xe`（0xE1 预览 .xe）、`/tmp/rsplit_b`、`/tmp/rsplit_g`、`/tmp/rsplit_rest`。
