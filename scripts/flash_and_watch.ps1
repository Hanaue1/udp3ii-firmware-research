# flash_and_watch.ps1 — rev-C 首刷监视器（2027-01-02 外部审核整改版）
#
# 用法：
#   .\flash_and_watch.ps1 -Image <镜像.bin> [-ExpectedHash <sha256>] [-WatchAfterSeconds 120]
#                          [-DryRun] [-NoVerifyDump] [-AllowUnknownHash] [-DfuScript <path>] [-SelfTest]
#
# 与旧版差异（审核 P0-4 / P0-5 整改）：
#   * watcher 先起：dfu_flash.py 以 Start-Process 后台启动，1s 轮询同时覆盖 刷写前 / 刷写中 / 刷写后；
#     刷写脚本退出后再观察 -WatchAfterSeconds 秒（默认 120）
#   * 目标绑定：刷前快照里 VID_152A 设备的 InstanceId 记为目标；CYCLING 只在目标设备上判定
#     （~60s 周期复位 = 出现后 45–90s 消失，连续 ≥2 个周期）
#   * 退出码传播：0=SUCCESS / FACTORY；2=dfu_flash.py 非零退出（失败）；3=待人工确认（CYCLING / WATCHDOG? / UNCLEAR）；1=L0 闸门或参数拒绝
#   * -SelfTest：合成事件序列离线自测判读逻辑（不碰设备、不刷写）
#
# 行为：
#   0) L0 哈希闸门：镜像 SHA256 必须与 -ExpectedHash 或内置登记表（= firmware-rev-c/ARTIFACTS.md）一致，
#      且尺寸必须 119808，否则拒绝刷写（防拿错文件/位腐）
#   1) 刷前快照（VID_152A / VID_20B1），绑定目标 InstanceId
#   2) 后台启动 dfu_flash.py（非 DryRun 时带 --execute --yes [--verify-dump]）
#   3) 总窗口内轮询设备集合，记录 APPEARED/DISAPPEARED 事件（时间戳）
#   4) 判读并写日志
#   5) 以判读/退出码退出
#
# 刷写日纪律（务必遵守）：
#   * 台式机或接交流电的笔记本，系统设为不睡眠；设备直插主机 USB 口
#   * 刷写期间不动 USB 线、不开其他大负载任务
#   * 一次失败 → 停下看日志分析，不连续重试（dfu_flash.py 已默认不自动恢复；需显式 --auto-recover）
param(
    [string]$Image,
    [string]$ExpectedHash,
    [int]$WatchAfterSeconds = 120,
    [switch]$DryRun,
    [switch]$NoVerifyDump,
    [switch]$AllowUnknownHash,
    [string]$DfuScript,
    [switch]$SelfTest
)
$ErrorActionPreference = "Continue"

# ---------------- 判读核心（纯函数，-SelfTest 直接测它） ----------------

function Resolve-Verdict {
    param([array]$Events, [int]$ExitCode, [string[]]$Before152A, [double]$EndT)

    $ev = @($Events)
    if ($ExitCode -ne 0) { return @{ Code = 'FLASH_FAILED'; Exit = 2 } }

    foreach ($e in $ev) {
        if ($e.kind -eq 'APP' -and $e.id -match 'VID_20B1') { return @{ Code = 'FACTORY'; Exit = 0 } }
    }

    # CYCLING：只对刷前绑定的目标 InstanceId 判；~60s 周期（45–90s）连续 ≥2 个周期
    $before = @()
    foreach ($id in $Before152A) { if ($id) { $before += $id } }
    foreach ($id in $before) {
        $appT = $null
        $cycles = 0
        foreach ($e in $ev) {
            if ($e.id -ne $id) { continue }
            if ($e.kind -eq 'APP') { $appT = [double]$e.t }
            elseif ($e.kind -eq 'DIS' -and $null -ne $appT) {
                $period = [double]$e.t - $appT
                if ($period -ge 45 -and $period -le 90) { $cycles += 1 }
                $appT = $null
            }
        }
        if ($cycles -ge 2) { return @{ Code = 'CYCLING'; Exit = 3 } }
    }

    # 结束时 152A 设备成员
    $state = @{}
    foreach ($id in $before) { $state[$id] = $true }
    foreach ($e in $ev) {
        if ($e.id -notmatch 'VID_152A') { continue }
        if ($e.kind -eq 'APP') { $state[$e.id] = $true }
        else { [void]$state.Remove($e.id) }
    }

    # SUCCESS：刷后出现过 152A 设备（APP 事件），且在观察结束时已保持 ≥10s
    foreach ($id in @($state.Keys)) {
        $lastApp = 0.0
        foreach ($e in $ev) {
            if ($e.id -eq $id -and $e.kind -eq 'APP' -and [double]$e.t -gt $lastApp) { $lastApp = [double]$e.t }
        }
        if ($lastApp -gt 0 -and ($EndT - $lastApp) -ge 10) { return @{ Code = 'SUCCESS'; Exit = 0 } }
    }

    # WATCHDOG?：刷前目标消失且结束时没有任何 152A 设备（也没有 20B1）
    $gone = $false
    foreach ($id in $before) { if (-not $state.ContainsKey($id)) { $gone = $true } }
    if ($gone -and @($state.Keys).Count -eq 0) { return @{ Code = 'WATCHDOG?'; Exit = 3 } }

    return @{ Code = 'UNCLEAR'; Exit = 3 }
}

function Invoke-SelfTest {
    $x = 'USB\VID_152A&PID_88E2\A1'
    $y = 'USB\VID_152A&PID_88E2\B2'
    $f = 'USB\VID_20B1&PID_3033\C3'
    $cases = @(
        @{ name = 'S1 SUCCESS stable';               ev = @(@{t = 1; kind = 'DIS'; id = $x }, @{t = 3; kind = 'APP'; id = $x });   exit = 0; before = @($x); end = 120; want = 'SUCCESS'; wcode = 0 }
        @{ name = 'S2 FACTORY fallback';              ev = @(@{t = 70; kind = 'DIS'; id = $x }, @{t = 72; kind = 'APP'; id = $f }); exit = 0; before = @($x); end = 200; want = 'FACTORY'; wcode = 0 }
        @{ name = 'S3 CYCLING 60s x2';                 ev = @(@{t = 10; kind = 'DIS'; id = $x }, @{t = 11; kind = 'APP'; id = $x }, @{t = 71; kind = 'DIS'; id = $x }, @{t = 72; kind = 'APP'; id = $x }, @{t = 132; kind = 'DIS'; id = $x }, @{t = 133; kind = 'APP'; id = $x }); exit = 0; before = @($x); end = 200; want = 'CYCLING'; wcode = 3 }
        @{ name = 'S4 WATCHDOG? gone, no 20B1';        ev = @(@{t = 65; kind = 'DIS'; id = $x });                                   exit = 0; before = @($x); end = 150; want = 'WATCHDOG?'; wcode = 3 }
        @{ name = 'S5 FLASH_FAILED (exit 2)';          ev = @(@{t = 1; kind = 'DIS'; id = $x });                                    exit = 2; before = @($x); end = 150; want = 'FLASH_FAILED'; wcode = 2 }
        @{ name = 'S6 noise: other 152A not target';   ev = @(@{t = 5; kind = 'APP'; id = $y }, @{t = 6; kind = 'DIS'; id = $y }, @{t = 2; kind = 'DIS'; id = $x }, @{t = 4; kind = 'APP'; id = $x }); exit = 0; before = @($x); end = 120; want = 'SUCCESS'; wcode = 0 }
        @{ name = 'S7 no events -> UNCLEAR';           ev = @();                                                                   exit = 0; before = @($x); end = 120; want = 'UNCLEAR'; wcode = 3 }
        @{ name = 'S8 held <10s -> UNCLEAR';           ev = @(@{t = 1; kind = 'DIS'; id = $x }, @{t = 115; kind = 'APP'; id = $x }); exit = 0; before = @($x); end = 120; want = 'UNCLEAR'; wcode = 3 }
        @{ name = 'S9 unbound 152A appears & holds';   ev = @(@{t = 2; kind = 'APP'; id = $y });                                   exit = 0; before = @();   end = 120; want = 'SUCCESS'; wcode = 0 }
    )
    $fail = 0
    foreach ($c in $cases) {
        $r = Resolve-Verdict -Events $c.ev -ExitCode $c.exit -Before152A $c.before -EndT $c.end
        $ok = ($r.Code -eq $c.want -and $r.Exit -eq $c.wcode)
        if (-not $ok) { $fail++ }
        $tag = "FAIL"; if ($ok) { $tag = "PASS" }
        Write-Host ("[{0}] {1} -> got {2}/{3} want {4}/{5}" -f $tag, $c.name, $r.Code, $r.Exit, $c.want, $c.wcode)
    }
    Write-Host ("SELFTEST: {0} cases, {1} failed" -f $cases.Count, $fail)
    return ($fail -eq 0)
}

if ($SelfTest) {
    $ok = Invoke-SelfTest
    if ($ok) { exit 0 } else { exit 1 }
}

if (-not $Image) { Write-Host "缺少 -Image <镜像.bin>"; exit 1 }

# ---------------- 日志 ----------------
$log = Join-Path $PSScriptRoot ("flash_watch_{0:yyyyMMdd_HHmmss}.log" -f (Get-Date))
function L($m) { $m | Tee-Object -FilePath $log -Append }

L "=== rev-C flash & watch $(Get-Date -Format o) ==="
L "image: $Image"

# ---------------- 前置：镜像存在 ----------------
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

# ---------------- 解析 dfu_flash.py（dump 路径由 dfu_flash.py 自行解析：UDP3II_DUMP 或相对目录） ----------------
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

# ---------------- 快照 ----------------
function GetDevSnap {
    Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -match '^USB\\VID_(152A|20B1)' } |
        ForEach-Object { $_.InstanceId }
}

# ---------------- DryRun：同步只做本地解析，不刷写、不监视 ----------------
$pyArgs = @($Image)
if (-not $DryRun) {
    $pyArgs += @("--execute", "--yes")
    if (-not $NoVerifyDump) { $pyArgs += "--verify-dump" }
} 
if ($DryRun) {
    L "[dry-run] 只做镜像本地解析，不碰设备"
    & $pyExe $dfu @pyArgs 2>&1 | Tee-Object -FilePath $log -Append
    L ("[dry-run] 退出码 {0}" -f $LASTEXITCODE)
    exit $LASTEXITCODE
}
L ("[flash] {0} {1} {2}" -f $pyExe, $dfu, ($pyArgs -join ' '))

# ---------------- 刷前快照 + 目标绑定 ----------------
$before = @(GetDevSnap)
$before152A = @($before | Where-Object { $_ -match '^USB\\VID_152A' })
L ("[before] {0} 个 VID_152A/20B1 设备（其中 152A 目标 {1} 个）：" -f $before.Count, $before152A.Count)
$before | ForEach-Object { L "  $_" }
if ($before152A.Count -eq 0) { L "[bind] 警告：刷前无 152A 设备 → 目标未绑定，判读按出现设备做（结果需人工确认）" }
elseif ($before152A.Count -gt 1) { L "[bind] 警告：刷前有多台 152A 设备 → 全部记为候选目标" }

# ---------------- 事件容器 + 后台启动 dfu_flash.py ----------------
$events = New-Object System.Collections.ArrayList
$seen = @{}
foreach ($b in $before) { $seen[$b] = $true }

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
} catch {
    L ("!! 启动 dfu_flash.py 失败: {0}" -f $_.Exception.Message)
    exit 2
}

$pyExit = $null
$postSw = $null
$hardCap = 900
while ($true) {
    Start-Sleep -Milliseconds 1000
    $t = [math]::Round($sw.Elapsed.TotalSeconds, 1)
    $cur = @(GetDevSnap)
    $curSet = @{}
    foreach ($d in $cur) { $curSet[$d] = $true }
    foreach ($k in @($seen.Keys)) {
        if (-not $curSet.ContainsKey($k)) {
            [void]$events.Add(@{t = $t; kind = 'DIS'; id = $k })
            L ("[t={0}s] - {1}" -f $t, $k)
            $seen.Remove($k)
        }
    }
    foreach ($k in @($curSet.Keys)) {
        if (-not $seen.ContainsKey($k)) {
            [void]$events.Add(@{t = $t; kind = 'APP'; id = $k })
            L ("[t={0}s] + {1}" -f $t, $k)
            $seen[$k] = $true
        }
    }
    if ($null -eq $pyExit) {
        $exited = $false
        try { $exited = $p.HasExited } catch { $exited = $true }
        if ($exited) {
            $pyExit = -999
            try { $pyExit = $p.ExitCode } catch { }
            $postSw = [Diagnostics.Stopwatch]::StartNew()
            L ("[flash] dfu_flash.py 退出 @t={0}s，退出码 {1}" -f $t, $pyExit)
            if (Test-Path $pyOut) { Get-Content $pyOut | Tee-Object -FilePath $log -Append }
            if (Test-Path $pyErr) {
                $e = Get-Content $pyErr
                if ($e) { $e | Tee-Object -FilePath $log -Append }
            }
            if ($pyExit -ne 0) { L "!! dfu_flash.py 非零退出 → 判定 FLASH_FAILED（仍继续观察设备状态）" }
        }
    }
    if ($null -ne $pyExit) {
        if ($postSw.Elapsed.TotalSeconds -ge $WatchAfterSeconds) { break }
    }
    if ($sw.Elapsed.TotalSeconds -ge $hardCap) { L ("!! 观察硬上限 {0}s 到达，强制结束" -f $hardCap); break }
}

if ($null -eq $pyExit) { $pyExit = 99; L "!! dfu_flash.py 未在硬上限内退出（超时，按失败处理）" }
$endT = $sw.Elapsed.TotalSeconds

$v = Resolve-Verdict -Events $events -ExitCode $pyExit -Before152A $before152A -EndT $endT
L "=== 判读 ==="
L ("VERDICT: {0} (exit {1})  观察 {2:N1}s，事件 {3} 条" -f $v.Code, $v.Exit, $endT, $events.Count)
switch ($v.Code) {
    'SUCCESS'      { L "SUCCESS: 刷后出现 152A 设备并保持 ≥10s —— rev-C 枚举成功。立即 usbview 抓描述符存档。" }
    'FACTORY'      { L "FACTORY: 152A 消失后出现 VID_20B1 —— 看门狗落回 Gustard 工厂区（原厂固件复活，不砖）。保 .log；按 HANDOVER §4 复核 XN。" }
    'CYCLING'      { L "CYCLING（待人工确认）: 目标设备 ~60s 周期复位 ×≥2 —— 看门狗复位循环特征（擦不动或持续无 host）。断电重上电观察一次；循环依旧 → 送修 / L6。" }
    'WATCHDOG?'    { L "WATCHDOG?（待人工确认）: 目标 152A 消失、未回且无 20B1。若消失发生在 t≈60–75s → 看门狗触发但工厂固件未以 20B1 出现；插拔后重跑确认。" }
    'UNCLEAR'      { L "UNCLEAR（待人工确认）: 事件形态无法自动归类。人工看 dfu 输出/设备管理器后判读。" }
    'FLASH_FAILED' { L "FLASH_FAILED: dfu_flash.py 退出码非零。看上面 python 输出；按纪律停下分析，不连续重试。" }
}
L "=== 日志存档：$log ==="
exit $v.Exit