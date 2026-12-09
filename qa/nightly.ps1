<#
.SYNOPSIS
    Nightly QA for the Belfast map (T-309): build, G0 to G4, digest, clean shutdown. No LLM session.

.DESCRIPTION
    What it does (docs/nightly.md has the details):
      1. Preflight: exit at once, changing nothing, if any BeamNG process exists (exit 2), if it is
         09:00-18:00 and -AllowDaytime is not given (exit 3), or if another nightly run holds
         H:\BelfastData\nightly\nightly.lock (exit 4).
      2. Source: a dedicated git worktree H:\BelfastData\nightly\src, detached at -Ref (default: local dev),
         plus a plain clone of MapNG at the pinned commit with the belfast patches applied.
      3. Stages: build, G0, install, G1G2, G3, sweep, G4, digest. Each external command is a child process
         with a timeout; on timeout only that child's process tree is killed.
      4. Cleanup, always: stop our game, unload the local model, stop the LM Studio server if it was not
         running before, remove the lock, then check that nothing is left running.

    Output: H:\BelfastData\nightly\runs\<yyyy-MM-dd_HHmmss>\ (nightly.log, summary.json, build, static, digest,
    logs), copied to H:\BelfastData\reports\latest\ (nightly.log, summary.json, DIGEST.md).

    Exit codes: 0 ran to the end and nothing is left running (gate results are in summary.json, not here);
    1 tool error (the script failed, or a stage ended in error or timeout); 2 BeamNG already running;
    3 daytime; 4 another nightly run holds the lock; 5 something was left running.

    This script never registers a scheduled task. qa\nightly_task.ps1 does that.

.PARAMETER Ref
    Git ref to test (default: ref_default in config\nightly.json, local dev).
.PARAMETER AllowDaytime
    Allow a run between 09:00 and 18:00 and ignore the 08:30 deadline. Never for the unattended run.
.PARAMETER NoUpdate
    Do not re-run a newer copy of this script found in the checkout (used for the re-run itself).
.PARAMETER Only
    Run only these stages: build, G0, install, G1G2, G3, sweep, G4, digest (G1 and G2 mean G1G2).
.PARAMETER Skip
    Skip these stages.
.PARAMETER DryRun
    Print the plan and every command; launch nothing, create nothing.
.PARAMETER Zip
    Use this zip instead of building (for -Only G0 and so on).
.PARAMETER IssuesDir
    Override issues_dir in the config (issue cards are written here).
#>
[CmdletBinding()]
param(
    [string]$Ref = '',
    [switch]$AllowDaytime,
    [switch]$NoUpdate,
    [string[]]$Only = @(),
    [string[]]$Skip = @(),
    [switch]$DryRun,
    [string]$Zip = '',
    [string]$IssuesDir = '',
    [string]$ConfigPath = '',
    [string]$ResumeRunDir = ''
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$ScriptPath = $PSCommandPath
$ScriptRepo = Split-Path -Parent (Split-Path -Parent $ScriptPath)
if (-not $ConfigPath) { $ConfigPath = Join-Path $ScriptRepo 'config\nightly.json' }
$Cfg = Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
if (-not $Ref) { $Ref = [string]$Cfg.ref_default }
$Only = @($Only | ForEach-Object { $_ -split ',' } | Where-Object { $_ } | ForEach-Object { $_.Trim() })
$Skip = @($Skip | ForEach-Object { $_ -split ',' } | Where-Object { $_ } | ForEach-Object { $_.Trim() })
$StageNames = @('build', 'G0', 'install', 'G1G2', 'G3', 'sweep', 'G4', 'digest')
function ConvertTo-StageName([string]$n) {
    if ($n -eq 'G1' -or $n -eq 'G2') { return 'G1G2' }
    foreach ($s in $StageNames) { if ($s -ieq $n) { return $s } }
    throw "unknown stage '$n' (stages: $($StageNames -join ', '))"
}
$Only = @($Only | ForEach-Object { ConvertTo-StageName $_ })
$Skip = @($Skip | ForEach-Object { ConvertTo-StageName $_ })

# ------------------------------------------------------------------ constants and paths
$MainRepo = [string]$Cfg.main_repo
$NightlyRoot = [string]$Cfg.nightly_root
$Src = Join-Path $NightlyRoot 'src'
$MapngDir = Join-Path $NightlyRoot 'mapng'
$RunsRoot = Join-Path $NightlyRoot 'runs'
$StampDir = Join-Path $NightlyRoot 'stamps'
$PrevDir = Join-Path $NightlyRoot 'previous'
$LockPath = Join-Path $NightlyRoot 'nightly.lock'
$LatestDir = [string]$Cfg.reports_latest
$QaRoot = 'H:\BelfastData\qa'
$GpuLock = 'H:\BelfastData\gpu.lock'
$GameState = 'H:\BelfastData\game.state.json'
$Level = [string]$Cfg.level
$IssuesPath = if ($IssuesDir) { $IssuesDir } else { [string]$Cfg.issues_dir }
$LmsExe = if ($env:LMS_EXE) { $env:LMS_EXE } else { Join-Path $env:USERPROFILE '.lmstudio\bin\lms.exe' }
$QaMods = [string]$Cfg.qa_mods_dir
$InstallTarget = Join-Path $QaMods ($Level + '.zip')
$LmUrl = 'http://127.0.0.1:1234/v1/models'

$env:UV_CACHE_DIR = 'H:\BelfastData\cache\uv'
$env:UV_PYTHON_INSTALL_DIR = 'H:\BelfastData\uv-python'
$env:NPM_CONFIG_CACHE = 'H:\BelfastData\cache\npm'
$env:BELFAST_MAPNG_ROOT = $MapngDir
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONUTF8 = '1'

$StartedAt = Get-Date
$DeadlineDt = [datetime]::MaxValue
$HardStopDt = [datetime]::MaxValue
$ReexecDone = $false
$Stamp = $StartedAt.ToString('yyyy-MM-dd_HHmmss')
$RunDir = ''
$LogDir = ''
$ExitCode = 0
$Gates = [ordered]@{}
foreach ($g in 'G0', 'G1', 'G2', 'G3', 'G4') { $Gates[$g] = [ordered]@{ result = 'not-run'; reason = 'not reached' } }
$Stages = [ordered]@{}
$St = @{
    zip = $null; zipReason = ''; installBlock = ''; gameFail = ''
    sweepDir = $null; staticDir = $null; probeDir = $null; driveDir = $null
    child = $null; lockHeld = $false; lmWasUp = $false; transcript = $false
    toolError = $false; srcSha = ''; mapngPin = ''; leftovers = @(); why = ''
}
$Sum = [ordered]@{
    tool = 'qa/nightly.ps1'; started = $StartedAt.ToString('s'); finished = $null; ref = $Ref; ref_sha = ''
    dry_run = [bool]$DryRun; allow_daytime = [bool]$AllowDaytime; only = $Only; skip = $Skip
    area = [string]$Cfg.area; dem = [string]$Cfg.dem; level = $Level; run_dir = ''
    deadline = $null; hard_stop = $null; exit_code = $null; exit_meaning = ''
    installed_zip = [ordered]@{ target = $InstallTarget; sha256 = ''; replaced_sha256 = ''; replaced_copy = '' }
    mapng = [ordered]@{ pin = ''; dir = $MapngDir }
    lm_studio_server_running_before = $false; gpu_lock_at_start = ''
    gates = $Gates; stages = $Stages; leftovers = @(); pruned_build_zips = @()
}

function Write-Log([string]$Msg) { Write-Host ("[{0}] {1}" -f (Get-Date).ToString('HH:mm:ss'), $Msg) }

function Get-NextAt([datetime]$From, [string]$HHmm) {
    $t = $From.Date + [TimeSpan]::Parse($HHmm)
    if ($t -le $From) { $t = $t.AddDays(1) }
    return $t
}

# ------------------------------------------------------------------ summary
function Save-Summary {
    if ($DryRun -or -not $RunDir) { return }
    $Sum.finished = (Get-Date).ToString('s')
    $json = $Sum | ConvertTo-Json -Depth 9
    [System.IO.File]::WriteAllText((Join-Path $RunDir 'summary.json'), $json, (New-Object System.Text.UTF8Encoding($false)))
}

function New-Rec([string]$Name) {
    $rec = [ordered]@{
        name = $Name; started = (Get-Date).ToString('s'); ended = $null; seconds = $null; exit_code = $null
        result = 'running'; reason = ''; outputs = [ordered]@{}; commands = @()
    }
    $Stages[$Name] = $rec
    return $rec
}

function Close-Rec($Rec, [string]$Result, [string]$Reason, $Exit) {
    $Rec.ended = (Get-Date).ToString('s')
    $Rec.seconds = [math]::Round(((Get-Date) - [datetime]$Rec.started).TotalSeconds, 1)
    if ($Result -eq 'skipped' -or $Result -eq 'not-selected') { $Rec.seconds = 0 }
    $Rec.result = $Result
    $Rec.reason = $Reason
    if ($null -ne $Exit) { $Rec.exit_code = $Exit }
    if ($Result -eq 'error' -or $Result -eq 'timeout') { $St.toolError = $true }
    Write-Log ("stage {0}: {1}{2} ({3} s)" -f $Rec.name, $Result, $(if ($Reason) { ' - ' + $Reason } else { '' }), $Rec.seconds)
    Save-Summary
}

function Set-Gate([string]$Gate, [string]$Result, [string]$Reason) {
    $Gates[$Gate] = [ordered]@{ result = $Result; reason = $Reason }
    Write-Log ("gate {0}: {1} - {2}" -f $Gate, $Result, $Reason)
}

function Add-SkipRec([string]$Name, [string]$Result, [string]$Reason) {
    $rec = New-Rec $Name
    Close-Rec $rec $Result $Reason $null
}

function Test-Selected([string]$Name) {
    if ($Only.Count -gt 0 -and $Only -notcontains $Name) { return $false }
    if ($Skip -contains $Name) { return $false }
    return $true
}

function Get-Remaining {
    return ($HardStopDt - (Get-Date)).TotalSeconds
}

function Test-PastDeadline {
    if ($AllowDaytime) { return $false }
    return ((Get-Date) -ge $DeadlineDt)
}

# Returns $true if the stage should run; otherwise records why not.
function Test-StageStart([string]$Name, [string]$BlockReason, [bool]$UseDeadline) {
    if (-not (Test-Selected $Name)) {
        $St.why = 'stage not selected (-Only or -Skip)'
        if (-not $DryRun) { Add-SkipRec $Name 'not-selected' $St.why } else { Write-Log "DRYRUN stage $Name not selected" }
        return $false
    }
    if ($BlockReason) {
        $St.why = $BlockReason
        if (-not $DryRun) { Add-SkipRec $Name 'skipped' $BlockReason } else { Write-Log "DRYRUN stage $Name would be skipped: $BlockReason" }
        return $false
    }
    if ($UseDeadline -and (Test-PastDeadline)) {
        $St.why = 'deadline ' + [string]$Cfg.deadline + ' passed before the stage could start'
        if (-not $DryRun) { Add-SkipRec $Name 'skipped' $St.why }
        return $false
    }
    return $true
}

function Get-StageTimeout([string]$Key) {
    $t = [int]$Cfg.timeouts_s.$Key
    if (-not $AllowDaytime) {
        $rem = [int][math]::Floor((Get-Remaining))
        if ($rem -lt $t) { $t = $rem }
    }
    return $t
}

# ------------------------------------------------------------------ helpers: processes, git
function Quote-Arg([string]$a) {
    if ($a -eq '') { return '""' }
    if ($a -match '[\s"]') { return '"' + $a.Replace('"', '\"') + '"' }
    return $a
}

function Stop-Tree([int]$ProcId) {
    & taskkill.exe /PID $ProcId /T /F 2>&1 | Out-Null
}

function Show-Tail([string]$Path, [int]$N) {
    if (Test-Path -LiteralPath $Path) {
        $lines = @(Get-Content -LiteralPath $Path -Tail $N -ErrorAction SilentlyContinue)
        foreach ($l in $lines) { Write-Host ('    | ' + $l) }
    }
}

# After a timeout kill: stop our game (if its state file exists) and unload the model, so the next stage starts clean.
function Invoke-PostTimeoutCleanup {
    $root = if (Test-Path -LiteralPath (Join-Path $Src 'tools\gamectl.py')) { $Src } else { $ScriptRepo }
    try {
        if (Test-Path -LiteralPath $GameState) {
            Write-Log 'after the timeout: game state file exists, running gamectl stop'
            & (Get-Uv) (Get-PyArgs @('requests', 'pillow') (Join-Path $root 'tools\gamectl.py') @('stop')) | Out-Null
        }
        Write-Log 'after the timeout: unloading the local model'
        & (Get-Uv) (Get-PyArgs @('requests', 'pillow') (Join-Path $root 'tools\vlm.py') @('unload')) | Out-Null
    }
    catch { Write-Log ('after the timeout: cleanup failed: ' + $_.Exception.Message) }
}

# Run one child process with a timeout and logs. Returns ExitCode, TimedOut, Seconds, OutFile, ErrFile.
function Invoke-Child {
    param([string]$Label, [string]$File, [string[]]$ArgList, [int]$TimeoutS, [string]$WorkDir, [int]$Tail = 8)
    $argStr = ($ArgList | ForEach-Object { Quote-Arg $_ }) -join ' '
    Write-Log ("run [{0}] timeout {1}s: {2} {3}" -f $Label, $TimeoutS, $File, $argStr)
    if ($DryRun) {
        return [pscustomobject]@{ ExitCode = 0; TimedOut = $false; Seconds = 0; OutFile = ''; ErrFile = ''; DryRun = $true }
    }
    if ($TimeoutS -lt 20) {
        return [pscustomobject]@{ ExitCode = -2; TimedOut = $false; Seconds = 0; OutFile = ''; ErrFile = ''; DryRun = $false; NoTime = $true }
    }
    $outF = Join-Path $LogDir ($Label + '.out.txt')
    $errF = Join-Path $LogDir ($Label + '.err.txt')
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $p = Start-Process -FilePath $File -ArgumentList $argStr -WorkingDirectory $WorkDir `
        -RedirectStandardOutput $outF -RedirectStandardError $errF -NoNewWindow -PassThru
    $null = $p.Handle
    $St.child = $p
    $timedOut = $false
    while (-not $p.WaitForExit(1000)) {
        if ($sw.Elapsed.TotalSeconds -ge $TimeoutS) {
            $timedOut = $true
            Write-Log "TIMEOUT [$Label] after $TimeoutS s: killing process tree of pid $($p.Id)"
            Stop-Tree $p.Id
            $null = $p.WaitForExit(20000)
            break
        }
    }
    if (-not $timedOut) { $p.WaitForExit() }
    $code = $null
    try { $code = $p.ExitCode } catch { $code = -1 }
    if ($null -eq $code) { $code = -1 }
    $St.child = $null
    $sw.Stop()
    Write-Log ("done [{0}] exit {1} in {2:N1} s{3}" -f $Label, $code, $sw.Elapsed.TotalSeconds, $(if ($timedOut) { ' (timed out)' } else { '' }))
    Show-Tail $outF $Tail
    if ($code -ne 0) { Show-Tail $errF $Tail }
    if ($timedOut -and $Label -notlike 'cleanup*' -and $Label -ne 'gamectl-stop') { Invoke-PostTimeoutCleanup }
    return [pscustomobject]@{ ExitCode = [int]$code; TimedOut = $timedOut; Seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1); OutFile = $outF; ErrFile = $errF; DryRun = $false }
}

function Add-Cmd($Rec, [string]$Label, $R) {
    $Rec.commands += [ordered]@{ label = $Label; exit_code = $R.ExitCode; seconds = $R.Seconds; timed_out = [bool]$R.TimedOut }
}

$Uv = $null
function Get-Uv {
    if (-not $script:Uv) {
        $c = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $c) { throw 'uv not found on PATH' }
        $script:Uv = $c.Source
    }
    return $script:Uv
}

# uv run --no-project --python 3.12 [--with X]... python SCRIPT ARGS
function Get-PyArgs([string[]]$With, [string]$Script, [string[]]$ScriptArgs) {
    $a = @('run', '--no-project', '--python', '3.12')
    foreach ($w in $With) { $a += @('--with', $w) }
    $a += @('python', $Script)
    $a += $ScriptArgs
    return $a
}

function Invoke-Py {
    param([string]$Label, [string[]]$With, [string]$Script, [string[]]$ScriptArgs, [int]$TimeoutS)
    return Invoke-Child -Label $Label -File (Get-Uv) -ArgList (Get-PyArgs $With $Script $ScriptArgs) -TimeoutS $TimeoutS -WorkDir $Src
}

function Invoke-Git {
    param([string[]]$GitArgs, [switch]$AllowFail)
    $out = & git @GitArgs
    $code = $LASTEXITCODE
    if ($code -ne 0 -and -not $AllowFail) { throw "git $($GitArgs -join ' ') failed with exit $code" }
    if ($AllowFail) { return [pscustomobject]@{ Code = $code; Out = @($out) } }
    return @($out)
}

function Assert-Path([string]$Path, [string]$Expected) {
    $a = [System.IO.Path]::GetFullPath($Path).TrimEnd('\')
    $b = [System.IO.Path]::GetFullPath($Expected).TrimEnd('\')
    if ($a -ine $b) { throw "path guard: '$a' is not the expected '$b'; refusing to touch it" }
}

function Get-FileSha([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return '' }
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLower()
}

# hash of a text file with CR removed, so LF and CRLF checkouts of the same script compare equal
function Get-TextSha([string]$Path) {
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $clean = New-Object System.Collections.Generic.List[byte]
    foreach ($b in $bytes) { if ($b -ne 13) { $clean.Add($b) } }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    return ([System.BitConverter]::ToString($sha.ComputeHash($clean.ToArray()))).Replace('-', '').ToLower()
}

# ------------------------------------------------------------------ preflight
function Test-BeamNgRunning {
    return @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'BeamNG*' }).Count -gt 0
}

function Test-LmServer {
    try {
        $r = Invoke-WebRequest -Uri $LmUrl -UseBasicParsing -TimeoutSec 3
        return ($r.StatusCode -eq 200)
    }
    catch { return $false }
}

function Get-LockOwner {
    try {
        $txt = (Get-Content -LiteralPath $LockPath -Raw -ErrorAction Stop)
        if ($txt -match 'pid=(\d+)') { return [int]$Matches[1] }
    }
    catch { }
    return 0
}

function Enter-Lock {
    # one nightly at a time; a lock whose pid is dead is stale
    New-Item -ItemType Directory -Force -Path $NightlyRoot | Out-Null
    for ($i = 0; $i -lt 2; $i++) {
        try {
            $fs = [System.IO.File]::Open($LockPath, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
            $bytes = [System.Text.Encoding]::ASCII.GetBytes(("pid={0} started={1} run={2}`r`n" -f $PID, $StartedAt.ToString('s'), $Stamp))
            $fs.Write($bytes, 0, $bytes.Length)
            $fs.Close()
            $St.lockHeld = $true
            return $true
        }
        catch [System.IO.IOException] {
            $owner = Get-LockOwner
            $alive = $false
            if ($owner -gt 0) { $alive = [bool](Get-Process -Id $owner -ErrorAction SilentlyContinue) }
            if ($alive) { return $false }
            Write-Host "stale nightly lock (pid $owner is not running); removing it"
            Remove-Item -LiteralPath $LockPath -Force -ErrorAction SilentlyContinue
        }
    }
    return $false
}

function Exit-Lock {
    if ($St.lockHeld -and (Test-Path -LiteralPath $LockPath)) {
        if ((Get-LockOwner) -eq $PID) { Remove-Item -LiteralPath $LockPath -Force -ErrorAction SilentlyContinue }
    }
    $St.lockHeld = $false
}

# ------------------------------------------------------------------ prepare: source worktree and MapNG
function Get-Descendants([int]$RootPid) {
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    $found = New-Object System.Collections.Generic.List[object]
    $queue = New-Object System.Collections.Generic.Queue[int]
    $queue.Enqueue($RootPid)
    $seen = @{}
    while ($queue.Count -gt 0) {
        $cur = $queue.Dequeue()
        foreach ($p in $all) {
            if ($p.ParentProcessId -eq $cur -and -not $seen.ContainsKey([int]$p.ProcessId)) {
                $seen[[int]$p.ProcessId] = $true
                $found.Add($p)
                $queue.Enqueue([int]$p.ProcessId)
            }
        }
    }
    return $found.ToArray()
}

# Returns 'ok', or 'reexec' when the checkout holds a newer copy of this script.
function Invoke-Prepare {
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'prepare' }
    try {
        Write-Log "prepare: source worktree $Src at ref '$Ref'"
        $sha = ''
        $r = Invoke-Git -GitArgs @('-C', $MainRepo, 'rev-parse', '--verify', '--quiet', "$Ref^{commit}") -AllowFail
        if ($r.Code -ne 0 -or $r.Out.Count -eq 0) { throw "ref '$Ref' does not resolve to a commit in $MainRepo" }
        $sha = [string]$r.Out[0]
        $St.srcSha = $sha
        $Sum.ref_sha = $sha
        Write-Log "ref $Ref = $sha"
        $lt = @(Invoke-Git -GitArgs @('-C', $MainRepo, 'ls-tree', $sha, 'third_party/mapng'))
        if ($lt.Count -eq 0 -or ([string]$lt[0]) -notmatch '^160000 commit ([0-9a-f]{40})\s') { throw "no MapNG gitlink in $sha" }
        $pin = $Matches[1]
        $St.mapngPin = $pin
        $Sum.mapng.pin = $pin
        Write-Log "MapNG gitlink $pin"

        if ($DryRun) {
            Write-Log "DRYRUN would: git -C $MainRepo worktree add --detach $Src $sha   (first run only)"
            Write-Log "DRYRUN would: git -C $Src checkout --detach --force $sha; git -C $Src reset --hard; git -C $Src clean -fdx   (after asserting the path is $Src)"
            Write-Log "DRYRUN would: clone $MainRepo\.git\modules\third_party\mapng to $MapngDir (first run), reset it to $pin, run: tools\mapng_patches.py apply --reset (BELFAST_MAPNG_ROOT=$MapngDir)"
            Write-Log "DRYRUN would: npm ci --ignore-scripts --prefer-offline in $MapngDir when package-lock.json changed"
            return 'ok'
        }

        New-Item -ItemType Directory -Force -Path $NightlyRoot, $StampDir, $PrevDir | Out-Null
        # --- source worktree
        Assert-Path $Src (Join-Path $NightlyRoot 'src')
        if (-not (Test-Path -LiteralPath (Join-Path $Src '.git'))) {
            if (Test-Path -LiteralPath $Src) {
                $n = @(Get-ChildItem -LiteralPath $Src -Force -ErrorAction SilentlyContinue).Count
                if ($n -gt 0) { throw "$Src exists, is not a git worktree and is not empty; refusing to use it" }
                Remove-Item -LiteralPath $Src -Force
            }
            Invoke-Git -GitArgs @('-C', $MainRepo, 'worktree', 'prune') | Out-Null
            Write-Log "creating worktree $Src"
            Invoke-Git -GitArgs @('-C', $MainRepo, 'worktree', 'add', '--detach', $Src, $sha) | Out-Null
        }
        Assert-Path $Src (Join-Path $NightlyRoot 'src')
        $top = (@(Invoke-Git -GitArgs @('-C', $Src, 'rev-parse', '--show-toplevel')))[0]
        Assert-Path ($top -replace '/', '\') $Src
        Invoke-Git -GitArgs @('-C', $Src, 'checkout', '--quiet', '--detach', '--force', $sha) | Out-Null
        Invoke-Git -GitArgs @('-C', $Src, 'reset', '--hard', '--quiet') | Out-Null
        Invoke-Git -GitArgs @('-C', $Src, 'clean', '-fdx', '--quiet') | Out-Null
        $head = (@(Invoke-Git -GitArgs @('-C', $Src, 'rev-parse', 'HEAD')))[0]
        if ($head -ne $sha) { throw "worktree is at $head, wanted $sha" }
        Write-Log "source worktree ready at $head"

        # --- self-update
        if (-not $NoUpdate) {
            $mine = [System.IO.Path]::GetFullPath($ScriptPath)
            $theirs = Join-Path $Src 'qa\nightly.ps1'
            if ($mine -ine [System.IO.Path]::GetFullPath($theirs) -and (Test-Path -LiteralPath $theirs)) {
                if ((Get-TextSha $mine) -ne (Get-TextSha $theirs)) {
                    Write-Log "the checkout has a different qa\nightly.ps1: re-running that copy once"
                    Close-Rec $rec 'ok' 're-running the checked-out nightly.ps1' $null
                    return 'reexec'
                }
            }
        }

        # --- MapNG: plain clone from the local module repository, no network
        $modRepo = Join-Path $MainRepo '.git\modules\third_party\mapng'
        if (-not (Test-Path -LiteralPath (Join-Path $MapngDir '.git'))) {
            if (-not (Test-Path -LiteralPath $modRepo)) { throw "MapNG module repository not found at $modRepo" }
            if ((Test-Path -LiteralPath $MapngDir) -and @(Get-ChildItem -LiteralPath $MapngDir -Force).Count -gt 0) {
                throw "$MapngDir exists, is not a git clone and is not empty; refusing to use it"
            }
            Write-Log "cloning MapNG from $modRepo"
            Invoke-Git -GitArgs @('clone', '--no-checkout', '--quiet', $modRepo, $MapngDir) | Out-Null
        }
        Assert-Path $MapngDir (Join-Path $NightlyRoot 'mapng')
        $have = Invoke-Git -GitArgs @('-C', $MapngDir, 'cat-file', '-e', "$pin^{commit}") -AllowFail
        if ($have.Code -ne 0) {
            Write-Log "pinned commit not in the clone: fetching from the local module repository"
            Invoke-Git -GitArgs @('-C', $MapngDir, 'fetch', '--quiet', $modRepo, '+refs/heads/*:refs/remotes/module/*') | Out-Null
        }
        $py = Join-Path $Src 'tools\mapng_patches.py'
        $patchState = Invoke-Child -Label 'mapng-patches-status' -File (Get-Uv) -ArgList (Get-PyArgs @() $py @('status')) -TimeoutS 300 -WorkDir $Src
        $dirty = @(Invoke-Git -GitArgs @('-C', $MapngDir, 'status', '--porcelain', '--untracked-files=no'))
        if ($patchState.ExitCode -ne 0 -or $dirty.Count -gt 0) {
            Write-Log "MapNG is not at pin + patches: resetting the nightly clone and applying the series"
            Assert-Path $MapngDir (Join-Path $NightlyRoot 'mapng')
            Invoke-Git -GitArgs @('-C', $MapngDir, 'reset', '--hard', '--quiet') | Out-Null
            Invoke-Git -GitArgs @('-C', $MapngDir, 'checkout', '--quiet', '--detach', $pin) | Out-Null
            $ap = Invoke-Child -Label 'mapng-patches-apply' -File (Get-Uv) -ArgList (Get-PyArgs @() $py @('apply', '--reset')) -TimeoutS 600 -WorkDir $Src
            if ($ap.ExitCode -ne 0) { throw "mapng_patches.py apply --reset failed with exit $($ap.ExitCode)" }
        }
        # --- npm, only when package-lock.json changed
        $lock = Join-Path $MapngDir 'package-lock.json'
        $npmStamp = Join-Path $StampDir 'mapng_npm.sha256'
        $lockSha = Get-FileSha $lock
        $oldSha = ''
        if (Test-Path -LiteralPath $npmStamp) { $oldSha = (Get-Content -LiteralPath $npmStamp -Raw).Trim() }
        if ($lockSha -ne $oldSha -or -not (Test-Path -LiteralPath (Join-Path $MapngDir 'node_modules'))) {
            $npm = (Get-Command npm.cmd -CommandType Application | Select-Object -First 1).Source
            $n = Invoke-Child -Label 'npm-ci' -File $npm -ArgList @('ci', '--ignore-scripts', '--prefer-offline') -TimeoutS ([int]$Cfg.timeouts_s.prepare) -WorkDir $MapngDir -Tail 15
            if ($n.ExitCode -ne 0) { throw "npm ci failed with exit $($n.ExitCode)" }
            [System.IO.File]::WriteAllText($npmStamp, $lockSha, (New-Object System.Text.UTF8Encoding($false)))
        }
        else { Write-Log "npm: package-lock.json unchanged, node_modules kept" }
        $rec.outputs.source = $Src
        $rec.outputs.mapng = $MapngDir
        $rec.outputs.ref_sha = $sha
        Close-Rec $rec 'ok' '' 0
        return 'ok'
    }
    catch {
        Write-Log ("prepare failed: " + $_.Exception.Message)
        if ($rec) { Close-Rec $rec 'error' $_.Exception.Message $null }
        $St.toolError = $true
        return 'failed'
    }
}

# ------------------------------------------------------------------ stages
function Find-LatestZip {
    $best = $null
    if (Test-Path -LiteralPath $RunsRoot) {
        $best = Get-ChildItem -Path (Join-Path $RunsRoot "*\build\$Level.zip") -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
    }
    if ($best) { return $best.FullName }
    return $null
}

function Invoke-BuildStage {
    $block = ''
    if (-not (Test-StageStart 'build' $block $true)) {
        if ($Zip) { $St.zip = $Zip }
        elseif (-not $DryRun) {
            $z = Find-LatestZip
            if ($z) { $St.zip = $z } else { $St.zipReason = 'no build zip available: build did not run, no -Zip, no earlier run' }
        }
        else { $St.zip = Join-Path $RunDir "build\$Level.zip" }
        return
    }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'build' }
    $buildDir = Join-Path $RunDir 'build'
    $script = Join-Path $Src 'tools\mapng_export.py'
    $r = Invoke-Py -Label 'build' -With @() -Script $script `
        -ScriptArgs @('export', [string]$Cfg.area, '--dem', [string]$Cfg.dem, '--level', $Level, '--out-dir', $buildDir) `
        -TimeoutS (Get-StageTimeout 'build')
    if ($DryRun) { $St.zip = Join-Path $buildDir "$Level.zip"; return }
    Add-Cmd $rec 'build' $r
    $zipPath = Join-Path $buildDir "$Level.zip"
    $rec.outputs.build_dir = $buildDir
    if ($r.TimedOut) {
        $St.zipReason = 'build timed out'
        $St.installBlock = $St.zipReason
        Close-Rec $rec 'timeout' "build killed after the timeout" $r.ExitCode
    }
    elseif ($r.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $zipPath)) {
        $St.zipReason = "build failed (exit $($r.ExitCode))"
        $St.installBlock = $St.zipReason
        Close-Rec $rec 'error' $St.zipReason $r.ExitCode
    }
    else {
        $St.zip = $zipPath
        $rec.outputs.zip = $zipPath
        $rec.outputs.zip_sha256 = Get-FileSha $zipPath
        Close-Rec $rec 'ok' '' 0
    }
}

function Invoke-G0Stage {
    $block = ''
    if (-not $St.zip) { $block = $St.zipReason }
    if (-not (Test-StageStart 'G0' $block $true)) {
        Set-Gate 'G0' 'not-run' $St.why
        return
    }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'G0' }
    $staticDir = Join-Path $RunDir 'static'
    $St.staticDir = $staticDir
    $script = Join-Path $Src 'qa\static_checks'
    $r = Invoke-Py -Label 'G0' -With @('numpy', 'shapely') -Script $script `
        -ScriptArgs @('--zip', $St.zip, '--out-dir', $staticDir, '--mapng-dir', $MapngDir) -TimeoutS (Get-StageTimeout 'G0')
    if ($DryRun) { return }
    Add-Cmd $rec 'G0' $r
    $rec.outputs.static_dir = $staticDir
    $detail = ''
    if ($r.OutFile -and (Test-Path -LiteralPath $r.OutFile)) {
        $last = @(Get-Content -LiteralPath $r.OutFile | Where-Object { $_ -match '^\{' } | Select-Object -Last 1)
        if ($last.Count -eq 1) {
            try { $j = $last[0] | ConvertFrom-Json; $detail = "$($j.findings) findings, $($j.high) high" } catch { }
        }
    }
    if ($r.TimedOut) { Set-Gate 'G0' 'fail' 'static checks timed out'; Close-Rec $rec 'timeout' 'static checks timed out' $r.ExitCode }
    elseif ($r.ExitCode -eq 0) { Set-Gate 'G0' 'pass' $detail; Close-Rec $rec 'ok' $detail 0 }
    elseif ($r.ExitCode -eq 1) {
        Set-Gate 'G0' 'fail' $detail
        Close-Rec $rec 'ok' ("gate failed: " + $detail) 1
        if ([bool]$Cfg.stop_on_g0_fail) { $St.installBlock = 'G0 failed and stop_on_g0_fail is true' }
    }
    else {
        Set-Gate 'G0' 'not-run' "static checks error (exit $($r.ExitCode))"
        Close-Rec $rec 'error' "static checks error (exit $($r.ExitCode))" $r.ExitCode
    }
}

function Invoke-InstallStage {
    $block = ''
    if (-not $St.zip) { $block = $St.zipReason } elseif ($St.installBlock) { $block = $St.installBlock }
    if (-not (Test-StageStart 'install' $block $true)) {
        if ($block -and (Test-Selected 'install')) { $St.installBlock = "not installed: $block" }
        return
    }
    if ($DryRun) { Write-Log "DRYRUN would copy $($St.zip) to $InstallTarget (keeping the replaced zip under $PrevDir)"; return }
    $rec = New-Rec 'install'
    try {
        # the only target allowed
        $full = [System.IO.Path]::GetFullPath($InstallTarget)
        if ($full -ine (Join-Path ([System.IO.Path]::GetFullPath($QaMods)) ((Split-Path -Leaf $full))) -or
            -not ($full.StartsWith('H:\BeamNG-QA\profile\current\mods\', [System.StringComparison]::OrdinalIgnoreCase)) -or
            ((Split-Path -Leaf $full) -notmatch '^[A-Za-z0-9_-]+\.zip$')) {
            throw "install target '$full' is not a zip directly in H:\BeamNG-QA\profile\current\mods; refusing"
        }
        $newSha = Get-FileSha $St.zip
        $oldSha = Get-FileSha $InstallTarget
        $Sum.installed_zip.replaced_sha256 = $oldSha
        if ($oldSha -and $oldSha -ne $newSha) {
            New-Item -ItemType Directory -Force -Path $PrevDir | Out-Null
            $keep = Join-Path $PrevDir ("{0}_{1}.zip" -f $Level, $oldSha.Substring(0, 12))
            if (-not (Test-Path -LiteralPath $keep)) { Copy-Item -LiteralPath $InstallTarget -Destination $keep }
            $Sum.installed_zip.replaced_copy = $keep
        }
        if ($oldSha -ne $newSha) { Copy-Item -LiteralPath $St.zip -Destination $InstallTarget -Force }
        $got = Get-FileSha $InstallTarget
        $Sum.installed_zip.sha256 = $got
        if ($got -ne $newSha) { throw "installed zip hash $got differs from the build $newSha" }
        $rec.outputs.target = $InstallTarget
        $rec.outputs.sha256 = $got
        $rec.outputs.replaced_sha256 = $oldSha
        $rec.outputs.unchanged = ($oldSha -eq $newSha)
        Close-Rec $rec 'ok' $(if ($oldSha -eq $newSha) { 'identical zip already installed' } else { 'installed' }) 0
    }
    catch {
        $St.installBlock = 'install failed: ' + $_.Exception.Message
        Close-Rec $rec 'error' $_.Exception.Message $null
    }
}

function Invoke-GameStop($Rec, [string]$Label) {
    $gc = Join-Path $Src 'tools\gamectl.py'
    $r = Invoke-Py -Label $Label -With @('requests', 'pillow') -Script $gc -ScriptArgs @('stop') -TimeoutS ([int]$Cfg.timeouts_s.game_stop)
    if ($Rec -and -not $DryRun) { Add-Cmd $Rec $Label $r }
    return $r
}

function Invoke-G1G2Stage {
    $block = $St.installBlock
    if (-not (Test-StageStart 'G1G2' $block $true)) {
        Set-Gate 'G1' 'not-run' $St.why
        Set-Gate 'G2' 'not-run' $St.why
        return
    }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'G1G2' }
    $gc = Join-Path $Src 'tools\gamectl.py'
    $with = @('requests', 'pillow')
    $probeDir = Join-Path $QaRoot ("probe\" + $Stamp)
    $St.probeDir = $probeDir
    $gameDir = Join-Path $RunDir 'game'
    if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $gameDir | Out-Null }
    $final = 'ok'
    $finalReason = ''
    try {
        $r = Invoke-Py -Label 'gamectl-start' -With $with -Script $gc -ScriptArgs @('start') -TimeoutS (Get-StageTimeout 'game_start')
        if (-not $DryRun) { Add-Cmd $rec 'gamectl-start' $r }
        if (-not $DryRun -and $r.ExitCode -ne 0) {
            $why = "gamectl start exit $($r.ExitCode)" + $(if ($r.TimedOut) { ' (timed out)' } else { '' })
            $refused = @(2, 3, 4) -contains $r.ExitCode
            Set-Gate 'G1' $(if ($refused) { 'not-run' } else { 'fail' }) $why
            Set-Gate 'G2' 'not-run' $why
            $St.gameFail = "game did not start: $why"
            $final = 'error'
            $finalReason = $St.gameFail
            return
        }
        $r = Invoke-Py -Label 'gamectl-load-level' -With $with -Script $gc -ScriptArgs @('load-level', $Level, '--timeout', '300') -TimeoutS (Get-StageTimeout 'game_load')
        if (-not $DryRun) { Add-Cmd $rec 'gamectl-load-level' $r }
        if (-not $DryRun -and $r.ExitCode -ne 0) {
            $why = "load-level exit $($r.ExitCode)" + $(if ($r.TimedOut) { ' (timed out)' } else { '' })
            Set-Gate 'G1' 'fail' $why
            Set-Gate 'G2' 'not-run' $why
            $St.gameFail = "level did not load: $why"
            $finalReason = "gate G1 failed: $($St.gameFail)"
            return
        }
        $ing = Join-Path $Src 'tools\mapng_ingame.py'
        $r = Invoke-Py -Label 'ingame-tests' -With @() -Script $ing -ScriptArgs @('tests', $Level, $probeDir) -TimeoutS (Get-StageTimeout 'game_probes')
        if (-not $DryRun) {
            Add-Cmd $rec 'ingame-tests' $r
            $rec.outputs.probe_dir = $probeDir
            if ($r.TimedOut) { Set-Gate 'G2' 'fail' 'surface probes timed out' }
            elseif ($r.ExitCode -eq 0) { Set-Gate 'G2' 'pass' 'surface probes within the failure limit' }
            else { Set-Gate 'G2' 'fail' "surface probes exit $($r.ExitCode)" }
        }
        $ignore = @()
        foreach ($p in @($Cfg.log_error_ignore)) { $ignore += @('--ignore', [string]$p) }
        $r = Invoke-Py -Label 'gamectl-log-errors' -With $with -Script $gc -ScriptArgs (@('log-errors') + $ignore) -TimeoutS ([int]$Cfg.timeouts_s.game_log)
        if (-not $DryRun) {
            Add-Cmd $rec 'gamectl-log-errors' $r
            $errs = @()
            $parsed = $false
            if ($r.ExitCode -eq 0 -and (Test-Path -LiteralPath $r.OutFile)) {
                $txt = Get-Content -LiteralPath $r.OutFile -Raw
                [System.IO.File]::WriteAllText((Join-Path $gameDir 'log-errors.json'), $txt, (New-Object System.Text.UTF8Encoding($false)))
                try { $j = $txt | ConvertFrom-Json; $errs = @($j.errors); $parsed = $true } catch { }
            }
            $rec.outputs.log_errors = (Join-Path $gameDir 'log-errors.json')
            if (-not $parsed) { Set-Gate 'G1' 'fail' "log-errors could not be read (exit $($r.ExitCode))" }
            elseif ($errs.Count -gt 0) {
                Set-Gate 'G1' 'fail' ("level loaded, {0} console error(s) not on the ignore list, first: {1}" -f $errs.Count, ([string]$errs[0]).Trim())
            }
            else { Set-Gate 'G1' 'pass' 'level loaded, no console errors beyond the ignore list' }
        }
    }
    finally {
        $s = Invoke-GameStop $rec 'gamectl-stop'
        if (-not $DryRun) {
            if ($s.ExitCode -ne 0) {
                Write-Log "gamectl stop exit $($s.ExitCode); cleanup will try again"
                $final = 'error'
                $finalReason = "gamectl stop exit $($s.ExitCode)"
            }
            Close-Rec $rec $final $finalReason $null
        }
    }
}

function Invoke-G3Stage {
    $block = $St.installBlock
    if (-not $block) { $block = $St.gameFail }
    if (-not (Test-StageStart 'G3' $block $true)) {
        Set-Gate 'G3' 'not-run' $St.why
        return
    }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'G3' }
    $out = Join-Path $QaRoot ("drive\" + $Stamp)
    $St.driveDir = $out
    $r = Invoke-Py -Label 'G3' -With @('requests') -Script (Join-Path $Src 'qa\drive_suite.py') -ScriptArgs @('run', '--gate', '--out', $out) -TimeoutS (Get-StageTimeout 'G3')
    if ($DryRun) { return }
    Add-Cmd $rec 'G3' $r
    $rec.outputs.drive_dir = $out
    $detail = ''
    $mj = Join-Path $out 'metrics.json'
    if (Test-Path -LiteralPath $mj) {
        try {
            $m = Get-Content -LiteralPath $mj -Raw | ConvertFrom-Json
            $detail = "$($m.summary.completed) of $($m.summary.routes) routes completed"
        } catch { }
    }
    if ($r.TimedOut -or $r.ExitCode -eq 21) { Set-Gate 'G3' 'fail' 'drive suite timed out'; Close-Rec $rec 'timeout' 'drive suite timed out' $r.ExitCode }
    elseif ($r.ExitCode -eq 0) { Set-Gate 'G3' 'pass' $detail; Close-Rec $rec 'ok' $detail 0 }
    elseif ($r.ExitCode -eq 20) { Set-Gate 'G3' 'fail' $detail; Close-Rec $rec 'ok' ('gate failed: ' + $detail) 20 }
    else {
        Set-Gate 'G3' 'not-run' "drive suite tool error (exit $($r.ExitCode))"
        Close-Rec $rec 'error' "drive suite tool error (exit $($r.ExitCode))" $r.ExitCode
    }
}

function Invoke-SweepStage {
    $block = $St.installBlock
    if (-not $block) { $block = $St.gameFail }
    if (-not (Test-StageStart 'sweep' $block $true)) { return }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'sweep' }
    $out = Join-Path $QaRoot ("sweep\" + $Stamp)
    $St.sweepDir = $out
    $r = Invoke-Py -Label 'sweep' -With @('requests', 'pillow') -Script (Join-Path $Src 'qa\junction_sweep.py') -ScriptArgs @('run', '--out', $out) -TimeoutS (Get-StageTimeout 'sweep')
    if ($DryRun) { return }
    Add-Cmd $rec 'sweep' $r
    $rec.outputs.sweep_dir = $out
    $manifest = Join-Path $out 'manifest.json'
    if ($r.TimedOut) { Close-Rec $rec 'timeout' 'junction sweep timed out' $r.ExitCode }
    elseif ($r.ExitCode -eq 0) { Close-Rec $rec 'ok' '' 0 }
    elseif ($r.ExitCode -eq 22) { Close-Rec $rec 'ok' 'some shots failed or missing (sweep exit 22)' 22 }
    else { Close-Rec $rec 'error' "junction sweep exit $($r.ExitCode)" $r.ExitCode }
    if (-not (Test-Path -LiteralPath $manifest)) { $St.sweepDir = $null }
}

function Invoke-G4Stage {
    $block = ''
    $dir = $St.sweepDir
    if (-not $dir -and (Test-Selected 'G4') -and -not (Test-Selected 'sweep')) {
        $latest = $null
        $sroot = Join-Path $QaRoot 'sweep'
        if (Test-Path -LiteralPath $sroot) {
            $latest = Get-ChildItem -LiteralPath $sroot -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'manifest.json') } |
                Sort-Object Name -Descending | Select-Object -First 1
        }
        if ($latest) { $dir = $latest.FullName; $St.sweepDir = $dir }
    }
    if (-not $dir -and -not $DryRun) { $block = 'no junction sweep with a manifest to judge' }
    if (-not $dir -and $DryRun) { $dir = Join-Path $QaRoot ("sweep\" + $Stamp) }
    if (-not (Test-StageStart 'G4' $block $true)) {
        Set-Gate 'G4' 'not-run' $St.why
        return
    }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'G4' }
    $r = Invoke-Py -Label 'G4' -With @('requests', 'pillow') -Script (Join-Path $Src 'qa\image_judge.py') -ScriptArgs @('--manifest', $dir) -TimeoutS (Get-StageTimeout 'G4')
    if ($DryRun) { return }
    Add-Cmd $rec 'G4' $r
    $rec.outputs.sweep_dir = $dir
    $fj = Join-Path $dir 'findings_image_judge.json'
    $rec.outputs.findings = $fj
    if ($r.TimedOut) {
        Set-Gate 'G4' 'not-run' 'image judge timed out'
        Close-Rec $rec 'timeout' 'image judge timed out' $r.ExitCode
    }
    elseif ($r.ExitCode -eq 0 -and (Test-Path -LiteralPath $fj)) {
        $n = -1; $q = 0
        try { $j = Get-Content -LiteralPath $fj -Raw | ConvertFrom-Json; $n = @($j.findings).Count; $q = @($j.review_queue).Count } catch { }
        if ($n -eq 0) { Set-Gate 'G4' 'pass' "no findings ($q in the review queue, not counted)" }
        elseif ($n -gt 0) { Set-Gate 'G4' 'fail' "$n finding(s), $q in the review queue" }
        else { Set-Gate 'G4' 'not-run' 'findings_image_judge.json could not be read' }
        Close-Rec $rec 'ok' "$n finding(s)" 0
    }
    elseif ($r.ExitCode -eq 1 -and (Test-Path -LiteralPath $fj)) {
        Set-Gate 'G4' 'not-run' 'image judge exit 1: some frame has no valid result'
        Close-Rec $rec 'error' 'image judge exit 1' 1
    }
    else {
        Set-Gate 'G4' 'not-run' "image judge exit $($r.ExitCode)"
        Close-Rec $rec 'error' "image judge exit $($r.ExitCode)" $r.ExitCode
    }
}

function Invoke-DigestStage {
    if (-not (Test-StageStart 'digest' '' $false)) { return }
    $rec = $null
    if (-not $DryRun) { $rec = New-Rec 'digest' }
    $digestDir = Join-Path $RunDir 'digest'
    $inputs = @()
    foreach ($d in @($St.staticDir, $St.probeDir, $St.driveDir, $St.sweepDir)) {
        if ($d -and ($DryRun -or (Test-Path -LiteralPath $d))) { $inputs += $d }
    }
    $a = @()
    if ($inputs.Count -gt 0) { $a += '--input'; $a += $inputs }
    else { $a += @('--input', (Join-Path $RunDir 'no-inputs')) }
    $a += @('--issues', $IssuesPath, '--reports', $digestDir)
    # --input is repeatable, one value each
    $args2 = @()
    foreach ($i in $inputs) { $args2 += @('--input', $i) }
    if ($inputs.Count -eq 0) { $args2 += @('--input', (Join-Path $RunDir 'no-inputs')) }
    $args2 += @('--issues', $IssuesPath, '--reports', $digestDir)
    $r = Invoke-Py -Label 'digest' -With @() -Script (Join-Path $Src 'qa\digest.py') -ScriptArgs $args2 -TimeoutS ([int]$Cfg.timeouts_s.digest)
    if ($DryRun) { return }
    Add-Cmd $rec 'digest' $r
    $rec.outputs.digest = (Join-Path $digestDir 'DIGEST.md')
    $rec.outputs.issues_dir = $IssuesPath
    $rec.outputs.inputs = $inputs
    if ($r.ExitCode -eq 0 -and (Test-Path -LiteralPath (Join-Path $digestDir 'DIGEST.md'))) { Close-Rec $rec 'ok' '' 0 }
    else { Close-Rec $rec 'error' "digest exit $($r.ExitCode)" $r.ExitCode }
}

# ------------------------------------------------------------------ cleanup and leftovers
function Get-LmModels {
    # returns @{ Ok = bool; Models = identifiers } ; Ok is false when lms could not be asked
    try {
        $out = & $LmsExe ps --json
        $txt = ($out | Out-String)
        $i = $txt.IndexOf('[')
        if ($i -lt 0) { return [pscustomobject]@{ Ok = $false; Models = @() } }
        $j = $txt.Substring($i).Trim()
        $names = @()
        if ($j -ne '[]') {
            $parsed = $j | ConvertFrom-Json
            foreach ($m in @($parsed)) { if ($m) { $names += [string]$m.identifier } }
        }
        return [pscustomobject]@{ Ok = $true; Models = $names }
    }
    catch { return [pscustomobject]@{ Ok = $false; Models = @() } }
}

function Invoke-Cleanup {
    Write-Log 'cleanup: start'
    if ($St.child) {
        try { if (-not $St.child.HasExited) { Stop-Tree $St.child.Id } } catch { }
        $St.child = $null
    }
    if ($DryRun) {
        Write-Log "DRYRUN would: gamectl stop (if $GameState exists); vlm.py unload; lms server stop (only if the server was down before); remove $LockPath; leftovers check"
        return
    }
    try {
        if (Test-Path -LiteralPath $GameState) {
            Write-Log "cleanup: game state file exists, running gamectl stop"
            $null = Invoke-Py -Label 'cleanup-gamectl-stop' -With @('requests', 'pillow') -Script (Join-Path $Src 'tools\gamectl.py') -ScriptArgs @('stop') -TimeoutS ([int]$Cfg.timeouts_s.cleanup)
        }
    }
    catch { Write-Log ("cleanup: gamectl stop failed: " + $_.Exception.Message) }
    try {
        $null = Invoke-Py -Label 'cleanup-vlm-unload' -With @('requests', 'pillow') -Script (Join-Path $Src 'tools\vlm.py') -ScriptArgs @('unload') -TimeoutS ([int]$Cfg.timeouts_s.cleanup)
    }
    catch { Write-Log ("cleanup: vlm unload failed: " + $_.Exception.Message) }
    try {
        if (-not $St.lmWasUp -and (Test-LmServer)) {
            Write-Log 'cleanup: LM Studio server was not running before the night: stopping it'
            & $LmsExe server stop
        }
    }
    catch { Write-Log ("cleanup: lms server stop failed: " + $_.Exception.Message) }
    # a game lock whose owner is gone and no state file: gamectl knows how to clear it
    try {
        if ((Test-Path -LiteralPath $GpuLock) -and -not (Test-BeamNgRunning)) {
            $null = Invoke-Py -Label 'cleanup-clear-lock' -With @('requests', 'pillow') -Script (Join-Path $Src 'tools\gamectl.py') -ScriptArgs @('clear-lock') -TimeoutS ([int]$Cfg.timeouts_s.cleanup)
        }
    }
    catch { Write-Log ("cleanup: clear-lock failed: " + $_.Exception.Message) }
    Write-Log 'cleanup: done'
}

function Get-Leftovers {
    $left = @()
    $bng = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'BeamNG*' })
    foreach ($p in $bng) { $left += "BeamNG process $($p.ProcessName) pid $($p.Id)" }
    if (Test-Path -LiteralPath $GpuLock) { $left += ("gpu.lock exists: " + ((Get-Content -LiteralPath $GpuLock -Raw -ErrorAction SilentlyContinue) -as [string]).Trim()) }
    if (Test-Path -LiteralPath $GameState) { $left += 'game.state.json exists' }
    $models = Get-LmModels
    if (-not $models.Ok) { Write-Log 'leftovers: lms ps could not be read (not counted)' }
    else { foreach ($m in $models.Models) { $left += ("model loaded: " + $m) } }
    if ((Test-LmServer) -and -not $St.lmWasUp) { $left += 'LM Studio server is running (it was not before the night)' }
    foreach ($d in (Get-Descendants $PID)) {
        if ($d.Name -ieq 'conhost.exe' -or $d.Name -ieq 'WmiPrvSE.exe') { continue }
        $left += ("live child of ours: {0} pid {1}" -f $d.Name, $d.ProcessId)
    }
    return $left
}

function Remove-OldBuildZips {
    $removed = @()
    if (-not (Test-Path -LiteralPath $RunsRoot)) { return $removed }
    $cut = (Get-Date).AddDays(-[int]$Cfg.keep_build_days)
    foreach ($d in Get-ChildItem -LiteralPath $RunsRoot -Directory) {
        if ($d.FullName -ieq $RunDir) { continue }
        if ($d.Name -notmatch '^\d{4}-\d{2}-\d{2}_\d{6}$') { continue }
        $when = [datetime]::ParseExact($d.Name, 'yyyy-MM-dd_HHmmss', [System.Globalization.CultureInfo]::InvariantCulture)
        if ($when -ge $cut) { continue }
        $b = Join-Path $d.FullName 'build'
        if (-not (Test-Path -LiteralPath $b)) { continue }
        foreach ($z in Get-ChildItem -LiteralPath $b -Filter '*.zip' -File) {
            if (-not $z.FullName.StartsWith($RunsRoot + '\', [System.StringComparison]::OrdinalIgnoreCase)) { continue }
            Remove-Item -LiteralPath $z.FullName -Force
            $removed += $z.FullName
        }
    }
    return $removed
}

# ------------------------------------------------------------------ main
$ExitMeaning = @{
    0 = 'ran to the end, nothing left running'; 1 = 'tool error'; 2 = 'BeamNG already running'
    3 = 'daytime (09:00-18:00) without -AllowDaytime'; 4 = 'another nightly run holds the lock'; 5 = 'something was left running'
}

Write-Host ("nightly.ps1 {0}  ref={1}  only=[{2}] skip=[{3}] dry-run={4} allow-daytime={5}" -f $Stamp, $Ref, ($Only -join ','), ($Skip -join ','), [bool]$DryRun, [bool]$AllowDaytime)

# --- preflight: exit at once, change nothing
if (Test-BeamNgRunning) {
    Write-Host 'preflight: a BeamNG process exists; leaving it alone and exiting (2)'
    if (-not $DryRun) { exit 2 }
    Write-Host 'DRYRUN: would exit 2 here; carrying on to print the plan'
}
$now = Get-Date
$from = [TimeSpan]::Parse([string]$Cfg.refuse_from)
$to = [TimeSpan]::Parse([string]$Cfg.refuse_to)
if (-not $AllowDaytime -and $now.TimeOfDay -ge $from -and $now.TimeOfDay -lt $to) {
    Write-Host ("preflight: it is {0}; no game runs between {1} and {2} (exit 3)" -f $now.ToString('HH:mm'), $Cfg.refuse_from, $Cfg.refuse_to)
    if (-not $DryRun) { exit 3 }
    Write-Host 'DRYRUN: would exit 3 here; carrying on to print the plan'
}
if (-not $AllowDaytime) {
    if ($now.TimeOfDay -lt $from) {
        $DeadlineDt = $now.Date + [TimeSpan]::Parse([string]$Cfg.deadline)
        $HardStopDt = $now.Date + [TimeSpan]::Parse([string]$Cfg.hard_stop)
    }
    else {
        $DeadlineDt = Get-NextAt $now ([string]$Cfg.deadline)
        $HardStopDt = Get-NextAt $now ([string]$Cfg.hard_stop)
    }
    $Sum.deadline = $DeadlineDt.ToString('s')
    $Sum.hard_stop = $HardStopDt.ToString('s')
}
if ($DryRun) {
    Write-Host 'DRYRUN: nothing will be created or launched'
}
elseif (-not (Enter-Lock)) {
    Write-Host "preflight: another nightly run holds $LockPath (exit 4)"
    exit 4
}

try {
    if ($DryRun) { $RunDir = Join-Path $RunsRoot $Stamp }
    if (-not $DryRun) {
        if ($ResumeRunDir) { $RunDir = $ResumeRunDir } else { $RunDir = Join-Path $RunsRoot $Stamp }
        $LogDir = Join-Path $RunDir 'logs'
        New-Item -ItemType Directory -Force -Path $RunDir, $LogDir | Out-Null
        $Sum.run_dir = $RunDir
        try { Start-Transcript -LiteralPath (Join-Path $RunDir 'nightly.log') -Append | Out-Null; $St.transcript = $true } catch { }
    }
    Write-Log ("run folder: {0}" -f $(if ($RunDir) { $RunDir } else { '(dry run)' }))
    Write-Log ("deadline for starting stages: {0}; hard stop for running stages: {1}" -f $(if ($AllowDaytime) { 'none (-AllowDaytime)' } else { $DeadlineDt.ToString('s') }), $(if ($AllowDaytime) { 'none' } else { $HardStopDt.ToString('s') }))

    $St.lmWasUp = Test-LmServer
    $Sum.lm_studio_server_running_before = $St.lmWasUp
    if (Test-Path -LiteralPath $GpuLock) { $Sum.gpu_lock_at_start = ([string](Get-Content -LiteralPath $GpuLock -Raw -ErrorAction SilentlyContinue)).Trim() }
    Write-Log ("LM Studio server running before the night: {0}" -f $St.lmWasUp)
    $Sum.installed_zip.replaced_sha256 = Get-FileSha $InstallTarget
    Write-Log ("installed zip before the night: {0}" -f $(if ($Sum.installed_zip.replaced_sha256) { $Sum.installed_zip.replaced_sha256 } else { '(none)' }))

    $prep = Invoke-Prepare
    if ($prep -eq 'failed') {
        $ExitCode = 1
    }
    elseif ($prep -eq 'reexec') {
        if ($St.transcript) { Stop-Transcript | Out-Null; $St.transcript = $false }
        Exit-Lock
        $child = Join-Path $Src 'qa\nightly.ps1'
        $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $child, '-NoUpdate', '-Ref', $Ref, '-ResumeRunDir', $RunDir, '-ConfigPath', (Join-Path $Src 'config\nightly.json'))
        if ($AllowDaytime) { $a += '-AllowDaytime' }
        if ($Only.Count -gt 0) { $a += @('-Only', ($Only -join ',')) }
        if ($Skip.Count -gt 0) { $a += @('-Skip', ($Skip -join ',')) }
        if ($Zip) { $a += @('-Zip', $Zip) }
        if ($IssuesDir) { $a += @('-IssuesDir', $IssuesDir) }
        $psExe = (Get-Command powershell.exe -CommandType Application | Select-Object -First 1).Source
        $argStr = ($a | ForEach-Object { Quote-Arg $_ }) -join ' '
        Write-Host "re-running: $psExe $argStr"
        if ($DryRun) { $ExitCode = 0 }
        else {
            $p = Start-Process -FilePath $psExe -ArgumentList $argStr -NoNewWindow -PassThru
            $null = $p.Handle
            $p.WaitForExit()
            $ExitCode = [int]$p.ExitCode
        }
        $ReexecDone = $true
        exit $ExitCode
    }
    else {
        Invoke-BuildStage
        Invoke-G0Stage
        Invoke-InstallStage
        Invoke-G1G2Stage
        Invoke-G3Stage
        Invoke-SweepStage
        Invoke-G4Stage
        Invoke-DigestStage
    }
}
catch {
    Write-Log ("UNEXPECTED ERROR: " + $_.Exception.Message)
    Write-Log ($_.ScriptStackTrace)
    $St.toolError = $true
    $ExitCode = 1
}
finally {
    if (-not $ReexecDone) {
        try { Invoke-Cleanup } catch { Write-Log ("cleanup error: " + $_.Exception.Message); $St.toolError = $true }
        if (-not $DryRun) {
            try {
                $left = @(Get-Leftovers)
                $Sum.leftovers = $left
                if ($left.Count -gt 0) {
                    Write-Log ("LEFTOVERS ({0}):" -f $left.Count)
                    foreach ($l in $left) { Write-Log ("  - " + $l) }
                    # one more attempt for the cheap ones
                    Invoke-Cleanup
                    $left = @(Get-Leftovers)
                    $Sum.leftovers = $left
                }
                if ($left.Count -eq 0) { Write-Log 'leftovers check: nothing left running (no BeamNG, no gpu.lock, no game state, no model loaded, no child of ours)' }
                else { Write-Log ("leftovers check: STILL LEFT: " + ($left -join '; ')) }
            }
            catch { Write-Log ("leftovers check failed: " + $_.Exception.Message); $St.toolError = $true; $Sum.leftovers = @('leftovers check failed') }
            if (@($Sum.leftovers).Count -gt 0) { $ExitCode = 5 }
            elseif ($St.toolError -and $ExitCode -eq 0) { $ExitCode = 1 }
            try { $Sum.pruned_build_zips = @(Remove-OldBuildZips) } catch { Write-Log ("prune failed: " + $_.Exception.Message) }
        }
        elseif ($St.toolError) { $ExitCode = 1 }
        if ($ExitCode -eq 0 -and $St.toolError) { $ExitCode = 1 }
        $Sum.exit_code = $ExitCode
        $Sum.exit_meaning = $ExitMeaning[$ExitCode]
        Exit-Lock
        if (-not $DryRun -and $RunDir) {
            Save-Summary
            Write-Log ("exit code {0}: {1}" -f $ExitCode, $ExitMeaning[$ExitCode])
            if ($St.transcript) { try { Stop-Transcript | Out-Null } catch { } }
            try {
                New-Item -ItemType Directory -Force -Path $LatestDir | Out-Null
                Copy-Item -LiteralPath (Join-Path $RunDir 'nightly.log') -Destination (Join-Path $LatestDir 'nightly.log') -Force
                Copy-Item -LiteralPath (Join-Path $RunDir 'summary.json') -Destination (Join-Path $LatestDir 'summary.json') -Force
                $dg = Join-Path $RunDir 'digest\DIGEST.md'
                if (Test-Path -LiteralPath $dg) { Copy-Item -LiteralPath $dg -Destination (Join-Path $LatestDir 'DIGEST.md') -Force }
            }
            catch { Write-Host ("copy to latest failed: " + $_.Exception.Message) }
        }
        else { Write-Log ("DRYRUN done; would exit {0}" -f $ExitCode) }
    }
}
exit $ExitCode
