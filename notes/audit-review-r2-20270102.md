# 外部审核（GPT6LUNA）第二轮 · r2 记录与核实 · 2027-01-02

> 审核来源：GPT6LUNA《UDP-3ii r2 研究审核与修改要求》（docx，54 段 / 3188 字，原文见附录）
> 审核对象：`UDP-3ii-Research-Handoff-20270102-r2-shareable.zip`
> 结论：**审核发现属实 → 已按 A+B 范围整改**（P0×4 / P1×3 全部落地；固件仍不动）。
> 上轮（第一轮，r1 之后）记录见 `notes/audit-review-20270102.md`。

## 1. 审核结论（原文摘录）

> r2 已完成多项文档修订，撤回了缺乏依据的概率，并改善了脚本的失败处理。当前仍有设备误判、分享包残留地址和未关闭的固件风险。建议暂停实机刷写，先修复监视判读与脱敏问题，再复核最终版本证据。
> 本轮保留用户此前选择的 A+B 范围。固件缺陷已登记为待办，是否修改镜像需由所有者决定。

## 2. 逐项核实

| # | 审核要点 | 核实依据（源码） | 判定 | 整改（见 §3） |
|---|---|---|---|---|
| P0-1 | 监视判读仍可误报：SUCCESS 遍历所有 152A；FACTORY 遇任意 20B1 即返回；未绑定也能成功（S9 把它算通过）；python 用设备索引 0 未与目标对应 | `flash_and_watch.ps1` v2 的 `Resolve-Verdict`：SUCCESS 遍历 `@($state.Keys)`（全部 152A 状态）；FACTORY 的 `foreach` 遇 `VID_20B1` APP 事件即 `return`；`$tgt.Count -eq 0` 未拦截；SelfTest S9 期望 UNCLEAR→SUCCESS 改前为 SUCCESS；`dfu_flash.py` 的 `OpenDeviceByIndex(0)` / `StartDfuDownload(0,0,0)` / `StartDfuUpload(0,0,0)` | **成立** | v3：目标身份（ContainerId 优先）+ SUCCESS/FACTORY 只认目标 + 未绑定判 UNCLEAR + 无/多目标拒绝启动；dfu_flash 增加 `TUSBAUDIO_GetDeviceProperties` 枚举 + `--target-serial` / `--list-devices`；SelfTest 新增反例 S12–S15 |
| P0-2 | 写入失败与结果未确认混为一谈（dfu 3 被压成 FLASH_FAILED/2） | v2 `Resolve-Verdict`：`if ($ExitCode -ne 0) { return FLASH_FAILED/2 }`（非零一律 2） | **成立** | v3 退出码分相：1=FLASH_FAILED / 2=ARG_REFUSED / 3=READBACK_UNVERIFIED / 4=READBACK_MISMATCH / -1=START_FAILED / 124=TIMEOUT_UNKNOWN / 其它=FLASH_ERROR；dfu_flash 回读不一致 → 4；SelfTest S5–S10 |
| P0-3 | 超时只把 `$pyExit` 设 99，子进程可能仍在刷写且无状态说明 | v2 主循环：`if ($sw.Elapsed -ge $hardCap) break` → `if ($null -eq $pyExit) { $pyExit = 99 }` | **成立** | v3：不杀进程；记录 PID/alive → TIMEOUT_UNKNOWN/5；启动前检测已有 `dfu_flash.py` 进程（Win32_Process）→ 拒绝第二份；新增 `-WatchOnly` 与 `-HardCapSeconds`；SelfTest 增加模拟子进程超时用例 S18 |
| P0-4 | 可分享包 Git 对象残留主机地址（blob d414243fa267…，不在重建引用里、`git log --all` 搜不到） | 原因：repo/.git/objects 含旧历史（filter-repo 前/强制推送前）dangling 对象；`git log --all -S` 只覆盖可达引用 | **成立** | r3 可分享版 **不含 repo/.git**（无任何 git 对象）；打包时对全条目做 IP/密码/私钥模式复扫（见 §3） |
| P1-1 | 复现基准仍读旧 `udp3ii_revc_dfu.bin`、w2 提示写 86ec4b09、MISMATCH 不退出非 0；输入路径（port7.py / repack_firmware.py / decoded bin）在分享包中错位 | `port_revc2_rebuild.py`：`can = open(T + r"\udp3ii_revc_dfu.bin")`、`print("w2 = ... (canonical 86ec4b09)")`、`print("VERDICT: ... MISMATCH")` 无 `sys.exit`；`port_revc2.py` 同读旧名 | **成立** | 新增 `firmware-rev-c/build/udp3ii_paths.py`（工作区/交接包双布局 + 环境变量覆盖 + 缺文件报错）；`port_revc2_rebuild.py` 改 `--baseline` / `--baseline-sha256`（默认 rev-C‴ canonical）/ `--pull` / `--out`，基准不符 exit 2、MISMATCH exit 1、一致 exit 0；`port_revc2.py` 改统一解析 + `--out` |
| P1-2 | 部分汇总仍写「四重验证全过」「永远可回」「不变砖」「必然可回读」「恢复闭环确认」 | HANDOVER §0 l.34 / §7 l.182,185 / §8.1 l.211 / §8.2 l.213；README 里程碑 VII/XVIII + 关键发现 6；XVIII l.4,22,41；firmware-rev-c/README l.14,17 | **成立** | 逐处改写为带版本与证据范围的措辞（旧 rev-C / 推定 / 条件与待验证项；去保证性措辞） |
| P1-3 | 保留固件缺陷的未修状态与停止条件 | r2 已登记缺陷并排 rev-D；但缺「所有者接受的残余风险 + 停止条件」明文 | **成立** | `notes/risk-register.md` 新增 §六「停止条件」（开刷前 4 条 / 刷写中后 4 条 / 研发阶段 2 条）+ 现状与适用条件声明 |

## 3. 整改实施记录（r3，A+B）

| 项 | 文件 | 内容 |
|---|---|---|
| P0-1 / P0-2 / P0-3 | `scripts/flash_and_watch.ps1`（v3 重写） | 目标绑定（唯一 152A，或 `-TargetInstanceId`；多/零台拒绝；`-AllowUnbound` 一律 UNCLEAR）；身份 = ContainerId 优先；SUCCESS/FACTORY 只认目标身份（FACTORY 需目标消失 + 结束时 20B1 仍在且出现于目标最后消失之后）；退出码分相（1/2/3/4/5/2 映射见脚本头）；超时未知（不杀进程、记 PID/alive）；已有 dfu_flash 进程守卫；`-WatchOnly`、`-HardCapSeconds` |
| P0-1 | `scripts/dfu_flash.py` | 新增 `TUSBAUDIO_GetDeviceProperties` 封装；`--list-devices` 只读枚举；`select_device`（`--target-serial` 匹配 serialNumberString；未给时要求 VID 设备恰好 1 台，否则 exit 2）；`DEVICE_INDEX` 贯通 Open/Download/Upload/Revert/wait_device；回读不一致 → 退出码 4 |
| P1-1 | `firmware-rev-c/build/udp3ii_paths.py`（新）、`port_revc2_rebuild.py`、`port_revc2.py` | 统一路径解析 + 缺输入报错；复现基准显式参数 + 退出码 |
| P1-2 | HANDOVER / README / XVIII / firmware-rev-c/README / cheatsheet | 去保证性措辞、加版本与证据范围 |
| P1-3 | `notes/risk-register.md` §六 | 停止条件 + 所有者接受残余风险（固件不改） |
| P0-4 | r3 可分享包 | 不含 `.git`；全对象脱敏复扫 |

**自测结果（本轮，本机）**
- `flash_and_watch.ps1 -SelfTest` → **18/18 PASS**（17 判读用例含反例 S12 无关 152A→UNCLEAR、S13 瞬时 20B1→UNCLEAR、S14 未绑定→UNCLEAR、S15 同 ContainerId 换 ID→SUCCESS；退出码 S5–S10；S18 模拟子进程超时）
- `dfu_flash.py --paths`（设 `UDP3II_DUMP`）exit 0；`--list-devices` exit 0（本机无设备 → 空表）；dry-run（canonical）exit 0、w2=3d17942e
- `port_revc2_rebuild.py`（旧 revc2 ELF → 对 rev-C‴ 基准）：**MISMATCH / exit 1**（符合预期：旧 rev-C 重建产物 ≠ rev-C‴；rev-C‴ 复现验证仍待重跑）
- r3 可分享包：无 `.git` 条目、无 credentials、无 LOCAL-ACCESS、IP/密码/私钥模式命中 0
- 未做：xsim、ssh 服务器、实机（与审核边界一致）

## 4. 仍未关闭项（如实保留）

- 固件缺陷（watchdog configured 后退出 / `flash_init` 失败仍复位 / 擦除终态未检查）：**未修**，排 rev-D；所有者接受并按 §六 停止条件执行。
- rev-C‴ 的 T1/T3/T4/T5 验证：**待重跑**（`notes/verification-matrix.md`）。
- 实机（L1 canary / L2 rev-C‴ / 0xE0 等）：待机器寄回。

---

## 附：审核报告原文（GPT6LUNA，r2，2027-01-02）

> UDP-3ii r2 研究审核与修改要求
> 审核对象　UDP-3ii-Research-Handoff-20270102-r2-shareable.zip
> 审核日期　2027-01-02
> 结论
> r2 已完成多项文档修订，撤回了缺乏依据的概率，并改善了脚本的失败处理。当前仍有设备误判、分享包残留地址和未关闭的固件风险。建议暂停实机刷写，先修复监视判读与脱敏问题，再复核最终版本证据。
> 本轮保留用户此前选择的 A+B 范围。固件缺陷已登记为待办，是否修改镜像需由所有者决定。
> 已独立核查
> r2 清单 621 条 SHA256 均匹配，无缺失、重复或未登记文件。canonical、canary、原厂升级镜像哈希与登记值一致。与 r1 比较，canonical 及抽查的 8 个固件源文件逐字节一致。
> 隔离提取判读与自测函数后，9 个内置合成用例均通过。额外合成反例复现无关设备触发 SUCCESS 和 FACTORY。未运行刷写入口、连接设备、运行 xsim 或重建固件。
> 修订优先级
> P0 影响安全判读或分享范围，需在使用或转发前处理。P1 影响复现、文档一致性和证据质量。哈希一致仅证明清单完整。
>
> P0　监视判读仍可误报
> P0-1　绑定目标并验证回退
> 位置　repo/scripts/flash_and_watch.ps1 的 Resolve-Verdict、Invoke-SelfTest、GetDevSnap；repo/scripts/dfu_flash.py 的设备索引调用。
> 发现　CYCLING 使用刷前候选 ID，但 SUCCESS 遍历所有 152A 状态，FACTORY 遇到任意 20B1 的 APP 事件立即返回。目标未绑定时也可成功，S9 还把这种结果写为通过。Python 使用设备索引 0，未与监视目标建立对应。
> 修改要求　无目标或多目标时要求明确选择并验证映射；识别重枚举后的同一物理设备。无法确认时返回待人工确认。FACTORY 需确认目标设备及结束状态。加入无关 152A、瞬时 20B1、无目标、多目标和 ID 变化的反例。
> 复现实例　设刷前目标为 A。仅无关 152A 设备 B 在 t=1s 出现并保持至 t=130s，当前函数返回 SUCCESS/0。仅无关 20B1 设备在 t=1s 出现、t=2s 消失，当前函数仍返回 FACTORY/0。以上均由隔离的判读函数实测。
> P0-2　区分写入失败与结果未确认
> 位置　repo/scripts/flash_and_watch.ps1 的 $pyExit、Resolve-Verdict；repo/scripts/dfu_flash.py 的 --verify-dump。
> 发现　Python 回读不可用返回 3，但监视器把所有非零码统一映射为 FLASH_FAILED/2。会丢失“写操作返回成功、回读未确认”的区别。
> 修改要求　保留原始退出码与阶段，分别报告写入失败、回读不一致、回读不可用。为退出码 1、2、3 及进程启动失败分别增加合成测试。
>
> P0　超时与脱敏
> P0-3　明确超时后的进程状态
> 位置　repo/scripts/flash_and_watch.ps1 的 $hardCap=900 与后台 Start-Process。
> 发现　达到观察硬上限时退出循环，若 Python 尚未结束则只将 $pyExit 设为 99。子进程可能仍在执行刷写，脚本未明确交代其状态。
> 修改要求　记录子进程 PID 与实时状态，将观察超时标为结果未知，说明如何继续观察并阻止误启动第二次刷写。不要在写入期间盲目终止进程。用无设备的模拟子进程测试超时路径。
> P0-4　清理分享包中的 Git 对象
> 位置　repo/.git/objects/（含 pack）；repo/notes/audit-review-20270102.md §5。
> 发现　包中没有发现凭据目录或私钥内容。独立扫描 262 个 Git 对象时，在 blob d414243fa267… 中发现与原凭据文件 host 完全一致的地址。该对象不在重建的包内分支、标签等引用可达集合中。git log --all 搜索无法覆盖这类对象。
> 修改要求　优先从允许公开的文件生成无 .git 的分享包。确需历史时，创建干净仓库并检查全部对象、引用、配置和打包内容。重新打包并对原地址、凭据、私钥模式复扫。地址残留不等同于密码泄露。
> 本次与原包 host、password 做精确比对。分享包普通文件未命中，Git 对象仅命中 host。私钥格式扫描未命中。此结果不保证不存在其他类型的敏感信息。
>
> P1　复现与证据
> P1-1　修正复现基准与输入路径
> 位置　repo/firmware-rev-c/build/port_revc2_rebuild.py、port_revc2.py；repo/scripts/README.md。
> 发现　重建脚本仍读取 .temp/udp3ii_revc_dfu.bin，输出提示写旧 w2=86ec4b09，比较的是旧命名镜像。哈希不一致仅打印 MISMATCH，未显式返回非零码。流水线还读取 .temp/port7.py、原目录下的 repack_firmware.py 和 dump/udp3ii_fw_decoded.bin，分享包中分别位于 temp_scripts/、early_dfu_probe/、early_dfu_probe/dump/。
> 修改要求　以明确参数指定最终 rev-C‴ 的基准路径及 SHA256；校验失败返回非零码。提供可验证的工作区映射或统一路径解析，检查缺失输入与输出目录。避免把旧版本复现结论套给新镜像。
> P1-2　同步历史与当前结论
> 位置　repo/HANDOVER.md §0、§7、§8；repo/README.md 里程碑与风险段；repo/notes/offline-research-XVIII.md R1–R3。
> 发现　verification-matrix 已标明 T1/T3/T4/T5 待复核，部分汇总仍写“四重验证全过”“永远可回”“不变砖”，并称 canary 必然可回读。阶段 XVIII 仍称恢复闭环确认。
> 修改要求　历史记录加版本与当时证据范围，当前摘要统一引用矩阵。将实际启动配置、擦除结果、USB 和回读列为条件或待验证项，移除保证性措辞。
>
> P1　剩余风险与验收
> P1-3　保留固件缺陷的停止条件
> 位置　repo/firmware-rev-c/watchdog.xc；repo/notes/risk-register.md；repo/notes/verification-matrix.md。
> 发现　看门狗在 configured 后退出；flash_init 失败后仍复位，擦除终态未检查。r2 已如实登记并排入 rev-D。A、B、S′ 的恢复条件仍依赖实际 DFU 可达性和擦除成功。
> 修改要求　维持明确的未修状态和适用条件。若决定修改固件，另建版本并重新登记哈希、测试。若继续保留镜像，需记录所有者接受的残余风险与停止条件。
> 上轮问题处理情况
> 风险概率撤回、C1 归类、回退命令修正、默认关闭自动恢复、回读失败非零码、证据矩阵和路径说明均有实质改进。看门狗错误分支仍待处理，监视绑定与分享脱敏尚未达到验收要求。
> 交付验收
> 提交修订清单与逐项测试结果。优先提供无设备的反例测试、超时与退出码测试、分享包全对象脱敏扫描，以及最终镜像对应的验证矩阵。未做的 xsim、构建与实机验证应保留待验证标记。
> 审核边界　本次核对压缩包、源码、哈希和隔离的纯判读函数。未访问远程仓库或服务器，未操作设备。真实硬件恢复能力仍未知。
