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
| `udp3ii.xn` | 48004d4beed3a089a908f9b6b5c048b8 | XN 板文件（21 行端口对齐，rev-C 终版） |
| `user_main.h` | 401bef7e378f37111b254fbd23481cb1 | USER_MAIN_CORES 尾部注入 WatchdogTask |
| `watchdog.c` | b519ed57dd68df683f2729de128dd174 | `g_wd_host_configured` + `UserHostActive`（C 侧，覆盖 lib_xua weak 钩子） |
| `watchdog.xc` | ccf9199d328d92d98b48ca9c04a9e203 | 看门狗任务（产线版，60s 窗口，asm ldw 读 flag） |

## 目录

- `build/` —— 构建/移植流水线：
  `revc_patch.py`（XN 换名，对账②修正表）→ `revc_fix_lrclk.py`（LRCLK 补丁）→
  `revc_wd2.sh`（看门狗两文件 + user_main.h 注入 + 服务器构建）→
  `port_revc.py`（xobjdump 拆分 + 拉回 ELF）→ `port_revc2.py`（双流压缩塞容器 + w2 重算 + 自检）→
  `port_revc2_rebuild.py`（复现验证：rebuild → 流水线 → 与 canonical SHA256 对比）
- `sim/` —— xsim 验证台：`wd_sim_v3.sh`（三组用例主脚本）、`wd_logic2.sh`（独立逻辑快速用例）

## 从零重建

命令级流程见 `HANDOVER.md` §6（可复制粘贴）。预期输出：
`b1: 45628→31625/38884`、`b2 回环 OK`、`w2=86ec4b09`、
`SHA256=9AAE8A1E4502B04FCC2B447207E7D1C078BDBD94C7283544BE5AAA0E9CE49E8B`（与 `ARTIFACTS.md` 登记一致）。

> 注意：`port_revc.py` / `port_revc2_rebuild.py` 的服务器地址用环境变量
> `UDP3II_SERVER`（真实 IP 见本地 `LOCAL-ACCESS.md`，不入库）。
