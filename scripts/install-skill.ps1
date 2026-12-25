# Scan local AI agent skill directories and install skills/simworks-cli/SKILL.md (Windows).
#
#   .\scripts\install-skill.ps1
#   .\scripts\install-skill.ps1 -Interactive
#   .\scripts\install-skill.ps1 -Agents cursor,claude,agents
#   .\scripts\install-skill.ps1 -Dir "$env:USERPROFILE\.my-agent\skills"
#   .\scripts\install-skill.ps1 -All
#   .\scripts\install-skill.ps1 -AllExisting
#   .\scripts\install-skill.ps1 -List
param(
    [switch]$Interactive,
    [switch]$All,
    [switch]$AllExisting,
    [switch]$List,
    [string]$Agents = '',
    [string[]]$Dir = @(),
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
$GenericSkillsDir = Join-Path $env:USERPROFILE '.agents\skills'

$ExcludedParents = @('.cache', '.local', '.npm', '.yarn', '.pnpm', '.cargo', '.rustup', '.git')

function Get-DerivedMeta([string]$Path) {
    $homePrefix = $env:USERPROFILE.TrimEnd('\') + '\'
    $rel = if ($Path.StartsWith($homePrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        $Path.Substring($homePrefix.Length)
    } else {
        $Path
    }
    if ($rel -ieq '.agents\skills') {
        return @{ Id = 'agents'; Label = 'Agents (generic)' }
    }
    if ($rel -imatch '^\.config\\([^\\]+)\\skills$') {
        return @{ Id = $Matches[1].ToLower(); Label = $Matches[1] }
    }
    if ($rel -imatch '^\.gemini\\([^\\]+)\\skills$') {
        return @{ Id = "gemini-$($Matches[1].ToLower())"; Label = "gemini-$($Matches[1])" }
    }
    if ($rel -imatch '^\.([^\\]+)\\skills$') {
        return @{ Id = $Matches[1].ToLower(); Label = $Matches[1] }
    }
    if ($rel -imatch '^([^\\]+)\\skills$') {
        return @{ Id = $Matches[1].ToLower(); Label = $Matches[1] }
    }
    $fallback = Split-Path -Leaf (Split-Path -Parent $Path)
    return @{ Id = $fallback.ToLower(); Label = $fallback }
}

function Scan-AgentDirs {
    $results = @()
    $seen = @{}

    function Add-Entry([string]$Id, [string]$Label, [string]$Path, [bool]$Exists) {
        $key = $Path.ToLower()
        if (-not $seen.ContainsKey($key)) {
            $seen[$key] = $true
            $script:scanResults += [pscustomobject]@{
                Id = $Id
                Label = $Label
                Path = $Path
                Exists = $Exists
            }
        }
    }

    $script:scanResults = @()

    # 1. Scan %USERPROFILE%\.*\skills
    Get-ChildItem -LiteralPath $env:USERPROFILE -Directory -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.Name.StartsWith('.') -and ($ExcludedParents -notcontains $_.Name) } |
        ForEach-Object {
            $skillsDir = Join-Path $_.FullName 'skills'
            if (Test-Path -LiteralPath $skillsDir -PathType Container) {
                $meta = Get-DerivedMeta $skillsDir
                Add-Entry $meta.Id $meta.Label $skillsDir $true
            }
        }

    # 2. Scan %USERPROFILE%\.config\*\skills
    $configRoot = Join-Path $env:USERPROFILE '.config'
    if (Test-Path -LiteralPath $configRoot -PathType Container) {
        Get-ChildItem -LiteralPath $configRoot -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object {
            $skillsDir = Join-Path $_.FullName 'skills'
            if (Test-Path -LiteralPath $skillsDir -PathType Container) {
                $meta = Get-DerivedMeta $skillsDir
                Add-Entry $meta.Id $meta.Label $skillsDir $true
            }
        }
    }

    # 3. Scan %USERPROFILE%\.gemini\*\skills (e.g. antigravity)
    $geminiRoot = Join-Path $env:USERPROFILE '.gemini'
    if (Test-Path -LiteralPath $geminiRoot -PathType Container) {
        Get-ChildItem -LiteralPath $geminiRoot -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object {
            $skillsDir = Join-Path $_.FullName 'skills'
            if (Test-Path -LiteralPath $skillsDir -PathType Container) {
                $meta = Get-DerivedMeta $skillsDir
                Add-Entry $meta.Id $meta.Label $skillsDir $true
            }
        }
    }

    # 4. Scan %USERPROFILE%\DoubaoWork\skills
    $doubaoDir = Join-Path $env:USERPROFILE 'DoubaoWork\skills'
    if (Test-Path -LiteralPath $doubaoDir -PathType Container) {
        Add-Entry 'doubao' 'Doubao' $doubaoDir $true
    }

    # 5. Always include %USERPROFILE%\.agents\skills as generic fallback
    Add-Entry 'agents' 'Agents (generic)' $GenericSkillsDir (Test-Path -LiteralPath $GenericSkillsDir -PathType Container)

    return $script:scanResults
}

function Resolve-IdToTarget([string]$Want, $Discovered) {
    $hit = $Discovered | Where-Object { $_.Id -ieq $Want } | Select-Object -First 1
    if ($hit) {
        return [pscustomobject]@{ Label = $hit.Label; Path = $hit.Path }
    }
    switch ($Want.ToLower()) {
        'agents'   { return [pscustomobject]@{ Label = 'Agents (generic)'; Path = $GenericSkillsDir } }
        'opencode' { return [pscustomobject]@{ Label = 'opencode'; Path = (Join-Path $env:USERPROFILE '.config\opencode\skills') } }
        'doubao'   { return [pscustomobject]@{ Label = 'Doubao'; Path = (Join-Path $env:USERPROFILE 'DoubaoWork\skills') } }
        default    { return [pscustomobject]@{ Label = $Want; Path = (Join-Path $env:USERPROFILE ".$Want\skills") } }
    }
}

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

function Select-Scanned($Discovered, [bool]$IncludeMissing) {
    $targets = @()
    foreach ($a in $Discovered) {
        if ($IncludeMissing -or $a.Exists) {
            $targets += [pscustomobject]@{ Label = $a.Label; Path = $a.Path }
        }
    }
    return $targets
}

function Show-List($Discovered) {
    $i = 1
    '{0,-4} {1,-16} {2,-22} {3}' -f '#', 'id', 'name', 'path'
    foreach ($a in $Discovered) {
        $marker = if ($a.Exists) { '[detected]' } else { '[generic/will create]' }
        '{0,-4} {1,-16} {2,-22} {3} {4}' -f ("$i)"), $a.Id, $a.Label, $a.Path, $marker
        $i++
    }
}

function Prompt-Interactive($Discovered) {
    $detectedCount = @($Discovered | Where-Object { $_.Exists }).Count
    Write-Host ''
    Write-Host 'Install simworks-cli Agent Skill?'
    Write-Host "Scanned local agent skill directories ($detectedCount detected):"
    Write-Host "Select by number (e.g. 1,2), id, custom path, 'detected', 'all', or 'none'."
    Write-Host ''
    $i = 1
    foreach ($a in $Discovered) {
        $marker = if ($a.Exists) { 'detected' } else { 'will create' }
        '  {0,2}) {1,-20} ({2,-12}) {3} [{4}]' -f $i, $a.Label, $a.Id, $a.Path, $marker
        $i++
    }
    Write-Host ''
    $defaultChoice = if ($detectedCount -gt 0) { 'detected' } else { 'agents' }
    $choice = Read-Host "Choice [$defaultChoice]"
    if (-not $choice) { $choice = $defaultChoice }
    $choice = $choice.Trim()
    $lowerChoice = ($choice.ToLower() -replace '\s', '')

    switch -Regex ($lowerChoice) {
        '^(none|n|skip)$' {
            Write-Host 'Skipped Agent Skill install.'
            return @()
        }
        '^(all|a)$' { return Select-Scanned $Discovered $true }
        '^(detected|existing|e)$' { return Select-Scanned $Discovered $false }
        default {
            $targets = @()
            foreach ($part in ($choice -split ',')) {
                $p = $part.Trim()
                if (-not $p) { continue }
                if ($p -match '^\d+$') {
                    $idx = [int]$p
                    if ($idx -ge 1 -and $idx -le $Discovered.Count) {
                        $hit = $Discovered[$idx - 1]
                        $targets += [pscustomobject]@{ Label = $hit.Label; Path = $hit.Path }
                    } else {
                        Write-Warning "out of range: $p"
                    }
                } elseif ($p -match '^[A-Za-z]:\\' -or $p.StartsWith('\') -or $p.StartsWith('~')) {
                    $expanded = if ($p.StartsWith('~')) { Join-Path $env:USERPROFILE $p.Substring(1).TrimStart('\', '/') } else { $p }
                    $targets += [pscustomobject]@{ Label = 'custom'; Path = $expanded }
                } else {
                    $targets += Resolve-IdToTarget $p $Discovered
                }
            }
            return $targets
        }
    }
}

$discovered = Scan-AgentDirs

if ($List) {
    Show-List $discovered
    exit 0
}

$targets = @()
if ($Agents -or $env:SIMWORKS_CLI_SKILL_AGENTS) {
    $raw = if ($Agents) { $Agents } else { $env:SIMWORKS_CLI_SKILL_AGENTS }
    foreach ($id in ($raw -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $targets += Resolve-IdToTarget $id $discovered
    }
} elseif ($All -or $env:SIMWORKS_CLI_SKILL_ALL -eq '1') {
    $targets = Select-Scanned $discovered $true
} elseif ($AllExisting) {
    $targets = Select-Scanned $discovered $false
} elseif ($Dir -and $Dir.Count -gt 0 -and -not $Interactive) {
    # Custom dirs only
} else {
    $targets = Prompt-Interactive $discovered
}

foreach ($d in $Dir) {
    foreach ($part in ($d -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })) {
        $expanded = if ($part.StartsWith('~')) { Join-Path $env:USERPROFILE $part.Substring(1).TrimStart('\', '/') } else { $part }
        $targets += [pscustomobject]@{ Label = 'custom'; Path = $expanded }
    }
}

# Deduplicate by Path
$uniqueTargets = @()
$seenPaths = @{}
foreach ($t in $targets) {
    $k = $t.Path.ToLower()
    if (-not $seenPaths.ContainsKey($k)) {
        $seenPaths[$k] = $true
        $uniqueTargets += $t
    }
}

if (-not $uniqueTargets -or $uniqueTargets.Count -eq 0) {
    Write-Host 'No agent skill directories selected; Skill not installed.'
    exit 0
}

$src = Resolve-SkillSrc
$installed = 0
foreach ($t in $uniqueTargets) {
    Write-Host "==> $($t.Label) ($($t.Path))"
    Install-ToRoot $t.Path $src
    $installed++
}
Write-Host ''
Write-Host "Done. Updated $installed agent skill location(s)."
