# flash_and_watch.ps1 — rev-C 首刷监视器（保险层 L0 哈希闸门 + L2 监视 + L2.5 回读对账）
# 用法：
#   .\flash_and_watch.ps1 -Image <镜像.bin> [-ExpectedHash <sha256>] [-WatchSeconds 150] [-DryRun] [-NoVerifyDump] [-AllowUnknownHash]
# 刷写日纪律（务必遵守）：
#   * 台式机或接交流电的笔记本，系统设为不睡眠；设备直插主机 USB 口
#   * 刷写期间不动 USB 线、不开其他大负载任务
#   * 一次失败 → 停下看日志分析，不连续重试
# 行为：
#   0) L0 哈希闸门：镜像 SHA256 必须与 -ExpectedHash 或内置登记表（= firmware-rev-c/ARTIFACTS.md）一致，
#      且尺寸必须 119808，否则拒绝刷写（防拿错文件/位腐）
#   1) 刷前对 USB\VID_152A* 与 VID_20B1* 设备做快照（20B1 = Gustard 工厂固件身份）
#   2) 调 dfu_flash.py --execute --yes --verify-dump 刷写并回读对账（DryRun 时只做本地解析，不碰设备）
#   3) 以 1s 间隔轮询设备集合，记录出现/消失事件（时间戳）
#   4) 自动判读四种结局：
#      SUCCESS      —— 刷后出现新的 VID_152A 设备且保持 ≥10s（rev-C 枚举成功）
#      FACTORY      —— 152A 设备消失后 VID_20B1 出现（看门狗触发并落回 Gustard 工厂区，确认而非猜测）
#      CYCLING      —— 设备以 ~60s 周期反复消失/重现（看门狗复位循环：擦除失败或持续无 host，深砖特征）
#      UNCLEAR      —— 其他形态（保留日志人工判读）
# 判读依据见 HANDOVER.md §7/§8。
param(
    [Parameter(Mandatory=$true)][string]$Image,
    [string]$ExpectedHash,
    [int]$WatchSeconds = 150,
    [switch]$DryRun,
    [switch]$NoVerifyDump,
    [switch]$AllowUnknownHash,
    [string]$DfuScript
)
$ErrorActionPreference = "Continue"

# ---- 已知良好镜像登记表（与 firmware-rev-c/ARTIFACTS.md 保持一致） ----
$HashRegistry = @{
    "udp3ii_revc3_dfu.bin"                 = "84C8BB03BF647BAC6FB6640E0FAB7919F117786AA00E59FAAA5E207164B020E2"
    "udp3ii_fw_patchtest_crc.bin"          = "86E1BB22035A5B4E351934AD594A94F8788BC42E6BBCD4D55FE355A09AC231D2"
    "udp3ii_fw_upload_20261231_212250.bin" = "7B23C77815D772D6EC5D2F81E428E9A5DA5131C6391E90FE19FCE905699D4BC2"
}

$log = Join-Path $PSScriptRoot ("flash_watch_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date))
function L($m){ $m | Tee-Object -FilePath $log -Append }

L "=== rev-C flash & watch $(Get-Date -Format o) ==="
L "image: $Image"

# ---- 前置：镜像存在 ----
if (-not (Test-Path $Image)) { L "!! 镜像不存在，退出"; exit 1 }

# ---- L0 哈希闸门 ----
$imgHash = (Get-FileHash $Image -Algorithm SHA256).Hash
$imgName = Split-Path $Image -Leaf
$expect = $null
if ($ExpectedHash) { $expect = $ExpectedHash }
elseif ($HashRegistry.ContainsKey($imgName)) { $expect = $HashRegistry[$imgName] }
L ("[L0] image sha256 = {0}" -f $imgHash)
if ($expect) {
    if ($imgHash -ne $expect.ToUpper()) {
        L ("!! [L0] 哈希不符：期望 {0}，实际 {1} —— 拒绝刷写（文件损坏或拿错文件）" -f $expect.ToUpper(), $imgHash)
        exit 1
    }
    L "[L0] 哈希闸门通过"
} else {
    if ($AllowUnknownHash) {
        L "[L0] 警告：镜像不在登记表且未提供 -ExpectedHash（-AllowUnknownHash 跳过闸门）"
    } else {
        L "!! 镜像不在登记表且未提供 -ExpectedHash。确要刷写请附 -ExpectedHash <sha256> 或 -AllowUnknownHash"
        exit 1
    }
}
$sz = (Get-Item $Image).Length
if ($sz -ne 119808) { L ("!! 镜像尺寸 {0} != 119808，拒绝刷写" -f $sz); exit 1 }

# ---- 解析 dfu_flash.py：仓库副本需要同级 dump\ 才能自检/自动恢复，优先选带 dump 的那份 ----
$cands = @()
if ($DfuScript) { $cands += $DfuScript }
$cands += (Join-Path $PSScriptRoot "dfu_flash.py")
$cands += "C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dfu_flash.py"
$dfu = $null
foreach ($c in $cands) {
    if (Test-Path $c) {
        $d = Split-Path $c -Parent
        if (Test-Path (Join-Path $d "dump\udp3ii_fw_upload_20261231_212250.bin")) { $dfu = $c; break }
    }
}
if (-not $dfu) { L "!! 找不到可用的 dfu_flash.py（其同级目录需有 dump\udp3ii_fw_upload_20261231_212250.bin）"; exit 1 }
L "[pre] dfu_flash.py = $dfu"

function Snap {
    Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -match '^USB\\VID_(152A|20B1)' } |
        ForEach-Object { "{0}|{1}|{2}" -f $_.InstanceId, $_.Status, $_.FriendlyName }
}

$before = @(Snap)
L ("[before] {0} 个 VID_152A/20B1 设备：" -f $before.Count)
$before | ForEach-Object { L "  $_" }

$pyArgs = @($Image)
if ($DryRun) {
    L "[dry-run] 只做镜像本地解析，不碰设备"
} else {
    $pyArgs += @("--execute","--yes")
    if (-not $NoVerifyDump) {
        $pyArgs += "--verify-dump"
        L "[L2.5] 已启用刷后回读对账（--verify-dump）：canary（原厂系）必然可用；rev-C 视其 DFU server 响应情况尽力而为，回读失败不判砖"
    }
}
L "[flash] python $dfu $($pyArgs -join ' ')"
& python $dfu @pyArgs 2>&1 | Tee-Object -FilePath $log -Append
if ($LASTEXITCODE -ne 0) { L "!! dfu_flash.py 退出码 $LASTEXITCODE（失败时它会尝试自动恢复，见其输出）" }

if ($DryRun) { L "[dry-run] 完成（只解析，未刷写、未监视）。"; L "=== 日志存档：$log ==="; exit 0 }

# ---- 监视轮询 ----
L "[watch] 轮询 ${WatchSeconds}s ..."
$events = New-Object System.Collections.Generic.List[string]
$disappearTimes = New-Object System.Collections.Generic.List[int]
$seen = @{}
foreach ($b in $before) { $seen[$b] = $true }
$last = $null
$factorySeen = $false
$sw = [Diagnostics.Stopwatch]::StartNew()
while ($sw.Elapsed.TotalSeconds -lt $WatchSeconds) {
    Start-Sleep -Seconds 1
    $t = [int]$sw.Elapsed.TotalSeconds
    $cur = @{}
    foreach ($d in @(Snap)) { $cur[$d] = $true }
    foreach ($k in @($seen.Keys)) {
        if (-not $cur.ContainsKey($k)) {
            $events.Add("[t=${t}s] DISAPPEARED: $k")
            L ("[t={0}s] - {1}" -f $t, $k)
            $disappearTimes.Add($t)
            $seen.Remove($k)
        }
    }
    foreach ($k in @($cur.Keys)) {
        if (-not $seen.ContainsKey($k)) {
            $events.Add("[t=${t}s] APPEARED: $k")
            L ("[t={0}s] + {1}" -f $t, $k)
            $seen[$k] = $true
            if ($k -match 'USB\\VID_20B1') { $factorySeen = $true }
            if ($k -match 'USB\\VID_152A') { $last = @{t=$t; id=$k} }
        }
    }
}
L "=== 判读 ==="
$any = $events.Count -gt 0
if (-not $any) {
    if ($before.Count -gt 0) { L "UNCLEAR: 设备集合全程无变化（原设备一直在）——可能刷写未生效或处于 DFU runtime。人工看 dfu 输出与设备管理器。" }
    else { L "UNCLEAR: 全程无 VID_152A/20B1 设备。看门狗若已触发应重枚举为工厂固件；插拔/换口后重跑本脚本。" }
} else {
    L ("事件序列：{0}" -f ($events -join ' ; '))
    if ($disappearTimes.Count -ge 2) {
        L ("CYCLING: 设备反复消失 {0} 次（t={1}s）——看门狗复位循环特征（擦除失败或持续无 host）。处置：断电重上电观察一次；若循环依旧属深砖场景（升级镜像 CRC 仍有效 + USB 层死 + flash 擦不动），走 L6 离线救援（CH341A+SOIC8）或再送修。日志务必存档。" -f $disappearTimes.Count, (($disappearTimes | ForEach-Object { "t=$_" }) -join ','))
    }
    elseif ($factorySeen) {
        L "FACTORY: 152A 消失后出现 VID_20B1 设备——看门狗触发并确认落回 Gustard 工厂区（原厂固件复活，不变砖）。保 .log；按 HANDOVER §4 复核 XN/构建层，迭代 rev-D。"
    }
    elseif ($null -ne $last) {
        $hold = $WatchSeconds - $last.t
        if ($hold -ge 10) { L "SUCCESS: 刷后出现新 VID_152A 设备并保持 ${hold}s —— rev-C 枚举成功。立即用 usbview 抓描述符存档。" }
        else { L "PARTIAL: 末期才出现设备，保持不足 10s。重跑观察或换 USB 口/主机验证。" }
    }
    else {
        L "WATCHDOG?: 全程只有消失、无新设备。若消失发生在 t≈60-75s，正是看门狗落工厂区的特征（工厂固件可能以 VID_20B1 出现——本机未见到，插拔后重跑确认）。"
    }
}
L "=== 日志存档：$log ==="
