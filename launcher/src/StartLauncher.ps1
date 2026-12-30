# Starts the launcher window (src\ui\launcher.py) with a suitable Python. Started by "Start Launcher.cmd".
# The window needs Python 3.12 or later, 64-bit, with Tk (python.org's installer has it by default). Looked for, in this
# order: $env:BURST_PYTHON; in the development archive native-port's venv; the "py" launcher's list; python.exe on PATH
# (never the Microsoft Store stub); the usual install folders. The first one that is new enough and has tkinter wins
# (the newest if several). Nothing is installed or downloaded here: when none is found a message says what is needed and
# offers to open python.org (the player decides).
#   -QuickStart   the last start again without the window (src\ui\quickstart.py; "Quick Start.bat")
#   -Before  started from launcher.old by "Start Launcher.cmd": the new launcher has not opened; asks whether to go back
#   -Check   only print the Python found (no window)       -Config <file>  a launcher config file (tests)
param([switch]$Check, [string]$Config = "", [switch]$QuickStart, [switch]$Before)
$ErrorActionPreference = "Stop"
$mark = Join-Path (Split-Path -Parent $PSScriptRoot) "first-start.json"   # an update's launcher that has not been open yet (engine\ownupdate.py)
if ($Before) {
    $kit = Split-Path -Parent (Split-Path -Parent $PSScriptRoot); $new = Join-Path $kit "launcher"
    # a start a few seconds ago may still be opening its window
    if (((Get-Date) - (Get-Item -LiteralPath (Join-Path $new "first-start.json")).LastWriteTime).TotalSeconds -gt 20) {
        Add-Type -AssemblyName System.Windows.Forms
        $a = [System.Windows.Forms.MessageBox]::Show("The new launcher did not open the last time. Use the one from before again?`r`n`r`nYes: the launcher from before; your saves, settings and modules stay as they are.`r`nNo: try the new one once more.", "PROJECT BURST launcher update", "YesNo", "Question")
        if ($a -eq "Yes") {
            $n = 1; while (Test-Path -LiteralPath "$new.bad$n") { $n++ }
            try {
                [IO.Directory]::Move($new, "$new.bad$n")
                [IO.Directory]::Move("$new.old", $new)
            } catch {
                if (-not (Test-Path -LiteralPath $new)) { [IO.Directory]::Move("$new.bad$n", $new) }
                [void][System.Windows.Forms.MessageBox]::Show("Not changed: something still uses the launcher's folder. Close the launcher's windows and start it again.", "PROJECT BURST launcher update")
                exit 1
            }
        }
    }
    & (Join-Path $new "src\StartLauncher.ps1") -Config $Config
    exit
}
if (-not $QuickStart -and -not $Check -and (Test-Path -LiteralPath $mark)) { (Get-Item -LiteralPath $mark).LastWriteTime = Get-Date }
$ui = Join-Path $PSScriptRoot $(if ($QuickStart) { "ui\quickstart.py" } else { "ui\launcher.py" })
$min = [version]"3.12"

function Test-Python([string]$Exe) {   # -> @{ Exe; Version; Tk } or $null (not usable at all)
    if (-not $Exe -or -not (Test-Path -LiteralPath $Exe)) { return $null }
    try {
        $o = @(& $Exe -I -c "import sys; print('%d.%d %s' % (sys.version_info[0], sys.version_info[1], sys.maxsize > 2**32))" 2>$null)
        if ($LASTEXITCODE -or $o.Count -lt 1 -or "$($o[0])" -notmatch '^(\d+\.\d+) (True|False)$') { return $null }
        $v = [version]$Matches[1]; $x64 = $Matches[2] -eq "True"
        & $Exe -I -c "import tkinter" 2>$null; $tk = ($LASTEXITCODE -eq 0)
        [pscustomobject]@{ Exe = $Exe; Version = $v; X64 = $x64; Tk = $tk }
    } catch { $null }
}

$cand = New-Object System.Collections.ArrayList
if ($env:BURST_PYTHON) { [void]$cand.Add($env:BURST_PYTHON) }
$devVenv = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "native-port\tools\venv\Scripts\python.exe"   # development archive only
if (-not $env:BURST_NO_DEV_PYTHON -and (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) "config.dev.json")) -and (Test-Path -LiteralPath $devVenv)) { [void]$cand.Add($devVenv) }
$pyl = Get-Command py.exe -ErrorAction SilentlyContinue
if ($pyl) { foreach ($l in @(& $pyl.Source -0p 2>$null)) { if ("$l" -match '([A-Za-z]:\\.*python\.exe)\s*$') { [void]$cand.Add($Matches[1].Trim()) } } }
foreach ($g in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) { if ($g.Source -notlike "*\WindowsApps\*") { [void]$cand.Add($g.Source) } }
foreach ($d in @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles\Python", "${env:ProgramFiles(x86)}\Python")) {
    foreach ($p in @(Get-ChildItem "$d*" -Directory -ErrorAction SilentlyContinue)) { [void]$cand.Add((Join-Path $p.FullName "python.exe")) }
}
$best = $null; $noTk = $null; $old = $null
foreach ($c in @($cand | Select-Object -Unique)) {
    $r = Test-Python $c
    if (-not $r -or -not $r.X64) { continue }
    if ($r.Version -lt $min) { if (-not $old -or $r.Version -gt $old.Version) { $old = $r }; continue }
    if (-not $r.Tk) { if (-not $noTk -or $r.Version -gt $noTk.Version) { $noTk = $r }; continue }
    if (-not $best -or $r.Version -gt $best.Version) { $best = $r }
}

if ($Check) {
    if ($best) { "python: $($best.Exe) $($best.Version)"; exit 0 }
    "none: $(if ($noTk) { "$($noTk.Exe) $($noTk.Version) has no tkinter" } elseif ($old) { "$($old.Exe) $($old.Version) is too old" } else { 'no Python found' })"; exit 1
}
if (-not $best) {
    Add-Type -AssemblyName System.Windows.Forms
    $why = if ($noTk) { "Python $($noTk.Version) was found ($($noTk.Exe)), but without Tk, which the launcher window needs.`r`nRun the Python installer again, choose Modify and tick `"tcl/tk and IDLE`"." }
           elseif ($old) { "Python $($old.Version) was found, but 3.12 or later is needed." }
           else { "The launcher window needs Python 3.12 or later (64-bit); none was found." }
    $a = [System.Windows.Forms.MessageBox]::Show("$why`r`n`r`nInstall it from python.org (the normal installer; `"Add to PATH`" is not needed), then start the launcher again.`r`n`r`nOpen python.org/downloads now?", "PROJECT BURST launcher", "YesNo", "Information")
    if ($a -eq "Yes") { Start-Process "https://www.python.org/downloads/windows/" }
    exit 1
}
$exe = $best.Exe
$w = Join-Path (Split-Path -Parent $exe) "pythonw.exe"   # no console window
if (Test-Path -LiteralPath $w) { $exe = $w }
$a = @("-I", "`"$ui`"")
if ($Config) { $a += @("--config", "`"$Config`"") }
Start-Process -FilePath $exe -ArgumentList $a -WorkingDirectory (Split-Path -Parent $PSScriptRoot)
