# Agentic Learning Studio — Universal Windows PowerShell Installer (v5.0.1)
# Configures global studio preferences ($HOME\.learning-studio\config.json)
# and installs the als skill, 4 agentic chat commands, 6 specialized subagents,
# and the 7-command mechanical CLI (`als`) across AI coding agents.
#
# Usage:
#   irm https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/install.ps1 | iex
#   .\install.ps1 [-Theme <theme>] [-Notes <bool>] [-NotesStructure <mode>] [-Defaults]

[CmdletBinding()]
param(
    [Parameter()]
    [ValidateSet('slate-clean', 'editorial-paper', 'midnight-neon', 'nordic-frost', 'warm-amber', 'solarized-ink', 'forest-zen')]
    [string]$Theme = 'slate-clean',

    [Parameter()]
    [bool]$Notes = $true,

    [Parameter()]
    [ValidateSet('per-topic', 'per-cluster', 'per-tier', 'single-file')]
    [string]$NotesStructure = 'per-topic',

    [Parameter()] [switch]$All,
    [Parameter()] [switch]$Antigravity,
    [Parameter()] [switch]$Claude,
    [Parameter()] [switch]$Cursor,
    [Parameter()] [switch]$Codex,
    [Parameter()] [Alias('y')] [switch]$Defaults,
    [Parameter()] [Alias('h')] [switch]$Help
)

$ErrorActionPreference = 'Stop'
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    $dir = Split-Path -Parent $Path
    if (-not [string]::IsNullOrEmpty($dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    [System.IO.File]::WriteAllText($Path, $Text, $Utf8NoBom)
}

if ($Help) {
    Write-Host @"
==========================================================
  Agentic Learning Studio — Windows Installer (v5.0.1)
==========================================================
Usage: .\install.ps1 [OPTIONS]

Parameters:
  -Theme <name>          slate-clean, editorial-paper, midnight-neon, nordic-frost, warm-amber, solarized-ink, forest-zen
  -Notes <bool>          `$true | `$false
  -NotesStructure <str>  per-topic | per-cluster | per-tier | single-file
  -All, -Antigravity, -Claude, -Cursor, -Codex
  -Defaults, -y          Install using default preferences without prompting
"@
    exit 0
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Agentic Learning Studio — Universal Installer (v5.0.1)  " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

$HomeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }
$GlobalStudioDir = if ($env:ALS_GLOBAL_DIR) { $env:ALS_GLOBAL_DIR } else { Join-Path $HomeDir ".learning-studio" }
$GlobalBin = Join-Path $GlobalStudioDir "bin"
$GlobalConfig = Join-Path $GlobalStudioDir "config.json"
$GlobalProjects = Join-Path $GlobalStudioDir "projects.json"

$PriorConfig = @{}
if (Test-Path $GlobalConfig) {
    try {
        $prior = Get-Content -Raw $GlobalConfig | ConvertFrom-Json
        foreach ($p in $prior.PSObject.Properties) { $PriorConfig[$p.Name] = $p.Value }
        if (-not $PSBoundParameters.ContainsKey('Theme')) {
            if ($prior.themeId) { $Theme = $prior.themeId }
            elseif ($prior.artifactStyle) { $Theme = $prior.artifactStyle }
        }
        if (-not $PSBoundParameters.ContainsKey('NotesStructure') -and $prior.notesStructure) {
            $NotesStructure = $prior.notesStructure
        }
        if (-not $PSBoundParameters.ContainsKey('Notes') -and $null -ne $prior.autoGenerateNotes) {
            $Notes = [bool]$prior.autoGenerateNotes
        }
    } catch {}
}

$SourceRoot = $null
$TempDir = $null

$ScriptRootPath = $PSScriptRoot
if (-not [string]::IsNullOrEmpty($ScriptRootPath) -and (Test-Path (Join-Path $ScriptRootPath "skills\als\SKILL.md"))) {
    $SourceRoot = $ScriptRootPath
} else {
    Write-Host "Fetching latest release archive from GitHub..." -ForegroundColor Yellow
    $TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("als-install-" + [System.Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
    $ZipUrl = "https://github.com/alph-a07/agentic-learning-studio/archive/refs/heads/main.zip"
    $ZipFile = Join-Path $TempDir "als.zip"
    [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipFile -UseBasicParsing
    Expand-Archive -Path $ZipFile -DestinationPath $TempDir -Force
    $ArchiveRoot = Get-ChildItem -Path $TempDir -Directory | Where-Object { Test-Path (Join-Path $_.FullName "skills\als\SKILL.md") } | Select-Object -First 1
    if (-not $ArchiveRoot) { throw "Downloaded archive does not contain skills\als\SKILL.md" }
    $SourceRoot = $ArchiveRoot.FullName
}

$SourceSkillsDir = Join-Path $SourceRoot "skills"
$SourceAgentsDir = Join-Path $SourceRoot "agents"
$SourceBinDir = Join-Path $SourceRoot "bin"

try {
    New-Item -ItemType Directory -Path $GlobalStudioDir -Force | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $GlobalStudioDir "projects") -Force | Out-Null
    New-Item -ItemType Directory -Path $GlobalBin -Force | Out-Null

    $PriorConfig["`$schemaVersion"] = "5.0"
    $PriorConfig["schemaVersion"] = "5.0"
    $PriorConfig["artifactStyle"] = $Theme
    $PriorConfig["themeId"] = $Theme
    if (-not $PriorConfig.ContainsKey("typographyPreset")) { $PriorConfig["typographyPreset"] = "technical-sans" }
    if (-not $PriorConfig.ContainsKey("deliveryChannel")) { $PriorConfig["deliveryChannel"] = "artifact-first-html" }
    $PriorConfig["outputType"] = "html"
    $PriorConfig["autoGenerateNotes"] = $Notes
    $PriorConfig["notesStructure"] = $NotesStructure
    $PriorConfig["offlineMode"] = $true

    Write-Utf8NoBom $GlobalConfig ($PriorConfig | ConvertTo-Json -Depth 6)

    if (-not (Test-Path $GlobalProjects)) {
        $EmptyReg = @{ "`$schemaVersion" = "5.0"; "activeProjectId" = $null; "projects" = @() } | ConvertTo-Json -Depth 4
        Write-Utf8NoBom $GlobalProjects $EmptyReg
    }

    $UserInst = Join-Path $GlobalStudioDir "USER-INSTRUCTIONS.md"
    if (-not (Test-Path $UserInst)) {
        Write-Utf8NoBom $UserInst "# User Global Custom Instructions`n`n> Applies to ALL projects across this machine.`n`n## Global`n`n## Curriculum & Pacing`n`n## Lesson Crafter`n`n## Visuals & Formatting`n`n## Verification & Sounding Board`n`n## Study Notes`n"
    }

    $ManualSelection = $All.IsPresent -or $Antigravity.IsPresent -or $Claude.IsPresent -or $Cursor.IsPresent -or $Codex.IsPresent
    $InstallAll = $All.IsPresent
    $InstallAnti = $Antigravity.IsPresent
    $InstallClaude = $Claude.IsPresent
    $InstallCursor = $Cursor.IsPresent
    $InstallCodex = $Codex.IsPresent

    if (-not $ManualSelection) {
        if ((Get-Command agy -ErrorAction SilentlyContinue) -or (Get-Command gemini -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path $HomeDir ".gemini")) -or (Test-Path (Join-Path $HomeDir ".agents"))) { $InstallAnti = $true }
        if ((Get-Command claude -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path $HomeDir ".claude"))) { $InstallClaude = $true }
        if ((Get-Command cursor -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path $HomeDir ".cursor")) -or ($env:APPDATA -and (Test-Path (Join-Path $env:APPDATA "Cursor")))) { $InstallCursor = $true }
        if ((Get-Command codex -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path $HomeDir ".codex"))) { $InstallCodex = $true }
        if (-not ($InstallAnti -or $InstallClaude -or $InstallCursor -or $InstallCodex)) { $InstallAll = $true }
    }
    if ($InstallAll) {
        $InstallAnti = $true; $InstallClaude = $true; $InstallCursor = $true; $InstallCodex = $true
    }

    $AgentSkillTargets = [System.Collections.Generic.List[string]]::new()
    $AgentAgentTargets = [System.Collections.Generic.List[string]]::new()
    $AgentSkillTargets.Add((Join-Path $GlobalStudioDir "skills"))
    $AgentAgentTargets.Add((Join-Path $GlobalStudioDir "agents"))

    if ($InstallAnti) {
        $AgentSkillTargets.Add((Join-Path $HomeDir ".gemini\antigravity\skills"))
        $AgentSkillTargets.Add((Join-Path $HomeDir ".gemini\config\skills"))
        $AgentSkillTargets.Add((Join-Path $HomeDir ".agents\skills"))
        $AgentAgentTargets.Add((Join-Path $HomeDir ".gemini\antigravity\agents"))
        $AgentAgentTargets.Add((Join-Path $HomeDir ".gemini\config\agents"))
        $AgentAgentTargets.Add((Join-Path $HomeDir ".agents\agents"))
    }
    if ($InstallClaude) {
        $AgentSkillTargets.Add((Join-Path $HomeDir ".claude\skills"))
        $AgentAgentTargets.Add((Join-Path $HomeDir ".claude\agents"))
        if ($env:APPDATA) { $AgentSkillTargets.Add((Join-Path $env:APPDATA "Claude\skills")) }
    }
    if ($InstallCursor) {
        $AgentSkillTargets.Add((Join-Path $HomeDir ".cursor\skills"))
        $AgentAgentTargets.Add((Join-Path $HomeDir ".cursor\agents"))
        if ($env:APPDATA) {
            $AgentSkillTargets.Add((Join-Path $env:APPDATA "Cursor\User\skills"))
            $AgentAgentTargets.Add((Join-Path $env:APPDATA "Cursor\User\agents"))
        }
    }
    if ($InstallCodex) {
        $AgentSkillTargets.Add((Join-Path $HomeDir ".codex\skills"))
        $AgentAgentTargets.Add((Join-Path $HomeDir ".codex\agents"))
    }

    $SourceMainSkill = [System.IO.Path]::GetFullPath((Join-Path $SourceSkillsDir "als"))
    $CompanionSkills = Get-ChildItem -Path $SourceSkillsDir -Directory | Where-Object { $_.Name -like "als-*" }
    $InstalledCount = 0

    foreach ($targetParent in $AgentSkillTargets) {
        New-Item -ItemType Directory -Path $targetParent -Force | Out-Null
        $dest = [System.IO.Path]::GetFullPath((Join-Path $targetParent "als"))
        if ($dest -ne $SourceMainSkill) {
            if (Test-Path $dest) { Remove-Item -Path $dest -Recurse -Force | Out-Null }
            Copy-Item -Path $SourceMainSkill -Destination $dest -Recurse -Force
            Get-ChildItem -Path $dest -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        }
        foreach ($comp in $CompanionSkills) {
            $compDest = [System.IO.Path]::GetFullPath((Join-Path $targetParent $comp.Name))
            if ($compDest -ne [System.IO.Path]::GetFullPath($comp.FullName)) {
                if (Test-Path $compDest) { Remove-Item -Path $compDest -Recurse -Force | Out-Null }
                Copy-Item -Path $comp.FullName -Destination $compDest -Recurse -Force
            }
        }
        $InstalledCount++
    }

    if ($InstallClaude) {
        $ClaudeCmds = Join-Path $HomeDir ".claude\commands"
        New-Item -ItemType Directory -Path $ClaudeCmds -Force | Out-Null
        foreach ($comp in $CompanionSkills) {
            $sk = Join-Path $comp.FullName "SKILL.md"
            if (Test-Path $sk) { Copy-Item -Path $sk -Destination (Join-Path $ClaudeCmds "$($comp.Name).md") -Force }
        }
    }
    if ($InstallCodex) {
        $CodexPrompts = Join-Path $HomeDir ".codex\prompts"
        New-Item -ItemType Directory -Path $CodexPrompts -Force | Out-Null
        foreach ($comp in $CompanionSkills) {
            $sk = Join-Path $comp.FullName "SKILL.md"
            if (Test-Path $sk) { Copy-Item -Path $sk -Destination (Join-Path $CodexPrompts "$($comp.Name).md") -Force }
        }
    }

    if (Test-Path $SourceAgentsDir) {
        $Subagents = Get-ChildItem -Path $SourceAgentsDir -Filter "als-*"
        foreach ($targetAgentParent in $AgentAgentTargets) {
            New-Item -ItemType Directory -Path $targetAgentParent -Force | Out-Null
            foreach ($sa in $Subagents) {
                $saDest = [System.IO.Path]::GetFullPath((Join-Path $targetAgentParent $sa.Name))
                if ($saDest -ne [System.IO.Path]::GetFullPath($sa.FullName)) {
                    if (Test-Path $saDest) { Remove-Item -Path $saDest -Recurse -Force | Out-Null }
                    Copy-Item -Path $sa.FullName -Destination $saDest -Recurse -Force
                }
            }
        }
    }

    if (Test-Path $SourceBinDir) {
        foreach ($f in @("als", "als.cmd", "als.ps1")) {
            $src = Join-Path $SourceBinDir $f
            if (Test-Path $src) { Copy-Item -Path $src -Destination (Join-Path $GlobalBin $f) -Force }
        }
    }
    foreach ($f in @("update.ps1", "update.sh", "plugin.json", "marketplace.json")) {
        $src = Join-Path $SourceRoot $f
        if (Test-Path $src) { Copy-Item -Path $src -Destination (Join-Path $GlobalStudioDir $f) -Force }
    }
    $CacheFile = Join-Path $GlobalStudioDir ".update-check.json"
    if (Test-Path $CacheFile) { Remove-Item -Path $CacheFile -Force -ErrorAction SilentlyContinue }

    $UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $Paths = ($UserPath -split ';') | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
    if ($Paths -notcontains $GlobalBin) {
        $NewUserPath = if ([string]::IsNullOrEmpty($UserPath)) { $GlobalBin } else { "$UserPath;$GlobalBin" }
        [Environment]::SetEnvironmentVariable('Path', $NewUserPath, 'User')
        $env:Path = "$GlobalBin;$env:Path"
    }

    Write-Host "🎉 Agentic Learning Studio installed across $InstalledCount agent location(s)!" -ForegroundColor Green
    Write-Host "   Run: als init --starter system-design && als dashboard" -ForegroundColor Yellow
} finally {
    if ($null -ne $TempDir -and (Test-Path $TempDir)) {
        Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
