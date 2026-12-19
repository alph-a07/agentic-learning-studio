<#
.SYNOPSIS
Agentic Learning Studio CLI for Windows PowerShell (als.ps1)
Thin forwarding shim to the canonical 7-command bin/als Python entrypoint (v5.2.0).
#>
param(
    [Parameter(Position=0)]
    [string]$Command = "--help",
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$RemainingArgs
)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$GlobalDir = if ($env:ALS_GLOBAL_DIR) { $env:ALS_GLOBAL_DIR } else { Join-Path $HOME ".learning-studio" }

$PyCmd = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } elseif (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { $null }
if (-not $PyCmd) {
    Write-Error "Python 3 is required to run Agentic Learning Studio. Please install Python 3 from https://python.org"
    exit 1
}

$AlsForward = Join-Path $ScriptDir "als"
if (-not (Test-Path $AlsForward)) {
    $AlsForward = Join-Path $GlobalDir "bin\als"
}

if (-not (Test-Path $AlsForward)) {
    Write-Error "Canonical als CLI entrypoint not found near $ScriptDir or $GlobalDir\bin."
    exit 1
}

$FwdArgs = @($AlsForward)
if ($PSBoundParameters.ContainsKey('Command') -or ($RemainingArgs -and $RemainingArgs.Count -gt 0)) {
    $FwdArgs += $Command
} else {
    $FwdArgs += "--help"
}
if ($RemainingArgs) {
    $FwdArgs += $RemainingArgs
}
& $PyCmd @FwdArgs
exit $LASTEXITCODE
