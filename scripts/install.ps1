# One-command install of simworks-cli on Windows (pipx preferred),
# then optionally install the Agent Skill into selected agents.
#
#   irm https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.ps1 | iex
#
# Env (optional):
#   $env:SIMWORKS_CLI_REPO_URL = 'https://github.com/SimWorksSoft/simworks-cli.git'
#   $env:SIMWORKS_CLI_SKIP_SKILL = '1'
#   $env:SIMWORKS_CLI_SKILL_AGENTS = 'cursor,codex,opencode'
#   $env:SIMWORKS_CLI_SKILL_ALL = '1'
$ErrorActionPreference = 'Stop'

$OwnerRepo = if ($env:SIMWORKS_CLI_GITHUB_REPO) { $env:SIMWORKS_CLI_GITHUB_REPO } else { 'SimWorksSoft/simworks-cli' }
$Branch = if ($env:SIMWORKS_CLI_BRANCH) { $env:SIMWORKS_CLI_BRANCH } else { 'main' }
$RepoUrl = if ($env:SIMWORKS_CLI_REPO_URL) {
    $env:SIMWORKS_CLI_REPO_URL
} else {
    "https://github.com/$OwnerRepo.git"
}
$PipxSpec = if ($RepoUrl -like 'git+*') { $RepoUrl } else { "git+$RepoUrl" }
$RawBase = if ($env:SIMWORKS_CLI_RAW_BASE) {
    $env:SIMWORKS_CLI_RAW_BASE
} else {
    "https://raw.githubusercontent.com/$OwnerRepo/$Branch"
}
$RawInstallSkill = if ($env:SIMWORKS_CLI_INSTALL_SKILL_URL) {
    $env:SIMWORKS_CLI_INSTALL_SKILL_URL
} else {
    "$RawBase/scripts/install-skill.ps1"
}
$RawSkillMd = if ($env:SIMWORKS_CLI_SKILL_URL) {
    $env:SIMWORKS_CLI_SKILL_URL
} else {
    "$RawBase/skills/simworks-cli/SKILL.md"
}

function Resolve-Python {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return @{ Exe = $cmd.Source; Prefix = @() } }
    $cmd = Get-Command python3 -ErrorAction SilentlyContinue
    if ($cmd) { return @{ Exe = $cmd.Source; Prefix = @() } }
    $cmd = Get-Command py -ErrorAction SilentlyContinue
    if ($cmd) { return @{ Exe = 'py'; Prefix = @('-3') } }
    return $null
}

function Invoke-Python {
    param([Parameter(Mandatory = $true)][object]$Py, [Parameter(ValueFromRemainingArguments = $true)]$Args)
    & $Py.Exe @($Py.Prefix + $Args)
}

function Ensure-UserPathContains([string]$Dir) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not $userPath) { $userPath = '' }
    $parts = $userPath -split ';' | Where-Object { $_ -and $_.Trim() -ne '' }
    $normalized = $Dir.TrimEnd('\')
    foreach ($p in $parts) {
        if ($p.TrimEnd('\') -ieq $normalized) {
            Write-Host "==> PATH already contains $Dir (User)"
            return
        }
    }
    $newPath = if ($userPath) { "$Dir;$userPath" } else { $Dir }
    [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
    $env:Path = "$Dir;$env:Path"
    Write-Host "==> Added $Dir to User PATH"
    Write-Host "    Open a new terminal for it to apply everywhere."
}

Write-Host "==> Installing simworks-cli from $PipxSpec"

$py = Resolve-Python
if (-not $py) {
    throw 'Python 3.9+ is required (python / python3 / py not found on PATH).'
}

function Install-WithPipx {
    $pipx = Get-Command pipx -ErrorAction SilentlyContinue
    if (-not $pipx) {
        Write-Host '==> pipx not found; installing with pip --user'
        Invoke-Python $py -m pip install --user pipx
        Invoke-Python $py -m pipx ensurepath
        $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
        $pipx = Get-Command pipx -ErrorAction SilentlyContinue
    }
    if (-not $pipx) { throw 'pipx still not available after install' }
    & pipx install --force $PipxSpec
}

function Install-WithVenv {
    $prefix = if ($env:SIMWORKS_CLI_PREFIX) { $env:SIMWORKS_CLI_PREFIX } else { Join-Path $env:LOCALAPPDATA 'simworks-cli' }
    $venv = Join-Path $prefix 'venv'
    $scripts = Join-Path $venv 'Scripts'
    Write-Host "==> Falling back to venv at $venv"
    Invoke-Python $py -m venv $venv
    & (Join-Path $scripts 'python.exe') -m pip install --upgrade pip -q
    & (Join-Path $scripts 'python.exe') -m pip install $PipxSpec -q

    $shimDir = Join-Path $env:USERPROFILE '.local\bin'
    New-Item -ItemType Directory -Force -Path $shimDir | Out-Null
    $shim = Join-Path $shimDir 'simworks-cli.cmd'
    $exe = Join-Path $scripts 'simworks-cli.exe'
    @"
@echo off
"$exe" %*
"@ | Set-Content -Encoding ASCII -Path $shim
    Write-Host "Installed launcher: $shim"
    Ensure-UserPathContains $shimDir
}

try {
    Install-WithPipx
} catch {
    Write-Host "==> pipx install failed; falling back to user venv"
    Write-Host $_.Exception.Message
    Install-WithVenv
}

$localBin = Join-Path $env:USERPROFILE '.local\bin'
Ensure-UserPathContains $localBin
$env:Path = "$localBin;$env:Path"

Write-Host ''
$cli = Get-Command simworks-cli -ErrorAction SilentlyContinue
if ($cli) {
    & simworks-cli --version
} else {
    Write-Host "warning: simworks-cli not on PATH in this session."
    Write-Host "  Try:  `$env:Path = `"$localBin;`$env:Path`""
    Write-Host "  Then: simworks-cli --version"
}

Write-Host ''
Write-Host 'Next: configure the product path, e.g.'
Write-Host '  simworks-cli config set-home "C:\Program Files\SimWorks FD Solutions"'
Write-Host '  simworks-cli config show'
Write-Host ''

if ($env:SIMWORKS_CLI_SKIP_SKILL -eq '1') {
    Write-Host '==> Skipping Agent Skill install (SIMWORKS_CLI_SKIP_SKILL=1)'
    return
}

$tmpSkillPs1 = Join-Path $env:TEMP ("simworks-cli-install-skill-{0}.ps1" -f [guid]::NewGuid().ToString('N'))
$tmpSkillMd = Join-Path $env:TEMP ("simworks-cli-skill-{0}.md" -f [guid]::NewGuid().ToString('N'))
try {
    Write-Host "==> Fetching Skill installer from $RawBase"
    Invoke-WebRequest -UseBasicParsing -Uri $RawInstallSkill -OutFile $tmpSkillPs1
    Invoke-WebRequest -UseBasicParsing -Uri $RawSkillMd -OutFile $tmpSkillMd

    $skillArgs = @('-SkillSrc', $tmpSkillMd)
    if ($env:SIMWORKS_CLI_SKILL_AGENTS) {
        $skillArgs += @('-Agents', $env:SIMWORKS_CLI_SKILL_AGENTS)
    } elseif ($env:SIMWORKS_CLI_SKILL_ALL -eq '1') {
        $skillArgs += '-All'
    } else {
        $skillArgs += '-Interactive'
    }
    & powershell -NoProfile -ExecutionPolicy Bypass -File $tmpSkillPs1 @skillArgs
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $tmpSkillPs1, $tmpSkillMd
}
