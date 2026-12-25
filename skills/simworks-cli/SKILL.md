---
name: simworks-cli
display_name: simworks-cli
description: >-
  Use the simworks-cli shell CLI to drive SimWorks FD Solutions or Interconnect:
  --product fd|interconnect, path config, attach/detach session, doctor/commands,
  kb search/doc/sync/status (shared local SimWorks knowledge base),
  add/select/set/info/status/layout/view/results, solve/*, object/*, material/*,
  jobs/*, group/*, workspace/*, load/save-data/file-io, signal, eme, dataset,
  eval/get/put/call/run/repl. Trigger when the user mentions simworks-cli,
  simworks CLI, FD/Interconnect CLI, or wants terminal scripting without MCP.
  For FD modeling rules/MCP tools, also use the fdsolutions skill from fdsolutions-mcp.
description_zh: >-
  使用 simworks-cli 命令行驱动 FD Solutions 或 Interconnect：--product、路径配置、
  attach 持久会话、doctor/commands、kb 共享知识库检索（search/doc/sync/status）、
  与 MCP 对齐的全套薄封装、eval/get/put/call/run/repl。
  用户提到 simworks-cli、FD/Interconnect 终端脚本或查询官方命令/属性/案例文档时使用。
  FD 建模规则见 fdsolutions-mcp 的 fdsolutions Skill。
license: Apache-2.0
version: 0.4.0
metadata:
  repository: https://github.com/SimWorksSoft/simworks-cli
  keywords: [simworks, fd-solutions, interconnect, cli, kb]
  requires:
    bins: ["simworks-cli"]
---

# simworks-cli

独立 CLI 仓：只提供命令行壳，**不内置** `simworks.py` / `interconnect.py`。运行时从本机产品安装（或 develop 树）加载 API。

仿真建模规则、单位、确认跑仿真等 → 用 **`fdsolutions` Skill**（MCP 仓）。本 Skill 只管 CLI 用法与共享知识库查询。

## 知识库查询（Agent 思考前必用，防幻觉）

SimWorks 桌面软件负责从官方 API 同步并维护**唯一一份本地共享知识库索引**（macOS：`~/Library/Caches/SimWorks/kb_index.json`，Windows：`%LOCALAPPDATA%\SimWorks\kb_index.json`，Linux：`~/.cache/simworks/kb_index.json`，可用 `SIMWORKS_KB_CACHE` 覆盖）。`simworks-cli kb` 直接读取该共享索引，毫秒级离线返回，不重复抓网。

```bash
# 按中英文关键词 / 命令 / 案例检索（BM25，支持 -s fd|interconnect|script|case）
simworks-cli kb search "getdataset"
simworks-cli kb search "光收发器" -n 5
simworks-cli kb search "object properties" -s script --json

# 读取某条脚本命令或文档的完整正文（精确命令名 / 标题 / URL）
simworks-cli kb doc getdataset
simworks-cli kb doc setnamed --max-chars 6000

# 查看本地共享索引状态与软件 GUI Bridge 是否在线
simworks-cli kb status

# 读取与软件内置 AI 助手完全一致的最新建模/脚本规则（chat_system.md）
simworks-cli kb rules

# 触发正在运行的 SimWorks 软件增量同步（或 --force 全量重建）共享知识库
simworks-cli kb sync
simworks-cli kb sync --force
```

**Agent 使用规则（重要）：**
1. **先查再写**：编写或执行任何你不 100% 确定语法、参数、返回值或前置条件的 MathScript 命令（如 `getdataset`、`setnamed`、`add*`）、对象属性名、内置材料名或案例思路前，**先执行 `simworks-cli kb doc <命令名>` 或 `simworks-cli kb search "<关键词>"`** 核对官方文档，禁止凭记忆猜命令或参数。
2. **报错先查**：脚本执行报错（未知命令、属性不存在、前置条件未满足）时，立刻用 `simworks-cli kb doc` / `kb search` 查证后再修正。
3. **仅由软件同步**：`kb sync` 本质通过本地 GUI Bridge 通知运行中的 SimWorks 软件同步并落盘共享缓存；若提示软件未运行或本地索引不存在，提示用户先打开 SimWorks 软件完成同步。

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

环境变量：`SIMWORKS_PRODUCT`，`SIMWORKS_HOME` / `FDSOLUTIONS_HOME`，`SIMWORKS_PYTHON_API` / `FDSOLUTIONS_PYTHON_API`，`SIMWORKS_KB_CACHE`。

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

# 知识库（读软件维护的共享本地缓存）
simworks-cli kb status
simworks-cli kb search "ring resonator" -n 5
simworks-cli kb doc addrect
simworks-cli kb sync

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

## 对象层级路径、默认命名与等价命令（重要）

1. **顶层对象（禁止加 `FDTD::` / `<Solver>::` 前缀）**：
   - 所有几何结构（`rectangle`、`circle`、`polygon`、波导等 Structure）、`Structure Group`、`Assembly Group` 以及 Solver 本身，创建时都在**顶层**（与 `FDTD` 同级）。
   - 直接按名字寻址，如 `simworks-cli select wg_slab` 或 `setnamed("wg_slab", ...)`，**绝不能写成 `FDTD::wg_slab`**（仅当显式放入某结构组时才写 `GroupName::wg_slab`）。
2. **求解器子节点（必须加 `<Solver>::` 全路径）**：
   - 仅 **Source**、**Monitor**、**Analysis Group**、**Port Group**（及其下的 Port）以及 FDCharge 所属掺杂/导入对象会挂在 Solver 下，按名寻址必须用 `::` 全路径：
     - FDTD：`FDTD::<SourceName>`、`FDTD::<MonitorName>`、`FDTD::Analysis Group::<ObjectName>`（支持嵌套）、`FDTD::Port Group::<PortName>`
     - EME：`EME::Ports::<PortName>`、`EME::<MonitorName>`
     - FDFD：`FDFD::<SourceName>`、`FDFD::<MonitorName>`、`FDFD::Analysis Group::<ObjectName>`、`FDFD::Port Group::<PortName>`
     - RCWA：`RCWA::<MonitorName>`
     - FDCharge：`FDCharge::<ChargeMonitorName>` / `<ConstantDopingName>` / `<DiffusionDopingName>` / `<NewImportName>`
3. **默认命名与自动编号**：
   - `Source`、`Monitor` 等既是类别也是新建时的默认对象名，且**不区分具体子类型**（如 Mode Source、Dipole Source 新建默认名均为 `Source`，重名依次编号为 `Source`、`Source_1`、`Source_2`……）。
   - 想在 `add*` 后拿到准确名字，直接在 `add*` 后执行 `get("name")`（`simworks-cli add` 会自动回显 `Name=...`），或立即 `set("name", "...")` 显式重命名后再按全路径寻址。
4. **等价监视器别名**：
   - `addfieldmonitor`、`addpowermonitor`、`adddftmonitor` 三者完全等价（CLI 中 `field_monitor` / `power_monitor` / `dft_monitor` 等价），均创建 Power Monitor（类型 `FDFPMonitor`）。

## Agent 注意

1. 先 `config show` / `doctor` / `--help`，别猜路径。
2. 写/改 MathScript 或查对象属性前，先用 `simworks-cli kb doc` / `kb search` 核对官方文档，别猜命令和参数。
3. 多步建模先 `attach`，结束 `detach`。
4. Windows 路径可带引号或混用斜杠；`set` 数值用 SI（米等），禁止 `"1.5 um"`。
5. 跑仿真 / 覆盖工程 / `layout design`（可能丢结果）前先征得用户确认；超时后用 `status` 轮询，勿立刻再 `solve run`。
6. 需要建模细节时读 `fdsolutions` Skill 或 MCP 工具 schema。
