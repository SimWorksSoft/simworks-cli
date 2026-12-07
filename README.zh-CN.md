# simworks-cli

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue)](https://www.python.org/)
[![Apache](https://img.shields.io/badge/License-Apache%202.0-blue)](https://opensource.org/licenses/Apache-2.0)

[English](README.md) | **简体中文**

**SimWorks FD Solutions** 与 **SimWorks Interconnect** 的命令行工具。

本仓库只提供 CLI 壳（命令名 `simworks-cli`），**不包含**产品 Python API 与原生引擎——这些来自本机已安装的产品：

| 产品 | API 模块 | 原生通道库 |
|------|----------|------------|
| `fd` | `simworks.py` | `libscript_channel*` |
| `interconnect` | `interconnect.py` | `libinterconnect_script_channel*` |

打包方式与 [fdsolutions-mcp](https://github.com/SimWorksSoft/fdsolutions-mcp) 相同：CLI 独立发布，运行时再解析本机产品路径。

> Python 包导入名是 `simworks_cli`（避免与 FD API 模块 `simworks` 冲突）。终端命令是 **`simworks-cli`**。

## 一键安装

### macOS / Linux

```bash
pipx install "git+https://github.com/SimWorksSoft/simworks-cli.git"

curl -fsSL https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.sh | bash
```

### Windows（PowerShell）

```powershell
pipx install "git+https://github.com/SimWorksSoft/simworks-cli.git"

irm https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.ps1 | iex
```

安装结束时会弹出 Agent 选择菜单（Cursor / Codex / OpenCode 等）。

非交互指定 Skill（Unix 示例；Windows 在 `irm … | iex` 前设置同样的环境变量）：

```bash
INSTALL_URL="https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.sh"
SIMWORKS_CLI_SKIP_SKILL=1 curl -fsSL "$INSTALL_URL" | bash
SIMWORKS_CLI_SKILL_AGENTS=cursor,codex,opencode curl -fsSL "$INSTALL_URL" | bash
```

若新开终端找不到命令：

```bash
# macOS / Linux
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

```powershell
# Windows（写入用户 PATH，新开终端生效）
$bin = "$env:USERPROFILE\.local\bin"
[Environment]::SetEnvironmentVariable("Path", "$bin;" + [Environment]::GetEnvironmentVariable("Path","User"), "User")
$env:Path = "$bin;$env:Path"
```

安装脚本会尽量自动补 PATH。

### 安装后按产品配置路径

```bash
# FD Solutions（默认）— macOS
simworks-cli config set-product fd
simworks-cli config set-home "/Applications/SimWorks FD Solutions.app"

# FD Solutions — Windows（注意常见安装路径带 SimWorks 子目录）
# simworks-cli config set-home "C:\Program Files\SimWorks\SimWorks FD Solutions"

# Interconnect
simworks-cli config set-product interconnect
simworks-cli config set-home "/Applications/SimWorks Interconnect.app"
# Windows: simworks-cli config set-home "C:\Program Files\SimWorks Interconnect"

simworks-cli --product interconnect eval 'a=1;'
simworks-cli config show
```

路径按产品分别保存在 `~/.config/simworks/config.json`（旧版 `~/.config/simworksfd/` 会自动迁移）。

## 环境要求

- Python 3.9+（Windows：PATH 上有 `python` 或 `py -3`）
- 已安装并授权 **FD Solutions** 和/或 **Interconnect**
- 磁盘上能找到对应产品 Python API（`simworks.py` 或 `interconnect.py`）
- Windows REPL 方向键可选：`pip install pyreadline3`（或 `pip install "simworks-cli[windows]"`）

## 常用命令

### 诊断与发现

```bash
simworks-cli doctor
simworks-cli doctor --probe-session
simworks-cli commands
simworks-cli commands --filter load --limit 20
```

### 持久会话（多步建模）

未 `attach` 时，每条命令都会开关一次会话。先 attach，再 `select` / `set` 才能跨命令共享状态：

```bash
simworks-cli attach
simworks-cli session
simworks-cli new
simworks-cli call addrect
simworks-cli select Ring
simworks-cli set x 1.5e-6
simworks-cli info property
simworks-cli solve run       # 跑仿真前先征得用户确认
simworks-cli status
simworks-cli results data --object 'FDTD::mon' --dataset T
simworks-cli detach
```

### 工程 / 建模 / 求解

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

### 脚本原语（完整 CAD 面）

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

`getcommands` 里的任意 CAD 命令都可通过 `call` / `commands` 使用。薄封装已对齐 fdsolutions-mcp 全工具面（`add`、工程、属性、查询、求解、结果、对象、材料、作业、视图、组、光源信号、EME 分析、工作区/数据 I/O、dataset）。

全局参数：`--product`、`--hide`、`--home`、`--python-api`、`--host` / `--port`（远程预留）。

路径参数支持带引号的 Windows 路径以及正斜杠/反斜杠（会自动去掉引号）。`set` 的数值必须是 **SI**（如 `1.5e-6`，不要 `"1.5 um"`）。

## 路径解析顺序

| 目标 | 来源（高 → 低） |
|------|-----------------|
| 安装根 / 原生库 | `--home` → `SIMWORKS_HOME` / `FDSOLUTIONS_HOME` → `~/.config/simworks/config.json` 的 `home` |
| Python API | `--python-api` → `SIMWORKS_PYTHON_API` / `FDSOLUTIONS_PYTHON_API` → 配置里的 `python_api` → `<home>/api/python` |

## Agent Skill

给 Cursor / Claude / Codex / OpenCode 等的薄 CLI Skill：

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

更完整的 FD 建模规则见 MCP 仓的 Skill：`fdsolutions-mcp/skills/fdsolutions`。

## 本地开发安装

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
pip install -e ".[windows]"   # 可选：REPL 方向键
simworks-cli --version
```

## 许可证

本项目采用 [Apache License 2.0](LICENSE)。

## 免责声明

本 CLI 为配套组件，运行需要本机已安装并完成授权的 **FD Solutions** 和/或 **Interconnect**。可用能力取决于各产品暴露的 Python API，并可能随版本变化。SimWorks 产品商标归其权利人所有；本仓库不授予产品使用许可。
