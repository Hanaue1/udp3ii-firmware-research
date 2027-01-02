# scripts/ 主机侧工具与依赖清单（2027-01-02 审核 r2 整改版）

| 脚本 | 用途 | 依赖 |
|---|---|---|
| `dfu_flash.py` | DFU 刷写 / 回读对账 / 回滚出厂；设备绑定（`--target-serial` / `--list-devices`） | Windows + JC AUDIO 驱动 DLL；原厂 dump（见下）；Python 3.12+（仅标准库） |
| `flash_and_watch.ps1` | 首刷监视器 v3：watcher 先行 + 目标绑定（ContainerId 身份）+ 退出码细分 + 超时未知 + WatchOnly | PowerShell 5.1+（含中文须 UTF-8 BOM）；`-SelfTest` 离线自测 |
| `dbg_status.py` | 读 0xE0 状态块 / 0xE1 写 + 0xE2 读回 | Windows + DLL |
| `image_crc.py` / `repack_firmware.py` / `step1_verify.py` / `probe_baseline.py` / `compress_b2.py` | 镜像 E2 CRC / LZ 容器重打包 / 回读对账 / USB 只读探测 | 纯标准库 |

## 环境变量

| 变量 | 含义 |
|---|---|
| `UDP3II_DUMP` | dump 目录（含 `udp3ii_fw_upload_20261231_212250.bin`）；不设则自动按相对目录找（同目录 dump/、交接包 `early_dfu_probe/dump/`、向上搜索） |
| `UDP3II_SERVER` | SSH 目标（构建服务器，真实地址见本地 `LOCAL-ACCESS.md`） |
| `UDP3II_WORKSPACE` | 原机工作区根目录（含 `.temp` 与 `UDP-3ii_DFU只读探测`）—— `firmware-rev-c/build/udp3ii_paths.py` 用 |
| `UDP3II_TEMP` / `UDP3II_PRJ` | 单独覆盖 temp / PRJ 目录（可选） |
| `UDP3II_API` / `UDP3II_API_DLL` | `jc` \| `gust` 选 DLL 家族；或直接指定 DLL 全路径 |

## 只读自检（不碰设备、不刷写）

- `python scripts\dfu_flash.py --paths` — 打印解析到的 dump / baseline / DLL 是否存在；dump 找不到 → 退出码 2。
- `python scripts\dfu_flash.py --list-devices` — 枚举设备（索引 / VID / PID / serial，来自 `TUSBAUDIO_GetDeviceProperties`）。
- `powershell -ExecutionPolicy Bypass -File scripts\flash_and_watch.ps1 -SelfTest` — 17 条合成判读用例 + 1 条模拟子进程超时路径（共 18），不碰设备。

## dfu_flash.py 退出码

| 码 | 含义 |
|---|---|
| 0 | 成功（刷写 + 若 `--verify-dump` 回读一致） |
| 1 | 刷写失败 / 设备未在 45s 内回 APP |
| 2 | 参数被拒 / 镜像自检失败 / 找不到 dump / 设备无法绑定（零台或多台） |
| 3 | 回读失败（写已返回成功但结果未确认） |
| 4 | 回读不一致（回读内容与目标镜像不同） |

- 设备绑定（r2）：未给 `--target-serial` 时要求 VID 匹配的设备**恰好 1 台**，否则 exit 2；`--target-serial <serial>` 按 `serialNumberString` 匹配（= 监视器目标 InstanceId 尾段）——监视器自动传。
- 默认**不自动恢复**（与「一次失败即停」纪律一致）；确需刷回原厂 dump 时显式加 `--auto-recover`（最多 2 次）。

## flash_and_watch.ps1 退出码

| 码 | 含义 |
|---|---|
| 0 | SUCCESS（目标设备 152A 稳定 ≥10s）或 FACTORY（目标消失、20B1 仍在） |
| 1 | 参数 / L0 哈希闸门拒绝；或目标绑定失败（无/多目标未指定 `-TargetInstanceId`） |
| 2 | FLASH_FAILED（dfu 1）/ ARG_REFUSED（dfu 2）/ START_FAILED / FLASH_ERROR |
| 3 | READBACK_UNVERIFIED（dfu 3）/ CYCLING / WATCHDOG? / UNCLEAR / WATCH-ONLY 结束 |
| 4 | READBACK_MISMATCH（dfu 4） |
| 5 | TIMEOUT_UNKNOWN（观察硬上限到达，子进程仍在跑，**未杀进程**） |

## 目标绑定与超时（r2 新增）

- 默认自动绑定刷前**唯一** VID_152A 设备；多台 → 必须 `-TargetInstanceId <USB\VID_152A&PID_88E2\...>`；零台 → 拒绝启动（确要继续显式 `-AllowUnbound`，判读一律 UNCLEAR/3）。
- 身份 = PnP **ContainerId**（`DEVPKEY_Device_ContainerId`）优先、否则 InstanceId → 重枚举后 id 变了也能认同一物理设备；SUCCESS 只认目标身份，FACTORY 要求目标消失 + 结束时 20B1 仍在。
- `-HardCapSeconds 900`：超时不再伪装成普通失败——不杀进程，记录 PID/alive，判 TIMEOUT_UNKNOWN/5；启动前检测已有 `dfu_flash.py` 进程 → 拒绝再启动第二份。
- `-WatchOnly`：只观察（刷写后/超时后人工复核用），不刷写、不判读。
- 状态检查（`Get-Process -Id <pid>`）、接管观察：`flash_and_watch.ps1 -WatchOnly -WatchAfterSeconds <n>`。

## 构建流水线路径解析（`firmware-rev-c/build/udp3ii_paths.py`，r2 新增）

- 原机布局：`UDP3II_WORKSPACE=<ws>` → `<ws>/.temp` + `<ws>/UDP-3ii_DFU只读探测`；
- 交接包布局：从 `<pkg>/repo/firmware-rev-c/build/` 运行 → `<pkg>/temp_scripts` + `<pkg>/early_dfu_probe`（自动识别）；
- 覆盖：`UDP3II_TEMP` / `UDP3II_PRJ` / `UDP3II_DUMP`；缺输入文件直接报错 exit 2。
- 复现验证：`python port_revc2_rebuild.py --baseline <rev-C‴ dfu bin> --baseline-sha256 <hash>`（默认 `<temp>/udp3ii_revc4_dfu.bin` 与 DDF698FF…；`--pull` 才走 ssh）——基准 SHA 不符 exit 2，重建不一致 exit 1，一致 exit 0。

注：`analysis/` 下为研究期一次性脚本（含原机绝对路径），仅作方法参照，不保证在交接包直接可跑。