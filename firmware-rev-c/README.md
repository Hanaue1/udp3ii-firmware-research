# firmware-rev-c — UDP-3ii 自研固件 rev-C（厂商对齐版 + 60s 看门狗）

> 状态：**已交付、未刷写**（纯待命镜像，指纹见 `ARTIFACTS.md`）
> 生成：2027-01-02 · 端口依据：对账①②（`notes/firmware_dump_notes.md`）

## rev-C 是什么

- 基于 lib_xua 开源栈（`app_usb_aud_xk_216_mc` 配置）重建的自研固件；
- XN 端口表与原厂固件**逐口一致**（对账①②钉死的厂商 CRT 24-init 表 + 反编译同型匹配）：
  USB FLAG0/1/2=1E/1F/1G、握手 1H/1I/1J/1K、数据 8A/8B、MCLK_IN=1M、BCLK/DSD_CLK=1P、
  LRCLK/DSD_DAC1=1N、I2S 数据/DSD_DAC0=1O、MCLK_COUNT=16B、flash 1B/1C/4E；
- 新增 **60s 开机看门狗**：USB 若 60s 内未进入 configured 状态 →
  复刻 lib_dfu `action_revert_factory` 擦除升级镜像头扇区（**工厂区永不触碰**）→
  PLL 复位重启 → 落 Gustard 工厂区，原厂固件自恢复（不变砖）；
- 三重验证已通过：xsim 行为仿真（独立逻辑 A/B + 全量短窗口）、Ghidra 静态反编译逐句对应、
  构建复现 SHA256 逐位一致 —— 完整报告见 `notes/watchdog-sim-report.md`。

## 源文件清单（与服务器产线逐字节一致）

| 文件 | md5 | 说明 |
|---|---|---|
| `udp3ii.xn` | 48004d4beed3a089a908f9b6b5c048b8 | XN 板文件（21 行端口对齐，rev-C 终版）。**rev-C″ 更新**：+`PORT_4F_CTRL`（tile0）→ md5 变为 d9fe94630e4c74099caa141ac0032664 |
| `user_main.h` | 401bef7e378f37111b254fbd23481cb1 | USER_MAIN_CORES 尾部注入 WatchdogTask |
| `watchdog.c` | b519ed57dd68df683f2729de128dd174 | `g_wd_host_configured` + `UserHostActive`（C 侧，覆盖 lib_xua weak 钩子） |
| `watchdog.xc` | ccf9199d328d92d98b48ca9c04a9e203 | 看门狗任务（产线版，60s 窗口，asm ldw 读 flag） |
| `hwctrl.xc` | 43f9986288797356307f839a2647493c | **rev-C″**：AudioHwConfig 覆写 → PORT_4F（bit0=44.1 族 / bit1=48 族 / bit3=DSD） |

## 目录

- `build/` —— 构建/移植流水线：
  `revc_patch.py`（XN 换名，对账②修正表）→ `revc_fix_lrclk.py`（LRCLK 补丁）→
  `revc_wd2.sh`（看门狗两文件 + user_main.h 注入 + 服务器构建）→
  `port_revc.py`（xobjdump 拆分 + 拉回 ELF）→ `port_revc2.py`（双流压缩塞容器 + w2 重算 + 自检）→
  `port_revc2_rebuild.py`（复现验证：rebuild → 流水线 → 与 canonical SHA256 对比）
- `sim/` —— xsim 验证台：`wd_sim_v3.sh`（三组用例主脚本）、`wd_logic2.sh`（独立逻辑快速用例）

## 从零重建

命令级流程见 `HANDOVER.md` §6（可复制粘贴）。预期输出（rev-C′）：
`b1: 44372→30885/38884`、`b2 回环 OK`、`w2=a6e9c3f7`、
`SHA256=AD74834E81607E50D60E377FBB7449CA2E630583EA3209A870B70AE3431C2E72`（与 `ARTIFACTS.md` 登记一致）。

> 注意：`port_revc.py` / `port_revc2_rebuild.py` 的服务器地址用环境变量
> `UDP3II_SERVER`（真实 IP 见本地 `LOCAL-ACCESS.md`，不入库）。

## rev-C′（2027-01-02 parity 修复后，当前 canonical）

在 rev-C 基础上按 `notes/revc-vendor-parity.md` 修复 USB 描述符对齐（**不动 watchdog / XN**）：

- `xua_conf.h`（快照见本目录，md5 `e50baf60d0445a646f3356e8095ec47e`）：
  `DFU_PID → PID_AUDIO_2`（DFU 态 PID=0x88E2，匹配 J.C 驱动 INF 唯一硬件 ID）、
  `OUTPUT_VOLUME_CONTROL 0`（去 Feature Unit）、
  `#undef` 后 `BCD_DEVICE_J/M/N = 0x02/0x1/0x2`（`work/shared/version.h` 里预定义 0x0920，必须 undef）、
  `VENDOR_STR "JC AUDIO"`、`PRODUCT_STR_A2 "JC USB Audio 2.0"`
- `lib_xua/src/core/endpoint0/xua_endpoint0.c`：`_XUA_ENABLE_BOS_DESC` 的 `#if XUA_DFU_EN` 分支 `(1)→(0)`（关 BOS/MSOS，bcdUSB 回 0x0200；该开关在源码里硬编码，只能改 .c）
- 结果：`udp3ii_revc2_dfu.bin` 119808B，w2=`a6e9c3f7`，SHA256=`AD74834E81607E50D60E377FBB7449CA2E630583EA3209A870B70AE3431C2E72`；tile0 44372→b1 30885/38884
- 旧 rev-C（9AAE8A1E…）已废弃勿刷；见 ARTIFACTS.md

## rev-C″（2027-01-02 4F 家族选择修复后，当前 canonical）

在 rev-C′ 基础上按 `notes` 阶段 XI 续（0x40aa4 钩子反编译）补齐 **PORT_4F 控制位**：

- `udp3ii.xn`：tile0 加 `<Port Location="XS1_PORT_4F" Name="PORT_4F_CTRL"/>`（与 16B 的 MCLK_COUNT 同脚别名——xcommon 构建无报错，与厂商同用两者的情形一致）
- `hwctrl.xc`（新）：覆写 lib_xua weak 钩子 `AudioHwConfig(samFreq, mClk, dsdMode, …)`（xua_audiohub.xc:929 每次采样率/模式变化调用 = vendor 0x40aa4 对应物）：
  `fam44 = (45158400 % samFreq == 0)`（vendor「44100<<10 能被当前率整除」判族）；`bit0=fam44, bit1=!fam44, bit3=(dsdMode==1||2)`；`peek(p_4f)` 读-改-写
- 结果：`udp3ii_revc3_dfu.bin` 119808B，w2=`8462ee4c`，SHA256=`84C8BB03BF647BAC6FB6640E0FAB7919F117786AA00E59FAAA5E207164B020E2`；tile0 44568→b1 31004/38884
- rev-C′（AD74834E…）已废弃勿刷
