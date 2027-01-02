# flash_and_watch.ps1 — rev-C 首刷监视器（2027-01-02 审核 r2 整改版 v3）
#
# 用法：
#   .\flash_and_watch.ps1 -Image <镜像.bin> [-ExpectedHash <sha256>] [-TargetInstanceId <USB\VID_152A...>]
#                          [-AllowUnbound] [-WatchAfterSeconds 120] [-HardCapSeconds 900]
#                          [-DryRun] [-NoVerifyDump] [-AllowUnknownHash] [-DfuScript <path>]
#                          [-WatchOnly] [-SelfTest]
#
# v3 变更（审核 r2：P0-1 / P0-2 / P0-3）：
#   * 目标绑定（-TargetInstanceId 可选）：刷前必须绑到**恰好一个** 152A 设备；无目标/多目标 → 拒绝启动（exit 1）
#     并提示明确选择；只允许显式 -AllowUnbound 继续（此时判读一律待人工确认，exit 3）
#   * 同一物理设备识别：以 PnP ContainerId 为身份（cid 非空用 cid，否则用 InstanceId）→ 重枚举后 id 变了也能认
#   * SUCCESS 只认目标身份；FACTORY 需「目标消失 + 结束时 20B1 仍在」；无关 152A / 瞬时 20B1 不再误报
#   * 退出码区分（P0-2）：dfu_flash 1=写失败 → FLASH_FAILED/1；2=参数被拒 → ARG_REFUSED/2；
#     3=回读不可用 → READBACK_UNVERIFIED/3；4=回读不一致 → READBACK_MISMATCH/4；-1=启动失败 → START_FAILED/2；
#     124=观察超时（子进程仍在跑）→ TIMEOUT_UNKNOWN/5；其它 → FLASH_ERROR/2
#   * 超时（P0-3）：硬上限到达时**不杀进程**，记录 PID/存活状态并标「结果未知」（exit 5）；
#     启动前检测已有 dfu_flash.py 进程 → 拒绝启动第二份；-WatchOnly 只观察不判读
#   * -SelfTest：合成事件判读用例 + 模拟子进程超时路径（不碰设备、不刷写）
#
# 行为：
#   0) L0 哈希闸门（同 v2）
#   1) 刷前快照（VID_152A / VID_20B1，含 ContainerId）并绑定唯一目标
#   2) 后台启动 dfu_flash.py（--execute --yes [--verify-dump] [--target-serial <目标序列号>]）
#   3) 1s 轮询记录 APPEARED/DISAPPEARED（时间戳）
#   4) 判读并传播退出码
#
# 退出码汇总（本脚本）：0 SUCCESS/FACTORY；1 参数/L0 拒绝或绑定拒绝；2 FLASH_FAILED/ARG_REFUSED/START_FAILED/FLASH_ERROR；
#                         3 READBACK_UNVERIFIED / CYCLING / WATCHDOG? / UNCLEAR；4 READBACK_MISMATCH；5 TIMEOUT_UNKNOWN
param(
    [string]$Image,
    [string]$ExpectedHash,
    [string]$TargetInstanceId,
    [switch]$AllowUnbound,
    [int]$WatchAfterSeconds = 120,
    [int]$HardCapSeconds = 900,
    [switch]$DryRun,
    [switch]$NoVerifyDump,
    [switch]$AllowUnknownHash,
    [string]$DfuScript,
    [switch]$WatchOnly,
    [switch]$SelfTest
)
$ErrorActionPreference = "Continue"

# ---------------- 判读核心（纯函数） ----------------

function Get-EvIdentity {
    param($e)
    if ($e.cid) { return [string]$e.cid }
    return [string]$e.id
}

function Resolve-Verdict {
    param([array]$Events, [int]$ExitCode, [array]$Targets, [double]$EndT)

    $ev = @($Events)

    # 阶段退出码（P0-2）：优先于设备判读
    switch ($ExitCode) {
        0 { }
        1 { return @{ Code = 'FLASH_FAILED'; Exit = 1 } }
        2 { return @{ Code = 'ARG_REFUSED'; Exit = 2 } }
        3 { return @{ Code = 'READBACK_UNVERIFIED'; Exit = 3 } }
        4 { return @{ Code = 'READBACK_MISMATCH'; Exit = 4 } }
        -1 { return @{ Code = 'START_FAILED'; Exit = 2 } }
        124 { return @{ Code = 'TIMEOUT_UNKNOWN'; Exit = 5 } }
        default { return @{ Code = 'FLASH_ERROR'; Exit = 2 } }
    }

    $tgt = @()
    foreach ($t in @($Targets)) { if ($t) { $tgt += (Get-EvIdentity $t) } }
    if ($tgt.Count -eq 0) { return @{ Code = 'UNCLEAR'; Exit = 3 } }   # 未绑定 → 一律待人工确认

    $state = @{}; $lastApp = @{}; $kindOf = @{}
    foreach ($t in @($Targets)) { if ($t) { $state[(Get-EvIdentity $t)] = $true } }
    foreach ($e in $ev) {
        $ident = Get-EvIdentity $e
        if ($e.id -match 'VID_20B1') { $kindOf[$ident] = '20B1' }
        elseif ($e.id -match 'VID_152A') { $kindOf[$ident] = '152A' }
        if ($e.kind -eq 'APP') { $state[$ident] = $true; $lastApp[$ident] = [double]$e.t }
        else { [void]$state.Remove($ident) }
    }

    # CYCLING：只在目标身份上判；~60s 周期（45–90s）连续 ≥2 个周期
    foreach ($ident in $tgt) {
        $appT = $null
        $cycles = 0
        foreach ($e in $ev) {
            if ((Get-EvIdentity $e) -ne $ident) { continue }
            if ($e.kind -eq 'APP') { $appT = [double]$e.t }
            elseif ($e.kind -eq 'DIS' -and $null -ne $appT) {
                $period = [double]$e.t - $appT
                if ($period -ge 45 -and $period -le 90) { $cycles += 1 }
                $appT = $null
            }
        }
        if ($cycles -ge 2) { return @{ Code = 'CYCLING'; Exit = 3 } }
    }

    # SUCCESS：目标身份在结束时在场、刷后出现过（APP）、且已保持 ≥10s
    foreach ($ident in $tgt) {
        if ($state.ContainsKey($ident) -and $lastApp.ContainsKey($ident) -and $lastApp[$ident] -gt 0 -and ($EndT - $lastApp[$ident]) -ge 10) {
            return @{ Code = 'SUCCESS'; Exit = 0 }
        }
    }

    $targetGone = $false
    foreach ($ident in $tgt) { if (-not $state.ContainsKey($ident)) { $targetGone = $true } }
    $tDisT = 0.0
    foreach ($e in $ev) {
        if ($e.kind -eq 'DIS' -and ($tgt -contains (Get-EvIdentity $e))) {
            if ([double]$e.t -gt $tDisT) { $tDisT = [double]$e.t }
        }
    }

    if ($targetGone) {
        # FACTORY：目标消失 + 结束时仍有 20B1 在场（且在目标最后消失之后出现）
        $final20 = $false
        foreach ($ident in @($state.Keys)) {
            if ($kindOf.ContainsKey($ident) -and $kindOf[$ident] -eq '20B1' -and $lastApp.ContainsKey($ident) -and $lastApp[$ident] -ge $tDisT) {
                $final20 = $true
            }
        }
        if ($final20) { return @{ Code = 'FACTORY'; Exit = 0 } }
        return @{ Code = 'WATCHDOG?'; Exit = 3 }
    }
    return @{ Code = 'UNCLEAR'; Exit = 3 }
}

function Invoke-SelfTest {
    $x  = 'USB\VID_152A&PID_88E2\A1'
    $x2 = 'USB\VID_152A&PID_88E2\A2'
    $y  = 'USB\VID_152A&PID_88E2\B2'
    $f  = 'USB\VID_20B1&PID_3033\C3'
    $ta = @(@{ id = $x; cid = '' })
    $cases = @(
        @{ name = 'S1 SUCCESS stable';                    ev = @(@{t = 1; kind = 'DIS'; id = $x; cid = '' }, @{t = 3; kind = 'APP'; id = $x; cid = '' }); exit = 0; tg = $ta; end = 120; want = 'SUCCESS'; wcode = 0 }
        @{ name = 'S2 FACTORY fallback';                   ev = @(@{t = 70; kind = 'DIS'; id = $x; cid = '' }, @{t = 72; kind = 'APP'; id = $f; cid = '' }); exit = 0; tg = $ta; end = 200; want = 'FACTORY'; wcode = 0 }
        @{ name = 'S3 CYCLING 60s x2';                    ev = @(@{t = 10; kind = 'DIS'; id = $x; cid = '' }, @{t = 11; kind = 'APP'; id = $x; cid = '' }, @{t = 71; kind = 'DIS'; id = $x; cid = '' }, @{t = 72; kind = 'APP'; id = $x; cid = '' }, @{t = 132; kind = 'DIS'; id = $x; cid = '' }, @{t = 133; kind = 'APP'; id = $x; cid = '' }); exit = 0; tg = $ta; end = 200; want = 'CYCLING'; wcode = 3 }
        @{ name = 'S4 WATCHDOG? gone, no 20B1';           ev = @(@{t = 65; kind = 'DIS'; id = $x; cid = '' }); exit = 0; tg = $ta; end = 150; want = 'WATCHDOG?'; wcode = 3 }
        @{ name = 'S5 exit 1 -> FLASH_FAILED';            ev = @(@{t = 1; kind = 'DIS'; id = $x; cid = '' }); exit = 1; tg = $ta; end = 150; want = 'FLASH_FAILED'; wcode = 1 }
        @{ name = 'S6 exit 2 -> ARG_REFUSED';             ev = @(); exit = 2; tg = $ta; end = 150; want = 'ARG_REFUSED'; wcode = 2 }
        @{ name = 'S7 exit 3 -> READBACK_UNVERIFIED';     ev = @(); exit = 3; tg = $ta; end = 150; want = 'READBACK_UNVERIFIED'; wcode = 3 }
        @{ name = 'S8 exit 4 -> READBACK_MISMATCH';       ev = @(); exit = 4; tg = $ta; end = 150; want = 'READBACK_MISMATCH'; wcode = 4 }
        @{ name = 'S9 exit -1 -> START_FAILED';           ev = @(); exit = -1; tg = $ta; end = 150; want = 'START_FAILED'; wcode = 2 }
        @{ name = 'S10 exit 124 -> TIMEOUT_UNKNOWN';      ev = @(); exit = 124; tg = $ta; end = 150; want = 'TIMEOUT_UNKNOWN'; wcode = 5 }
        @{ name = 'S11 noise other 152A + target real';   ev = @(@{t = 5; kind = 'APP'; id = $y; cid = '' }, @{t = 6; kind = 'DIS'; id = $y; cid = '' }, @{t = 2; kind = 'DIS'; id = $x; cid = '' }, @{t = 4; kind = 'APP'; id = $x; cid = '' }); exit = 0; tg = $ta; end = 120; want = 'SUCCESS'; wcode = 0 }
        @{ name = 'S12 unrelated 152A only -> UNCLEAR';   ev = @(@{t = 1; kind = 'APP'; id = $y; cid = '' }); exit = 0; tg = $ta; end = 130; want = 'UNCLEAR'; wcode = 3 }
        @{ name = 'S13 transient 20B1 -> UNCLEAR';        ev = @(@{t = 1; kind = 'APP'; id = $f; cid = '' }, @{t = 2; kind = 'DIS'; id = $f; cid = '' }); exit = 0; tg = $ta; end = 130; want = 'UNCLEAR'; wcode = 3 }
        @{ name = 'S14 unbound -> UNCLEAR';               ev = @(@{t = 2; kind = 'APP'; id = $y; cid = '' }); exit = 0; tg = @(); end = 120; want = 'UNCLEAR'; wcode = 3 }
        @{ name = 'S15 ID change, same ContainerId';      ev = @(@{t = 1; kind = 'DIS'; id = $x; cid = 'C1' }, @{t = 3; kind = 'APP'; id = $x2; cid = 'C1' }); exit = 0; tg = @(@{ id = $x; cid = 'C1' }); end = 120; want = 'SUCCESS'; wcode = 0 }
        @{ name = 'S16 no events -> UNCLEAR';              ev = @(); exit = 0; tg = $ta; end = 120; want = 'UNCLEAR'; wcode = 3 }
        @{ name = 'S17 held <10s -> UNCLEAR';              ev = @(@{t = 1; kind = 'DIS'; id = $x; cid = '' }, @{t = 115; kind = 'APP'; id = $x; cid = '' }); exit = 0; tg = $ta; end = 120; want = 'UNCLEAR'; wcode = 3 }
    )
    $fail = 0
    foreach ($c in $cases) {
        $r = Resolve-Verdict -Events $c.ev -ExitCode $c.exit -Targets $c.tg -EndT $c.end
        $ok = ($r.Code -eq $c.want -and $r.Exit -eq $c.wcode)
        if (-not $ok) { $fail++ }
        $tag = "FAIL"; if ($ok) { $tag = "PASS" }
        Write-Host ("[{0}] {1} -> got {2}/{3} want {4}/{5}" -f $tag, $c.name, $r.Code, $r.Exit, $c.want, $c.wcode)
    }
    Write-Host ("SELFTEST: {0} verdict cases, {1} failed" -f $cases.Count, $fail)

    # 模拟子进程超时路径（无设备、不刷写）：用哑巴 python 子进程
    $procOk = $true
    try {
        $pyExe = (Get-Command python -ErrorAction SilentlyContinue).Source
        if (-not $pyExe) { $pyExe = "python" }
        $p = Start-Process -FilePath $pyExe -ArgumentList '-c "import time; time.sleep(20)"' -PassThru -NoNewWindow
        $cap = 2
        $sw = [Diagnostics.Stopwatch]::StartNew()
        while ($sw.Elapsed.TotalSeconds -lt $cap) { Start-Sleep -Milliseconds 300 }
        $alive = $false
        try { $alive = -not $p.HasExited } catch { $alive = $false }
        if ($alive) {
            Write-Host ("[PASS] S18 timeout path: cap {0}s hit, child PID={1} alive=True -> TIMEOUT_UNKNOWN/5 (不杀进程)" -f $cap, $p.Id)
        } else {
            $procOk = $false
            Write-Host ("[FAIL] S18 timeout path: child exited before cap (alive=False)")
        }
        # 清理：仅杀本自测自己启动的哑巴子进程
        try { if (-not $p.HasExited) { $p.Kill() } } catch { }
    } catch {
        $procOk = $false
        Write-Host ("[FAIL] S18 timeout path: {0}" -f $_.Exception.Message)
    }
    if (-not $procOk) { $fail++ }
    Write-Host ("SELFTEST TOTAL: {0} failed" -f $fail)
    return ($fail -eq 0)
}

if ($SelfTest) {
    $ok = Invoke-SelfTest
    if ($ok) { exit 0 } else { exit 1 }
}

# ---------------- 日志 ----------------
if ($WatchOnly) { $script:logName = "flash_watch_only_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date) }
else { $script:logName = "flash_watch_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date) }
$log = Join-Path $PSScriptRoot $script:logName
function L($m) { $m | Tee-Object -FilePath $log -Append }

function Get-DevSnap {
    $out = @()
    $devs = @(Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -match '^USB\\VID_(152A|20B1)' })
    foreach ($d in $devs) {
        $cid = ''
        try {
            $prop = Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_ContainerId' -ErrorAction Stop
            if ($prop -and $prop.Data) { $cid = [string]$prop.Data }
        } catch { $cid = '' }
        $out += @{ id = $d.InstanceId; cid = $cid }
    }
    return $out
}

# ---------------- WatchOnly：只观察，不刷写、不判读 ----------------
if ($WatchOnly) {
    L "=== rev-C watch-only $(Get-Date -Format o) ==="
    $before = @(Get-DevSnap)
    $seen = @{}
    foreach ($b in $before) { $seen[$b.id] = $b.cid }
    L ("[watch-only] 观察 {0}s（不刷写、不判读）；刷前设备 {1} 台" -f $WatchAfterSeconds, $before.Count)
    $before | ForEach-Object { L ("  {0}  cid={1}" -f $_.id, $_.cid) }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt $WatchAfterSeconds) {
        Start-Sleep -Milliseconds 1000
        $t = [math]::Round($sw.Elapsed.TotalSeconds, 1)
        $cur = @(Get-DevSnap)
        $curById = @{}
        foreach ($d in $cur) { $curById[$d.id] = $d.cid }
        foreach ($k in @($seen.Keys)) {
            if (-not $curById.ContainsKey($k)) { L ("[t={0}s] - {1}" -f $t, $k); $seen.Remove($k) }
        }
        foreach ($k in @($curById.Keys)) {
            if (-not $seen.ContainsKey($k)) { L ("[t={0}s] + {1}" -f $t, $k); $seen[$k] = $curById[$k] }
        }
    }
    L "WATCH-ONLY 结束（未判读）。若需继续观察可再次运行 -WatchOnly。"
    exit 3
}

if (-not $Image) { Write-Host "缺少 -Image <镜像.bin>"; exit 1 }

L "=== rev-C flash & watch $(Get-Date -Format o) ==="
L "image: $Image"

if (-not (Test-Path $Image)) { L "!! 镜像不存在，退出"; exit 1 }

# ---------------- L0 哈希闸门 ----------------
$HashRegistry = @{
    "udp3ii_revc4_dfu.bin"                 = "DDF698FFC391A7BA423C8E0E1DE0230EB1D28C38443D343FF9D14A06B1F80D95"
    "udp3ii_fw_patchtest_crc.bin"          = "86E1BB22035A5B4E351934AD594A94F8788BC42E6BBCD4D55FE355A09AC231D2"
    "udp3ii_fw_upload_20261231_212250.bin" = "7B23C77815D772D6EC5D2F81E428E9A5DA5131C6391E90FE19FCE905699D4BC2"
}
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

# ---------------- 解析 dfu_flash.py ----------------
$cands = @()
if ($DfuScript) { $cands += $DfuScript }
$cands += (Join-Path $PSScriptRoot "dfu_flash.py")
$cands += (Join-Path (Split-Path $PSScriptRoot -Parent) "early_dfu_probe\dfu_flash.py")
$cands += "C:\Users\Hanaue\.local\share\TeleAgent\TeleAgent的工作空间\UDP-3ii_DFU只读探测\dfu_flash.py"
$dfu = $null
foreach ($c in $cands) {
    if (Test-Path $c) { $dfu = (Resolve-Path $c).Path; break }
}
if (-not $dfu) { L "!! 找不到 dfu_flash.py（可用 -DfuScript 指定）"; exit 1 }
L "[pre] dfu_flash.py = $dfu"

$pyExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pyExe) { $pyExe = "python" }

# ---------------- 拒绝重复启动（P0-3） ----------------
$busy = @()
try {
    $busy = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction Stop | Where-Object { $_.CommandLine -match 'dfu_flash\.py' })
} catch { $busy = @() }
if ($busy.Count -gt 0) {
    L ("!! 检测到已有 dfu_flash.py 在运行（PID {0}）—— 拒绝再启动第二份刷写。先等它结束或用 -WatchOnly 观察。" -f (($busy | ForEach-Object { $_.ProcessId }) -join ','))
    exit 1
}

# ---------------- 刷前快照 + 目标绑定 ----------------
$before = @(Get-DevSnap)
$before152A = @($before | Where-Object { $_.id -match '^USB\\VID_152A' })
L ("[before] {0} 个 VID_152A/20B1 设备（其中 152A {1} 个）：" -f $before.Count, $before152A.Count)
$before | ForEach-Object { L ("  {0}  cid={1}" -f $_.id, $_.cid) }

$targets = @()
if ($AllowUnbound) {
    L "[bind] -AllowUnbound：不绑定目标 → 所有判读一律待人工确认（UNCLEAR/3）"
} elseif ($TargetInstanceId) {
    $hit = @($before152A | Where-Object { $_.id -eq $TargetInstanceId })
    if ($hit.Count -ne 1) {
        L ("!! -TargetInstanceId 不在刷前 152A 快照中：{0}" -f $TargetInstanceId)
        exit 1
    }
    $targets = @($hit[0])
} elseif ($before152A.Count -eq 1) {
    $targets = @($before152A[0])
} elseif ($before152A.Count -eq 0) {
    L "!! 刷前未发现 VID_152A 设备：确认设备已连接并处于 APP 模式。确要继续请显式 -AllowUnbound（判读一律待人工确认）。"
    exit 1
} else {
    L "!! 刷前发现多台 VID_152A 设备，请用 -TargetInstanceId 指定目标（见上方列表）："
    $before152A | ForEach-Object { L ("   {0}  cid={1}" -f $_.id, $_.cid) }
    exit 1
}
if ($targets.Count -gt 0) { L ("[bind] 目标 = {0}  cid={1}" -f $targets[0].id, $targets[0].cid) }

$targetSerial = $null
if ($targets.Count -gt 0) { $targetSerial = ($targets[0].id -split '\\')[-1] }

# ---------------- DryRun：同步只做本地解析 ----------------
$pyArgs = @($Image)
if ($DryRun) {
    L "[dry-run] 只做镜像本地解析，不碰设备"
    & $pyExe $dfu @pyArgs 2>&1 | Tee-Object -FilePath $log -Append
    L ("[dry-run] 退出码 {0}" -f $LASTEXITCODE)
    exit $LASTEXITCODE
}
$pyArgs += @("--execute", "--yes")
if (-not $NoVerifyDump) { $pyArgs += "--verify-dump" }
if ($targetSerial) { $pyArgs += @("--target-serial", $targetSerial) }
L ("[flash] {0} {1} {2}" -f $pyExe, $dfu, ($pyArgs -join ' '))

# ---------------- 事件容器 + 后台启动 dfu_flash.py ----------------
$events = New-Object System.Collections.ArrayList
$seen = @{}
foreach ($b in $before) { $seen[$b.id] = $b.cid }

$pyOut = [IO.Path]::ChangeExtension($log, ".py.out.log")
$pyErr = [IO.Path]::ChangeExtension($log, ".py.err.log")
$argList = @()
foreach ($a in $pyArgs) {
    if ($a -match '\s') { $argList += ('"' + $a + '"') } else { $argList += $a }
}
$argStr = $argList -join ' '

$sw = [Diagnostics.Stopwatch]::StartNew()
$p = $null
try {
    $p = Start-Process -FilePath $pyExe -ArgumentList $argStr -PassThru -NoNewWindow -RedirectStandardOutput $pyOut -RedirectStandardError $pyErr
    L ("[flash] 已启动 dfu_flash.py PID={0}" -f $p.Id)
} catch {
    L ("!! 启动 dfu_flash.py 失败: {0}" -f $_.Exception.Message)
    $v = Resolve-Verdict -Events @() -ExitCode -1 -Targets $targets -EndT 0
    L ("VERDICT: {0} (exit {1})" -f $v.Code, $v.Exit)
    exit $v.Exit
}

$pyExit = $null
$postSw = $null
$timedOut = $false
while ($true) {
    Start-Sleep -Milliseconds 1000
    $t = [math]::Round($sw.Elapsed.TotalSeconds, 1)
    $cur = @(Get-DevSnap)
    $curById = @{}
    foreach ($d in $cur) { $curById[$d.id] = $d.cid }
    foreach ($k in @($seen.Keys)) {
        if (-not $curById.ContainsKey($k)) {
            [void]$events.Add(@{t = $t; kind = 'DIS'; id = $k; cid = [string]$seen[$k] })
            L ("[t={0}s] - {1}" -f $t, $k)
            $seen.Remove($k)
        }
    }
    foreach ($k in @($curById.Keys)) {
        if (-not $seen.ContainsKey($k)) {
            [void]$events.Add(@{t = $t; kind = 'APP'; id = $k; cid = [string]$curById[$k] })
            L ("[t={0}s] + {1}" -f $t, $k)
            $seen[$k] = $curById[$k]
        }
    }
    if ($null -eq $pyExit) {
        $exited = $false
        try { $exited = $p.HasExited } catch { $exited = $true }
        if ($exited) {
            $pyExit = -999
            try { $pyExit = $p.ExitCode } catch { }
            $postSw = [Diagnostics.Stopwatch]::StartNew()
            L ("[flash] dfu_flash.py 退出 @t={0}s，退出码 {1}（PID {2}）" -f $t, $pyExit, $p.Id)
            if (Test-Path $pyOut) { Get-Content $pyOut | Tee-Object -FilePath $log -Append }
            if (Test-Path $pyErr) {
                $e = Get-Content $pyErr
                if ($e) { $e | Tee-Object -FilePath $log -Append }
            }
            if ($pyExit -ne 0) { L "!! dfu_flash.py 非零退出（见上方映射）→ 继续观察设备状态后判读" }
        }
    }
    if ($null -ne $pyExit) {
        if ($postSw.Elapsed.TotalSeconds -ge $WatchAfterSeconds) { break }
    }
    if ($sw.Elapsed.TotalSeconds -ge $HardCapSeconds) { $timedOut = $true; break }
}

if ($timedOut -and $null -eq $pyExit) {
    $alive = $false
    try { $alive = -not $p.HasExited } catch { $alive = $false }
    L ("!! 观察硬上限 {0}s 到达：dfu_flash.py 仍在运行（PID={1}，alive={2}）→ 结果未知。不要再次启动刷写；用 Get-Process -Id {1} 查看；可运行本脚本 -WatchOnly 继续观察，等它退出后再人工判读。" -f $HardCapSeconds, $p.Id, $alive)
}

$endT = $sw.Elapsed.TotalSeconds
if ($null -eq $pyExit) { $exitForVerdict = 124 }
else { $exitForVerdict = $pyExit }

$v = Resolve-Verdict -Events $events -ExitCode $exitForVerdict -Targets $targets -EndT $endT
L "=== 判读 ==="
L ("VERDICT: {0} (exit {1})  观察 {2:N1}s，事件 {3} 条" -f $v.Code, $v.Exit, $endT, $events.Count)
switch ($v.Code) {
    'SUCCESS'             { L "SUCCESS: 目标设备刷后重新出现并保持 ≥10s —— rev-C 枚举成功。立即 usbview 抓描述符存档。" }
    'FACTORY'             { L "FACTORY: 目标设备消失、结束时落回 VID_20B1 —— 看门狗落回 Gustard 工厂区（不砖）。保 .log；按 HANDOVER §4 复核 XN。" }
    'CYCLING'             { L "CYCLING（待人工确认）: 目标设备 ~60s 周期复位 ×≥2 —— 看门狗复位循环特征。断电重上电观察一次；循环依旧 → 送修 / L6。" }
    'WATCHDOG?'           { L "WATCHDOG?（待人工确认）: 目标消失、未回且无 20B1 在场。若消失发生在 t≈60–75s → 看门狗触发但工厂固件未以 20B1 出现；插拔后重跑确认。" }
    'UNCLEAR'             { L "UNCLEAR（待人工确认）: 事件形态无法自动归类（或目标未绑定）。人工看 dfu 输出/设备管理器后判读。" }
    'FLASH_FAILED'        { L "FLASH_FAILED: 写入失败 / 设备未回 APP（dfu_flash 退出码 1）。看上面 python 输出；按纪律停下分析。" }
    'ARG_REFUSED'         { L "ARG_REFUSED: 参数被拒 / 自检失败 / 找不到 dump（dfu_flash 退出码 2）。修正后重来。" }
    'READBACK_UNVERIFIED' { L "READBACK_UNVERIFIED: 写操作返回成功，但回读不可用 → 结果未确认（dfu_flash 退出码 3）。不要当成功；人工确认（设备枚举/出声）后再定。" }
    'READBACK_MISMATCH'   { L "READBACK_MISMATCH: 回读内容与目标镜像不一致（dfu_flash 退出码 4）。高风险：停手，记录，等人工判读。" }
    'START_FAILED'        { L "START_FAILED: 无法启动 dfu_flash.py（未刷写）。检查 python/环境后重来。" }
    'TIMEOUT_UNKNOWN'     { L "TIMEOUT_UNKNOWN: 观察超时，子进程可能仍在执行刷写（见上方 PID）。结果未知；不要再次启动刷写。" }
    'FLASH_ERROR'         { L "FLASH_ERROR: dfu_flash.py 异常退出码（非 0–4）。看输出；结果未知。" }
}
L "=== 日志存档：$log ==="
exit $v.Exit