# 阶段 XVI — 等待期离线研究（6 项，2027-01-02）

> 承接阶段 XV 清单的「可执行离线研究」6 项。全部只读/本地计算；不改 canonical 源码与产物。
> 结论：第 1 项补齐了 tile1 服务协议的 tile0 对端；第 3/4 项把 F3 的可行性落到硬数字；第 6 项因无 dump 关闭。
> **证据等级（2027-01-02 审核 P1-4 注）**：本文件结论均为**静态反编译推断**（Ghidra 文本 + 纸面精算，未实机验证）；“✔”只表示分析完成，不代表已实测。第 3 项 DSP 资源账为**静态估算**（符号计数 + 内存量），未做真实调度/最坏情况测量；验收方法 = 实机 192k 播放 + CPU 余量 / underrun 观测。

## 1. C 续：tile0 侧 opcode 调用者定位 ✔

- **tile0 对端找到：app1 `0x41ae0` 的 `param_6` 通道**（USB Audio 类请求处理），消息形状与 app2 `0x4175e` 分发器逐条对应：
  - `out(chan, 3); out(chan, 1); outct(chan,1); v=in(chan); chkct(chan,1)` ↔ app2 opcode 3 分支（回 4 字节值）
  - `out(chan, 1); out(chan, val); outct(chan,1)` ↔ opcode 1（写值）
  - `out(chan, 0); outct(chan,1); v=in(chan); …` ↔ opcode 0（读）
  - 出现在 UAC 请求 `bRequest 0x28`（写）/`0x2a`、`0x2b`（读）分支 → **这是 vendor 的「控制量读写代理」：tile0 处理 UAC 请求时把实际动作转给 tile1**。
- `0x4022e`（USB 请求主处理）另有 `out(param_3, 4/8/2 …)` → 同一通道的 opcode **2/4/8**（采样率/模式类）。
- **app1 侧已见 opcode：0,1,2,3,4,8**（对应 app2 分发器 0x00–0x22 中的一部分）。语义初判：**1=写、3=读回 4B、0=读、2/4/8=率/模式**。
- 意义：**tile1 = 服务端（寄存器/参数服务器）**，tile0 是客户端。面板旋钮/滤波等「用户可改」的 vendor 参数很可能也走这条通道（0x28 写 / 0x2a 读）；实机阶段可对照 vendor 行为抓取具体值。

## 2. 端口「未归属」再查（4C + CRT 表全清） ✔

- **app1 0x44a6c / 0x44a88（4C init/disable）**：与 4A/4B/4E 完全同构 —— `setc(port,8); setclk(port,6)` / `setc(port,0)`；无消费者、无 I2C 位敲。
- **CRT 24-init 表（0x4cbb0..0x4cc04）镜像内 22 槽全解**：
  - **17 端口**：4F(槽0) 4E(2) 1G(3) 1E(4) 1F(5) 1I(6) 8A(7) 8B(8) 1J(9) 1H(10) 1K(11) 1O(14) 1N(15) 1P(16) 1M(17) 16B(18) 4C(21)
  - **5 个非端口项**（槽1=0x00200000，12=0x506，13=0x406，19=0x206，20=0x306）= 时钟块资源
  - **无未归属槽**；槽 22–23 落在 app 镜像末尾之外（0x4cc08）。
  - 表外引脚：1A=PLL_REF（模板）、1B/1C=flash 位敲簇自配、1D/1L 未初始化。
- **结论：DAC I2C 线不在 CRT 初始化端口名单内** → 候选只剩 tile1 死句柄 4A/4B/4E、或表外未用脚 1D/1L。

## 3. DSP 资源账（纸面精算） ✔

- **线程**：tile0 符号可见任务 = XUD_Main / XUA_Buffer / XUA_Endpoint0 / usb_audio_io(AudioHub) / DebugLoggerTask（+ WatchdogTask，阶段 VIII 0x41810 launcher）→ **6/8 线程占用**。
- **RAM**：tile0 LOAD memsz **55008 B / 262144 B**（余 ≈207 KB）；tile1 2810 B（几乎全空）。
- **周期**：500 MHz → 每样本 issue 槽：192k=**2604**；384k=1302；768k=651。
- **biquad 成本**（DF2T，每段每样本 ≈10–14 instr：5 乘 + 4 加 + 移位；双声道）：
  - **8 段** ≈ 160–224 instr/样本 → 192k 占 6–9%；单线程可承载（6 线程时线程份额 ≈325–434 槽/样本）
  - **32 段** ≈ 640–900 instr/样本 → 占 25–35% @192k；**单线程装不下** → 需独立线程或放 tile1
  - 384k 预算减半 → 8 段仍可；32 段必须 tile1
- **结论**：8 段级（含低频增强 1 段）挂 tile0 主循环没问题；**32 段建议放 tile1**（8 线程/RAM 全空，可作 lib_xua user task）。

## 4. PEQ 定点原型 + 数值验证 ✔

- 交付 `analysis/dsp/peq_proto.py`（可复现）：float64 参考 + int32 **Q28** 系数 / int64 状态 DF2T。
- 结果：**8 段 SNR 126.5 dB、32 段 118.7 dB**（阈值 90 dB）；最大 |coef| = 0x1fc0314c（< int32 上限）→ **ALL PASS**。
- C 版：`firmware-rev-d-preview/peq_dsp.c`（同一模型，未集成未构建）。

## 5. dbg_status.py 扩展 0xE1 写 / 0xE2 读回 ✔

- `scripts/dbg_status.py` 更新：0xE0 读取保留；新增 `--write <val>` → `TUSBAUDIO_ClassVendorRequestOut(0xE1, wValue=1, wIndex=val)`，随后 0xE2 读回并打印 MATCH/MISMATCH。
- 已确认 DLL 导出 `TUSBAUDIO_ClassVendorRequestOut`（本地 ctypes 探测）。
- 配套：`firmware-rev-d-preview/dbg.c`（0xE1/0xE2 预览源，与阶段 XV-G 构建件对应）。
- 待实机验证（无设备时 API 参数序按 In 同型镜像，未实跑）。

## 6. 工厂区固件 4F 对比旁证 ✘（不可执行）

- 本机无工厂区（2 MB 级）dump 文件，只有升级区 119808 B 系列；工厂区 Gustard 扇区从未写过亦无导出。
- 结论：离线无法对比 → 降级为「实机若走 Gustard 身份（VID 20B1:3033）再试读回」。本轮关闭。

## 附：文件变更

- 新增 `analysis/dsp/peq_proto.py`、`firmware-rev-d-preview/{peq_dsp.c,dbg.c}`、`notes/offline-research-XVI.md`
- 修改 `scripts/dbg_status.py`（0xE1/0xE2）、`README.md`（里程碑 XV/XVI + 路线图行）、`HANDOVER.md` §12.12
