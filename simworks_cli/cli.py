"""Typer entrypoint for the SimWorks CLI."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console

from simworks_cli import __version__
from simworks_cli.bootstrap import resolve_paths
from simworks_cli.config import (
    ENV_HOME,
    ENV_PRODUCT,
    clear_home,
    clear_python_api,
    config_path,
    get_product,
    load_config,
    set_home,
    set_product,
    set_python_api,
)
from simworks_cli.doctor import run_doctor
from simworks_cli import ops
from simworks_cli.paths import coerce_path, optional_path, require_file
from simworks_cli.products import PRODUCTS
from simworks_cli.runtime import (
    attach_session,
    detach_session,
    list_cad_commands,
    open_runtime_session,
    session_info,
)
from simworks_cli.util import format_value, parse_args, parse_value

_APP_HELP = """\
SimWorks CLI for FD Solutions and Interconnect.

Uses the product Python API on this machine (does not ship API modules).
Prefer attach for multi-step modeling so select/set share one session.

Command groups: config, solve, object, material, jobs, group, workspace.
Core: doctor, attach/detach/session, add/select/set/info, layout/view,
results, eval/get/put/call/run/repl, load/save-data/file-io, signal, eme, dataset.
"""

_APP_EPILOG = (
    "Examples:\n"
    "  simworks-cli doctor\n"
    "  simworks-cli attach\n"
    "  simworks-cli add rectangle --x 0 --y 0 --z 0\n"
    "  simworks-cli select Ring && simworks-cli set x 1.5e-6\n"
    "  simworks-cli solve run   # confirm with user first\n"
    "  simworks-cli COMMAND --help"
)

app = typer.Typer(
    name="simworks-cli",
    help=_APP_HELP,
    epilog=_APP_EPILOG,
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(
    name="config",
    help="Configure product, install path, and Python API location.",
    no_args_is_help=True,
)
solve_app = typer.Typer(
    name="solve",
    help="Run / solve / sweep actions (confirm costly actions with the user first).",
    no_args_is_help=True,
)
object_app = typer.Typer(
    name="object",
    help="Selection and object-tree actions.",
    no_args_is_help=True,
)
material_app = typer.Typer(
    name="material",
    help="Material library operations.",
    no_args_is_help=True,
)
jobs_app = typer.Typer(
    name="jobs",
    help="Simulation job queue.",
    no_args_is_help=True,
)
group_app = typer.Typer(
    name="group",
    help="Group membership and group variables.",
    no_args_is_help=True,
)
workspace_app = typer.Typer(
    name="workspace",
    help="Clear workspace / console / globals.",
    no_args_is_help=True,
)
kb_app = typer.Typer(
    name="kb",
    help="Sync and search the SimWorks knowledge base (FD, Interconnect, Script Commands, Cases).",
    no_args_is_help=True,
)
app.add_typer(config_app, name="config")
app.add_typer(solve_app, name="solve")
app.add_typer(object_app, name="object")
app.add_typer(material_app, name="material")
app.add_typer(jobs_app, name="jobs")
app.add_typer(group_app, name="group")
app.add_typer(workspace_app, name="workspace")
app.add_typer(kb_app, name="kb")
console = Console()
err_console = Console(stderr=True)


@dataclass
class GlobalOptions:
    hide: bool = False
    host: Optional[str] = None
    port: Optional[int] = None
    home: Optional[str] = None
    python_api: Optional[str] = None
    product: Optional[str] = None


OPTIONS = GlobalOptions()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"simworks-cli {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show CLI version and exit.",
    ),
    product: Optional[str] = typer.Option(
        None,
        "--product",
        "-p",
        help=f"Product backend: {', '.join(PRODUCTS)} (default: config or fd).",
    ),
    hide: bool = typer.Option(
        False,
        "--hide",
        help="Launch without showing the GUI.",
    ),
    host: Optional[str] = typer.Option(
        None,
        "--host",
        help="Remote hostname. Omit for local engine launch (default).",
    ),
    port: Optional[int] = typer.Option(
        None,
        "--port",
        help="Remote port. Requires --host.",
    ),
    home: Optional[str] = typer.Option(
        None,
        "--home",
        help="Product install root (.app / Windows install dir / develop build).",
    ),
    python_api: Optional[str] = typer.Option(
        None,
        "--python-api",
        help="Directory containing simworks.py or interconnect.py.",
    ),
) -> None:
    """Global options shared by all subcommands."""
    OPTIONS.hide = hide
    OPTIONS.host = host
    OPTIONS.port = port
    try:
        OPTIONS.home = optional_path(home)
        OPTIONS.python_api = optional_path(python_api)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    OPTIONS.product = product


def _session(*, force_ephemeral: bool = False):
    """Prefer an attached daemon session; otherwise open a short-lived one."""
    return open_runtime_session(
        product=OPTIONS.product,
        hide=OPTIONS.hide,
        host=OPTIONS.host,
        port=OPTIONS.port,
        cli_home=OPTIONS.home,
        cli_python_api=OPTIONS.python_api,
        prefer_attached=True,
        force_ephemeral=force_ephemeral,
    )


def _fail(exc: BaseException) -> None:
    err_console.print(f"[red]error:[/red] {exc}")
    raise typer.Exit(code=1) from exc


# ---------------------------------------------------------------------------
# Diagnostics / discovery
# ---------------------------------------------------------------------------


@app.command("doctor")
def doctor_cmd(
    probe_session: bool = typer.Option(
        False,
        "--probe-session",
        help="Also open a short-lived session to verify the engine starts.",
    ),
) -> None:
    """Diagnose product paths, API import, and native library."""
    report = run_doctor(
        product=OPTIONS.product,
        cli_home=OPTIONS.home,
        cli_python_api=OPTIONS.python_api,
        probe_session=probe_session,
        hide=True if probe_session else OPTIONS.hide,
    )
    for check in report.checks:
        mark = "[green]OK[/green]" if check.ok else "[red]FAIL[/red]"
        console.print(f"{mark} {check.name}: {check.detail}")
    if not report.ok:
        raise typer.Exit(code=1)
    console.print(f"[green]doctor OK[/green] ({report.product})")


@app.command("commands")
def commands_cmd(
    filter: Optional[str] = typer.Option(
        None,
        "--filter",
        "-f",
        help="Substring filter (case-insensitive).",
    ),
    limit: int = typer.Option(0, "--limit", help="Max names to print (0 = all)."),
) -> None:
    """List CAD commands bound on a live product session (via getcommands)."""
    try:
        with _session() as fd:
            names = list_cad_commands(fd)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    if filter:
        needle = filter.lower()
        names = [n for n in names if needle in n.lower()]
    if limit > 0:
        names = names[:limit]
    for name in names:
        console.print(name)
    err_console.print(f"# {len(names)} command(s)")


# ---------------------------------------------------------------------------
# Persistent session
# ---------------------------------------------------------------------------


@app.command("attach")
def attach_cmd(
    show: bool = typer.Option(
        False,
        "--show",
        help="Show the GUI (default: hide for background attach).",
    ),
) -> None:
    """Start a background daemon that keeps a live product session.

    Later commands reuse this session (select then set works across invocations).
    """
    try:
        info = attach_session(
            product=OPTIONS.product,
            hide=(OPTIONS.hide or not show),
            host=OPTIONS.host,
            port=OPTIONS.port,
            cli_home=OPTIONS.home,
            cli_python_api=OPTIONS.python_api,
        )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] attached {info.get('product')} pid={info.get('pid')} port={info.get('port')}")


@app.command("detach")
def detach_cmd() -> None:
    """Stop the attached background session for the active product."""
    try:
        stopped = detach_session(OPTIONS.product)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if stopped:
        console.print("[green]ok[/green] detached")
    else:
        console.print("no attached session")


@app.command("session")
def session_cmd() -> None:
    """Show whether a background product session is attached."""
    info = session_info(OPTIONS.product)
    console.print(format_value(info))


# ---------------------------------------------------------------------------
# Project helpers
# ---------------------------------------------------------------------------


@app.command("new")
def new_cmd() -> None:
    """Create a new empty project (newproject)."""
    try:
        with _session() as fd:
            fd.newproject()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print("[green]ok[/green] new project")


@app.command("open")
def open_cmd(
    project: str = typer.Argument(
        ...,
        help="Project file to load (e.g. .mpps).",
    ),
) -> None:
    """Open (load) a project file into a product session."""
    try:
        path = str(require_file(project, label="project").resolve())
        with _session() as fd:
            fd.loadproject(path)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] loaded {path}")


@app.command("save")
def save_cmd(
    path: Optional[str] = typer.Argument(
        None,
        help="Destination project path (default: save current project).",
    ),
) -> None:
    """Save the current project (opens a session if needed)."""
    try:
        with _session() as fd:
            if path:
                dest = str(coerce_path(path).expanduser().resolve())
                parent = Path(dest).parent
                if not parent.is_dir():
                    raise NotADirectoryError(f"parent directory missing: {parent}")
                fd.saveproject(dest)
                console.print(f"[green]ok[/green] saved {dest}")
            else:
                fd.saveproject()
                console.print("[green]ok[/green] saved current project")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)


# ---------------------------------------------------------------------------
# Modeling helpers (thin wrappers over CAD / eval / getv)
# ---------------------------------------------------------------------------


@app.command("select")
def select_cmd(
    name: str = typer.Argument(..., help="Object path, e.g. Ring or FDTD::Ports::Port_in."),
    name2: Optional[str] = typer.Argument(
        None, help="Optional second select argument (value / type)."
    ),
    partial: bool = typer.Option(False, "--partial", help="Use selectpartial."),
    shift: bool = typer.Option(False, "--shift", help="Add to selection (shiftselect*)."),
) -> None:
    """Select object(s) in the project tree."""
    try:
        with _session() as fd:
            msg = ops.select_object(fd, name, name2, partial=partial, shift=shift)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("set")
def set_cmd(
    property_name: str = typer.Argument(..., help="Exact SimWorks property name."),
    value: str = typer.Argument(
        ...,
        help='SI number / bool / string. Refuse unit strings like "1.5 um".',
    ),
    k: Optional[int] = typer.Option(
        None, "--k", help="Selection index when multiple objects are selected."
    ),
) -> None:
    """Set a property on the current selection (SI units only)."""
    parsed = parse_value(value)
    try:
        with _session() as fd:
            ops.set_property(fd, property_name, parsed, k=k)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] set {property_name}")


@app.command("info")
def info_cmd(
    kind: str = typer.Argument(
        ...,
        help=(
            "Query kind: property | unit_scale | selection_count | work_path | "
            "program_path | parent_data | has_data | source_list | homogeneity | "
            "sweep_has_data | sweep_data | solver_data | eme_analysis"
        ),
    ),
    name: Optional[str] = typer.Option(
        None, "--name", "-n", help="Primary name (property / object / sweep / …)."
    ),
    name2: Optional[str] = typer.Option(
        None, "--name2", help="Second name (e.g. data_name for has_data/sweep)."
    ),
    name3: Optional[str] = typer.Option(
        None, "--name3", help="Third name (sweep_data getsweepoptdata)."
    ),
    physical_quantity: Optional[str] = typer.Option(
        None, "--quantity", help="For unit_scale: length | time | frequency."
    ),
    source_query: str = typer.Option(
        "all", "--source-query", help="For source_list: all | id | name."
    ),
    monitor_name: Optional[str] = typer.Option(
        None, "--monitor", help="Monitor name for homogeneity."
    ),
    index_0: Optional[float] = typer.Option(
        None, "--index0", help="Optional homogeneity reference index."
    ),
    epsilon: Optional[float] = typer.Option(
        None, "--epsilon", help="Optional homogeneity tolerance."
    ),
    variable_name: str = typer.Option(
        "val", "--var", help="Workspace variable for sweep_data / solver_data."
    ),
) -> None:
    """Query properties / metadata (prefer before inventing property names for set)."""
    try:
        with _session() as fd:
            value = ops.get_info(
                fd,
                kind,
                name=name,
                name2=name2,
                name3=name3,
                physical_quantity=physical_quantity,
                source_query=source_query,
                monitor_name=monitor_name,
                index_0=index_0,
                epsilon=epsilon,
                variable_name=variable_name,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(format_value(value))


@app.command("status")
def status_cmd() -> None:
    """Poll FDTD simulation status (use after run / timeout)."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "status")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(msg)


@app.command("layout")
def layout_cmd(
    layout: str = typer.Argument(..., help="design | run"),
) -> None:
    """Switch design/run layout (confirm first if results would be discarded)."""
    try:
        with _session() as fd:
            msg = ops.switch_layout(fd, layout)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("results")
def results_cmd(
    kind: str = typer.Argument(
        ...,
        help=(
            "Result kind: data | raw | dataset | electric | magnetic | "
            "dipole_power | source_power | source_intensity | source_norm | "
            "update_index_monitor | monitor_to_dataset | eme_sweep"
        ),
    ),
    object_name: Optional[str] = typer.Option(
        None, "--object", "-o", help="Object path, e.g. FDTD::mon."
    ),
    dataset_name: Optional[str] = typer.Option(
        None, "--dataset", "-d", help="Dataset name inside object (E, H, T, …)."
    ),
    data_name: Optional[str] = typer.Option(
        None, "--data", help="Component inside dataset (Ex, …)."
    ),
    id_val: Optional[int] = typer.Option(
        None, "--id", help="Object id alternative to --object."
    ),
    monitor_name: Optional[str] = typer.Option(
        None, "--monitor", help="Monitor name for field/power helpers."
    ),
    source_name: Optional[str] = typer.Option(
        None, "--source", help="Optional source filter for power helpers."
    ),
    wavelength: Optional[float] = typer.Option(
        None, "--wavelength", help="Wavelength in meters (SI) for dipole_power."
    ),
    wavelength_list: Optional[str] = typer.Option(
        None,
        "--wavelengths",
        help='JSON/Python list of wavelengths (SI m), e.g. "[1.5e-6,1.55e-6]".',
    ),
    variable_name: str = typer.Option(
        "data", "--var", help="Workspace variable to store the result."
    ),
) -> None:
    """Extract simulation results into the workspace and print them."""
    wl_list = parse_value(wavelength_list) if wavelength_list is not None else None
    try:
        with _session() as fd:
            value = ops.get_results(
                fd,
                kind,
                object_name=object_name,
                dataset_name=dataset_name,
                data_name=data_name,
                id_val=id_val,
                monitor_name=monitor_name,
                source_name=source_name,
                wavelength=wavelength,
                wavelength_list=wl_list if isinstance(wl_list, list) else wl_list,
                variable_name=variable_name,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(format_value(value))


@object_app.command("do")
def object_do_cmd(
    action: str = typer.Argument(
        ...,
        help=(
            "select|select_partial|shift_select|shift_select_partial|"
            "select_all|unselect_all|select_parent|enable|disable|copy|"
            "delete|delete_all|add_vertex|delete_vertex"
        ),
    ),
    name: Optional[str] = typer.Option(
        None, "--name", "-n", help="Object path / name for select* actions."
    ),
    name2: Optional[str] = typer.Option(
        None, "--name2", help="Optional second select argument (value / type)."
    ),
    cord_1: Optional[float] = typer.Option(None, "--x", help="Vertex coord 1 (SI m)."),
    cord_2: Optional[float] = typer.Option(None, "--y", help="Vertex coord 2 (SI m)."),
    order_num: Optional[int] = typer.Option(None, "--order", help="Vertex order."),
    k: int = typer.Option(1, "--k", help="Selected polygon index (1 = uppermost)."),
) -> None:
    """Object-tree action (select / enable / delete / vertices; mirrors MCP object_action)."""
    try:
        with _session() as fd:
            msg = ops.object_action(
                fd,
                action,
                name=name,
                name2=name2,
                cord_1=cord_1,
                cord_2=cord_2,
                order_num=order_num,
                k=k,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("run")
def solve_run_cmd() -> None:
    """Launch simulation (confirm with user first)."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "run")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("status")
def solve_status_cmd() -> None:
    """Poll FDTD simulation status."""
    status_cmd()


@solve_app.command("mode")
def solve_mode_cmd(
    object_name: Optional[str] = typer.Argument(None, help="Optional FDE object path."),
) -> None:
    """FDE mode solve."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "solve_mode", object_name=object_name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("setup")
def solve_setup_cmd() -> None:
    """Run structure-group setup script."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "run_setup")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("analysis")
def solve_analysis_cmd(
    object_name: Optional[str] = typer.Argument(None, help="Optional analysis object path."),
) -> None:
    """Run analysis-group script."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "run_analysis", object_name=object_name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("eme-propagate")
def solve_eme_propagate_cmd() -> None:
    """EME propagation."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "eme_propagate")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("sweep")
def solve_sweep_cmd(
    name: Optional[str] = typer.Argument(None, help="Optional sweep name (omit = all)."),
) -> None:
    """Parameter sweep (confirm with user first)."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "run_sweep", object_name=name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("eme-sweep")
def solve_eme_sweep_cmd(
    mode: Optional[str] = typer.Argument(
        None,
        help="Optional: 'propagation sweep' | 'wavelength sweep' | 'mode convergence sweep'.",
    ),
) -> None:
    """EME sweep (confirm with user first)."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "eme_sweep", eme_sweep_mode=mode)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@solve_app.command("resources")
def solve_resources_cmd() -> None:
    """List CPU/GPU resources."""
    try:
        with _session() as fd:
            msg = ops.run_action(fd, "resource_info")
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(msg)


# ---------------------------------------------------------------------------
# Add / view / material / jobs / group / workspace / I/O / signal / EME / dataset
# ---------------------------------------------------------------------------


@app.command("add")
def add_cmd(
    kind: str = typer.Argument(
        ...,
        help=(
            "Object kind (structures/sources/monitors/solvers/groups). "
            f"One of: {', '.join(ops.ADD_KINDS)}"
        ),
    ),
    x: Optional[float] = typer.Option(
        None, "--x", help="Center x (SI m). Provide x/y/z together or omit all."
    ),
    y: Optional[float] = typer.Option(
        None, "--y", help="Center y (SI m). Provide x/y/z together or omit all."
    ),
    z: Optional[float] = typer.Option(
        None, "--z", help="Center z (SI m). Provide x/y/z together or omit all."
    ),
    script_id: Optional[str] = typer.Option(
        None, "--script-id", help="For library_object; omit to list library ids."
    ),
    vertices: Optional[str] = typer.Option(
        None, "--vertices", help="planar_solid only: JSON Nx3 vertex matrix (SI m)."
    ),
    facets: Optional[str] = typer.Option(
        None,
        "--facets",
        help="planar_solid only: JSON face index lists (1-based), with --vertices.",
    ),
) -> None:
    """Add a simulation object (creation only; configure afterward with set)."""
    verts = parse_value(vertices) if vertices is not None else None
    facets_val = parse_value(facets) if facets is not None else None
    try:
        with _session() as fd:
            msg = ops.add_object(
                fd,
                kind,
                x_pos=x,
                y_pos=y,
                z_pos=z,
                script_id=script_id,
                vertices=verts if isinstance(verts, list) else verts,
                facets=facets_val if isinstance(facets_val, list) else facets_val,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("view")
def view_cmd(
    view: str = typer.Argument(
        ..., help="top|bottom|front|back|left|right|xy|yz|zx"
    ),
) -> None:
    """Switch CAD camera / view plane."""
    try:
        with _session() as fd:
            msg = ops.switch_view(fd, view)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("signal")
def signal_cmd(
    source_name: str = typer.Argument(..., help="Existing source path, e.g. FDTD::plane."),
    t: str = typer.Option(..., "--t", help="JSON list of time samples (s)."),
    amplitude: str = typer.Option(..., "--amplitude", help="JSON amplitude list."),
    phase: str = typer.Option(..., "--phase", help="JSON phase list (rad)."),
    fcentre: Optional[float] = typer.Option(None, "--fcentre", help="Center frequency (Hz)."),
    bandwidth: Optional[float] = typer.Option(None, "--bandwidth", help="Bandwidth (Hz)."),
) -> None:
    """Assign a custom time-domain signal (setsourcesignal)."""
    try:
        with _session() as fd:
            msg = ops.set_source_signal(
                fd,
                source_name,
                list(parse_value(t)),
                list(parse_value(amplitude)),
                list(parse_value(phase)),
                fcentre=fcentre,
                bandwidth=bandwidth,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("eme")
def eme_cmd(
    parameter: str = typer.Argument(..., help="EME Analysis Window parameter name."),
    value: str = typer.Argument(..., help="SI value / bool / string."),
) -> None:
    """Set an EME Analysis Window parameter (setemeanalysis)."""
    try:
        with _session() as fd:
            msg = ops.set_eme_analysis(fd, parameter, parse_value(value))
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("dataset")
def dataset_cmd(
    kind: str = typer.Argument(..., help="parameter | attribute"),
    var_name: str = typer.Argument(..., help="Workspace variable holding a dataset."),
    name: Optional[str] = typer.Option(
        None, "--name", "-n", help="Parameter/attribute name; omit to list."
    ),
) -> None:
    """Query parameters/attributes on a workspace dataset object."""
    try:
        with _session() as fd:
            value = ops.dataset_query(fd, kind, var_name, name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(format_value(value))


@app.command("load")
def load_cmd(
    kind: str = typer.Argument(
        ...,
        help=(
            "script|mdf|mat|h5|ascii|rfile|nk_file|nk_array|"
            "readm|readascii|readb|readgraph|fread"
        ),
    ),
    file_path: Optional[str] = typer.Option(None, "--file", "-f", help="Input path."),
    var: Optional[str] = typer.Option(None, "--var", help="Workspace target variable."),
    file_units: str = typer.Option("m", "--units", help="NK file units (nk_file)."),
    x0: float = typer.Option(0.0, "--x0", help="NK import origin x (SI m)."),
    y0: float = typer.Option(0.0, "--y0", help="NK import origin y (SI m)."),
    z0: float = typer.Option(0.0, "--z0", help="NK import origin z (SI m)."),
    reverse_index: int = typer.Option(
        0, "--reverse-index", help="NK import reverse_index flag."
    ),
    n_array: Optional[str] = typer.Option(None, "--n-array", help="JSON NK array for nk_array."),
    x_vec: Optional[str] = typer.Option(None, "--x-vec", help="JSON X vector for nk_array."),
    y_vec: Optional[str] = typer.Option(None, "--y-vec", help="JSON Y vector for nk_array."),
    z_vec: Optional[str] = typer.Option(None, "--z-vec", help="JSON Z vector for nk_array."),
    nitems: Optional[int] = typer.Option(None, "--nitems", help="fread item count."),
    type_name: Optional[str] = typer.Option(None, "--type", help="fread type name."),
    swapb: int = typer.Option(0, "--swapb", help="fread byte-swap flag."),
    size: Optional[str] = typer.Option(None, "--size", help="Optional readm size (JSON/literal)."),
    x: Optional[str] = typer.Option(None, "--x", help="Optional readascii x (JSON/literal)."),
) -> None:
    """Load script / data / NK into the workspace (use open for .mpps projects)."""
    path = str(require_file(file_path, label="file").resolve()) if file_path else None
    try:
        with _session() as fd:
            value = ops.load_data(
                fd,
                kind,
                file_path=path,
                var=var,
                file_units=file_units,
                x0=x0,
                y0=y0,
                z0=z0,
                reverse_index=reverse_index,
                n_array=parse_value(n_array) if n_array is not None else None,
                x_vec=parse_value(x_vec) if x_vec is not None else None,
                y_vec=parse_value(y_vec) if y_vec is not None else None,
                z_vec=parse_value(z_vec) if z_vec is not None else None,
                nitems=nitems,
                type_name=type_name,
                swapb=swapb,
                size=parse_value(size) if size is not None else None,
                x=parse_value(x) if x is not None else None,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if isinstance(value, str) and value.startswith(("loaded", "imported")):
        console.print(f"[green]ok[/green] {value}")
    else:
        console.print(format_value(value))


@app.command("save-data")
def save_data_cmd(
    kind: str = typer.Argument(..., help="mdf|mat|h5|ascii"),
    file_path: str = typer.Argument(..., help="Destination path."),
    vars: Optional[List[str]] = typer.Option(
        None, "--var", "-v", help="Variable names (repeatable); required for h5."
    ),
) -> None:
    """Save workspace variables to a data file (not the .mpps project)."""
    dest = str(coerce_path(file_path).expanduser())
    try:
        with _session() as fd:
            msg = ops.save_data(fd, kind, dest, var_names=vars)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@app.command("file-io")
def file_io_cmd(
    action: str = typer.Argument(
        ..., help="fopen|fclose|fwrite|write|writem|writeascii|spwrite"
    ),
    file_path: Optional[str] = typer.Option(
        None, "--file", "-f", help="File path (fopen/fclose/fwrite/write*)."
    ),
    access_type: Optional[str] = typer.Option(
        None, "--access", help="fopen access mode, e.g. w / r / a."
    ),
    args: Optional[str] = typer.Option(
        None, "--args", help="JSON list of objects for writeascii."
    ),
    type_name: Optional[str] = typer.Option(None, "--type", help="fwrite type name."),
    data: Optional[str] = typer.Option(
        None, "--data", help="fwrite payload, or matrix/sparse var name for writem/spwrite."
    ),
    sparse_format: str = typer.Option(
        "sparse", "--sparse-format", help="spwrite format string (default: sparse)."
    ),
) -> None:
    """Low-level file open/close/write helpers (workspace file I/O)."""
    try:
        with _session() as fd:
            value = ops.file_io(
                fd,
                action,
                file_path=file_path,
                access_type=access_type,
                args=parse_value(args) if args is not None else None,
                type_name=type_name,
                data=parse_value(data) if data is not None else data,
                sparse_format=sparse_format,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(format_value(value) if not isinstance(value, str) else f"[green]ok[/green] {value}")


@material_app.command("do")
def material_do_cmd(
    action: str = typer.Argument(
        ...,
        help="list_models|add|set|list_library|list_properties|get_property|get_model",
    ),
    model_name: Optional[str] = typer.Option(
        None, "--model", help="Material model type when action=add."
    ),
    material_name: Optional[str] = typer.Option(
        None, "--name", "-n", help="Material name in the library."
    ),
    property_name: Optional[str] = typer.Option(
        None, "--property", "-p", help="Property name for set/get_property."
    ),
    property_value: Optional[str] = typer.Option(
        None, "--value", help="Property value for action=set (JSON/literal)."
    ),
    wavelength: Optional[float] = typer.Option(
        None, "--wavelength", help="Wavelength in meters (SI) for get_model."
    ),
    data_type: int = typer.Option(
        0, "--data-type", help="get_model data_type (default 0)."
    ),
) -> None:
    """Material library action (list / add / set / query)."""
    try:
        with _session() as fd:
            value = ops.material_action(
                fd,
                action,
                model_name=model_name,
                material_name=material_name,
                property_name=property_name,
                property_value=parse_value(property_value)
                if property_value is not None
                else None,
                wavelength=wavelength,
                data_type=data_type,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if isinstance(value, str) and (
        value.startswith(("material", "set ")) or "added" in value
    ):
        console.print(f"[green]ok[/green] {value}")
    else:
        console.print(format_value(value))


@jobs_app.command("do")
def jobs_do_cmd(
    action: str = typer.Argument(..., help="add|list|clear|run"),
    file_path: Optional[str] = typer.Option(
        None, "--file", "-f", help="Project file path (required for add)."
    ),
    solver_type: Optional[str] = typer.Option(
        None, "--solver", help="Solver type / filter (required for add)."
    ),
    parallel_mode: int = typer.Option(
        0, "--parallel", help="Parallel mode for run (default 0)."
    ),
) -> None:
    """Job queue action (add / list / clear / run)."""
    path = str(require_file(file_path, label="project").resolve()) if file_path else None
    try:
        with _session() as fd:
            value = ops.jobs_action(
                fd,
                action,
                file_path=path,
                solver_type=solver_type,
                parallel_mode=parallel_mode,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if isinstance(value, str):
        console.print(f"[green]ok[/green] {value}")
    else:
        console.print(format_value(value))


@group_app.command("member")
def group_member_cmd(
    action: str = typer.Argument(..., help="add_to_group|remove_from_group"),
    group_name: Optional[str] = typer.Option(
        None, "--group", "-g", help="Target group name (required for add_to_group)."
    ),
) -> None:
    """Add/remove the current selection to/from a group."""
    try:
        with _session() as fd:
            msg = ops.group_membership(fd, action, group_name=group_name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@group_app.command("var")
def group_var_cmd(
    kind: str = typer.Argument(..., help="setup|parameter|result"),
    value_name: str = typer.Argument(..., help="Variable name."),
    value_type: Optional[str] = typer.Option(
        None,
        "--type",
        help="number|text|length|time|frequency|material|global variable",
    ),
    value_data: Optional[str] = typer.Option(None, "--data", help="Value (SI for numeric)."),
) -> None:
    """Add a setup/parameter/result variable on the selected group."""
    try:
        with _session() as fd:
            msg = ops.add_group_variable(
                fd,
                kind,
                value_name,
                value_type=value_type,
                value_data=parse_value(value_data) if value_data is not None else None,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


@workspace_app.command("do")
def workspace_do_cmd(
    action: str = typer.Argument(
        ..., help="clear|clear_all|clc|clear_global|clear_all_global"
    ),
    names: Optional[List[str]] = typer.Option(
        None, "--name", "-n", help="Variable names (repeatable)."
    ),
) -> None:
    """Clear workspace variables or the script console."""
    try:
        with _session() as fd:
            msg = ops.workspace_action(
                fd,
                action,
                names=names,
                name=names[0] if names and len(names) == 1 else None,
            )
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] {msg}")


# ---------------------------------------------------------------------------
# Scripting
# ---------------------------------------------------------------------------


@app.command("eval")
def eval_cmd(
    script: Optional[str] = typer.Argument(
        None,
        help="Script text to evaluate. Omit when using --file.",
    ),
    file: Optional[str] = typer.Option(
        None,
        "--file",
        "-f",
        help="Evaluate a script file (.lsf / .msf / plain text).",
    ),
) -> None:
    """Evaluate a SimWorks script string or file."""
    if bool(script) == bool(file):
        err_console.print("[red]error:[/red] provide exactly one of SCRIPT or --file")
        raise typer.Exit(code=2)

    try:
        if file is not None:
            source = require_file(file, label="script").read_text(encoding="utf-8")
        else:
            source = script
        assert source is not None
        with _session() as fd:
            out = fd.eval(source)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    if out:
        console.print(str(out))
    console.print("[green]ok[/green]")


@app.command("get")
def get_cmd(
    name: str = typer.Argument(..., help="Variable name in the session."),
) -> None:
    """Get a variable from the product session and print it."""
    try:
        with _session() as fd:
            value = fd.getv(name)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    console.print(format_value(value))


@app.command("put")
def put_cmd(
    name: str = typer.Argument(..., help="Variable name in the session."),
    value: str = typer.Argument(
        ...,
        help='Value as JSON/Python literal, e.g. 1.5, "abc", [1,2], {"a":1}.',
    ),
) -> None:
    """Put a variable into the product session."""
    parsed = parse_value(value)
    try:
        with _session() as fd:
            fd.putv(name, parsed)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    console.print("[green]ok[/green]")


@app.command("call")
def call_cmd(
    command: str = typer.Argument(..., help="CAD command name, e.g. loadproject / run."),
    args: Optional[List[str]] = typer.Argument(
        None,
        help="Command arguments (JSON/Python literals or plain strings).",
    ),
) -> None:
    """Call any CAD command exposed by the Python API (via getcommands)."""
    parsed_args = parse_args(list(args or []))
    try:
        with _session() as fd:
            method = getattr(fd, command, None)
            if method is None or not callable(method):
                raise AttributeError(f"unknown CAD command: {command}")
            result = method(*parsed_args)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    if result is None:
        console.print("[green]ok[/green]")
    else:
        console.print(format_value(result))


@app.command("run")
def run_cmd(
    project: str = typer.Argument(
        ...,
        help="Project file to load and run (e.g. .mpps).",
    ),
    save: Optional[str] = typer.Option(
        None,
        "--save",
        "-s",
        help="Optional path to save after run.",
    ),
) -> None:
    """Load a project, run it, and optionally save the result."""
    try:
        project_path = str(require_file(project, label="project").resolve())
        save_path = (
            str(coerce_path(save).expanduser().resolve()) if save is not None else None
        )
        with _session() as fd:
            fd.loadproject(project_path)
            fd.run()
            if save_path:
                fd.saveproject(save_path)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    console.print("[green]ok[/green]")


def _enable_repl_editing() -> Optional[Path]:
    try:
        import readline
    except ImportError:
        try:
            import gnureadline as readline  # type: ignore
        except ImportError:
            try:
                import pyreadline3 as readline  # type: ignore  # Windows
            except ImportError:
                hint = (
                    "pip install pyreadline3"
                    if sys.platform == "win32"
                    else "install GNU readline bindings"
                )
                err_console.print(
                    "[yellow]warning:[/yellow] readline unavailable; "
                    f"arrow keys / history disabled ({hint})"
                )
                return None

    try:
        readline.parse_and_bind("set editing-mode emacs")
        readline.parse_and_bind("tab: complete")
    except Exception:  # noqa: BLE001
        pass

    history_file = Path.home() / ".config" / "simworks" / "history"
    try:
        history_file.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        history_file = Path.home() / ".config" / "simworksfd" / "history"
        try:
            history_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
    try:
        readline.read_history_file(str(history_file))
    except OSError:
        pass
    try:
        readline.set_history_length(1000)
    except Exception:  # noqa: BLE001
        pass
    return history_file


def _save_repl_history(history_file: Optional[Path]) -> None:
    if history_file is None:
        return
    try:
        import readline
    except ImportError:
        try:
            import gnureadline as readline  # type: ignore
        except ImportError:
            try:
                import pyreadline3 as readline  # type: ignore
            except ImportError:
                return
    try:
        readline.write_history_file(str(history_file))
    except OSError:
        pass


@app.command("repl")
def repl_cmd() -> None:
    """Interactive REPL bound to a live product session.

    Meta-commands: :get / :put / :call / :help / :quit
    Other lines are evaluated as SimWorks script.
    """
    history_file = _enable_repl_editing()

    try:
        session_cm = _session()
        fd = session_cm.__enter__()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)

    console.print(
        "simworks-cli REPL — script lines are eval'd; "
        "meta: :get / :put / :call / :help / :quit"
    )

    def _handle_line(line: str) -> bool:
        text = line.strip()
        if not text:
            return True
        if text in {":quit", ":exit", "quit()", "exit()"}:
            return False
        if text in {":help", "help"}:
            console.print(
                ":get NAME\n"
                ":put NAME VALUE\n"
                ":call CMD [ARGS...]\n"
                ":quit\n"
                "other lines → session.eval(...)"
            )
            return True
        try:
            if text.startswith(":get "):
                console.print(format_value(fd.getv(text[5:].strip())))
                return True
            if text.startswith(":put "):
                parts = text[5:].strip().split(maxsplit=1)
                if len(parts) != 2:
                    raise ValueError("usage: :put NAME VALUE")
                fd.putv(parts[0], parse_value(parts[1]))
                console.print("[green]ok[/green]")
                return True
            if text.startswith(":call "):
                parts = text[6:].strip().split()
                if not parts:
                    raise ValueError("usage: :call CMD [ARGS...]")
                method = getattr(fd, parts[0], None)
                if method is None or not callable(method):
                    raise AttributeError(f"unknown CAD command: {parts[0]}")
                result = method(*parse_args(parts[1:]))
                if result is None:
                    console.print("[green]ok[/green]")
                else:
                    console.print(format_value(result))
                return True
            if text.startswith(":"):
                raise ValueError(f"unknown meta-command: {text.split()[0]}")
            fd.eval(text)
            console.print("[green]ok[/green]")
        except Exception as exc:  # noqa: BLE001
            err_console.print(f"[red]error:[/red] {exc}")
        return True

    try:
        while True:
            try:
                line = input("sw> ")
            except EOFError:
                console.print()
                break
            except KeyboardInterrupt:
                console.print()
                continue
            if not _handle_line(line):
                break
    finally:
        _save_repl_history(history_file)
        session_cm.__exit__(*sys.exc_info())


@config_app.command("show")
def config_show() -> None:
    """Show active product and resolved paths."""
    prod = get_product(OPTIONS.product)
    cfg = load_config()
    profile = (cfg.get("products") or {}).get(prod) or {}
    console.print(f"config file      : {config_path()}")
    console.print(f"active product   : {prod}")
    console.print(f"config product   : {cfg.get('product') or '(not set)'}")
    console.print(f"profile home     : {profile.get('home') or '(not set)'}")
    console.print(f"profile python_api: {profile.get('python_api') or '(not set)'}")
    console.print(f"env {ENV_PRODUCT}    : {os.environ.get(ENV_PRODUCT) or '(not set)'}")
    console.print(f"env {ENV_HOME}       : {os.environ.get(ENV_HOME) or '(not set)'}")
    console.print(f"--product        : {OPTIONS.product or '(not set)'}")
    console.print(f"--home           : {OPTIONS.home or '(not set)'}")
    console.print(f"--python-api     : {OPTIONS.python_api or '(not set)'}")
    try:
        resolved_prod, api, home = resolve_paths(
            OPTIONS.product, OPTIONS.home, OPTIONS.python_api
        )
        console.print(f"resolved product : {resolved_prod}")
        console.print(f"resolved home    : {home}")
        console.print(f"resolved api     : {api}")
    except Exception as exc:  # noqa: BLE001
        console.print(f"resolved         : [red]{exc}[/red]")


@config_app.command("set-product")
def config_set_product(
    product: str = typer.Argument(..., help=f"One of: {', '.join(PRODUCTS)}"),
) -> None:
    """Persist default product (fd or interconnect)."""
    try:
        value = set_product(product)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] product = {value}")
    console.print(f"saved to {config_path()}")


@config_app.command("set-home")
def config_set_home(
    path: str = typer.Argument(
        ...,
        help=(
            "Product install root. macOS: .app bundle. "
            'Windows: e.g. "C:\\Program Files\\SimWorks\\SimWorks FD Solutions beta".'
        ),
    ),
) -> None:
    """Persist install root for the active product. Auto-fills python_api when possible."""
    prod = get_product(OPTIONS.product)
    try:
        home = set_home(path, product=prod)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] product={prod} home={home}")
    profile = (load_config().get("products") or {}).get(prod) or {}
    if profile.get("python_api"):
        console.print(f"python_api (auto/kept) = {profile['python_api']}")
    else:
        console.print(
            "[yellow]hint:[/yellow] no api/python under home; "
            f'run: simworks-cli --product {prod} config set-python-api '
            f'"C:\\Program Files\\SimWorks\\SimWorks FD Solutions beta\\api\\python"'
        )
    console.print(f"saved to {config_path()}")
    try:
        resolved_prod, api, resolved_home = resolve_paths(prod, home, None)
        console.print(f"resolved product : {resolved_prod}")
        console.print(f"resolved home    : {resolved_home}")
        console.print(f"resolved api     : {api}")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]resolved check failed:[/yellow] {exc}")


@config_app.command("set-python-api")
def config_set_python_api(
    path: str = typer.Argument(
        ...,
        help="Directory containing simworks.py or interconnect.py.",
    ),
) -> None:
    """Persist Python API directory for the active product."""
    prod = get_product(OPTIONS.product)
    try:
        api = set_python_api(path, product=prod)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    console.print(f"[green]ok[/green] product={prod} python_api={api}")
    console.print(f"saved to {config_path()}")


@config_app.command("clear-home")
def config_clear_home() -> None:
    """Remove persisted install home for the active product."""
    prod = get_product(OPTIONS.product)
    clear_home(prod)
    console.print(f"[green]ok[/green] cleared home for product={prod}")


@config_app.command("clear-python-api")
def config_clear_python_api_cmd() -> None:
    """Remove persisted Python API path for the active product."""
    prod = get_product(OPTIONS.product)
    clear_python_api(prod)
    console.print(f"[green]ok[/green] cleared python_api for product={prod}")


# ---------------------------------------------------------------------------
# Knowledge base (kb)
# ---------------------------------------------------------------------------


@kb_app.command("sync")
def kb_sync_cmd(
    force: bool = typer.Option(
        False,
        "--force",
        help="Force full rebuild of the shared KB index in SimWorks desktop.",
    ),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Trigger the running SimWorks desktop app to sync the shared knowledge base."""
    from .kb import sync_kb

    try:
        res = sync_kb(force=force)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if json_out:
        console.print_json(data=res)
        return
    console.print(
        f"[green]ok[/green] synced via SimWorks app: "
        f"pages={res.get('pages', '?')}, articles={res.get('articles', '?')}, chunks={res.get('chunks', '?')}"
    )
    console.print(f"cache: {res.get('cache_path', '')}")


@kb_app.command("search")
def kb_search_cmd(
    query: str = typer.Argument(..., help="Search query (Chinese or English)."),
    top: int = typer.Option(5, "--top", "-n", min=1, max=50, help="Number of results."),
    source: Optional[str] = typer.Option(
        None,
        "--source",
        "-s",
        help="Filter by source: fd, interconnect, script, case.",
    ),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Search the shared local SimWorks knowledge base using BM25."""
    from .kb import search_kb

    try:
        hits = search_kb(query, top_n=top, source=source)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if json_out:
        console.print_json(data=hits)
        return
    if not hits:
        console.print("[yellow]No matching knowledge-base articles found.[/yellow]")
        return
    for i, h in enumerate(hits, 1):
        title = h["titleZh"] or h["titleEn"] or h["url"]
        if h["titleEn"] and h["titleEn"].lower() != title.lower():
            title = f"{title} ({h['titleEn']})"
        tags = f"  [{', '.join(h['tags'])}]" if h["tags"] else ""
        console.print(f"[bold]{i}. {title}[/bold]  [dim](score={h['score']}, src={h['source']})[/dim]{tags}")
        console.print(f"   {h['url']}")
        if h["excerpt"]:
            console.print(f"   [dim]{h['excerpt'][:220]}[/dim]")


@kb_app.command("doc")
def kb_doc_cmd(
    target: str = typer.Argument(..., help="Command name, article title, slug, or URL."),
    max_chars: int = typer.Option(8000, "--max-chars", min=200, help="Maximum body characters to print."),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Print full documentation for a command or article from the shared local KB."""
    from .kb import get_doc

    try:
        doc = get_doc(target)
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if json_out:
        console.print_json(data=doc)
        return
    title = doc["titleZh"] or doc["titleEn"] or doc["url"]
    if doc["titleEn"] and doc["titleEn"].lower() != title.lower():
        title = f"{title} ({doc['titleEn']})"
    console.print(f"[bold]{title}[/bold]")
    console.print(f"URL: {doc['url']}")
    if doc["tags"]:
        console.print(f"Tags: {', '.join(doc['tags'])}")
    if doc["keywordsZh"] or doc["keywordsEn"]:
        kw = doc["keywordsZh"] or doc["keywordsEn"]
        console.print(f"Keywords: {kw}")
    console.print()
    body = doc["body"] or doc["descriptionZh"] or doc["descriptionEn"]
    if len(body) > max_chars:
        body = body[:max_chars] + "\n… (truncated)"
    console.print(body)


@kb_app.command("status")
def kb_status_cmd(
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Show shared local knowledge-base cache status."""
    from .kb import kb_status

    info = kb_status()
    if json_out:
        console.print_json(data=info)
        return
    console.print(f"cache: {info['cache_path']} (exists={info['exists']})")
    console.print(f"version: {info['version']}  built_at: {info['built_at'] or 'never'}")
    console.print(
        f"pages: {info['total_pages']}  articles: {info['total_articles']}  chunks: {info['total_chunks']}"
    )
    console.print(f"gui_bridge_available: {info['gui_bridge_available']}")


@kb_app.command("rules")
def kb_rules_cmd(
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Print the shared SimWorks AI assistant rules & prompting guidelines (chat_system.md)."""
    from .kb import get_rules

    try:
        data = get_rules()
    except Exception as exc:  # noqa: BLE001
        _fail(exc)
    if json_out:
        console.print_json(data=data)
        return
    console.print(data["content"])


if __name__ == "__main__":
    app()
