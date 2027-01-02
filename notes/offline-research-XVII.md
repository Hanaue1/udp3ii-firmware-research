# 阶段 XVII — 五项剩余研究（2027-01-02）

> 承接「还能做什么」清单。1/2 为反编译深挖，3/4 为纸面设计/清单，5 为小项。
> 结论：tile1 服务的语义确认为 **UAC 时钟控制面代理**（不是音量/滤波）→ F2 不走这条 RPC；SPDIF RX 线程确认且三档数据通路已反编译。
> **证据等级（2027-01-02 审核 P1-4 注）**：§1 opcode 语义 = **静态推断**（entity ID 与 UAC2 AC 描述符对齐，映射未实测）；§2 「位级 SPDIF 解码」= **强推断**（模式识别：in(chan)+crc32+查表+outpw，无原厂文档/未实测）；§3/§4 为纸面设计/清单；均待实机验证。

## 1. tile1 服务语义定位（UAC entity ID → opcode 映射）✔

- 0x41ae0 的 `uVar4 = 16 位字段（offset +6）高字节` = **USB entity ID**（UAC2 setup 的 wIndex 高字节）。
- 与 vendor AC 描述符实体一一对上（parity 报告 L28）：
  - **0x28 = 40 = CLOCK_SELECTOR** → 走 opcode 0（读）/ opcode 1（写）
  - **0x29 = 41 = CLOCK_SOURCE** → 采样率范围/设置 → opcode 4（发到 param_4 通道）
  - **0x2a/0x2b**（42/43）→ opcode 3（读 4B 回值）
- **结论：tile1 服务协议 = UAC2 clock selector / clock source 控制面的代理**（时钟源、采样率状态类参数）。**不是音量，也不是滤波。**
- **对 F2 的含义**：滤波/冷暖切换不走这条 RPC → 面板 MCU 直接 I²C ES9038 的假说保留（F2 只能等实机摸面板 MCU / I²C 线）。
- 附带：app2 内部 0x4020a 会用同一分发器（入口 0x4175c）发 **opcode 0x52 + 4 字节值** → 协议是**双向**的：tile1→tile0 事件推送（很可能是采样率/时钟状态变化通知）。0x4020a 的调用者待查。

## 2. app2 SPDIF RX 线程深挖（0x40126 → 0x41208 → 三数据通路）✔

- **0x40126**：`setclk(dp[0xdd4], dp[0xdd8])`；`0x44f8c(dp[0xdd0], …)`；`setc(0x803f); setc(0xf)`；死循环 `0x41208(dp[0xdd0], chan)`。
- **0x41208**：从通道读两字 `(rate, v)`：rate 与 {44100, 48000, 88200, 96000, 176400, 192000 …（cp 常量）} 比对 → 取 `cp[0x350..0x364]` 的对应表项 → 算 `ratio = v/(rate<<8)` ∈ **{1,2,4}** → 分派到 **0x407a0 / 0x40a28 / 0x40d70**（按 256/512/1024fs 档）；不匹配则 drain 通道。
- **三个数据通路函数**（`.temp\decomp_app2_clock.txt`）：成对 `in(chan)` 取字 + `crc32(...)` 校验 + 查表解码 + `outpw(port, 8/16)` 连续输出（表在 dp 0x110/0x510/0x520/0x570/0x5f0 等）→ 位级 SPDIF 解码/输出数据通路。
  - 0x40a28 / 0x40d70 有 `setc(port, 0x17)` 开头（端口配置）。
- **结论**：阶段 XI「SPDIF RX 线程」定性正确；补充：**tile1 的 SPDIF RX 由 (rate, 倍率) 消息驱动、三档数据通路**。→ tile0 侧应有用消息把 rate 告诉 tile1 的调用（与 opcode 4/2/8 类消息吻合）。

## 3. F1 纸面设计（tile1 SPDIF RX 集成方案，rev-E 施工图）✔

**目标**：rev-E 让同轴/光纤（板级走线在 tile1 的 1P/1N）在自研固件上工作。

- 方案 A（lib_xua 内置 `XUA_SPDIF_RX_EN`）：**不可直接用** —— 它要求 `PORT_SPDIF_IN` 在 XUD tile（tile0），本机无空脚、走线在 tile1。
- 方案 B（推荐，vendor 同款思路）：**tile1 自建 SPDIF RX**
  1. XN 增补（tile1）：`PORT_SPDIF_IN`（1P，1bit）、看时钟块引用；tile1 现在 XN 是空的，需加 `<Tile>` 结构 + `par` 入口。
  2. tile1 任务：SPDIF RX 线程（lib_spdif 或移植 vendor 的三档数据通路 0x407a0 类），由 `USER_MAIN_CORES` 现在只管 tile0 → 需要扩成 tile0+tile1 两个 par 列表（或自建 main）。
  3. 数据流：tile1 RX → streaming chan（跨 tile channel，xcore 原生）→ tile0 AudioHub 输入 → 描述符 `NUM_USB_CHAN_IN` 增加 2（`XUA_SPDIF_RX_EN=1` 时 lib_xua 会算）。
  4. 时钟：lib_xua SPDIF RX 要求外部 CS2100（PORT_PLL_REF 同步）或 lib_sw_pll（仅 xcore.ai，XS2 不可用）→ 本机 1M=MCLK_IN 走外部时钟；vendor 用 1N/1P + clock 块。**实机先量 1P/1N 在 SPDIF 模式下的时钟形态**。
  5. 输入切换：UAC clock selector/source 由 tile1 服务协议代理（见 §1），SPDIF/USB 切换状态机要在 tile0+描述符侧实现（`XUA_SPDIF_RX` 的 clock source 选择）。
- **风险**：xsim 无 SPDIF 信号源模型 → 只能验编译/调度；先在 PC 端用合成 SPDIF 流验证解码器，再实机。
- 工作量粗估：XN+task+channel+配置 3–5 天等效。

## 4. 768k 补丁点清单（lib_xua）✔

- 采样率不是固定表：`xua_ep0_uacreqs.xc` ~L900-950「44.1/48 倍增 while (current<=maxFreq)」→ **MAX_FREQ 提高即自动列出 352800/384000/705600/768000**。
- 第一步：Makefile `-DMAX_FREQ=192000` → `-DMAX_FREQ=768000`（xua_conf.h 默认同）。
- 守卫 ①：`packet_sizes.h:14` `MAX_SAMPLES_PER_MICROFRAME_HS = ((MAX_FREQ+7999)/8000)+1`（768k → 97 样本/微帧）。
- 守卫 ②：`xud_conf.h:34` `#error MAX_HS_STREAM_PACKETSIZE > ...` → 需同步调 `MAX_HS_STREAM_PACKETSIZE` / `XUD_USB_ISO_MAX_TXNS_PER_MICROFRAME`。
- 描述符：`xua_ep0_descriptors.h` 高频段条件（`MAX_FREQ_FS` 系列）需审（现覆盖到 96000 的条件块；更高档走 `CHARIFY_SR(MAX_FREQ_FS)` 路径）。
- **最大风险=时钟**：`xua_conf.h` `MCLK_441 = 512*44100`（22.6MHz）；768k×512 = 393MHz 不现实 → 必须降 fs 倍率（128fs/64fs）或改分频 → 时钟树能力实机未知。
- 结论：改宏只是第一步，仍有 3 类守卫/约束要试；**先实机确认原厂是否真 768k** 再排期。

## 5. 小项

- **Thesycon 驱动**：`JCAUDIOUsbAudio.inf` 的 `[_Models.ntamd64]` 只按 `USB\VID_152A&PID_88E2` 匹配（无 bcdDevice 条件）→ **bcdDevice 0x0212 不参与驱动绑定**，parity 变更无驱动侧风险。
- **验收日速查**：新建 `notes/acceptance-day-cheatsheet.md`（命令级一页式 P1→P3 流程）。

## 附：文件变更

新增 `notes/offline-research-XVII.md`、`notes/acceptance-day-cheatsheet.md`；改 `README.md`（里程碑 XVII）、`HANDOVER.md` §12.13。

## 验收注记（同日复核，证据等级澄清）

逐项抽查后，以下三点从「结论」降级为「推断/未定」，证据链其余部分复核通过（见验收报告）：

1. **0x2a/0x2b 无实体对应**：vendor AC 描述符只登记了 CLOCK_SELECTOR 40 / CLOCK_SOURCE 41 / IT 2 / OT 20 四个实体；42/43 不在其中 → 「0x2a/0x2b = entity」为未定（也可能是 bRequest 或复合字段），其 opcode 3 分支行为已实证、归属待定。
2. **「SPDIF 解码」定性为强推断而非实证**：三数据通路（crc32×6 + outpw×58 + 查表 + setc 0x17）结构符合位级流解码，且沿用阶段 XI 的 1P/1N + setc 序号证据；但代码中未见 biphase/preamble 直接证据。待实机或更多函数反编译定案。
3. **param_4 通道归属为推断**：`out(param_4,4)`（L466）实证存在；把它归入「tile1 服务协议」的依据是 app2 分发器存在 opcode 2/4/8 分支（间接吻合），但 param_4 通道是否直达 0x4175e 未验证。
4. 项 4「描述符条件块只覆盖到 96000」为部分核实（grep 见条件到 96000 与 CHARIFY_SR(MAX_FREQ_FS) 路径，未逐条核实 176.4/192k 在描述符中的呈现方式）。

复核通过的实证锚点：0x41ae0 的 opcode 发送行（decomp L466/507/509/537/546）、entity 比较值 0x28/0x29/2a/2b（L495-522）、parity 报告 L28/L36 的 CLOCK_SOURCE 41 / CLOCK_SELECTOR 40、0x41208 ratio 分派（L137-147）、三数据通路 crc32/outpw 计数、INF 只匹配 VID_152A&PID_88E2（无 bcdDevice）。
