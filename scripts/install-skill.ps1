# Install skills/simworks-cli/SKILL.md into selected AI agent skill dirs (Windows).
#
#   .\scripts\install-skill.ps1
#   .\scripts\install-skill.ps1 -Interactive
#   .\scripts\install-skill.ps1 -Agents cursor,codex,opencode
#   .\scripts\install-skill.ps1 -All
#   .\scripts\install-skill.ps1 -AllExisting
#   .\scripts\install-skill.ps1 -List
param(
    [switch]$Interactive,
    [switch]$All,
    [switch]$AllExisting,
    [switch]$List,
    [string]$Agents = '',
    [string]$SkillSrc = ''
)

$ErrorActionPreference = 'Stop'
$Name = 'simworks-cli'
$LegacyNames = @('simworksfd', 'simworks')
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$DefaultSkillSrc = Join-Path $Root "skills\$Name\SKILL.md"
$RawSkillUrl = if ($env:SIMWORKS_CLI_SKILL_URL) {
    $env:SIMWORKS_CLI_SKILL_URL
} else {
    'https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/skills/simworks-cli/SKILL.md'
}

$AgentCatalog = @(
    @{ Id = 'cursor'; Label = 'Cursor'; Path = (Join-Path $env:USERPROFILE '.cursor\skills') }
    @{ Id = 'claude'; Label = 'Claude Code'; Path = (Join-Path $env:USERPROFILE '.claude\skills') }
    @{ Id = 'codex'; Label = 'Codex'; Path = (Join-Path $env:USERPROFILE '.codex\skills') }
    @{ Id = 'opencode'; Label = 'OpenCode'; Path = (Join-Path $env:USERPROFILE '.config\opencode\skills') }
    @{ Id = 'copilot'; Label = 'GitHub Copilot'; Path = (Join-Path $env:USERPROFILE '.copilot\skills') }
    @{ Id = 'gemini'; Label = 'Gemini CLI'; Path = (Join-Path $env:USERPROFILE '.gemini\skills') }
    @{ Id = 'gemini-ag'; Label = 'Gemini Antigravity'; Path = (Join-Path $env:USERPROFILE '.gemini\antigravity\skills') }
    @{ Id = 'agents'; Label = 'Agents (generic)'; Path = (Join-Path $env:USERPROFILE '.agents\skills') }
    @{ Id = 'continue'; Label = 'Continue'; Path = (Join-Path $env:USERPROFILE '.continue\skills') }
    @{ Id = 'trae'; Label = 'Trae'; Path = (Join-Path $env:USERPROFILE '.trae\skills') }
    @{ Id = 'trae-cn'; Label = 'Trae CN'; Path = (Join-Path $env:USERPROFILE '.trae-cn\skills') }
    @{ Id = 'qoder'; Label = 'Qoder'; Path = (Join-Path $env:USERPROFILE '.qoder\skills') }
    @{ Id = 'qoder-cn'; Label = 'Qoder CN'; Path = (Join-Path $env:USERPROFILE '.qoder-cn\skills') }
    @{ Id = 'lingma'; Label = 'Lingma'; Path = (Join-Path $env:USERPROFILE '.lingma\skills') }
    @{ Id = 'cherrystudio'; Label = 'Cherry Studio'; Path = (Join-Path $env:USERPROFILE '.cherrystudio\skills') }
    @{ Id = 'doubao'; Label = 'Doubao'; Path = (Join-Path $env:USERPROFILE 'DoubaoWork\skills') }
)

function Resolve-SkillSrc {
    if ($SkillSrc) { return $SkillSrc }
    if ($env:SIMWORKS_CLI_SKILL_SRC) { return $env:SIMWORKS_CLI_SKILL_SRC }
    if (Test-Path -LiteralPath $DefaultSkillSrc) { return $DefaultSkillSrc }
    $tmp = Join-Path $env:TEMP ("simworks-cli-skill-{0}.md" -f [guid]::NewGuid().ToString('N'))
    Write-Host "==> Fetching SKILL.md from $RawSkillUrl"
    Invoke-WebRequest -UseBasicParsing -Uri $RawSkillUrl -OutFile $tmp
    return $tmp
}

function Install-ToRoot([string]$RootDir, [string]$Src) {
    $dest = Join-Path $RootDir $Name
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    Copy-Item -Force -LiteralPath $Src -Destination (Join-Path $dest 'SKILL.md')
    Write-Host "installed: $(Join-Path $dest 'SKILL.md')"
    foreach ($legacy in $LegacyNames) {
        $legacyDir = Join-Path $RootDir $legacy
        if ((Test-Path -LiteralPath $legacyDir) -and ($legacyDir -ne $dest)) {
            Remove-Item -Recurse -Force -LiteralPath $legacyDir
            Write-Host "removed legacy: $legacyDir"
        }
    }
}

function Select-All([bool]$CreateMissing) {
    $ids = @()
    foreach ($a in $AgentCatalog) {
        if ($CreateMissing -or (Test-Path -LiteralPath $a.Path)) {
            $ids += $a.Id
        }
    }
    return $ids
}

function Show-List {
    $i = 1
    '{0,-4} {1,-14} {2,-22} {3}' -f '#', 'id', 'name', 'path'
    foreach ($a in $AgentCatalog) {
        $marker = if (Test-Path -LiteralPath $a.Path) { '[exists]' } else { '[missing]' }
        '{0,-4} {1,-14} {2,-22} {3} {4}' -f ("$i)"), $a.Id, $a.Label, $a.Path, $marker
        $i++
    }
}

function Prompt-Interactive {
    Write-Host ''
    Write-Host 'Install simworks-cli Agent Skill?'
    Write-Host "Select agents by number (e.g. 1,3,4), id (cursor,codex), 'all', 'existing', or 'none'."
    Write-Host ''
    $i = 1
    foreach ($a in $AgentCatalog) {
        $marker = if (Test-Path -LiteralPath $a.Path) { 'exists' } else { 'will create' }
        '  {0,2}) {1,-22} ({2,-12}) [{3}]' -f $i, $a.Label, $a.Id, $marker
        $i++
    }
    Write-Host ''
    $choice = Read-Host 'Choice [existing]'
    if (-not $choice) { $choice = 'existing' }
    $choice = ($choice.Trim().ToLower() -replace '\s', '')

    switch -Regex ($choice) {
        '^(none|n|skip)$' {
            Write-Host 'Skipped Agent Skill install.'
            return @()
        }
        '^(all|a)$' { return Select-All $true }
        '^(existing|e)$' { return Select-All $false }
        default {
            $ids = @()
            foreach ($part in ($choice -split ',')) {
                if (-not $part) { continue }
                if ($part -match '^\d+$') {
                    $idx = [int]$part
                    if ($idx -ge 1 -and $idx -le $AgentCatalog.Count) {
                        $ids += $AgentCatalog[$idx - 1].Id
                    } else {
                        Write-Warning "out of range: $part"
                    }
                } elseif ($AgentCatalog | Where-Object { $_.Id -eq $part }) {
                    $ids += $part
                } else {
                    Write-Warning "unknown selection: $part"
                }
            }
            return ($ids | Select-Object -Unique)
        }
    }
}

if ($List) {
    Show-List
    exit 0
}

$selected = @()
if ($Agents -or $env:SIMWORKS_CLI_SKILL_AGENTS) {
    $raw = if ($Agents) { $Agents } else { $env:SIMWORKS_CLI_SKILL_AGENTS }
    $selected = @($raw -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
} elseif ($All -or $env:SIMWORKS_CLI_SKILL_ALL -eq '1') {
    $selected = Select-All $true
} elseif ($AllExisting) {
    $selected = Select-All $false
} elseif ($Interactive -or -not ($All -or $AllExisting -or $Agents)) {
    $selected = Prompt-Interactive
}

if (-not $selected -or $selected.Count -eq 0) {
    Write-Host 'No agents selected; Skill not installed.'
    exit 0
}

$src = Resolve-SkillSrc
$installed = 0
foreach ($id in $selected) {
    $agent = $AgentCatalog | Where-Object { $_.Id -eq $id } | Select-Object -First 1
    if (-not $agent) {
        Write-Warning "unknown agent id: $id"
        continue
    }
    Write-Host "==> $($agent.Label) ($($agent.Id))"
    Install-ToRoot $agent.Path $src
    $installed++
}
Write-Host ''
Write-Host "Done. Updated $installed agent skill location(s)."
