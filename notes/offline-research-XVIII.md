# 阶段 XVIII — 降险研究（R1/R2 引导层自愈，2027-01-02）

> 背景：用户决策「不购 CH341A/XTAG，接受 C+D 类残余风险，继续研究降险」。本轮聚焦引导层。
> 核心成果（2027-01-02 审核 r2 P1-2 注：以下「闭环/确认」为当时结论——静态反汇编 + 手册 + 1 次实机观察；**实机未验证**，条件与待验证项见 `notes/verification-matrix.md`）：**引导段（原厂 boot loader）反编译完成 + flash 镜像扫描机制文档级确认 → 看门狗自愈终点推定 + v2 设计定案**。

## R1. 引导段反编译（dec 域 0x0C–0x7AC，1952B）✔

提取：`.temp\boot_seg.bin`（与 rev-C‴ 同段逐字节一致，锚点复证）。Ghidra 导入（语言 `xCORE:LE:32:XS2`，用户级 xCORE 扩展模块）。反编译链（`decomp_boot*.txt`）：

- **0x40 = boot 主入口**：设 cp/dp/sp 栈帧 → `0xf8(0x698, …)` / `0xf8(0x79c, …)`（thunk 间接跳）→ `0x100`（`getr(1)` 取 channel + `getid()`，按节点存 dp+0x40+id*4）→ `setc(6,8)/(6,0xf)`（时钟块配置）→ `0xa8`
- **0xa8**：`0x114`（QSPI flash 初始化：0x3c4/0x3a4/0x3d8）→ `0x150` → 节点数检查 `dp+0xfc`（`1<n` 走多节点路径）→ `0x168`（**多节点启动核心**：遍历节点表——每节点 0x20B 结构（id/cp/段数/RAM 基址…），逐段 `0x438/0x4cc` 拷贝、`0x3f8/0x474/0x384` 设寄存器并启动节点）→ `0x300`（**段拷贝执行器**：遍历 12B/项表，`0x45c` 从 flash 拷段到节点 RAM + `0x574`）
- **0x698/0x724（跨节点启动）**：`getr(2)` 取 channel → `setd(dst = node<<16 | 0xc20c)`（节点路由地址）→ `outct(0xc0)` 起始 token → 传参 → `inct` 回执；`setps(0x20b, 0x10)` 设从节点（tile1）PC —— 标准 XMOS 多节点 boot 协议
- **关键否定结论：引导段无镜像级 fallback 分支**——它无条件把本镜像的应用拷进 RAM 并启动节点。**应用死 = 引导段照常完成 = 静默**（场景 C 的机理定案）。

## flash 镜像扫描机制（文档级，XTC 15.3 xflash 手册）✔

- XTC flash 布局正式概念：`--factory`（至多 1 个）+ `--upgrade`（可多个，带版本号），**镜像按扇区边界对齐**放入 boot 分区
- `--image-search-sector`：**「The boot loader will search for images at every sector boundary in the boot partition」**——boot loader 逐扇区扫描找有效镜像（magic/头校验）
- **历史谜团全部解开**：
  - 第一次刷失败（重打包镜像头损坏）→ 头校验不过 → 扫描跳过 → 找到**工厂镜像（Gustard）** → 以 20B1:3033 枚举复活 ✓
  - rev-A 彻底静默（头有效、应用死）→ 引导段无条件启动死应用 → 无回退 → 静默 ✓
- **看门狗 v1 自愈终点（推定；依据=静态反编译 + XTC 手册 + 2026-12-31 一次观察；实机待验证）**：擦除升级区（头也没了）→ PLL 复位 → 重启后 boot loader 扫描跳过空/坏头 → **从工厂镜像 Gustard 启动** → 已装 Gustard 驱动即可 DFU 重刷升级区。L2 的 FACTORY（双 VID 监视）判据 = 该路径的监视覆盖（实际启动配置/擦除结果/掉电时序为待验证项）。

## R2. 看门狗 v2 设计（擦头触发工厂回退，排 rev-D）✔

- 依据：上述机制链（代码级 + 文档级 + 现象级三重证据）
- 方案：看门狗触发时只擦 **sector 0（4KB：magic/w1/w2/头/引导段）** → PLL 复位 → boot loader 找不到有效头 → 工厂镜像启动
- 对比 v1（擦全区 119808B≈30 扇区）：
  - 自愈时间：擦 1 扇区（典型 30–400ms）vs 30 扇区（1–12s）——**断电窗口缩小 ~30 倍**
  - flash 磨损：每 4KB 擦除 vs 122KB
  - 残留数据风险：升级区后段残留流数据（随机样）在扇区边界被误认 magic 概率 ≈ 2⁻²⁴/边界 且仍需过 CRC——可忽略；要更稳可擦头+镜像尾 1 扇区
- 实施排期：**rev-D**（与滤波命令同批）；不动 canonical（rev-C‴ 已 xsim 验证+审核，行为变化不冒险）

## R3. xsim 正常路径全量长跑 — 降级为可选（本轮不做）

理由：A2 全量仿真已证「应用启动→看门狗 tick→RESCUE 入口」+ B 案独立验证 disarmed 路径；R1 又确认了「擦除→工厂区」终点。正常路径的证据已被 A/B 组合覆盖，全量长跑增量小。留作 rev-D 仿真项。

## 对风险的净贡献

1. **场景 C 机理定案**：唯一生存条件 = 看门狗任务能跑起来（xsim 已证应用启动 OK）→ C 概率收窄到「CRT/极早死亡」薄层
2. **自愈链（推定，条件成立时）**：看门狗 → 擦除 → 复位 → **Gustard 工厂区**（本流程不触碰该区）→ Gustard 驱动重刷——**前提**：擦除成功、复位生效、boot loader 扇区扫描跳坏头（已观察 1 次）；且仅覆盖「开机 60s 内未 configured」的情形（C1 不在内）。条件不成立时无此出口。
3. v2（擦头）进一步压缩自愈时间与断电窗口——rev-D 落地

## 附：文件与产物

- `.temp\boot_seg.bin`（引导段提取）、`.temp\decomp_boot*.txt`（反编译）
- Ghidra 工程 UDP3ii 新增 program `boot_seg.bin`（xCORE:LE:32:XS2）
- `D:\Tools\ghscripts\ListFuncs.java`（辅助脚本）
- 本文件 + HANDOVER §12.14 + README 里程碑 XVIII
