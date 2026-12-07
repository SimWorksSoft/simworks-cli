---
name: simworks-cli
display_name: simworks-cli
description: >-
  Use the simworks-cli shell CLI to drive SimWorks FD Solutions or Interconnect:
  --product fd|interconnect, path config, attach/detach session, doctor/commands,
  add/select/set/info/status/layout/view/results, solve/*, object/*, material/*,
  jobs/*, group/*, workspace/*, load/save-data/file-io, signal, eme, dataset,
  eval/get/put/call/run/repl. Trigger when the user mentions simworks-cli,
  simworks CLI, FD/Interconnect CLI, or wants terminal scripting without MCP.
  For FD modeling rules/MCP tools, also use the fdsolutions skill from fdsolutions-mcp.
description_zh: >-
  使用 simworks-cli 命令行驱动 FD Solutions 或 Interconnect：--product、路径配置、
  attach 持久会话、doctor/commands、与 MCP 对齐的全套薄封装、eval/get/put/call/run/repl。
  用户提到 simworks-cli、FD/Interconnect 终端脚本时使用。FD 建模规则见
  fdsolutions-mcp 的 fdsolutions Skill。
license: Apache-2.0
version: 0.3.0
metadata:
  repository: https://github.com/SimWorksSoft/simworks-cli
  keywords: [simworks, fd-solutions, interconnect, cli]
  requires:
    bins: ["simworks-cli"]
---

# simworks-cli

独立 CLI 仓：只提供命令行壳，**不内置** `simworks.py` / `interconnect.py`。运行时从本机产品安装（或 develop 树）加载 API。

仿真建模规则、单位、确认跑仿真等 → 用 **`fdsolutions` Skill**（MCP 仓）。本 Skill 只管 CLI 用法。

## 安装

```bash
# macOS / Linux
pipx install "git+https://github.com/SimWorksSoft/simworks-cli.git"
curl -fsSL https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.sh | bash
```

```powershell
# Windows
pipx install "git+https://github.com/SimWorksSoft/simworks-cli.git"
irm https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.ps1 | iex
```

本地源码：`./scripts/install-skill.sh` 或 `.\scripts\install-skill.ps1`。

未安装时先装再执行业务命令。若提示找不到命令，把 `%USERPROFILE%\.local\bin`（Windows）或 `~/.local/bin`（Unix）加入 PATH。

## 产品与路径（必配）

```bash
simworks-cli config set-product fd          # 或 interconnect
# macOS:
simworks-cli config set-home "/Applications/SimWorks FD Solutions.app"
# Windows:
# simworks-cli config set-home "C:\Program Files\SimWorks FD Solutions"

# develop：home 与 python API 可分开
simworks-cli --product fd config set-home /path/to/fd_cloud/build/arm64
simworks-cli --product fd config set-python-api /path/to/fdsolutions-python
simworks-cli --product interconnect config set-python-api /path/to/interconnect-python

simworks-cli config show
simworks-cli doctor                 # 先诊断路径 / API / 原生库
simworks-cli --product interconnect eval 'a=1;'
```

环境变量：`SIMWORKS_PRODUCT`，`SIMWORKS_HOME` / `FDSOLUTIONS_HOME`，`SIMWORKS_PYTHON_API` / `FDSOLUTIONS_PYTHON_API`。

## 持久会话（多步建模必用）

未 attach 时，每条 CLI 命令都会新建并关闭会话；`select` 后再另开进程 `set` **不会**作用在同一选择上。

```bash
simworks-cli attach
simworks-cli session
# … 多步 call / select / set / solve …
simworks-cli detach
```

已 attach 时，后续 `eval` / `get` / `put` / `call` / `select` / `set` / … 自动走该会话。

## 常用命令

```bash
simworks-cli --help
simworks-cli doctor
simworks-cli commands --filter add

# 工程
simworks-cli new
simworks-cli open /abs/path/demo.mpps
simworks-cli save /abs/path/out.mpps

# 建模（对齐 MCP 全工具面）
simworks-cli add rectangle --x 0 --y 0 --z 0
simworks-cli select Ring
simworks-cli select 'FDTD::Ports::Port_in'
simworks-cli set x 1.5e-6
simworks-cli info property
simworks-cli view top
simworks-cli layout design
simworks-cli object do delete
simworks-cli material do list_library
simworks-cli group member add_to_group --group MyGroup
simworks-cli signal 'FDTD::plane' --t '[0,1e-14]' --amplitude '[0,1]' --phase '[0,0]'
simworks-cli eme 'start wavelength' 1.5e-6

# 求解 / 结果 / 作业 / 数据
simworks-cli solve run          # 先征得用户确认
simworks-cli status
simworks-cli solve sweep MySweep
simworks-cli jobs do list
simworks-cli results data --object 'FDTD::mon' --dataset T
simworks-cli dataset parameter data
simworks-cli load script -f /abs/path/build.msf
simworks-cli save-data mdf /abs/path/out.mdf -v T
simworks-cli workspace do clear

# 原语
simworks-cli eval 'cd("/tmp");'
simworks-cli eval -f script.msf
simworks-cli get varname
simworks-cli put varname 1.5
simworks-cli call loadproject /abs/path/demo.mpps
simworks-cli call run
simworks-cli run /abs/path/demo.mpps --save /abs/path/out.mpps
simworks-cli --hide repl
```

任意 CAD 命令：`simworks-cli commands` 列出，`simworks-cli call <name> [args…]` 调用。

### REPL

`sw>` 输入的是 **SimWorks 脚本**，不是 Python。

```text
sw> addrect;
sw> :get x
sw> :put x 1.5
sw> :call loadproject /path/a.mpps
sw> :quit
```

## Agent 注意

1. 先 `config show` / `doctor` / `--help`，别猜路径。
2. 多步建模先 `attach`，结束 `detach`。
3. Windows 路径可带引号或混用斜杠；`set` 数值用 SI（米等），禁止 `"1.5 um"`。
4. 跑仿真 / 覆盖工程 / `layout design`（可能丢结果）前先征得用户确认；超时后用 `status` 轮询，勿立刻再 `solve run`。
5. 需要建模细节时读 `fdsolutions` Skill 或 MCP 工具 schema。
