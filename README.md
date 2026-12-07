# simworks-cli

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue)](https://www.python.org/)
[![Apache](https://img.shields.io/badge/License-Apache%202.0-blue)](https://opensource.org/licenses/Apache-2.0)

**English** | [简体中文](README.zh-CN.md)

Command-line interface for **SimWorks FD Solutions** and **SimWorks Interconnect**.

This repository ships only the CLI shell (`simworks-cli`). It does **not** include product Python APIs or native engines — those come from your local installs:

| Product | API module | Native channel |
|---------|------------|----------------|
| `fd` | `simworks.py` | `libscript_channel*` |
| `interconnect` | `interconnect.py` | `libinterconnect_script_channel*` |

Same packaging model as [fdsolutions-mcp](https://github.com/SimWorksSoft/fdsolutions-mcp).

> Python package import name is `simworks_cli` (avoids clashing with the FD API module `simworks`). The shell command is **`simworks-cli`**.

## One-command install

### macOS / Linux

```bash
pipx install "git+https://github.com/SimWorksSoft/simworks-cli.git"

curl -fsSL https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.sh | bash
```

### Windows (PowerShell)

```powershell
pipx install "git+https://github.com/SimWorksSoft/simworks-cli.git"

irm https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.ps1 | iex
```

The installer ends with an interactive Agent menu (Cursor / Codex / OpenCode / …).

Non-interactive Skill options (Unix example; Windows uses the same env vars before `irm … | iex`):

```bash
INSTALL_URL="https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.sh"
SIMWORKS_CLI_SKIP_SKILL=1 curl -fsSL "$INSTALL_URL" | bash
SIMWORKS_CLI_SKILL_AGENTS=cursor,codex,opencode curl -fsSL "$INSTALL_URL" | bash
SIMWORKS_CLI_SKILL_ALL=1 curl -fsSL "$INSTALL_URL" | bash
```

If a new terminal says `command not found` / not recognized:

```bash
# macOS / Linux
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

```powershell
# Windows (User PATH; open a new terminal afterwards)
$bin = "$env:USERPROFILE\.local\bin"
[Environment]::SetEnvironmentVariable("Path", "$bin;" + [Environment]::GetEnvironmentVariable("Path","User"), "User")
$env:Path = "$bin;$env:Path"
```

Installers try to fix PATH automatically when missing.

After install, configure per product:

```bash
# FD Solutions (default) — macOS
simworks-cli config set-product fd
simworks-cli config set-home "/Applications/SimWorks FD Solutions.app"

# FD Solutions — Windows (often under a SimWorks parent folder)
# simworks-cli config set-home "C:\Program Files\SimWorks\SimWorks FD Solutions"

# Interconnect
simworks-cli config set-product interconnect
simworks-cli config set-home "/Applications/SimWorks Interconnect.app"
# Windows: simworks-cli config set-home "C:\Program Files\SimWorks Interconnect"
# develop: simworks-cli --product interconnect config set-python-api /path/to/interconnect-python

simworks-cli --product interconnect eval 'a=1;'
simworks-cli config show
```

Paths are stored **per product** under `~/.config/simworks/config.json` (legacy `~/.config/simworksfd/` is migrated automatically).

## Requirements

- Python 3.9+ (Windows: `python` / `py -3` on PATH)
- Installed / licensed **FD Solutions** and/or **Interconnect**
- Matching product Python API on disk (`simworks.py` or `interconnect.py`)
- Optional on Windows for REPL editing: `pip install pyreadline3` (or `pip install 'simworks-cli[windows]'`)

## Commands

### Diagnose & discovery

```bash
simworks-cli doctor
simworks-cli doctor --probe-session
simworks-cli commands
simworks-cli commands --filter load --limit 20
```

### Persistent session (multi-step modeling)

Each plain command opens/closes a session unless one is **attached**. Attach once so `select` then `set` share state:

```bash
simworks-cli attach          # background daemon (GUI hidden)
simworks-cli session
simworks-cli new
simworks-cli call addrect
simworks-cli select Ring
simworks-cli set x 1.5e-6
simworks-cli info property
simworks-cli solve run       # confirm with user first
simworks-cli status
simworks-cli results data --object 'FDTD::mon' --dataset T
simworks-cli detach
```

### Project / modeling / solve

```bash
simworks-cli new
simworks-cli open ./demo.mpps
simworks-cli save ./out.mpps
simworks-cli add rectangle --x 0 --y 0 --z 0
simworks-cli select 'FDTD::Ports::Port_in'
simworks-cli set name Waveguide
simworks-cli view top
simworks-cli layout design
simworks-cli object do delete
simworks-cli material do list_library
simworks-cli group member add_to_group --group MyGroup
simworks-cli group var setup myLen --type length --data 1.5e-6
simworks-cli signal 'FDTD::plane' --t '[0,1e-14]' --amplitude '[0,1]' --phase '[0,0]'
simworks-cli eme 'start wavelength' 1.5e-6
simworks-cli solve mode
simworks-cli solve sweep MySweep
simworks-cli jobs do list
simworks-cli results electric --monitor 'FDTD::mon'
simworks-cli dataset parameter data
simworks-cli workspace do clear
simworks-cli load script -f ./build.msf
simworks-cli save-data mdf ./out.mdf -v T
simworks-cli file-io fopen -f ./out.txt --access w
```

### Script primitives (full CAD surface)

```bash
simworks-cli eval 'addrect;'
simworks-cli eval -f script.msf
simworks-cli get varname
simworks-cli put varname 1.5
simworks-cli call loadproject ./demo.mpps
simworks-cli call run
simworks-cli run ./demo.mpps --save ./out.mpps
simworks-cli repl
```

Any CAD command from `getcommands` is available via `call` / `commands`. Thin wrappers mirror the full fdsolutions-mcp tool surface (`add`, `project`, `set_property`, `get_info`, `run_action`, `get_results`, `object_action`, `material`, `jobs`, `view`/`layout`, `group_*`, `set_source_signal`, `set_eme_analysis`, `workspace` / `load_data` / `save_data` / `file_io`, `dataset_query`).

Global flags: `--product`, `--hide`, `--home`, `--python-api`, `--host` / `--port` (remote reserved).

Path arguments accept quoted Windows paths and forward/back slashes (quotes are stripped). Numbers for `set` must be **SI** (e.g. `1.5e-6`, not `"1.5 um"`).

## Path resolution

| What | Sources (high → low) |
|------|----------------------|
| Install / native libs | `--home` → `SIMWORKS_HOME` / `FDSOLUTIONS_HOME` → `~/.config/simworks/config.json` `home` |
| Python API | `--python-api` → `SIMWORKS_PYTHON_API` / `FDSOLUTIONS_PYTHON_API` → config `python_api` → `<home>/api/python` |

## Agent Skill

Thin CLI skill for Cursor / Claude / Codex / OpenCode / etc.:

```bash
# macOS / Linux
./scripts/install-skill.sh
./scripts/install-skill.sh --agents cursor,codex,opencode
```

```powershell
# Windows
.\scripts\install-skill.ps1
.\scripts\install-skill.ps1 -Agents cursor,codex,opencode
.\scripts\install-skill.ps1 -List
```

Broader FD modeling rules live in the MCP skill (`fdsolutions-mcp/skills/fdsolutions`).

## Local develop install

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
simworks-cli --version
```

```powershell
# Windows
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
pip install -e ".[windows]"   # optional REPL readline
simworks-cli --version
```

## License

This project is licensed under the [Apache License 2.0](LICENSE).

## Disclaimer

This CLI is a companion component and requires a local, licensed installation of **FD Solutions** and/or **Interconnect**. Available capabilities follow each product’s exposed Python API and may change across releases. SimWorks product trademarks remain with their owners; this repository does not grant a product license.
