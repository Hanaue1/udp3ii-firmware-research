# HANDOVER — UDP-3ii（XU216）固件研究完整交接手册

> 版本：2027-01-02（rev-C 交付日）· 对应仓库 commit：见 git log 最新
> 读者：接手本项目的任何人类工程师或 AI agent。目标：**不读原始对话也能独立续研**。
> 阅读顺序建议：§0 → §1 → §4（端口表是本项目的灵魂）→ §6/§7（动手前必读）→ 其余按需。

---

## 0. 项目快照（你现在接手时的状态）

| 项 | 状态 |
|---|---|
| 设备 | J.C Acoustics UDP-3ii 解码耳放（XMOS XU216-512-TQ128 + ES9038Pro + S25FL116K 2MB QSPI flash），用户自有 |
| 设备现状 | rev-A 自制固件在机（USB 静默变砖），**已送原厂售后维修中**（2027-01-02），等寄回 |
| 终极目标 | lib_xua 开源栈重建固件：恢复 USB → bring-up 出声 → 描述符身份 → EP0 vendor → DSP 注入 |
| 路线 | **路线 v2（免 XTAG/免焊接）**：售后修复原厂 → DFU 刷 rev-C（含 60s 看门狗自救）→ canary 验证链 |
| 最新固件 | **rev-C‴**（rev-C″ + 调试腿：UART 115200@1D + USB vendor 0xE0 状态块）：`udp3ii_revc4_dfu.bin`，119808B，w2=3d17942e，SHA256=DDF698FFC391A7BA423C8E0E1DE0230EB1D28C38443D343FF9D14A06B1F80D95。**尚未刷入任何设备（纯待命）**。rev-C″（84C8BB03…）、rev-C′（AD74834E…）、rev-C（9AAE8A1E…）均已废弃勿刷。xsim/Ghidra/复现性四重验证继续有效（看门狗未动） |
| 本仓库 | 分析结论 + 可复现脚本 + 构建产物源码（不含任何原厂二进制） |
| 服务器 | 云构建机（Ubuntu，XTC 15.3.0 完整环境）。**IP/凭据见本地 `LOCAL-ACCESS.md`（不入库）** |
| 下一步 | 见 §10 playbook。第一动作永远是：**机器寄回后验机（枚举+出声），再谈刷写** |

---

## 1. 背景与时间线

2026-12-30 用户拿设备做固件研究。完整时间线：

1. **阶段 I**（12-30~12-31）：Thesycon DFU 通道打通（`dfu_flash.py`），原厂升级镜像回读 119808B（`udp3ii_fw_upload_20261231_212250.bin`，本地 `dump\`），LZ 容器解码，**改机链路实机验证成功**（"JC AUDIT" 单字符串镜像刷入→枚举→出声 44.1kHz——这是 DFU 链路端到端可行的实测证据，也是将来 canary 的模板）。
2. **阶段 II~IV**（12-31~01-01）：双 tile 反汇编审计、音频主循环 0x40dac 定案、E2 CRC 破解、LZ 容量红线（余量 46B）→ 判定"塞洞"路线不可行，转 lib_xua 源码重建。
3. **阶段 V**（01-01）：云服务器构建环境（XTC 15.3.0 + 15 模块）全绿，5 配置 .xe。
4. **阶段 VI**（01-01）：rev-A 构建刷入 → **USB 彻底静默（砖）**。根因：XUD 端口组布在 tile1，而 TQ128 的 tile1 没有这些引脚资源 → XUD PHY 握手死锁 → D+ 上拉不拉起。rev-B 改 tile0 但被对账②发现整组错位（见 §4），未刷。
5. **01-02 对账①②**（送修等待期，纯离线）：从原厂镜像 CRT 端口初始化表 + 反编译逐口提取厂商端口安放，**钉死全部关键引脚**，rev-A/rev-B 的两类错误根除。
6. **01-02 路线 v2 + rev-C**：用户放弃 XTAG（不焊接）→ 设计看门狗自救固件替代"RAM 试运行"保险 → rev-C 构建全绿 + xsim 验证（见 §8）。
7. **现在**：机器在售后。**旧 rev-C** 已过四重验证（§8.2）与复现性终裁；当前 canonical **rev-C‴** 的验证归属见 `notes/verification-matrix.md`（T2 逻辑级可继承；T1/T3/T4/T5 待重跑/待复核）。产物待命；仓库已同步。

---

## 2. 硬件与系统事实表（全部实测/实机验证）

| 项 | 值 | 证据 |
|---|---|---|
| 主控 | XMOS XU216-512-TQ128（XS2-L16A-512 双 tile，500MHz，tile 各 8 核/262144B RAM） | 芯片丝印 + pkg 文件 |
| DAC | ES9038 系列（I2S 输入；I2C 配置线在原厂由 tile1 RPC 机器驱动，bring-up 期可自由运行） | 逆向 |
| Flash | S25FL116K 2MB QSPI（XN 声明 NumPages 8192 × PageSize 256，Sector 4096） | XN + 原 XN 模板 |
| 工厂镜像 | **Gustard 变体**（VID 20B1:3033），从未被写过任何字节——终极回滚锚点 | 阶段 I 双身份发现 |
| 升级镜像 | JC AUDIO 贴牌（**运行时 VID 152A:PID 88E2**，bcdDevice 0x0212；DFU 模式 PID 0xD8E2 族） | pre_flash_baseline.json |
| Boot 链 | ROM → 工厂区（Gustard，内含 stage2 loader）→ 验算升级区 w2 CRC：对 → 跳升级镜像；错 → 回工厂区 | 阶段 I |
| 升级镜像容器 | 119808B：IMAGETAG_13 头 + 引导段 + **块1**（tile0，LZ 流区 0x7E2 起 0x97E4 长，b1 格式 0xBA/0xA9/0xDF token）+ **块2**（tile1，0xA0A0 起 0x131F8 长，b2 格式 0xF6/0xDF/0xDE，dist≤188）；两块解压目标均 0x40000 | 阶段 I/IV |
| w2 CRC | `CRC = ~E2(0xFFFFFFFF, words[0x0C..0x1D334))`，词按 `<I` 读自 **bitrev 解码域** | image_crc.py 实机复验 |
| DFU 协议 | Thesycon 高层 API（TUSBAudio_*，JCAUDIOUsbAudioapi_x64.dll）；revert-factory = 擦升级镜像头扇区+重启 | dfu_flash.py + 阶段 I |

**铁律：本机没有原理图。一切引脚结论的来源是"原厂固件在这块板上怎么用"（阶段 II/III/对账①②的静态证据），这是不需要原理图可达的最高证据等级。**

---

## 3. 证据链总索引（结论 → 文件 → 位置）

| 结论 | 证据文件 | 位置（本机） |
|---|---|---|
| 容器格式/CRC/双 LZ | `notes/firmware_dump_notes.md` 阶段 I~IV | 仓库 + 工作区 dump\ |
| 音频主循环、双 tile 审计 | 同上 阶段 II/III | 同上 |
| **厂商端口安放（对账①）** | 同上 "对账①"节；`analysis/port-audit/audit_vendor_ports.py`、`audit_slots.py` | 仓库 |
| **BCLK/MCLK_IN 定案（对账②）** | 同上 "对账②"节；反编译产物 `.temp\decomp_app1_c/d/e/f.txt` | 工作区 |
| rev-C 构建 | 同上 "阶段 VII"节；`firmware-rev-c/` | 仓库 |
| 看门狗设计与验证 | 本文档 §8 + `notes/watchdog-sim-report.md` | 仓库 |
| 风险登记册 | 同上 "风险注册表"节 | 仓库 |
| 原厂镜像（**不入库**） | `dump\udp3ii_fw_upload_20261231_212250.bin` 等全套 | 工作区 `UDP-3ii_DFU只读探测\dump\` |
| Ghidra 工程 | `D:\Tools\ghproj\UDP3ii`（program：udp3ii_app_40000.bin / udp3ii_app2_40000.bin） | 本机 |

---

## 4. 端口地图（本项目最核心的资产）

### 4.1 厂商固件 tile0 实际安放（= 板上真实走线，对账①②钉死）

| 功能 | 端口 | 证据 |
|---|---|---|
| USB FLAG0 / FLAG1 / FLAG2 | **1E / 1F / 1G** | lib_xud 默认值（xud.h）+ 厂商 CRT 24-init 表槽 3/4/5 |
| USB TX_READYIN / RX_READY / CLK / TX_READYOUT | **1H / 1I / 1J / 1K** | CRT 表槽 10/6/9/11 + lib_xud 默认 |
| USB TXD / RXD | **8A / 8B** | CRT 表槽 7/8 |
| **MCLK_IN（时钟块源）** | **1M** | 0x42254(ConfigAudioPorts)→0x461b4=configure_clock_src_divide(clk, **1M**, divide/2) |
| **BCLK（=DSD_CLK，硬件 clock-output 引脚）** | **1P** | configure_port_clock_output(p_bclk=dp+0x2050=**1P**) |
| **LRCLK（I2S 帧时钟）** | **1N** | ConfigAudioPorts 第 3 参（可空，DSD 时 null）；DSD 时 1N 复用为 DSD_DAC1 |
| **I2S/DSD 数据 D0** | **1O** | p_dac 数组（0x4b3a8=1O / 0x4adc0=1O） |
| MCLK_COUNT（反馈计数） | 16B | CRT 表槽 18（16bit 口），与 216-MC 模板同款 |
| 4-bit 控制 GPIO Bank（板级控制线：阶段 XV 据 ES9038 datasheet 证无硬件模式引脚 → 非 DAC 配置线；指时钟族选择 + DSD 指示） | 4F | 0x40100 = peek/位运算/out 单控制位操作 |
| 4E / 4C | 角色未明（4E 在 CRT 表内） | 待实机 |
| Flash（app 层 libquadflash） | 1B(CS) / 1C(SCLK) / 4E(SIO) | rev-C XN（4E 为厂商 24-init 暗示的备选） |
| PLL_REF | 1A | 模板沿用 |
| **tile1** | **无任何引脚资源**（rev-A 死因）；厂商 tile1 仅 RPC 卫星代码 | pkg 文件 + rev-A 验尸 |

### 4.2 三版 XN 对照（错在哪、改了什么）

| 角色 | rev-A（已砖） | rev-B（未刷） | **rev-C（现行）** |
|---|---|---|---|
| XUD 所在 tile | tile1 ❌（无引脚） | tile0 ✅ | tile0 ✅ |
| FLAG0/1/2 | tile1 1E/1F/1G | 1G/1L/1M ❌ | **1E/1F/1G ✅** |
| USB 握手/数据 7+2 口 | tile1 ❌ | 1H/1I/1J/1K/8A/8B ✅ | 同左 ✅ |
| MCLK_IN | — | 1F ❌ | **1M ✅** |
| BCLK | — | 1E ❌ | **1P ✅** |
| LRCLK | — | 1P ❌ | **1N ✅** |
| 数据 D0 / DSD_DAC0 | — | 1N ❌ | **1O ✅** |
| DSD_DAC1 | — | 1O ❌ | **1N ✅**（与 LRCLK 复用，模式互斥） |
| DSD_CLK | — | 1P ✅ | **1P ✅**（与 BCLK 同口，模式互斥） |
| MCLK_COUNT | — | 1D ❌ | **16B ✅** |
| 看门狗 | 无 | 无 | **有（60s）** |

> rev-B 若刷入的假想后果（对账②推演）：音频时钟块从 USB FLAG1 线取源、XUD FLAG2 被 DAC MCLK 方波喂入、BCLK 打在 FLAG0 线上——USB 与音频互染。rev-C 全部换名对齐。

---

## 5. 环境地图（所有东西在哪）

### 5.1 本机（Windows）
| 路径 | 内容 |
|---|---|
| `C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\` | **主项目区**：脚本（dfu_flash.py/image_crc.py/repack_firmware.py/…）、`dump\`（原厂备份+镜像+笔记）、`baseline\` |
| 同级 `.temp\` | 过程产物（rev-C 流水线脚本、反编译文本、audit 脚本、revc .elf）。**中间产物区，非交付** |
| `D:\Coding\udp3ii-firmware-research\` | 本仓库（git） |
| `D:\Tools\` | PortableGit / gh / ghidra_12.2_PUBLIC / jdk-25.0.5.1+2 / ghscripts（DecompX2.java 等）/ ghproj（Ghidra 工程） |
| `D:\Downloads\Edge\J.C_udp3ii_2.zip` | 原厂驱动/说明书/foobar 包 |

### 5.2 服务器（Ubuntu 2C/2G，IP 见 LOCAL-ACCESS.md）
| 路径 | 内容 |
|---|---|
| `~/udp3ii_build/` | XTC 15.3.0 工具链 + 15 模块 + `src/`（lib_xua/lib_xud/lib_dfu…develop 源码） |
| `~/udp3ii_build/work/app_usb_aud_xk_216_mc/` | 应用源（src/extensions/watchdog.{c,xc}、src/core/{udp3ii.xn,xua_conf.h,user_main.h}、Makefile） |
| `~/udp3ii_build/build216.sh` | **唯一推荐构建入口**（XMOS_MAKE_PATH + xmake -j2） |
| 产物 | `bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe`（其余 4 配置与本设备无关） |

### 5.3 镜像产物（待命三件套）
| 文件 | 位置 | 用途 |
|---|---|---|
| `udp3ii_revc4_dfu.bin` | 工作区 `.temp\` | **rev-C‴ 待刷镜像**（SHA256 见 §0）；旧 rev-C″/rev-C′/rev-C 已废弃 |
| `udp3ii_fw_patchtest_crc.bin` | 工作区 `dump\` | **canary**：原厂镜像仅改 iManufacturer 一串（曾实机验证枚举+出声） |
| `udp3ii_fw_upload_20261231_212250.bin` | 工作区 `dump\` | 原厂升级镜像备份（刷写工具的默认自动恢复源） |

---

## 6. 从零重建 rev-C（命令级流程，全部可复制粘贴）

> 前提：服务器环境已就绪（见 `server/build-server-setup.md`）。以下均在**本机 PowerShell** 执行，`$WS` 为工作空间路径。

```powershell
# ① 服务器构建（产线配方，勿用目标化 xmake——有坑，见 §11-K)
ssh ubuntu@<服务器> 'bash ~/udp3ii_build/build216.sh'
# 产物: work/app_usb_aud_xk_216_mc/bin/2AMxxo2xxxxx/app_usb_aud_xk_216_mc.xe

# ② 拆分 per-tile ELF（脚本: 仓库 firmware-rev-c\build\port_revc.py）
$env:UDP3II_SERVER = "ubuntu@<IP>"    # 真实 IP 见 LOCAL-ACCESS.md（不入库）
python <repo>\firmware-rev-c\build\port_revc.py     # xobjdump --split → 拉回 revc_image_n0c0_2.elf / n0c1_2.elf

# ③ 容器移植 + w2 重算 + 自检（脚本: firmware-rev-c\build\port_revc2.py）
python <repo>\firmware-rev-c\build\port_revc2.py    # 双流压缩(b1/b2)、塞容器、E2 CRC、bitrev、输出 udp3ii_revc_dfu.bin
# 预期输出(rev-C‴): b1: 45604→31811/38884 | b2 回环 OK | w2=3d17942e | magic+引导段 same

# ④ 复现验证（可选，firmware-rev-c\build\port_revc2_rebuild.py）
python <repo>\firmware-rev-c\build\port_revc2_rebuild.py
# 预期: VERDICT: IDENTICAL — SHA256 与 firmware-rev-c/ARTIFACTS.md 登记一致（2027-01-02 已验证通过）
```

源码改动点（若要在新机器重放）：`revc_patch.py`（XN 换名）+ `revc_fix_lrclk.py`（LRCLK 补丁）+ `revc_wd2.sh`（看门狗两文件+user_main.h 注入+构建）。全部在仓库 `firmware-rev-c/build/`；xsim 验证台在 `firmware-rev-c/sim/`；产物指纹登记在 `firmware-rev-c/ARTIFACTS.md`。rev-C′ 的 parity 修复（xua_conf.h：DFU_PID/OUTPUT_VOLUME_CONTROL/BCD_DEVICE/字符串；xua_endpoint0.c：关 BOS）见 `notes/revc-vendor-parity.md`，修后快照 `firmware-rev-c/xua_conf.h`。

**镜像自检锚点（每次必验）**：`raw[:4]==ven[:4]` 且 `raw[0x0C:0x7E2]==ven[0x0C:0x7E2]`（容器头+引导段与原厂逐字节一致）；w1/w2 必然不同（内容 CRC）；0x1D292 后残段允许平移（压缩流尾段，设计内）。

---

## 7. 刷写流程与保险层（首刷 checklist，机器寄回后执行）

**前置条件（全部满足才动手）**：
- [ ] 售后返回的机器验机通过：插 USB → 设备管理器出现 `USB\VID_152A&PID_88E2`，foobar 出声 44.1kHz
- [ ] `dump\udp3ii_fw_upload_20261231_212250.bin` 三副本完好（本机/仓库私存/服务器），SHA256 复核
- [ ] 用户已明确同意刷 rev-C（写明风险与回滚路径）

**保险层（按顺序，L0/L2.5/L6 为 2027-01-02 新增）**：

0. **L0 哈希闸门**（flash_and_watch.ps1 内置）：镜像 SHA256 必须与内置登记表（= `firmware-rev-c/ARTIFACTS.md`）或 `-ExpectedHash` 一致，尺寸必须 119808，否则拒绝刷写——防拿错文件/位腐。
1. **L1 canary 重演**：先刷 `udp3ii_fw_patchtest_crc.bin`（原厂+1 字符串，曾实机验证）：
   `python scripts\dfu_flash.py dump\udp3ii_fw_patchtest_crc.bin --execute --yes`
   → 枚举+出声 = 整条 DFU/容器/boot 链路在修好的机器上仍健康。**失败则停，机器状态与固件无关，找售后**。
2. **L2 监视刷写**：`scripts\flash_and_watch.ps1 -Image udp3ii_revc4_dfu.bin`（2027-01-02 审核整改 B 后：**watcher 先起、覆盖刷写前/中/后**；目标设备 InstanceId 绑定；监视 VID_152A 与 VID_20B1；判读 SUCCESS / FACTORY / CYCLING / WATCHDOG? / UNCLEAR / FAILED；**退出码传播**（0=SUCCESS/FACTORY，非零=失败或待人工确认）；日志落盘；`-SelfTest` 可离线自测判读逻辑）。
   - **L2.5 刷后回读对账**（脚本默认开启，`-NoVerifyDump` 关闭）：dfu_flash.py `--verify-dump` 以 DFU Upload 回读机内镜像比对 SHA256。canary（原厂系）曾实机验证可用（回读可用性以实际为准）；rev-C 视其 DFU server 响应情况尽力而为；**回读失败返回独立非零退出码 3（结果未确认，不再当作成功）；回读不一致 → 退出码 4**。
3. **L3 固件看门狗**（已在 rev-C 内，**仅覆盖开机 60s 窗口**）：60s 无 host configured → 擦升级镜像头扇区 → PLL 复位 → 落工厂区 → 原厂固件复活。configured 后看门狗任务 return（单向解除，永不干预）→ 之后的应用死机不在保护范围（C1 归不可恢复类，见 `notes/risk-register.md`）。见 §8。
4. **L4 主机侧兜底**：`python scripts\dfu_flash.py --revert-factory --execute --yes`（原厂固件活着时的软恢复通道；**必须带 `--execute`**，否则被拒）。
5. **L5 终极回滚（条件项，非保证）**：工厂区 Gustard 区从未被本流程擦写；2026-12-31 曾观察到一次坏头→回工厂区启动。实际可回性取决于 boot loader 扇区扫描行为、工厂区完好、擦除/复位生效——均为条件或待验证项（见 §8.3 与 `notes/verification-matrix.md`）。
6. **L6 离线救援（物理级，建议机器寄回前就备好件）**：CH341A 编程器 + SOIC8 测试夹（约 ¥30-60）——唯一覆盖深砖场景（升级镜像 CRC 有效 + USB 层死 + flash 擦不动，即 CYCLING 判读形态）的手段；需开盖夹 flash 芯片。

**刷写日纪律**：台式机/交流电、系统不睡眠、设备直插主机口、刷写期间不动 USB；**一次失败即停看日志，不连续重试**（dfu_flash.py 已改为**默认不自动恢复**，须显式 `--auto-recover` 才会刷回原厂 dump；`--verify-dump` 回读失败返回 3 = 结果未确认，需人工判读）。

**刷后三种结局的判读表**：
| 现象 | 结论 | 动作 |
|---|---|---|
| ≤5s 枚举出新设备，保持 | rev-C 成功 | usbview 抓描述符存档；进 bring-up |
| t≈60-75s 设备消失/重枚举回原厂 | 看门狗触发（rev-C USB 层失败） | 保 `.log`；按 §4 复核 XN；迭代 rev-D |
| 152A 消失后 VID_20B1 出现 | 看门狗触发并落 Gustard 工厂区（确认） | 同上；如需继续 DFU 可设 `UDP3II_API=gust` |
| 设备以 ~60s 周期反复消失/重现 | CYCLING：复位循环（擦除失败或持续无 host），深砖特征 | 断电重上电一次；循环依旧 → L6 离线救援或再送修 |
| 长期无变化 | 未刷入或早死 | 看 dfu 输出；插拔重试一次；再失败走 L4 |

---

## 8. 看门狗（rev-C 核心保险）设计与验证

### 8.1 设计
- **信号**：`UserHostActive(1)`（lib_xua weak 钩子，XUA_Endpoint0 在 `USB_SET_CONFIGURATION && wValue==1` 时调用 = 主机已配置设备）→ 置 `g_wd_host_configured`（C 侧 volatile）
- **任务**：`USER_MAIN_CORES` 注入 tile0，6×10s 轮询；任一轮读到 flag=1 → 静默退出（单向解除，之后永不干预）
- **⚠ 覆盖边界（审核 P0-2a，2027-01-02 更正）**：本设计是**开机看门狗**——只保护「上电后 60s 内未 configured」的失败（A 类）；主机 configured 之后的应用死机（C1）**没有**自动出口 → C1 不在可恢复类。
- **⚙ 已知缺陷（审核 P0-2b/c，未修，排 rev-D）**：`flash_init()` 失败 → 擦除函数直接 return → 调用方仍执行 `wd_reset_device()`（`watchdog.xc:24-25 → :58`）；`while(flash_erase_sector_async(ss) == DFU_FLASH_BUSY);` 轮询结束后**未检查终态**（`watchdog.xc:28-29`）。
- **救援**（60s 无 host）：
  1. `flash_init()` → `flash_erase_sector_async(sector_size)`（= lib_dfu `action_revert_factory` 的逐行复刻：内部 `fl_startImageReplace` **只擦现有升级镜像自身扇区，工厂区永不触碰**）
  2. `read/write_sswitch_reg(6)` PLL 复位（厂商 xuduser 同款复位序列）→ 重启落工厂区
- **误触发最坏代价**：按设计回到原厂固件（预期可恢复；实机行为待验证，不做保证）。与"播放中触发"互斥（播放时必为 configured）。

### 8.2 验证记录（2027-01-02，四重证据链，全部通过）——⚠ 针对**旧 rev-C**（9AAE8A1E…）；rev-C‴ 的验证归属见 `notes/verification-matrix.md`（T1/T3/T4/T5 待重跑）
完整日志与证据：`notes/watchdog-sim-report.md`
- **T1 集成（xsim 全量）**：完整 rev-C .xe 指令级仿真，看门狗任务打印 "task started" → par 注入+启动成立；短窗口变体（0.15s 窗口）推进至 tick 序列
- **T2 逻辑（独立仿真 wd2）**：A 无主机 → tick×3 → RESCUE → erase 轮询完成 → **PLL 写入即刻节点复位**（xsim 将 sswitch reg6 写建模为真实复位：日志 5 轮循环重演，"PLL reset written"打印未及出现）；B 主机早置位 → disarmed → 程序干净退出 rc=0
- **T3 静态（Ghidra）**：canonical ELF 符号 WatchdogTask@0x41478、launcher `__main__main_tile_0_task_WatchdogTask_0`@0x41810（tile0 注入直接证据）、`g_wd_host_configured`@0x4d27c；反编译与源码逐句对应（6×10s、flash erase 轮询、sswitch(6) 掩码 0x7FFFFFFF、复位后死循环）
- **T4 复现性**：产线全量重建（watchdog.xc 恢复 md5 ccf9199d 后）→ 同一移植流水线 → DFU bin **SHA256 逐位一致**（0/119808 字节差，w2=86ec4b09）
- **不可仿真项（如实声明）**：flash 芯片真实擦除、USB 主机真实枚举——留给实机 L1/L2 验证

### 8.3 已知盲区（残余风险全景，2027-01-02 更新）
1. **crt0 级死机**（看门狗未及调度）：rev-C 看门狗与 XUD 同在 `main par` 并行调度、独立核——rev-A 型 XUD 握手死锁**不会**饿死看门狗；残余窗口仅 crt0/全局初始化（毫秒级、纯 stock 代码）。该场景镜像 CRC 仍有效 → 每次启动进坏镜像 → 唯一兜底是 L6 离线救援。概率：极低。
2. **擦除失败 + USB 层死组合**：看门狗 60s 复位但 flash 擦不动（镜像 CRC 始终有效）→ 设备 ~60s 周期复位循环 = flash_and_watch.ps1 的 CYCLING 判读。boot 每次都读 flash 且过 CRC（读通路必通），擦不动只可能是写保护/硬件故障 → 概率极低；发生即深砖，走 L6。
3. 主机只供电不配置（纯充电口/部分集线器）60s 触发救援回原厂——设计内保守行为，非故障。
4. **configured 后的应用死机（审核 P0-2a 后新增）**：看门狗任务在 configured 时已 return，无心跳/超时监控 → 运行中挂死无自愈（C1 → 不可恢复类）。复核 DIFF：`watchdog.xc:53-54`；归 rev-D 设计项（v2 若加全程驻留/心跳）。
5. **`flash_init` 失败/擦除终态未检查（审核 P0-2b/c）**：错误分支仅复位重试（复位循环），无重试计数/日志/终态判定；排 rev-D。

---

## 9. 风险登记册（路线 v2 版，节选）

| 编号 | 风险 | 概率→后果 | 预案 |
|---|---|---|---|
| F1 | 时钟树毛刺（无声/沙声/左右反） | M→M | 1kHz 正弦+示波器逐口量（1P 方波/1M 高频/1N 帧）；先查 4F GPIO |
| F2 | rev-C 不枚举 | L→H | 看门狗自动落工厂区；按 §4 复核端口表迭代 |
| F7/11 | 描述符/驱动层 | M→L | usbview/Wireshark USB 对照厂商；ID 贴 152A 族 |
| F8 | EP0 vendor 注入破坏标准请求 | M→H | 注入点放分支链尾；RAM…（路线 v2 改为：canary 链+看门狗兜底） |
| F9 | DSP 超时 underrun | M→M | 先零延迟 word 运算后 PEQ |
| F12 | DAC 无 I2C 配置静默 | M→M | ES9038 自由运行；出声后辨 4C/4F 归属 |
| F13 | dump 损失 | L→H | 三副本+每次刷前 SHA256 |

完整版（13 项）见 `notes/firmware_dump_notes.md` "风险注册表"节。

---

## 10. 下一步 playbook（机器寄回后）

```
P1 验机（枚举+出声）→ dump 复核 → [用户决策点：上/不上自制固件]
P2 L1 canary → L2 监视刷 rev-C → 判读
   ├─ SUCCESS → P3 bring-up：1kHz 正弦、示波器、逐档采样率/DSD、usbview 存档
   └─ WATCHDOG → 复核端口表（§4 已是厂商铁证，出错概率集中在构建配置层）→ rev-D
P4 功能开发（严格顺序，每步独立验证）：描述符身份(✓rev-C′) → EP0 vendor(✓rev-C‴ 0xE0) → DAC 域命令族(滤波/音量) → DSP(0x40dac 挂点) → 面板 RPC → 输入源切换(SPDIF RX)
P4 里程碑 M-UI（电脑控台机）与功能移植全景（参考 JC 产品线）见 notes/feature-porting-roadmap.md
```

**每步动手前问：最坏是不是砖？** 是 → 确认 L5 兜底在手；否 → 直接做。

---

## 11. 操作陷阱清单（血泪坑，逐条读过能省半天）

| # | 坑 | 规避 |
|---|---|---|
| A | PowerShell 5.1 下 `.ps1` 含中文必须 **UTF-8 带 BOM** | 写后立即 `[IO.File]::WriteAllText($p,$t,[Text.UTF8Encoding]::new($true))` |
| B | `ssh "…grep a\|b…"` 双引号内 `|` `(` 被本地 PS/远端 bash 双重吞 | 远端复杂命令一律 **base64 传输**（`echo $b64 \| base64 -d > /tmp/x.sh && bash /tmp/x.sh`） |
| C | `python -c` 内嵌多行在 PS 易错 | 写 `.py` 文件再执行 |
| D | 管道 `… \| tail` 掩盖真实退出码 | 远端脚本内 `set -o pipefail` 或不用管道 |
| E | ssh 后台 `&` 仍挂住本地 | `nohup … > /tmp/x.out 2>&1 &` 且输出全重定向 |
| F | XMOS 构建必须 `XMOS_MAKE_PATH=$TC` + `source SetEnv` | **只用 build216.sh**，别手写 xmake |
| G | 目标化 `xmake bin/…/x.xe` 在脏状态会怪失败 | 同上，全量 xmake -j2 |
| H | `xcc` 单文件仿真需 target：用 `xobjdump --split` 产出的 `platform_def.xn` | 仓库 `analysis/` 有例 |
| I | XC 禁止 `volatile` 普通全局（拆 .c/.xc）；禁止 `par` 分支内 `return`（用 flag+break） | watchdog.c/.xc 即范例 |
| J | xc 全局跨任务读写：用 `asm("ldw/stw %0, dp[sym]")`（xuduser.xc 同款） | 同上 |
| K | Ghidra headless：`-process` 复用工程 + `-postScript DecompX2.java <out> <addr…>`；JDK 用 D:\Tools\jdk-25.0.5.1+2 | `.temp\run_decomp_*.ps1` 即模板 |
| L | xsim 全量 app 实测仅 ~0.12–0.6Mcycles/s；打印实时流出（非退出才刷，旧"丢打印"判断已修正） | 独立逻辑仿真+短窗口变体；全量用 `--max-cycles` 让其自然退出 |
| M | Ghidra 地址无 `0x` 前缀清单（`000406c8`）与正则注意 | audit 脚本已处理 |
| N | 并发跑两个 xmake 写同一 `.build` → `xs3_memcpy.S.pca.xml.decouple` 损坏（rc=2） | 串行构建；失败先 `ps` 查残留进程再重试 |
| O | `xcc` 单文件仿真报 XN11099 包无法解析 | 先 `cd toolchain && . ./SetEnv`（设 XPATH），别信"换封装名"偏方 |

---

## 12. 未决问题与观察项

1. 4E/4C 的确切角色（4F 已定=控制 GPIO bank）——出声后用示波器/逻辑分析仪分辨，或反编译 0x47xxx flash 簇。
   - 2027-01-02 补充（notes 阶段 XI）：TQ128 tile1 实有引脚 1A–1D/1L–1P/4A–4F/8A–8D（只缺 1E–1K）；app2 初始化 1P/1N（=SPDIF RX 线程 0x40126）+ 4A/4B/4E（句柄 dp[0x377..379] 只有 init/disable，消费者未定位）。阶段 III「0x416e2/0x4175e = DAC I2C master」条已证伪（实为通道协议分发器）。
2. tile1 的 RPC/面板机器细节（未来接管面板功能时需深挖 app2）。
3. rev-C 看门狗早死盲区（§8.3）。
4. **仓库历史中的服务器 IP 泄露（已解决）**：旧 commit 的 notes 含 IP；用户拍板选 `git filter-repo` 重写历史 + force push——6 个 commit 全换新 hash，全历史 IP 扫描零残留（2027-01-02）。旧 commit 在 GitHub 缓存中可能短期仍可按 SHA 直链访问（暴露窗口约 1 天、仅 IP+用户名、SSH 为密钥认证）；要彻底清除可联系 GitHub support。
5. Thesycon 驱动对新 bcdDevice 的行为（描述符身份阶段验证）。
6. **rev-C′ parity 修复（已处理，2027-01-02）**：rev-C 的 DFU 态 PID=0x58E2 不匹配驱动 INF 等 10 项差异已修 → rev-C′（`udp3ii_revc2_dfu.bin`，w2=a6e9c3f7，SHA256=AD74834E…）。修 4 处：DFU_PID→PID_AUDIO_2、OUTPUT_VOLUME_CONTROL 0、BCD_DEVICE 0x0212、关 BOS/MSOS + 字符串对齐；快照 `firmware-rev-c/xua_conf.h`。遗留到 rev-D 的功能 parity：DSD altset、32bit、768k。
7. **4F 家族选择位（已修，rev-C″，2027-01-02）**：vendor 在采样率/模式钩子（0x40aa4 = lib_xua `AudioHwConfig()` 的对应物）里翻 PORT_4F：bit0=44.1 族 / bit1=48 族 / bit3=DSD。rev-C″ 已加 XN `PORT_4F_CTRL` + `hwctrl.xc` 覆写 AudioHwConfig 复刻（`firmware-rev-c/hwctrl.xc`）→ `udp3ii_revc3_dfu.bin`（w2=8462ee4c）。详见 notes 阶段 XI 续 / XII。
8. **P4 前置（EP0 vendor 注入图谱，notes 阶段 XIII）**：lib_xua 自带 `VendorRequests()` weak 钩子（xua_endpoint0.c:916，默认 STALL）+ `VENDOR_REQUESTS_PARAMS` + 官方样例 `tests/.../test_dfu/src/vendorrequests.c`——P4 只需覆写该钩子，无需改厂商 blob；rev-C″ 未覆写（行为=默认 STALL）。
9. **调试腿（rev-C‴，2027-01-02）**：① UART TX 115200 8N1 @ PORT_UART_TX (XS1_PORT_1D, pin X0D11, 无别名, vendor 未用)，`dbg.xc` DebugLoggerTask 每 200ms 轮询、状态变化打一行 `SR= D= HW= F= H= W=`；② USB vendor request **0xE0**（bmRequestType 0xC0 D2H vendor device）返回 32B 状态块（magic 'RC3D'、samfreq、dsdmode、hwcount、reg4f、hostconfigured、wdticks），其余仍 STALL；dbg.c 覆写 VendorRequests；③ watchdog 每 tick 写 g_dbg_wdticks；④ 主机工具 `scripts/dbg_status.py`。
10. **功能移植路线图（2027-01-02 新增，参考 JC 产品线）**：详见 `notes/feature-porting-roadmap.md`。要点：同轴/光纤输入集成（vendor tile1 本就是 SPDIF RX，lib_xua 原生支持——高可行/大工程，rev-E）；DAC 滤波器命令化（4F bit2 疑似滤波档，待实机定论，rev-D）；PEQ/三档音色（tile1 资源余量大、tile0 流区 ~7KB 约束段数，rev-E）；768k/DSD512（rev-D 实验项，XS2 USB 路径存疑）；一机四用（FU 软音量+输出策略）；**电脑控台机正式立项为 P4 里程碑 M-UI**（手机/电脑当遥控，替代本机无遥控痛点）；不移植：红外遥控（无 IR 硬件）、蓝牙（无模块证据）。实机验收日顺带 4 项前置实验（roadmap §五）。
11. **阶段 XV 等待期离线研究（2027-01-02，`notes/offline-research-XV.md`）**：A ES9038Q2M/PRO datasheet 证无硬件模式引脚 → 4F 非 DAC 配置线（板级：时钟族 + DSD 指示），F2 滤波路径改道（面板 MCU I2C → 面板 RPC）；B DSP 桩构建实测 biquad 级联仅 +320B 原始 / +247B b1（余量→6826B）→ 代码空间不紧，瓶颈在 MIPS/RAM；C 0x4175e 通道协议 opcode 清单（0x00–0x22/0x30/0x40–42/0x51–52/0x70，req dp+0xed0/resp dp+0xecc，应答 byte3|=0x80）；D lib_xua SPDIF RX 开关现成但 PORT_SPDIF_IN 须在 XUD tile（=tile0；vendor 在 tile1）且需 CS2100 同步、上限 192k；E 0x41544 init 体仅 setc/setclk（4A/4B/4E 无 I2C 位敲→遗留端口）；F lib_xua 支持率上限 384k → 768k 非改宏可得；G 0xE1/0xE2 预览构建通过（.xe md5 ee2fcbfd…，tile0 +462B，/tmp/revd_preview_0xe1.xe），源码已还原、loadable 镜像逐字节同 canonical。
12. **阶段 XVI 离线研究（2027-01-02，`notes/offline-research-XVI.md`）**：①tile0 侧 RPC 调用者定位——app1 0x41ae0（param_6 通道）与 0x4022e 为 app2 0x4175e 分发器对端，已见 opcode 0/1/2/3/4/8（1=写值、3=读回、0=读、2/4/8=率/模式类）；②4C 0x44a6c/0x44a88 与 4A/4B/4E 同构死代码，CRT 24-init 表 22 槽全清无余槽（17 口+5 时钟资源）→ DAC I2C 线不在 CRT 名单；③DSP 资源账：tile0 6/8 线程、RAM 55008/262144；192k 每样本 2604 槽 → 8 段×2ch≈6-9% OK，32 段需独立线程/tile1；④PEQ 定点原型 SNR 126.5dB(8段)/118.7dB(32段)（analysis/dsp/peq_proto.py + firmware-rev-d-preview/peq_dsp.c）；⑤dbg_status.py 加 --write（0xE1）→0xE2 回读，DLL 有 ClassVendorRequestOut 导出；⑥工厂区 4F 对比无 dump 不可做（关闭）。
13. **阶段 XVII 剩余五项（2027-01-02，`notes/offline-research-XVII.md`）**：①tile1 服务语义=UAC2 时钟控制面代理：entity ID 0x28=CLOCK_SELECTOR/0x29=CLOCK_SOURCE/0x2a-0x2b，opcode 0/1/3/4 对应 —— 不是音量/滤波（F2 不走此 RPC）＋app2 0x4020a 用 opcode 0x52 推事件（协议双向）；②SPDIF RX 线程 0x40126→0x41208 从通道读 (rate,v) → ratio=v/(rate<<8)∈{1,2,4} → 分派 0x407a0/0x40a28/0x40d70（位级 SPDIF 解码，crc32+outpw）；③F1 施工图（tile1 自建 SPDIF RX，lib_xua 内置开关不可用因 port 须在 tile0）；④768k 补丁点：MAX_FREQ 倍增表+packet_sizes/xud_conf 守卫+时钟 512fs 不现实（最大风险）；⑤INF 只匹配 VID/PID（bcdDevice 无关）＋`notes/acceptance-day-cheatsheet.md` 验收日速查。
14. **风险决策与阶段 XVIII 降险研究（2027-01-02，`notes/offline-research-XVIII.md`）**：用户决策——**不购 CH341A/XTAG，接受 C（极早静默）+ D（硬件级）残余送修风险**，转降险研究路线。R1 引导段（dec 0x0C–0x7AC，`boot_seg.bin`，Ghidra xCORE:LE:32:XS2）反编译：0x40 主入口 → QSPI 初始化（0x114）→ 0x168 节点表遍历（0x20B/节点，段拷贝+启动）→ 0x300 段拷贝执行器 → 0x698/0x724 跨节点启动 token（setd 0xc20c、setps 0x20b）；**无镜像级 fallback 分支**。XTC 手册确认 flash 布局：factory+upgrade 镜像按扇区对齐、boot loader 逐扇区扫描（--image-search-sector）→ 历史谜团解开（头坏→扫描跳过→Gustard 复活；头好应用死→无回退→静默）→ **看门狗 v1 自愈终点 = 工厂区 Gustard（L2 的 FACTORY 双 VID 判据即此路径）**；R2 看门狗 v2（只擦 sector0，自愈时间缩 ~30 倍、断电窗口缩 ~30 倍）设计定案、排 rev-D、不动 canonical。C 类残余概率收窄至「CRT/极早死亡」薄层（xsim 已证应用可完整启动）。
15. **首刷 rev-C‴ 风险场景登记（2027-01-02，`notes/risk-register.md`）**：~~v1 主观贝叶斯点估计 + 90% 区间（不砖类合计 97%/砖类 3%、首刷后单次 ≈0.5%）~~ —— **2027-01-02 外部审核后已撤回**（样本 n=1 无法校准、汇总笔误、C1 归类错误）。v2 为定性登记：可恢复类 = S 完全成功 / S′ 枚举有缺陷 / A 主机不配置 / B DFU 失败（出口=看门狗自愈→工厂区 Gustard 重刷，或 0xE0+UART 诊断后 rev-D 修）；不可恢复类 = **C1 应用中期死亡（configured 之后，看门狗已 return）** / C2 CRT 极早死 / D 硬件级（送修，用户已接受）。附验收日现象→场景→动作判读表与敏感性（哪些假设一变结论就变）。
16. **外部审核（GPT6LUNA）记录与核实（2027-01-02，`notes/audit-review-20270102.md`）**：审核对象=本日交接包；9 项发现（P0×5：风险数字未校准 + 32%/97% 汇总矛盾；看门狗 configured 后退出致 C1 表述不成立 + flash_init 失败仍复位 + 擦除终态未检查；工厂回退表述过强；监视同步阻塞 + VID 过宽 + 退出码不传播；速查 §6 缺 `--execute` + 自动恢复 2 次冲突 + 回读失败仍成功。P1×4：T5 属旧 rev-C 缺版本×验证矩阵；包内路径失效 + 绝对路径；敏感材料隔离/历史核查；推断标注 + DSP 估算）。核实：**7 成立 / 2 部分成立 / 0 不成立 → 需要整改**；用户选 **A+B（文档级 + 脚本级，不动固件/不改 canonical 哈希）**；C 固件级（P0-2b/c）排 rev-D。详见该 note §4/§4b。
17. **审核整改 A+B 落地（2027-01-02）**：①`notes/risk-register.md` 重写 v2（删概率数字→定性；C1 归不可恢复；已知缺陷+未知项+敏感性）；README/HANDOVER §7/§8/§12.15 同步；速查 §6 补 `--execute`；新增 `notes/verification-matrix.md`（T1–T5 属旧 rev-C；rev-C‴ 待重跑 T1/T3/T4/T5）；XVI/XVII/roadmap 证据等级注。②`scripts/flash_and_watch.ps1` 重写（watcher 先行+目标绑定+退出码+`-SelfTest` 9/9）；`dfu_flash.py`（默认不自动恢复、回读失败退出码 3、`--paths` 自检、`UDP3II_DUMP` 路径解析）；`port_revc*.py` 改 `UDP3II_WORKSPACE`；新增 `scripts/README.md` 依赖清单。③r2 交接包（含凭据版 + 脱敏可分享版）。**固件与 canonical 未动**（DDF698FF…）。
18. **外部审核第二轮（GPT6LUNA r2，2027-01-02，`notes/audit-review-r2-20270102.md`）**：审核对象=r2 可分享包；P0×4（监视误报：SUCCESS 遍历全 152A / FACTORY 遇任意 20B1 即返回 / 未绑定也算成功 / python 索引 0 未绑目标；dfu 3 被压成 FLASH_FAILED/2；超时只设 99 无 PID 状态；分享包 .git 残留 host blob）+ P1×3（复现基准仍是旧 rev-C + 旧 w2 + MISMATCH 不退非零；保证性措辞残留！四重验证全过/永远可回/不变砖/必然可回读/闭环确认；缺固件缺陷停止条件）。核实：全部成立 → 已按 **A+B** 整改（r3）：flash_and_watch v3（ContainerId 身份/目标绑定/退出码分相/超时未知/-WatchOnly/-SelfTest 18 用例）、dfu_flash（GetDeviceProperties 枚举 + --target-serial/--list-devices/回读不一致=4）、udp3ii_paths + 复现基准参数化、文档去保证措辞、risk-register §六停止条件、r3 可分享包无 .git 并复扫（IP/密码/私钥 0 命中）。**固件仍未动**（canonical 不变）。

---

## 13. 词汇表

- **CRT 24-init 表**：原厂 app1 的 crt0 端口初始化表（cp[0x108]@0x4aae8，24 槽@0x4cbb0），每槽一个 (宽度<<16)|(序号<<8) 端口字 —— 端口安放的直接证据
- **b1/b2 流**：容器块1/块2 的 LZ 压缩流（tile0/tile1 镜像）
- **w1/w2**：容器头部 CRC 字段（w2=内容 CRC，算法见 §2）
- **canary**：原厂镜像+微小无害改动的验证镜像
- **看门狗自救**：60s 无 host configured → 擦升级镜像 → 复位落工厂区
- **路线 v2**：免 XTAG 的"售后修复+DFU+看门狗"方案

---

*本文档由研究过程的全部对话与档案蒸馏而成。若有与 `notes/firmware_dump_notes.md` 冲突之处，以 notes 为准（它是原始记录）。*
