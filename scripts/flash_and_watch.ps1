# flash_and_watch.ps1 — rev-C 首刷监视器（保险层②）
# 用法：
#   .\flash_and_watch.ps1 -Image ..\udp3ii_revc_dfu.bin [-WatchSeconds 150] [-DryRun]
# 行为：
#   1) 刷前对 USB\VID_152A* 设备做快照
#   2) 调 dfu_flash.py --execute --yes 刷写（DryRun 时只解析）
#   3) 以 1s 间隔轮询 VID_152A 设备集合，记录出现/消失事件（时间戳）
#   4) 自动判读三种结局：
#      SUCCESS   —— 刷后出现新的 152A 设备且保持 ≥10s（rev-C 枚举成功）
#      WATCHDOG  —— 设备在 ~60-75s 后消失/重枚举（看门狗触发，落回原厂固件）
#      UNCLEAR   —— 其他形态（保留日志人工判读）
# 判读依据见 HANDOVER.md §7。
param(
    [Parameter(Mandatory=$true)][string]$Image,
    [int]$WatchSeconds = 150,
    [switch]$DryRun,
    [string]$DfuScript = $PSScriptRoot + "\dfu_flash.py"
)
$ErrorActionPreference = "Continue"
$log = Join-Path $PSScriptRoot ("flash_watch_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date))
function L($m){ $m | Tee-Object -FilePath $log -Append }
function Snap {
    Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -match '^USB\\VID_152A' } |
        ForEach-Object { "{0}|{1}|{2}" -f $_.InstanceId, $_.Status, $_.FriendlyName }
}
L "=== rev-C flash & watch $(Get-Date -Format o) ==="
L "image: $Image"
if (-not (Test-Path $Image)) { L "!! 镜像不存在，退出"; exit 1 }
if (-not (Test-Path $DfuScript)) { L "!! dfu_flash.py 不存在：$DfuScript"; exit 1 }

$before = @(Snap)
L ("[before] {0} 个 VID_152A 设备：" -f $before.Count)
$before | ForEach-Object { L "  $_" }

$pyArgs = @($Image)
if ($DryRun) { L "[dry-run] 只做镜像解析，不碰设备" }
else { $pyArgs += @("--execute","--yes") }
L "[flash] python $DfuScript $($pyArgs -join ' ')"
& python $DfuScript @pyArgs 2>&1 | Tee-Object -FilePath $log -Append
if ($LASTEXITCODE -ne 0) { L "!! dfu_flash.py 退出码 $LASTEXITCODE（失败时它会尝试自动恢复，见其输出）" }

L "[watch] 轮询 ${WatchSeconds}s ..."
$events = New-Object System.Collections.Generic.List[string]
$seen = @{}
foreach ($b in $before) { $seen[$b] = $true }
$last = $null
$stableNew = $null
$sw = [Diagnostics.Stopwatch]::StartNew()
while ($sw.Elapsed.TotalSeconds -lt $WatchSeconds) {
    Start-Sleep -Seconds 1
    $t = [int]$sw.Elapsed.TotalSeconds
    $cur = @{}
    foreach ($d in @(Snap)) { $cur[$d] = $true }
    # 消失事件
    foreach ($k in @($seen.Keys)) {
        if (-not $cur.ContainsKey($k)) {
            $events.Add("[t=${t}s] DISAPPEARED: $k")
            L ("[t={0}s] - {1}" -f $t, $k)
            $seen.Remove($k)
        }
    }
    # 出现事件
    foreach ($k in @($cur.Keys)) {
        if (-not $seen.ContainsKey($k)) {
            $events.Add("[t=${t}s] APPEARED: $k")
            L ("[t={0}s] + {1}" -f $t, $k)
            $seen[$k] = $true
            $last = @{t=$t; id=$k}
        }
    }
}
L "=== 判读 ==="
$any = $events.Count -gt 0
if (-not $any) {
    if ($before.Count -gt 0) { L "UNCLEAR: 设备集合全程无变化（原设备一直在）——可能刷写未生效或处于 DFU runtime。人工看 dfu 输出与设备管理器。" }
    else { L "UNCLEAR: 全程无 VID_152A 设备。看门狗若已触发应重枚举为原厂固件；插拔/换口后重跑本脚本。" }
} else {
    L ("事件序列：{0}" -f ($events -join ' ; '))
    if ($null -ne $last) {
        $hold = $WatchSeconds - $last.t
        if ($hold -ge 10) { L "SUCCESS: 刷后出现新设备并保持 ${hold}s —— rev-C 枚举成功。立即用 usbview 抓描述符存档。" }
        else { L "PARTIAL: 末期才出现设备，保持不足 10s。重跑观察或换 USB 口/主机验证。" }
    } else {
        L "WATCHDOG?: 全程只有消失/无新设备。若消失发生在 t≈60-75s，正是看门狗落工厂区的特征；等待 10s 后重跑本脚本（不带 -Image 参数前先插拔）看原厂固件是否回来。"
    }
}
L "=== 日志存档：$log ==="
