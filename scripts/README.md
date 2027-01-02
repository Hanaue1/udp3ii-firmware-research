# scripts/ 主机侧工具与依赖清单（2027-01-02 审核整改版）

| 脚本 | 用途 | 依赖 |
|---|---|---|
| `dfu_flash.py` | DFU 刷写 / 回读回对 / 回滚出厂（Thesycon 高层 API） | Windows + JC AUDIO 驱动 DLL；原厂 dump（见下）；Python 3.12+（仅标准库） |
| `flash_and_watch.ps1` | 首刷监视器：watcher 先行 + 目标绑定 + 判读 + 退出码 | PowerShell 5.1+；`-SelfTest` 可离线自测判读 |
| `dbg_status.py` | 读 0xE0 状态块 / 0xE1 写 + 0xE2 读回 | Windows + DLL |
| `image_crc.py` / `repack_firmware.py` / `step1_verify.py` / `probe_baseline.py` / `compress_b2.py` | 镜像 E2 CRC / LZ 容器重打包 / 回读对账 / USB 只读探测 | 纯标准库 |

## 环境变量

| 变量 | 含义 |
|---|---|
| `UDP3II_DUMP` | dump 目录（含 `udp3ii_fw_upload_20261231_212250.bin`）；不设则自动按相对目录找（同目录 dump/、交接包 `early_dfu_probe/dump/`、向上搜索） |
| `UDP3II_SERVER` | SSH 目标（构建服务器，真实地址见本地 `LOCAL-ACCESS.md`） |
| `UDP3II_WORKSPACE` | 工作空间根目录（含 `.temp` 与 `UDP-3ii_DFU只读探测`）—— `firmware-rev-c/build/port_revc*.py` 用 |
| `UDP3II_API` / `UDP3II_API_DLL` | `jc` \| `gust` 选 DLL 家族；或直接指定 DLL 全路径 |

## 只读自检：`python scripts\dfu_flash.py --paths`

打印解析到的 dump / baseline / DLL 是否存在，不改任何东西；dump 找不到时退出码 2。

## dfu_flash.py 退出码

| 码 | 含义 |
|---|---|
| 0 | 成功（刷写 + 若 `--verify-dump` 回读一致） |
| 1 | 刷写失败 / 设备未在 45s 内回 APP / 回读不一致 |
| 2 | 参数被拒 / 镜像自检失败 / 找不到 dump |
| 3 | 回读失败（写已返回成功但结果未确认） |

默认**不自动恢复**（与「一次失败即停」纪律一致）；确需刷回原厂 dump 时显式加 `--auto-recover`（最多 2 次）。

## flash_and_watch.ps1 退出码

| 码 | 含义 |
|---|---|
| 0 | SUCCESS（152A 稳定 ≥10s）或 FACTORY（落回 20B1） |
| 1 | 参数 / L0 哈希闸门拒绝 |
| 2 | `dfu_flash.py` 非零退出（FLASH_FAILED） |
| 3 | 待人工确认：CYCLING / WATCHDOG? / UNCLEAR |

`-SelfTest`：9 个合成事件用例（成功/工厂/循环/看门狗/失败/噪声/无变化/保持不足/未绑定）离线自测判读函数，不碰设备。