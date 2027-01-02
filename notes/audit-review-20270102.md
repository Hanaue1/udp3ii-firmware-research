# 外部审核（GPT6LUNA）记录与核实 · 2027-01-02

> 审核来源：GPT6LUNA《UDP-3ii 研究成果审核与修改要求》（docx，59 段 / 2945 字，原文见文末附录）
> 审核对象：`UDP-3ii-Research-Handoff-20270102.zip`（2027-01-02 交接包）
> 核实方式：逐条对照本仓库源文件（只读核实；本轮未改动任何被审文件，除本记录 + README/HANDOVER 登记行）
> 一句话结论：**审核发现基本属实——9 项中 7 项成立、2 项部分成立、0 项不成立 → 需要整改**；整改范围（是否动固件/canonical）待用户确认。

## 1. 审核报告结论（原文摘录）

> 当前证据不足以支持"97% 不变砖""首刷后单次送修约 0.5%"或"恢复链已闭环"的表述。建议在修订和复核完成前暂缓实机刷写。
> 已完成的独立核查：压缩包内 596 条 SHA256 清单记录均匹配，无缺失或不一致；canonical rev-C‴、canary 和原厂升级镜像的 SHA256 均与登记值一致（仅说明压缩包与清单一致）。

## 2. 逐项核实

| # | 审核要点（摘要） | 核实依据（文件:行） | 判定 | 整改方向 |
|---|---|---|---|---|
| P0-1a | 「不砖类」标题写合计 ≈32%，分项实为 97% | `notes/risk-register.md:7`「合计 ≈32%」；分项 65+18+8+2+4=97 | **成立**（汇总笔误） | 改回 ≈97% 并同步 README/HANDOVER |
| P0-1b | 3% 送修概率 / 90% 区间无校准依据（样本 n=1） | 文档自称"主观贝叶斯估计、非统计频率"，无先验推导、无敏感性分析 | **成立**（方法层面） | 改为"主观判断 + 条件 + 未知项 + 敏感性"写法（或撤回精确数字）；同步 README/HANDOVER |
| P0-2a | 看门狗读到 configured 后退出 → 中期死亡无保护 | `firmware-rev-c/watchdog.xc:53-54`（`if(wd_read_flag()) return;`）；`HANDOVER.md:205`「单向解除，之后永不干预」；但 `notes/risk-register.md:15` C1 行写「看门狗在跑…同 A：看门狗擦除 → 工厂区 → 重刷」→ **文档自相矛盾** | **成立** | C1 归入砖类（或注明仅 60s 窗口内死机可救）；同步 README/HANDOVER §7-8 与合计 |
| P0-2b | `flash_init` 失败时擦除函数返回、调用方仍复位 | `watchdog.xc:24-25`（return）→ `:58` `wd_reset_device()` | **成立**（错误分支未处理；现状=复位后重启重试） | 设失败分支（重试/日志/复位前提确认）→ 动固件，排 rev-D 或另立 rev-C⁗ |
| P0-2c | 擦除轮询结束后未检查最终状态 | `watchdog.xc:28-29` `while(flash_erase_sector_async(ss) == DFU_FLASH_BUSY);` 无终态检查 | **成立** | 同上 |
| P0-3 | 工厂回退保证（"闭环/永远可回"）表述过强；掉电时序等未证明 | `notes/offline-research-XVIII.md` R1：依据=引导段反编译（无镜像级 fallback）+ xflash 手册（image-search-sector 逐扇区扫描）+ 2026-12-31 一次实机观察；擦除掉电、擦除失败、工厂区完好性未逐一验证 | **部分成立**（证据链存在，但需按"已观察 / 静态推断 / 待验证"分栏并保留维修可能） | 改 XVIII/HANDOVER §7/§8.3/README 措辞，列未知项清单 |
| P0-4a | 监视脚本同步等 Python 结束才起轮询，可能漏掉刷写期重枚举 | `scripts/flash_and_watch.ps1:107` 同步 `& python ... \| Tee-Object`；`:121` 才进入 watch 循环 | **成立** | 后台 watcher 先行（Start-Process/Job），覆盖刷写前/中/后 |
| P0-4b | VID 范围过宽；多次消失不足以判定循环复位 | `:88` 正则 `^USB\\VID_(152A\|20B1)`（任意 PID）；`:151` `$disappearTimes.Count -ge 2` 即判 CYCLING | **成立** | 绑定目标 InstanceId；要求"消失→再现"≥2 周期且间隔≈60s 才判 CYCLING |
| P0-4c | Python 非零退出后仍继续判读、不传播退出码 | `:108` 仅打日志；脚本结束固定 exit 0 | **成立** | `exit $LASTEXITCODE`；失败/不确定标"待人工确认" |
| P0-5a | 速查 §6 revert 命令缺 `--execute`，会被拒绝 | `notes/acceptance-day-cheatsheet.md:57` 无 `--execute`；`dfu_flash.py:254-257` 要求 execute+yes 否则 return 2 | **成立** | 速查补 `--execute --yes` |
| P0-5b | 失败自动恢复 2 次，与「一次失败即停」冲突 | `dfu_flash.py:318-328`（`range(1,3)` 两次 `do_download(orig)`）；`cheatsheet §7` 与 `HANDOVER.md:188`「一次失败即停，不连续重试」 | **成立**（口径冲突） | 自动恢复改默认关（显式 `--auto-recover`），或文档改口径，二选一 |
| P0-5c | 回读失败仅打印提示，程序仍可能返回成功 | `dfu_flash.py:343-344`（print 后继续）→ `:352-353` `return 0 if ok` | **成立** | 回读失败返回独立非零码（或 `--verify-dump` 改严格语义） |
| P1-1 | 报告 T5 的 `9AAE8A1E…` 属旧 rev-C；缺版本×验证矩阵 | `notes/watchdog-sim-report.md:96`（9AAE8A1E / w2 86ec4b09）；`ARTIFACTS.md:14` 注明该哈希=旧 rev-C 原版（已废弃）；`:27` watchdog.xc md5 60aebd2c… ≠ 报告 `:94` 的 ccf9199d… | **成立** | 建"版本×证据"矩阵：rev-C‴ 哪些可继承、哪些待重跑；未重跑标"待验证" |
| P1-2 | 包内路径失效；构建脚本含原机绝对路径 | `dfu_flash.py:32-35` 用 `HERE/dump`，包内 dump 在 `early_dfu_probe/dump/`；`port_revc*.py:5-7`、`flash_and_watch.ps1:75` 硬编码 `C:\Users\Hanaue\...` | **成立** | 路径改 env/相对兜底 + 明确错误提示 + 依赖清单 + 只读自检 |
| P1-3 | 敏感材料隔离与 Git 历史敏感信息核查 | 包内 `credentials/` 为 2027-01-02 按用户指示加入；本次独立复核：`git log --all -S <服务器 IP 字面量>` 空、`-S "OPENSSH PRIVATE KEY"` 空、HEAD 树无 IP、无 tracked 凭据文件 | **部分成立**（历史清白；建议另出无凭据可分享版；若包已超授权范围流转→由所有者评估轮换） | 生成脱敏可分享版（不含 credentials/ 与 LOCAL-ACCESS.md）；本地版保留 |
| P1-4 | 关键结论缺证据等级；DSP 周期预算为静态估算 | `offline-research-XVI.md` 0 处"推断"标注；XVII 3 处；`feature-porting-roadmap.md` 1 处；DSP 预算（55008B/2604 槽）为静态测算 | **成立** | XVI/XVII/roadmap 补"实测 / 静态 / 推断 / 待验证"标签；性能表述改"估算 + 测量条件 + 验收方法" |

**统计**：P0 5 项（每条拆出 3 个子点）全部成立；P1 4 项中 3 成立、1 部分成立。**合计 7 成立 / 2 部分成立 / 0 不成立。**

## 3. 核实中补充的发现（审核未提）

1. **风险登记册与 HANDOVER §8.1 自相矛盾**：`HANDOVER.md:205` 明写「单向解除，之后永不干预」，而 `risk-register.md:15` 的 C1 行称「看门狗在跑 → 同 A 可恢复」→ 佐证 P0-2a 成立。
2. `watchdog.xc` 的 md5 口径不一致：`ARTIFACTS.md:27` 60aebd2c…（rev-C‴ 含 wdticks 计数）对 `watchdog-sim-report.md:94` ccf9199d…（旧 rev-C）→ 佐证 P1-1 版本混用。
3. 包内 `repo/scripts/dfu_flash.py`（`HERE/dump` 找不到 dump）与 `early_dfu_probe/dfu_flash.py`（带 dump 可工作）两份并存 → P1-2 的实际后果。

## 4. 结论：需要整改（范围待用户确认）

按改动面分三级：

| 级别 | 条目 | 影响 |
|---|---|---|
| **A 文档级** | P0-1（32% 笔误 + 主观表述重写）、P0-2a（C1 归砖/注明 60s 窗口）、P0-3（措辞降级+未知项）、P1-1（版本×验证矩阵）、P1-4（证据标签）、P0-5a（速查补 --execute） | 不动固件、不动 canonical（DDF698FF…）；只改 `notes/`、`HANDOVER.md`、`README.md`、`notes/acceptance-day-cheatsheet.md` |
| **B 脚本级** | P0-4（watcher 先行 / 目标绑定 / 退出码传播 / 判读重写）、P0-5b/c（自动恢复 opt-in、回读失败非零码）、P1-2（路径可配置+错误提示+依赖清单）、P1-3（可分享脱敏包） | 主机侧脚本；加模拟事件自测（误报/漏报/失败路径） |
| **C 固件级** | P0-2b/c（`flash_init` 失败分支、擦除终态检查）→ 改变 rev-C‴ 镜像哈希，需新版本号（如 rev-C⁗）+ 重跑 xsim + 重新登记；P0-2a 根治（全程驻留+心跳）属 rev-D 设计 | 排 rev-D（或用户决定另立 rev-C⁗） |

**建议**：先做 A + B（不改 canonical），C 中的 b/c 记为 rev-D 待办；审核建议「修订和复核完成前暂缓实机刷写」——与机器尚未寄回的时间窗口吻合。

**用户决定（2027-01-02）**：选 **A+B**（文档级 + 脚本级，不动固件、不改 canonical 哈希）；C 固件级排 rev-D。

## 4b. 整改实施记录（A+B，2027-01-02）

| 项 | 落地文件 | 内容 |
|---|---|---|
| A · P0-1 / P0-2a / P0-3 | `notes/risk-register.md`（重写 v2） | 撤回概率与区间 → 定性场景登记；**C1 归不可恢复类**；列已知缺陷（`flash_init` 失败仍复位 / 擦除终态未检查）与未知项；敏感性清单；判读表更新 |
| 同步 | `README.md` 风险小节 + English summary；`HANDOVER.md` §7（L3 仅 60s 窗口、L4 补 `--execute`）、§8.1（覆盖边界+已知缺陷）、§8.3（+2 条）、§12.15（撤回声明） | 口径一致：可恢复 = S / S′ / A / B；不可恢复 = C1 / C2 / D；无概率数字 |
| A · P0-5a | `notes/acceptance-day-cheatsheet.md` §6 | revert 命令补 `--execute --yes`；§3 补退出码/自测；§7 纪律与默认不自动恢复对齐 |
| A · P1-1 | `notes/verification-matrix.md`（新）；`notes/watchdog-sim-report.md` 文首版本注 | 版本哈希锚 + 证据归属表（T1–T5 属旧 rev-C；rev-C‴ 可继承 = T2 逻辑级；T1/T3/T4/T5 = 待重跑/待复核） + 重跑方式 |
| A · P1-4 | `offline-research-XVI.md` / `XVII.md` / `feature-porting-roadmap.md` | 证据等级注（静态推断 / 强推断 / 静态估算）；DSP 预算标注“静态估算、实时性待实测” |
| B · P0-4 | `scripts/flash_and_watch.ps1`（重写） | watcher 先行（Start-Process 后台 python，1s 轮询覆盖刷前/中/后 + 刷后 `-WatchAfterSeconds` 120s）；目标 InstanceId 绑定（CYCLING 只在目标上判：45–90s 周期 ×≥2）；退出码 0/1/2/3；`-SelfTest`（9 用例全过） |
| B · P0-5b/c | `scripts/dfu_flash.py` | 默认不自动恢复（显式 `--auto-recover` 才 2 次）；`--verify-dump` 回读失败 → 退出码 3（未确认）；退出码表入 docstring；`--paths` 只读自检 |
| B · P1-2 | `scripts/dfu_flash.py`（dump 路径解析：`UDP3II_DUMP` + 相对候选 `early_dfu_probe/dump` 等 + 缺失报错）；`firmware-rev-c/build/port_revc*.py`（`UDP3II_WORKSPACE` 环境变量）；`scripts/README.md`（新：依赖/环境变量/退出码） | `--paths` 实测：无 env 退出码 2、设 env 后 0；dry-run 回显 w2=3d17942e 与 canonical 一致 |
| B · P1-3 | `UDP-3ii-Research-Handoff-20270102-r2.zip`（本地含凭据版）与 `…-r2-shareable.zip`（脱敏可分享版：无 credentials/、无 LOCAL-ACCESS.md、IP 字节替换） | 见包内 00_README_接手必读.md；git 全历史复核 IP/私钥零残留（本记录已脱敏，不含 IP 字面量） |

**未动**：固件源码、canonical 镜像（DDF698FF…）、构建产物、服务器 /tmp 内容。

## 5. 本轮独立复核记录

- git 全历史敏感扫描：`git log --all -S <服务器 IP 字面量>` 空、`git log --all -S "OPENSSH PRIVATE KEY"` 空、`git grep <服务器 IP 字面量> HEAD` 空、`git ls-files` 无凭据类文件 → 支撑 P1-3 的"历史清白"。
- 逐条源码核对：watchdog.xc / watchdog.c / flash_and_watch.ps1 / dfu_flash.py / acceptance-day-cheatsheet.md / watchdog-sim-report.md / ARTIFACTS.md / offline-research-XVIII.md / risk-register.md / HANDOVER §7-8 / README 风险小节。
- 未做：未运行 xsim、未连接服务器、未操作设备（与审核报告的静态审查边界一致）。

---

## 附：审核报告原文（GPT6LUNA，2027-01-02）

> UDP-3ii 研究成果审核与修改要求
> 审核对象　UDP-3ii-Research-Handoff-20270102.zip
> 审核日期　2027-01-02
> 审核结论
> 研究留下了可追查的端口分析、镜像处理、描述符比较和仿真材料。当前证据不足以支持“97% 不变砖”“首刷后单次送修约 0.5%”或“恢复链已闭环”的表述。建议在修订和复核完成前暂缓实机刷写。
> 请按下列问题逐项修订交接资料、风险登记及相关脚本，提交修改说明和可复核证据。涉及设备写入的验证需单独获得设备所有者授权。
> 已完成的独立核查
> 压缩包内 596 条 SHA256 清单记录均匹配，无缺失或不一致。canonical rev-C‴、canary 和原厂升级镜像的 SHA256 均与登记值一致。此结果仅说明压缩包与清单一致。
> 本次完成静态审查和独立哈希核验，未执行包内代码、重建固件、连接服务器或操作设备。仿真日志、实机行为和恢复能力仍需独立复核。
> 优先级
> P0 为影响刷写安全决策的问题，需优先修订。P1 为交接与证据质量问题，应在交付修订版前处理。
>
> P0　风险与恢复机制
> P0-1　撤回未经校准的风险数字
> 证据位置　repo/notes/risk-register.md；repo/README.md；repo/HANDOVER.md §7–8。
> 审核发现　历史实机样本不足以校准 3% 送修概率或 90% 区间。可恢复类别标题写约 32%，各项点估计实际合计 97%。
> 修改要求　修正汇总错误，删除无依据的精确概率和区间。按故障场景列出条件、证据、未知项与恢复出口。如保留主观概率，提供先验、更新方法、依赖假设和敏感性分析。同步所有摘要。
> P0-2　修正看门狗覆盖范围及错误处理
> 证据位置　repo/firmware-rev-c/watchdog.xc、watchdog.c；repo/notes/watchdog-sim-report.md。
> 审核发现　看门狗读到配置标志后退出，无法保护此后的应用死机。flash_init 失败时擦除函数返回，调用方仍复位。擦除轮询结束后未检查最终状态。
> 修改要求　修订 C1 场景及所有“中期死亡可自救”表述。审查 API 返回值、擦除目标及复位条件，设计失败分支和测试，记录无法恢复的情形。
> P0-3　收紧工厂回退保证
> 证据位置　repo/notes/offline-research-XVIII.md R1–R3；repo/HANDOVER.md §7。
> 审核发现　官方工具支持扇区搜索选项，设备实际配置、工厂区状态及各种掉电时序尚未完整证明。历史一次回退不足以证明永远可恢复。
> 修改要求　区分已观察、静态推断和待验证项。列明实际启动配置、镜像布局、擦除结果及复位前提的证据，保留深度故障与维修可能性。
>
> P0　监视与验收
> P0-4　修复监视时序和失败判定
> 证据位置　repo/scripts/flash_and_watch.ps1；repo/scripts/dfu_flash.py。
> 审核发现　监视脚本同步等待 Python 结束后才启动轮询，可能错过刷写期间的重枚举。VID 范围过宽，多次消失不足以证明循环复位。Python 非零退出后脚本仍继续判读。
> 修改要求　让观察覆盖刷写前、刷写中和刷写后，绑定目标设备身份并记录时间。传播失败退出码，将不确定情况标为待人工确认。用模拟事件验证误报、漏报和失败路径。
> P0-5　明确恢复与回读结果
> 证据位置　repo/scripts/dfu_flash.py 的 main、run_dfu、do_upload；repo/notes/acceptance-day-cheatsheet.md §6。
> 审核发现　速查命令缺少 --execute，实际会被拒绝。刷写失败时 Python 可自动尝试恢复两次，与“一次失败即停”的说明冲突。回读失败仅打印提示，程序仍可能返回成功。
> 修改要求　统一命令与自动重试策略，区分写入完成、回读一致、回读不可用和功能验收。明确自动恢复何时发生以及其授权条件。增加失败路径测试。
>
> P1　交接与版本证据
> P1-1　建立最终版本验证矩阵
> 证据位置　repo/notes/watchdog-sim-report.md T1–T5；repo/firmware-rev-c/ARTIFACTS.md；repo/firmware-rev-c/sim/wd_sim_v3.sh。
> 审核发现　报告 T5 的 9AAE8A1E… 对应旧 rev-C。全应用短窗口测试止于 RESCUE/flash_init，擦除复位由独立含 stub 测试覆盖。
> 修改要求　逐项列明版本哈希、源码、测试变体、日志、结果及覆盖边界。对最终 rev-C‴ 的变更说明哪些验证可继承，哪些需重跑。未重跑项标为待验证。
> P1-2　修复路径与复现说明
> 证据位置　repo/scripts/dfu_flash.py 的 ORIG_DUMP；压缩包 early_dfu_probe/dump/；repo/firmware-rev-c/build/port_revc2.py。
> 审核发现　脚本按自身目录查找 dump 下的原厂镜像，压缩包中对应文件位于 early_dfu_probe/dump。构建脚本含原机绝对路径。
> 修改要求　提供基于交接包目录的路径配置、依赖清单和只读自检。说明需外部环境的步骤，核验缺文件时的错误提示。
>
> P1　敏感材料与研究表述
> P1-3　隔离敏感材料
> 证据位置　credentials/、repo/LOCAL-ACCESS.md、repo/.git/。
> 审核发现　包内含 SSH 私钥、服务器凭据和访问说明。公开仓库无敏感信息的说法尚未由本次审核独立验证。
> 修改要求　生成不含凭据的可分享包，检查 Git 历史和配置中的敏感信息。若凭据已超出授权范围流转，由所有者评估轮换。不要在修改说明中粘贴密钥或密码。
> P1-4　标注推断与资源估算
> 证据位置　repo/notes/offline-research-XVI.md、offline-research-XVII.md；repo/notes/feature-porting-roadmap.md。
> 审核发现　SPDIF 解码和部分通道归属仍属推断。DSP 周期预算缺少真实调度与最坏情况测量，无法保证实时运行。
> 修改要求　为关键结论标注实测、静态证据、推断或待验证。将性能结论改为估算，并列出测量条件与验收方法。
> 修订交付与验收
> 提交修订文件清单、逐项回应及证据位置。每项说明已修复、部分修复或暂缓，并记录剩余风险。保留原始记录与版本标识。
> 验收以文档一致、脚本失败路径可测试、最终镜像与测试证据可对应为准。真实硬件验证未完成时，保留明确的待验证状态和停止条件。
> 参考资料　XMOS XTC Tools Guide v15.3，第 116 页，image-search-sector 选项。https://www.xmos.com/documentation/XM-014363-PC/pdf/xtc_tools_guide_v15.3.pdf#page=116
