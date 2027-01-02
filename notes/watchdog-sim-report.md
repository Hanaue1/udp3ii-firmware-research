# 看门狗（rev-C）验证报告

> 日期：2027-01-02 · 对象：`firmware-rev-c/watchdog.{c,xc}`（60s 开机看护 + 自救援）
> **⚠ 版本适用性（2027-01-02 审核 P1-1 注）**：本报告 T1–T5 针对**旧 rev-C**（T5 哈希 `9AAE8A1E…`，w2 86ec4b09；watchdog.xc md5 ccf9199d）。当前 canonical 是 **rev-C‴**（DDF698FF…，watchdog.xc md5 60aebd2c）——对 rev-C‴ 哪些可继承（T2 逻辑级）、哪些待重跑（T1/T3/T4/T5）见 [`notes/verification-matrix.md`](verification-matrix.md)。
> 结论：**四重证据链全部通过**（含第五项复现性终裁）。不可仿真项（真实 flash 擦除、真实 USB 枚举）留待实机 L1/L2（`HANDOVER.md` §7 刷写保险层）。

## 验证矩阵

| # | 验证 | 载体 | 结果 |
|---|---|---|---|
| T1 | 任务集成：被 par 注入并启动 | 完整 rev-C .xe（短窗口变体）→ xsim | ✅ "task started" |
| T2a | 无主机 → 救援链全程 + 节点复位 | 独立仿真 wd2_no_host.xe（stub flash） | ✅ 5 轮循环重演 |
| T2b | 主机置位 → 解除 | 独立仿真 wd2_host.xe | ✅ disarmed，rc=0 干净退出 |
| T3 | 全量上下文推进到 RESCUE | a2_full.xe（0.15s 窗口） | ✅ tick×3 → RESCUE entered → flash_init 尝试 |
| T4 | 静态：二进制与源码逐句对应 | Ghidra 反编译 canonical ELF | ✅ |
| T5 | 构建复现 | rebuild → 移植流水线 → SHA256 | ✅ 逐位一致（0/119808） |

## 测试台说明

- 产线 watchdog 源码：`firmware-rev-c/watchdog.xc`（60s 窗口、无打印）；仿真用变体仅缩短窗口/加打印/stub flash，**判定逻辑与产线逐句同型**（变体源码内嵌于 `firmware-rev-c/sim/wd_sim_v3.sh`、`wd_logic2.sh`）。
- xsim 特性实测：全量 app ~0.12–0.6Mcycles/s（按 500MHz 核周期计）；打印**实时流出**（非退出才刷，旧"timeout 丢打印"判断已修正）；`--max-cycles` 触发自然退出；对 `write_sswitch_reg(6)`（PLL 复位）建模为**节点真实复位**。
- 环境要点：`xcc` 单文件编译必须先 `source toolchain/SetEnv`（设 XPATH，否则 XN11099 包无法解析）；XN 用 `xobjdump --split` 产出的 `platform_def.xn`。

## T2a 完整日志（wd2_no_host.xe，节选）

```text
wd: standalone task started
wd: tick 1
wd: tick 2
wd: tick 3
wd: window elapsed, host never configured -> RESCUE
wd: [stub] flash_init -> OK
wd: erase polled to completion
（以上序列从头重演 5 轮，最终 xsim: error: C51188: maximum cycles reached (500000)）
```

**解读**："PLL reset written" 打印从未出现、序列从头重演 = `write_sswitch_reg_no_ack(6)` 执行后**节点即刻复位**（后继打印指令未及执行）——xsim 把 PLL 寄存器写建模为节点复位，这正是救援设计的预期硬件行为（实机重启 → ROM → 工厂区）。

## T2b 完整日志（wd2_host.xe）

```text
wd: standalone task started
hostsim: SET_CONFIGURATION -> flag=1
wd: tick 1
wd: host configured -> disarmed, exit quietly
```

rc=0：程序自然结束（主机已配置 → 看门狗安静退出，单向解除后永不干预）。

## T1+T3 完整日志（a2_full.xe：完整 rev-C 应用 + 0.15s 短窗口看门狗变体）

```text
wd: [full-app sim] task started, 0.15s window
wd: tick 1
wd: tick 2
wd: tick 3
wd: RESCUE path entered
wd: flash_init() real, no flash model in xsim -> expected block
wd: flash_init rc!=0
Unhandled exception: ILLEGAL_RESOURCE, data: 0x00000002
```

**解读**：完整应用上下文（全部 par 任务共存）中看门狗正常计时、无主机时进入 RESCUE；真实 `flash_init()` 在无 flash 器件模型的 xsim 中返回错误，随后 flash 口访问抛异常终止仿真——**设计内结局**（flash 物理行为不可仿真）。全量上下文的证据边界 = "RESCUE path entered"；擦除+PLL 复位链由 T2a（行为）与 T4（静态）覆盖。

## T4 静态证据（Ghidra，canonical rev-C ELF）

符号定位（`analysis/ghidra/sym_revc.py`）：
`WatchdogTask@0x41478`、`UserHostActive@0x40100`、`__main__main_tile_0_task_WatchdogTask_0@0x41810`（**tile0 主 par 注入的直接证据**）、`g_wd_host_configured@0x4d27c`。

反编译与源码逐句对应（节选，完整输出见研究档案 decomp_revc_wd.txt）：

```c
void WatchdogTask(void) {
  iVar3 = gettime();
  do {
    iVar3 = iVar3 + *(int *)(unaff_cp + 900);        // +1e9 ticks = 10s @ 100MHz
    setd(uVar1, iVar3); setc(uVar1, 9); in(uVar1);   // t when timerafter(time)
    if (*(int *)(unaff_dp + 0x3614) != 0) return;    // g_wd_host_configured 非零即解除
  } while (++uVar4 < 6);                             // 6 × 10s = 60s
  if (flash_init() == DFU_FLASH_OK) {
    erase_size = flash_get_sector_size();
    while (flash_erase_sector_async(erase_size) == DFU_FLASH_BUSY) ;  // 轮询擦除
  }
  read_sswitch_reg(get_local_tile_id(), 6, &pll);
  pll &= 0x7FFFFFFF;                                 // 常量池 cp+0x44c
  write_sswitch_reg_no_ack(get_local_tile_id(), 6, pll);
  while (true);                                      // 等待复位
}

void UserHostActive(int active) { if (active) *(dp + 0x3614) = 1; }
```

## T5 复现性终裁（⚠ 针对旧 rev-C，见文首版本注）

watchdog.xc 恢复产线版（md5 `ccf9199d…`）→ 全量重建（2535088B，rc=0）→ 同一移植流水线（`firmware-rev-c/build/port_revc2_rebuild.py`）→ `udp3ii_revc_dfu_rebuild.bin`：

- **SHA256 与 canonical 完全一致**：`9AAE8A1E4502B04FCC2B447207E7D1C078BDBD94C7283544BE5AAA0E9CE49E8B`，0/119808 字节差，w2 同为 `86ec4b09`；
- split ELF 差异仅 894B 符号表字符串（文件偏移 270207 起）+ 6B 引导镜像头（疑似构建时间戳）——纯元数据，可加载内容逐位复现；
- 结论：**从产线源码出发可确定性重建出交付镜像**，canonical 锚 = split ELF + DFU bin（指纹登记于 `firmware-rev-c/ARTIFACTS.md`）。

## 已知盲区（如实声明）

1. flash 芯片真实擦除时序与结果——实机 L1/L2 验证（canary 镜像先行）。
2. USB 主机真实枚举路径——同上。
3. 若固件 bug 早于看门狗任务启动（crt0 级死机），看门狗自身无保护（rev 系列历史无此形态，列观察项，见 HANDOVER §8.3）。
4. `UserHostActive` 依赖 lib_xua `XUA_Endpoint0` 在 `SET_CONFIGURATION && wValue==1` 时调用；若主机只供电长期不配置（纯充电口/部分集线器），60s 后会触发救援回原厂——**设计内保守行为**（宁可回原厂，不冒险留砖）。
