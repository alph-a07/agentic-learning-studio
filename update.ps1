# Agentic Learning Studio — Universal Windows PowerShell Updater (v5.2.2)
[CmdletBinding()]
param(
    [Parameter()]
    [string]$InstanceDir = ''
)

$ErrorActionPreference = 'Stop'
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Agentic Learning Studio — Universal Updater (v5.2.2)   " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

$HomeDir = if ($env:USERPROFILE) { $env:USERPROFILE } else { $HOME }
$GlobalStudioDir = if ($env:ALS_GLOBAL_DIR) { $env:ALS_GLOBAL_DIR } else { Join-Path $HomeDir ".learning-studio" }
$GlobalBin = Join-Path $GlobalStudioDir "bin"

if ([string]::IsNullOrWhiteSpace($InstanceDir)) {
    if (Test-Path ".learning-studio") { $InstanceDir = ".learning-studio" }
    elseif (Test-Path ".system-design") { $InstanceDir = ".system-design" }
}

$SourceRoot = $null
$TempDir = $null
$ScriptRootPath = $PSScriptRoot
if (-not [string]::IsNullOrEmpty($ScriptRootPath) -and (Test-Path (Join-Path $ScriptRootPath "install.ps1")) -and (Test-Path (Join-Path $ScriptRootPath "bin\als.ps1")) -and (Test-Path (Join-Path $ScriptRootPath "skills\als\SKILL.md"))) {
    $SourceRoot = $ScriptRootPath
} else {
    $TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("als-update-" + [System.Guid]::NewGuid().ToString("N"))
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
    $AgentSkillTargets = @(
        (Join-Path $GlobalStudioDir "skills"),
        (Join-Path $HomeDir ".gemini\antigravity\skills"),
        (Join-Path $HomeDir ".gemini\config\skills"),
        (Join-Path $HomeDir ".agents\skills"),
        (Join-Path $HomeDir ".claude\skills"),
        (Join-Path $HomeDir ".cursor\skills"),
        (Join-Path $HomeDir ".codex\skills")
    )
    if ($env:APPDATA) {
        $AgentSkillTargets += (Join-Path $env:APPDATA "Claude\skills")
        $AgentSkillTargets += (Join-Path $env:APPDATA "Cursor\User\skills")
    }

    $SourceMainSkill = [System.IO.Path]::GetFullPath((Join-Path $SourceSkillsDir "als"))
    $CompanionSkills = Get-ChildItem -Path $SourceSkillsDir -Directory | Where-Object { $_.Name -like "als-*" }
    $UpdatedCount = 0

    foreach ($targetParent in $AgentSkillTargets) {
        if (Test-Path $targetParent) {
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
            $UpdatedCount++
        }
    }

    if (Test-Path $SourceAgentsDir) {
        $AgentSubagentTargets = @(
            (Join-Path $HomeDir ".gemini\antigravity\agents"),
            (Join-Path $HomeDir ".gemini\config\agents"),
            (Join-Path $HomeDir ".claude\agents"),
            (Join-Path $HomeDir ".cursor\agents"),
            (Join-Path $HomeDir ".codex\agents"),
            (Join-Path $HomeDir ".agents\agents"),
            (Join-Path $GlobalStudioDir "agents")
        )
        if ($env:APPDATA) {
            $AgentSubagentTargets += (Join-Path $env:APPDATA "Cursor\User\agents")
        }
        foreach ($agentParent in $AgentSubagentTargets) {
            if (Test-Path $agentParent) {
                foreach ($agentFile in (Get-ChildItem -Path $SourceAgentsDir -Filter "als-*.md")) {
                    $destAgent = [System.IO.Path]::GetFullPath((Join-Path $agentParent $agentFile.Name))
                    if ($destAgent -ne [System.IO.Path]::GetFullPath($agentFile.FullName)) {
                        Copy-Item -Path $agentFile.FullName -Destination $destAgent -Force
                    }
                }
                foreach ($agentDir in (Get-ChildItem -Path $SourceAgentsDir -Directory | Where-Object { $_.Name -like "als-*" })) {
                    $destDir = [System.IO.Path]::GetFullPath((Join-Path $agentParent $agentDir.Name))
                    if ($destDir -ne [System.IO.Path]::GetFullPath($agentDir.FullName)) {
                        if (Test-Path $destDir) { Remove-Item -Path $destDir -Recurse -Force | Out-Null }
                        Copy-Item -Path $agentDir.FullName -Destination $destDir -Recurse -Force
                    }
                }
            }
        }
    }

    $ClaudeCmds = Join-Path $HomeDir ".claude\commands"
    if (Test-Path $ClaudeCmds) {
        foreach ($comp in $CompanionSkills) {
            $sk = Join-Path $comp.FullName "SKILL.md"
            if (Test-Path $sk) { Copy-Item -Path $sk -Destination (Join-Path $ClaudeCmds "$($comp.Name).md") -Force }
        }
    }
    $CodexPrompts = Join-Path $HomeDir ".codex\prompts"
    if (Test-Path $CodexPrompts) {
        foreach ($comp in $CompanionSkills) {
            $sk = Join-Path $comp.FullName "SKILL.md"
            if (Test-Path $sk) { Copy-Item -Path $sk -Destination (Join-Path $CodexPrompts "$($comp.Name).md") -Force }
        }
    }

    New-Item -ItemType Directory -Path $GlobalBin -Force | Out-Null
    New-Item -ItemType Directory -Path $GlobalStudioDir -Force | Out-Null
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

    Remove-Item -Path (Join-Path $GlobalStudioDir ".update-check.json") -Force -ErrorAction SilentlyContinue
    $SourceResDir = Join-Path $SourceMainSkill "resources"
    $SharedAssets = @("studio-core.css", "highlight.min.js", "highlight.js.LICENSE", "studio-highlight.js")
    if (Test-Path (Join-Path $SourceResDir "studio-core.css")) {
        $CssTargets = New-Object System.Collections.Generic.HashSet[string]([System.StringComparer]::OrdinalIgnoreCase)
        if (-not [string]::IsNullOrWhiteSpace($InstanceDir) -and (Test-Path $InstanceDir)) {
            [void]$CssTargets.Add([System.IO.Path]::GetFullPath($InstanceDir))
        }
        $RegFile = Join-Path $GlobalStudioDir "projects.json"
        if (Test-Path $RegFile) {
            try {
                $RegObj = Get-Content -Path $RegFile -Raw -Encoding UTF8 | ConvertFrom-Json
                foreach ($proj in $RegObj.projects) {
                    if ($proj.projectPath -and (Test-Path $proj.projectPath)) {
                        foreach ($candName in @(".learning-studio", ".system-design")) {
                            $cand = Join-Path $proj.projectPath $candName
                            if (Test-Path $cand) { [void]$CssTargets.Add([System.IO.Path]::GetFullPath($cand)) }
                        }
                    }
                }
            } catch {}
        }
        $ProjectsRoot = Join-Path $GlobalStudioDir "projects"
        if (Test-Path $ProjectsRoot) {
            Get-ChildItem -Path $ProjectsRoot -Directory -ErrorAction SilentlyContinue | ForEach-Object {
                foreach ($candName in @(".learning-studio", ".system-design")) {
                    $cand = Join-Path $_.FullName $candName
                    if (Test-Path $cand) { [void]$CssTargets.Add([System.IO.Path]::GetFullPath($cand)) }
                }
            }
        }
        $SyncedCss = 0
        foreach ($inst in $CssTargets) {
            try {
                $AssetsDir = Join-Path $inst "assets"
                New-Item -ItemType Directory -Path $AssetsDir -Force | Out-Null
                foreach ($assetName in $SharedAssets) {
                    $SrcAsset = Join-Path $SourceResDir $assetName
                    if (Test-Path $SrcAsset) {
                        Copy-Item -Path $SrcAsset -Destination (Join-Path $AssetsDir $assetName) -Force
                    }
                }
                $SyncedCss++
            } catch {}
        }
        if ($SyncedCss -gt 0) {
            Write-Host "🎨 Synced studio-core.css & highlight.js assets across $SyncedCss learning project(s)" -ForegroundColor Cyan
        }
    }
    if (-not [string]::IsNullOrWhiteSpace($InstanceDir) -and (Test-Path $InstanceDir)) {
        Remove-Item -Path (Join-Path $InstanceDir ".update-check.json") -Force -ErrorAction SilentlyContinue
        $PyCmd = if (Get-Command python3 -ErrorAction SilentlyContinue) { "python3" } elseif (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { $null }
        if ($PyCmd) {
            $SettingsFile = Join-Path $InstanceDir "settings.json"
            $TemplateSettings = Join-Path $SourceMainSkill "resources\settings-template.json"
            $MergeScript = Join-Path $SourceMainSkill "scripts\merge-settings.py"
            if ((Test-Path $SettingsFile) -and (Test-Path $TemplateSettings) -and (Test-Path $MergeScript)) {
                & $PyCmd $MergeScript --current $SettingsFile --template $TemplateSettings --output $SettingsFile
            }
            $VerifyScript = Join-Path $SourceMainSkill "scripts\verify-instance.py"
            if (Test-Path $VerifyScript) {
                & $PyCmd $VerifyScript $InstanceDir
            }
        }
    }

    Write-Host "🎉 Agentic Learning Studio updated across $UpdatedCount agent location(s)!" -ForegroundColor Green
    Write-Host "   🛡️  All learning progress and custom user settings were preserved." -ForegroundColor Gray
} finally {
    if ($null -ne $TempDir -and (Test-Path $TempDir)) {
        Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
