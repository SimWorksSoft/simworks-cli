"""Thin product-API wrappers (aligned with fdsolutions-mcp workflows)."""

from __future__ import annotations

import re
from typing import Any, Optional

# Number optionally followed by a unit token → reject for set().
_NUMBER_WITH_UNIT_RE = re.compile(
    r"^[+-]?\d*\.?\d+(?:[eE][+-]?\d+)?\s*[a-zA-Zμ\u4e00-\u9fff]+$"
)


def coerce_set_value(value: Any) -> Any:
    """Normalize a CLI value for ``session.set``. Numbers must already be SI."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if value is None:
        raise ValueError("value is required")

    if isinstance(value, str):
        text = value.strip()
        lower = text.lower()
        if lower in ("true", "false"):
            return lower == "true"
        if _NUMBER_WITH_UNIT_RE.match(text):
            raise ValueError(
                f"Refuse unit string {value!r}. Convert to SI yourself "
                "(meters, seconds, hertz) and pass a bare number, e.g. 1.5e-6 not '1.5 um'."
            )
        try:
            if re.fullmatch(r"[+-]?\d+", text):
                return int(text)
            if re.fullmatch(r"[+-]?\d*\.?\d+(?:[eE][+-]?\d+)?", text):
                return float(text)
        except ValueError:
            pass
        return text
    return value


def set_property(session: Any, property_name: str, value: Any, k: Optional[int] = None) -> Any:
    target = coerce_set_value(value)
    if k is not None:
        return session.set(property_name, target, k)
    return session.set(property_name, target)


def select_object(
    session: Any,
    name: Optional[str] = None,
    name2: Optional[str] = None,
    *,
    partial: bool = False,
    shift: bool = False,
) -> str:
    if name is None:
        raise ValueError("name is required for select")
    if shift and partial:
        if name2 is None:
            session.shiftselectpartial(name)
        else:
            session.shiftselectpartial(name, name2)
        return f"shift-select-partial {name!r}"
    if shift:
        if name2 is None:
            session.shiftselect(name)
        else:
            session.shiftselect(name, name2)
        return f"shift-select {name!r}"
    if partial:
        if name2 is None:
            session.selectpartial(name)
        else:
            session.selectpartial(name, name2)
        return f"select-partial {name!r}"
    if name2 is None:
        session.select(name)
    else:
        session.select(name, name2)
    return f"selected {name!r}"


def object_action(
    session: Any,
    action: str,
    name: Optional[str] = None,
    name2: Optional[str] = None,
    *,
    cord_1: Optional[float] = None,
    cord_2: Optional[float] = None,
    order_num: Optional[int] = None,
    k: int = 1,
) -> str:
    action = action.strip().lower().replace("-", "_")
    if action == "select":
        return select_object(session, name, name2, partial=False, shift=False)
    if action == "select_partial":
        return select_object(session, name, name2, partial=True, shift=False)
    if action == "shift_select":
        return select_object(session, name, name2, partial=False, shift=True)
    if action == "shift_select_partial":
        return select_object(session, name, name2, partial=True, shift=True)
    if action == "select_all":
        session.selectall()
        return "all objects selected"
    if action == "unselect_all":
        session.unselectall()
        return "all objects unselected"
    if action == "select_parent":
        session.selectparent()
        return "parent selected"
    if action == "enable":
        session.enable()
        return "enabled"
    if action == "disable":
        session.disable()
        return "disabled"
    if action == "copy":
        session.copy()
        return "copied"
    if action == "delete":
        session.delete()
        return "deleted"
    if action == "delete_all":
        session.deleteall()
        return "deleted all"
    if action == "add_vertex":
        if cord_1 is None or cord_2 is None:
            raise ValueError("cord_1 and cord_2 required for add_vertex")
        if order_num is None:
            session.addvertex(cord_1, cord_2, k)
        else:
            session.addvertex(cord_1, cord_2, order_num, k)
        return "vertex added"
    if action == "delete_vertex":
        if order_num is None:
            raise ValueError("order_num required for delete_vertex")
        session.delvertex(order_num, k)
        return "vertex deleted"
    raise ValueError(f"unknown object action: {action}")


def get_info(
    session: Any,
    kind: str,
    name: Optional[str] = None,
    name2: Optional[str] = None,
    name3: Optional[str] = None,
    *,
    physical_quantity: Optional[str] = None,
    source_query: str = "all",
    monitor_name: Optional[str] = None,
    index_0: Optional[float] = None,
    epsilon: Optional[float] = None,
    variable_name: str = "val",
) -> Any:
    kind = kind.strip().lower()
    if kind == "property":
        if not name:
            raw = session.get()
            if raw is None:
                return []
            try:
                flat = list(raw.flatten()) if hasattr(raw, "flatten") else list(raw)
            except TypeError:
                return raw
            return [str(x).strip() for x in flat if str(x).strip()]
        return session.get(name)

    if kind == "unit_scale":
        qty = physical_quantity or name
        if not qty:
            raise ValueError("physical_quantity required for unit_scale")
        return session.getunits(qty)

    if kind == "selection_count":
        return session.getnumber()

    if kind == "work_path":
        return session.getworkpath()

    if kind == "program_path":
        return session.getprogrampath()

    if kind == "parent_data":
        if not name:
            raise ValueError("name required for parent_data")
        return session.getparentdata(name)

    if kind == "has_data":
        if name is None and name2 is None:
            return session.havedata()
        if not name or not name2:
            raise ValueError("name and name2 required for has_data")
        return session.havedata(name, name2)

    if kind == "source_list":
        if source_query == "all":
            return session.getsourcelist()
        return session.getsourcelist(source_query)

    if kind == "homogeneity":
        mon = monitor_name or name
        if not mon:
            raise ValueError("monitor_name required for homogeneity")
        if index_0 is None:
            return session.ishomogeneity(mon)
        if epsilon is None:
            return session.ishomogeneity(mon, index_0)
        return session.ishomogeneity(mon, index_0, epsilon)

    if kind == "sweep_has_data":
        if not name or not name2:
            raise ValueError("name and name2 required for sweep_has_data")
        return session.havesweepoptdata(name, name2)

    if kind == "sweep_data":
        if not name:
            raise ValueError("name required for sweep_data")
        if name2 and name3:
            script = f'{variable_name} = getsweepoptdata("{name}", "{name2}", "{name3}");'
        elif name2:
            script = f'{variable_name} = getsweepoptdata("{name}", "{name2}");'
        else:
            script = f'{variable_name} = getsweepoptdata("{name}");'
        session.eval(script)
        return session.getv(variable_name)

    if kind == "solver_data":
        if not name:
            raise ValueError("name required for solver_data")
        session.eval(f'{variable_name} = getsolverdata("{name}");')
        return session.getv(variable_name)

    if kind == "eme_analysis":
        if not name:
            raise ValueError("name required for eme_analysis")
        return session.getemeanalysis(name)

    raise ValueError(f"unknown info kind: {kind}")


def run_action(
    session: Any,
    action: str,
    object_name: Optional[str] = None,
    eme_sweep_mode: Optional[str] = None,
) -> str:
    action = action.strip().lower().replace("-", "_")
    if action == "run":
        session.run()
        return "simulation completed"
    if action == "status":
        status = session.getdata("FDTD", "simulation status")
        return f"simulation status: {status}"
    if action == "solve_mode":
        if object_name:
            session.solvemode(object_name)
        else:
            session.solvemode()
        return "mode solve completed"
    if action == "run_setup":
        session.runsetup()
        return "structure group setup completed"
    if action == "run_analysis":
        if object_name:
            session.runanalysis(object_name)
        else:
            session.runanalysis()
        return "analysis completed"
    if action == "eme_propagate":
        session.emepropagate()
        return "EME propagation completed"
    if action == "run_sweep":
        if object_name:
            session.runsweep(object_name)
            return f"sweep {object_name!r} completed"
        session.runsweep()
        return "all sweeps completed"
    if action == "eme_sweep":
        if eme_sweep_mode:
            session.emesweep(eme_sweep_mode)
            return f"EME {eme_sweep_mode} completed"
        session.emesweep()
        return "EME propagation sweep completed"
    if action == "resource_info":
        return str(session.getresourceinfo())
    raise ValueError(f"unknown solve action: {action}")


def switch_layout(session: Any, layout: str) -> str:
    layout = layout.strip().lower()
    if layout in ("design", "switchtodesign"):
        session.switchtodesign()
        return "switched to design layout"
    if layout in ("run", "switchtorun"):
        session.switchtorun()
        return "switched to run layout"
    raise ValueError("layout must be design|run")


def get_results(
    session: Any,
    kind: str,
    *,
    object_name: Optional[str] = None,
    dataset_name: Optional[str] = None,
    data_name: Optional[str] = None,
    id_val: Optional[int] = None,
    monitor_name: Optional[str] = None,
    source_name: Optional[str] = None,
    wavelength: Optional[float] = None,
    wavelength_list: Optional[list] = None,
    variable_name: str = "data",
) -> Any:
    kind = kind.strip().lower()
    if kind == "data":
        if dataset_name is None and data_name is None:
            script = f"{variable_name} = getdata();"
        elif id_val is not None and dataset_name is not None and data_name is not None:
            script = f'{variable_name} = getdata({id_val}, "{dataset_name}", "{data_name}");'
        elif id_val is not None and dataset_name is not None and data_name is None:
            script = f'{variable_name} = getdata({id_val}, "{dataset_name}");'
        elif object_name is not None and dataset_name is not None and data_name is not None:
            script = (
                f'{variable_name} = getdata("{object_name}", "{dataset_name}", "{data_name}");'
            )
        elif object_name is not None and dataset_name is not None and data_name is None:
            script = f'{variable_name} = getdata("{object_name}", "{dataset_name}");'
        else:
            raise ValueError(
                "invalid getdata combination; use list mode or object/id + dataset [, data]"
            )
        session.eval(script)
        return session.getv(variable_name)

    if kind == "raw":
        if object_name and data_name:
            script = f'{variable_name} = getrawdata("{object_name}", "{data_name}");'
        else:
            script = f"{variable_name} = getrawdata();"
        session.eval(script)
        return session.getv(variable_name)

    if kind == "dataset":
        if not object_name or not dataset_name:
            raise ValueError("object_name and dataset_name required for dataset")
        script = f'{variable_name} = getdataset("{object_name}", "{dataset_name}");'
        session.eval(script)
        return session.getv(variable_name)

    mon = monitor_name or object_name
    if kind == "electric":
        if not mon:
            raise ValueError("monitor_name required")
        session.eval(f'{variable_name} = getelectric("{mon}");')
        return session.getv(variable_name)
    if kind == "magnetic":
        if not mon:
            raise ValueError("monitor_name required")
        session.eval(f'{variable_name} = getmagnetic("{mon}");')
        return session.getv(variable_name)

    if kind == "dipole_power":
        if wavelength is None:
            raise ValueError("wavelength (SI m) required")
        if source_name:
            script = f'{variable_name} = getdipolepower({wavelength}, "{source_name}");'
        else:
            script = f"{variable_name} = getdipolepower({wavelength});"
        session.eval(script)
        return session.getv(variable_name)

    if kind in ("source_power", "source_intensity", "source_norm"):
        if wavelength_list is None:
            raise ValueError("wavelength_list required")
        api = {
            "source_power": "getsourcepower",
            "source_intensity": "getsourceintensity",
            "source_norm": "getsourcenorm",
        }[kind]
        if source_name:
            script = f'{variable_name} = {api}({wavelength_list}, "{source_name}");'
        else:
            script = f"{variable_name} = {api}({wavelength_list});"
        session.eval(script)
        return session.getv(variable_name)

    if kind == "update_index_monitor":
        if not mon:
            raise ValueError("monitor_name required")
        session.updateindexmonitor(mon)
        return f"updated index monitor {mon!r}"

    if kind == "monitor_to_dataset":
        if not mon:
            raise ValueError("monitor_name required")
        session.addmonitor2dataset(mon)
        return f"extracted field data from {mon!r} into a dataset"

    if kind == "eme_sweep":
        if not dataset_name:
            raise ValueError("dataset_name required for eme_sweep")
        session.eval(f'{variable_name} = getemesweep("{dataset_name}");')
        return session.getv(variable_name)

    raise ValueError(f"unknown results kind: {kind}")


# ---------------------------------------------------------------------------
# Add object (MCP add kind table)
# ---------------------------------------------------------------------------

_ADD_API: dict[str, tuple[str, bool]] = {
    "polygon": ("addpoly", True),
    "triangle": ("addtriangle", True),
    "rectangle": ("addrect", True),
    "circle": ("addcircle", True),
    "ellipse": ("addellipse", True),
    "sector": ("addsector", True),
    "circular_ring": ("addcirclering", True),
    "elliptic_ring": ("addellipsering", True),
    "sphere": ("addsphere", True),
    "pyramid": ("addpyramid", True),
    "cone": ("addcone", True),
    "linear_waveguide": ("addlinearwaveguide", True),
    "arc_waveguide": ("addarcwaveguide", True),
    "linear_taper": ("addlineartaper", True),
    "sidewall_linear": ("addsidewalllinear", True),
    "sidewall_arc": ("addsidewallarc", True),
    "sidewall_bezier": ("addsidewallbezier", True),
    "2d_rectangle": ("add2drect", True),
    "2d_polygon": ("add2dpolygon", True),
    "photonic_crystal": ("addphotoniccrystal", True),
    "planar_solid": ("addplanarsolid", True),
    "equation": ("addequation", True),
    "import_nk": ("addimportnk", True),
    "group": ("addgroup", True),
    "structure_group": ("addstructuregroup", True),
    "assembly_group": ("addassemblygroup", True),
    "analysis_group": ("addanalysisgroup", True),
    "library_object": ("addobject", False),
    "dipole": ("adddipole", True),
    "plane": ("addplane", True),
    "tfsf": ("addtfsf", True),
    "mode_source": ("addmodesource", True),
    "gaussian": ("addgaussiansource", True),
    "import_source": ("addimportsource", True),
    "port_group": ("addportgroup", False),
    "mode_port": ("addmodeport", True),
    "eme_port": ("addemeport", False),
    "import_generation": ("addimportgeneration", False),
    "power_monitor": ("addpowermonitor", True),
    "field_monitor": ("addfieldmonitor", True),
    "time_monitor": ("addtimemonitor", True),
    "index_monitor": ("addindexmonitor", True),
    "eme_profile": ("addemeprofile", True),
    "eme_index": ("addemeindex", True),
    "fdtd": ("addfdtd", True),
    "fde": ("addfde", True),
    "fdfd": ("addfdfd", True),
    "eme": ("addeme", True),
    "rcwa": ("addrcwa", True),
    "fdcharge": ("addfdcharge", True),
    "mesh": ("addmesh", True),
}

ADD_KINDS = tuple(_ADD_API.keys())

# Common aliases normalized to canonical ADD_KINDS keys.
# Note: addfieldmonitor / addpowermonitor / adddftmonitor are identical (all create FDFP Power Monitor).
_ADD_ALIASES: dict[str, str] = {
    "gaussian_source": "gaussian",
    "dft_monitor": "power_monitor",
    "fdfp_monitor": "power_monitor",
}


def _coords_complete(
    x_pos: Optional[float], y_pos: Optional[float], z_pos: Optional[float]
) -> tuple[bool, bool]:
    coords = (x_pos, y_pos, z_pos)
    return any(c is not None for c in coords), all(c is not None for c in coords)


def _added_name_msg(session: Any, label: str, detail: str) -> str:
    try:
        name = session.get("name")
        return f"{label} added {detail}. Name={name!r}."
    except Exception:  # noqa: BLE001
        return f"{label} added {detail}."


def _add_planar_solid(
    session: Any,
    x_pos: Optional[float],
    y_pos: Optional[float],
    z_pos: Optional[float],
    vertices: Optional[list],
    facets: Optional[list],
) -> str:
    label = "planar solid"
    has_mesh = vertices is not None or facets is not None
    if has_mesh and (vertices is None or facets is None):
        raise ValueError("planar_solid custom mesh needs both vertices and facets")
    any_xyz, all_xyz = _coords_complete(x_pos, y_pos, z_pos)
    if any_xyz and not all_xyz:
        raise ValueError("provide all of x/y/z or omit all three")
    if has_mesh and all_xyz:
        session.addplanarsolid(x_pos, y_pos, z_pos, vertices, facets)
        return _added_name_msg(
            session, label, f"at ({x_pos:.2e}, {y_pos:.2e}, {z_pos:.2e}) with custom mesh"
        )
    if has_mesh:
        session.addplanarsolid(vertices, facets)
        return _added_name_msg(session, label, "with custom mesh (origin)")
    if all_xyz:
        session.addplanarsolid(x_pos, y_pos, z_pos)
        return _added_name_msg(
            session, label, f"at ({x_pos:.2e}, {y_pos:.2e}, {z_pos:.2e})"
        )
    session.addplanarsolid()
    return _added_name_msg(session, label, "(default rectangle at origin)")


def add_object(
    session: Any,
    kind: str,
    *,
    x_pos: Optional[float] = None,
    y_pos: Optional[float] = None,
    z_pos: Optional[float] = None,
    script_id: Optional[str] = None,
    vertices: Optional[list] = None,
    facets: Optional[list] = None,
) -> str:
    kind = kind.strip().lower()
    kind = _ADD_ALIASES.get(kind, kind)
    if kind not in _ADD_API:
        raise ValueError(f"unknown add kind {kind!r}; choose from: {', '.join(ADD_KINDS)}")
    if vertices is not None or facets is not None:
        if kind != "planar_solid":
            raise ValueError("vertices/facets only valid for kind=planar_solid")

    api_name, accepts_xyz = _ADD_API[kind]
    label = kind.replace("_", " ")

    if kind == "library_object":
        if script_id:
            session.addobject(script_id)
            return f"library object {script_id!r} added"
        return f"available library objects: {session.addobject()}"

    if kind == "planar_solid":
        return _add_planar_solid(session, x_pos, y_pos, z_pos, vertices, facets)

    method = getattr(session, api_name)
    if not accepts_xyz:
        method()
        return _added_name_msg(session, label, "successfully")

    any_xyz, all_xyz = _coords_complete(x_pos, y_pos, z_pos)
    if not any_xyz:
        method()
        return _added_name_msg(session, label, "(default position)")
    if not all_xyz:
        raise ValueError("provide all of x/y/z (SI m) or omit all three")
    method(x_pos, y_pos, z_pos)
    return _added_name_msg(
        session, label, f"at ({x_pos:.2e}, {y_pos:.2e}, {z_pos:.2e})"
    )


# ---------------------------------------------------------------------------
# Material / jobs / view / group / signal / EME / workspace / I/O / dataset
# ---------------------------------------------------------------------------

_VIEW_API = {
    "top": "switchtotopview",
    "bottom": "switchtobottomview",
    "front": "switchtofrontview",
    "back": "switchtobackview",
    "left": "switchtoleftview",
    "right": "switchtorightview",
    "xy": "switchtoXYview",
    "yz": "switchtoZYview",
    "zx": "switchtoZXview",
}


def material_action(
    session: Any,
    action: str,
    *,
    model_name: Optional[str] = None,
    material_name: Optional[str] = None,
    property_name: Optional[str] = None,
    property_value: Any = None,
    wavelength: Optional[float] = None,
    data_type: int = 0,
) -> Any:
    action = action.strip().lower()
    if action == "list_models":
        return session.addmaterial()
    if action == "add":
        if not model_name or not material_name:
            raise ValueError("model_name and material_name required for add")
        session.addmaterial(model_name, material_name)
        return f"material {material_name!r} ({model_name}) added"
    if action == "set":
        if not material_name or not property_name:
            raise ValueError("material_name and property_name required for set")
        session.setmaterial(material_name, property_name, property_value)
        return f"set {material_name}.{property_name} = {property_value!r}"
    if action == "list_library":
        return session.setmaterial()
    if action == "list_properties":
        if not material_name:
            raise ValueError("material_name required for list_properties")
        return session.setmaterial(material_name)
    if action == "get_property":
        if not material_name or not property_name:
            raise ValueError("material_name and property_name required for get_property")
        return session.getmaterial(material_name, property_name)
    if action == "get_model":
        if not material_name or wavelength is None:
            raise ValueError("material_name and wavelength required for get_model")
        return session.getmaterialmodel(material_name, wavelength, data_type)
    raise ValueError(f"unknown material action: {action}")


def jobs_action(
    session: Any,
    action: str,
    *,
    file_path: Optional[str] = None,
    solver_type: Optional[str] = None,
    parallel_mode: int = 0,
) -> Any:
    action = action.strip().lower()
    if action == "add":
        if not file_path or not solver_type:
            raise ValueError("file_path and solver_type required for add")
        session.addjob(file_path, solver_type)
        return f"job added: {file_path} ({solver_type})"
    if action == "list":
        return session.listjobs(solver_type) if solver_type else session.listjobs()
    if action == "clear":
        if solver_type:
            session.clearjobs(solver_type)
        else:
            session.clearjobs()
        return "job queue cleared"
    if action == "run":
        if solver_type:
            session.runjobs(solver_type, parallel_mode)
        else:
            session.runjobs(parallel_mode)
        return "jobs started"
    raise ValueError(f"unknown jobs action: {action}")


def switch_view(session: Any, view: str) -> str:
    view = view.strip().lower()
    api = _VIEW_API.get(view)
    if not api:
        raise ValueError(f"view must be one of: {', '.join(_VIEW_API)}")
    getattr(session, api)()
    return f"switched to {view} view"


def group_membership(
    session: Any, action: str, group_name: Optional[str] = None
) -> str:
    action = action.strip().lower().replace("-", "_")
    if action in ("add_to_group", "add"):
        if not group_name:
            raise ValueError("group_name required for add_to_group")
        session.addtogroup(group_name)
        return f"added selection to group {group_name!r}"
    if action in ("remove_from_group", "remove"):
        session.removefromgroup()
        return "removed selection from its group"
    raise ValueError("action must be add_to_group|remove_from_group")


def add_group_variable(
    session: Any,
    kind: str,
    value_name: str,
    *,
    value_type: Optional[str] = None,
    value_data: Any = None,
) -> str:
    kind = kind.strip().lower()
    if kind == "result":
        session.addresultvariable(value_name)
        return f"result variable {value_name!r} added"
    if value_type is None:
        raise ValueError("value_type required for setup/parameter variables")
    vt = value_type.lower()
    data = value_data
    if vt in ("number", "length", "time", "frequency"):
        data = coerce_set_value(data)
        if isinstance(data, str):
            raise ValueError(f"{vt} values must be SI numbers, got {value_data!r}")
    elif vt in ("text", "material", "global variable"):
        data = str(data)
    else:
        raise ValueError(f"invalid value_type {value_type!r}")
    if kind == "setup":
        session.addsetupvariable(value_name, value_type, data)
    elif kind == "parameter":
        session.addparametervariable(value_name, value_type, data)
    else:
        raise ValueError("kind must be setup|parameter|result")
    return f"{kind} variable {value_name!r} ({value_type}) = {data!r} added"


def set_source_signal(
    session: Any,
    source_name: str,
    t: list,
    amplitude: list,
    phase: list,
    *,
    fcentre: Optional[float] = None,
    bandwidth: Optional[float] = None,
) -> str:
    if not source_name or not str(source_name).strip():
        raise ValueError("source_name is required")
    if not t or not amplitude or not phase:
        raise ValueError("t, amplitude, and phase must be non-empty lists")
    n = len(t)
    if len(amplitude) != n or len(phase) != n:
        raise ValueError(
            f"t/amplitude/phase length mismatch ({n}, {len(amplitude)}, {len(phase)})"
        )
    if (fcentre is None) ^ (bandwidth is None):
        raise ValueError("provide both fcentre and bandwidth, or neither")
    if fcentre is not None and bandwidth is not None:
        session.setsourcesignal(source_name, t, amplitude, phase, fcentre, bandwidth)
        return f"setsourcesignal({source_name!r}, …, fcentre={fcentre}, bandwidth={bandwidth}) n={n}"
    session.setsourcesignal(source_name, t, amplitude, phase)
    return f"setsourcesignal({source_name!r}, t/amp/phase) n={n}"


def set_eme_analysis(session: Any, parameter: str, value: Any) -> str:
    if not parameter or not str(parameter).strip():
        raise ValueError("parameter is required")
    target = coerce_set_value(value)
    session.setemeanalysis(parameter, target)
    return f"setemeanalysis({parameter!r}, {target!r})"


def workspace_action(
    session: Any,
    action: str,
    *,
    names: Optional[list[str]] = None,
    name: Optional[str] = None,
) -> str:
    action = action.strip().lower().replace("-", "_")
    if action == "clear":
        if names:
            args = ", ".join(f'"{n}"' for n in names)
            session.eval(f"clear({args});")
            return f"cleared variables {names}"
        session.clear()
        return "workspace cleared"
    if action == "clear_all":
        session.clearall()
        return "all workspace cleared"
    if action == "clc":
        session.eval("clc;")
        return "script console cleared"
    if action == "clear_global":
        var = name or (names[0] if names else None)
        if not var:
            raise ValueError("name required for clear_global")
        session.eval(f'clearglobalvariable("{var}");')
        return f"cleared global {var!r}"
    if action == "clear_all_global":
        session.clearallglobalvariable()
        return "all globals cleared"
    raise ValueError(f"unknown workspace action: {action}")


def load_data(
    session: Any,
    kind: str,
    *,
    file_path: Optional[str] = None,
    var: Optional[str] = None,
    file_units: str = "m",
    x0: float = 0.0,
    y0: float = 0.0,
    z0: float = 0.0,
    reverse_index: int = 0,
    n_array: Optional[list] = None,
    x_vec: Optional[list] = None,
    y_vec: Optional[list] = None,
    z_vec: Optional[list] = None,
    nitems: Optional[int] = None,
    type_name: Optional[str] = None,
    swapb: int = 0,
    size: Any = None,
    x: Any = None,
) -> Any:
    kind = kind.strip().lower()
    if kind == "script":
        if not file_path:
            raise ValueError("file_path required for script")
        session.load(file_path)
        return f"loaded and ran script {file_path!r}"
    if kind == "nk_array":
        if n_array is None or x_vec is None or y_vec is None or z_vec is None:
            raise ValueError("n_array, x_vec, y_vec, z_vec required for nk_array")
        session.importnk2(n_array, x_vec, y_vec, z_vec)
        return "imported NK data from arrays"
    if kind == "nk_file":
        if not file_path:
            raise ValueError("file_path required")
        session.importnk(file_path, file_units, x0, y0, z0, reverse_index)
        return f"imported NK from {file_path}"
    if kind == "rfile":
        return session.rfile(file_path) if file_path else session.rfile()
    if not file_path:
        raise ValueError("file_path required")
    if kind == "mdf":
        session.loaddatafile(file_path, var) if var else session.loaddatafile(file_path)
    elif kind == "mat":
        (
            session.loadmatlabmatfile(file_path, var)
            if var
            else session.loadmatlabmatfile(file_path)
        )
    elif kind == "h5":
        session.loadh5file(file_path, var) if var else session.loadh5file(file_path)
    elif kind == "ascii":
        session.loadascii(file_path, var) if var else session.loadascii(file_path)
    elif kind == "readm":
        result = session.readm(file_path, size) if size is not None else session.readm(file_path)
        return result
    elif kind == "readascii":
        result = (
            session.readascii(file_path, x) if x is not None else session.readascii(file_path)
        )
        return result
    elif kind == "readb":
        session.readb(file_path)
    elif kind == "readgraph":
        return session.readgraph(file_path)
    elif kind == "fread":
        if nitems is None or not type_name:
            raise ValueError("nitems and type_name required for fread")
        return session.fread(file_path, nitems, type_name, swapb)
    else:
        raise ValueError(f"unknown load kind: {kind}")
    return f"loaded ({kind}) from {file_path!r}"


def save_data(
    session: Any,
    kind: str,
    file_path: str,
    var_names: Optional[list[str]] = None,
) -> str:
    kind = kind.strip().lower()
    api = {
        "mdf": "savedatafile",
        "mat": "savematlabmatfile",
        "h5": "saveh5file",
        "ascii": "saveascii",
    }.get(kind)
    if not api:
        raise ValueError("kind must be mdf|mat|h5|ascii")
    if var_names:
        args = ", ".join(var_names)
        session.eval(f'{api}("{file_path}",{args});')
        return f"saved {var_names} to {file_path!r} ({kind})"
    if kind == "h5":
        raise ValueError("var_names required for h5")
    session.eval(f'{api}("{file_path}");')
    return f"saved workspace to {file_path!r} ({kind})"


def file_io(
    session: Any,
    action: str,
    *,
    file_path: Optional[str] = None,
    access_type: Optional[str] = None,
    args: Optional[list] = None,
    type_name: Optional[str] = None,
    data: Any = None,
    sparse_format: str = "sparse",
) -> Any:
    action = action.strip().lower()
    if action == "fopen":
        if not file_path:
            raise ValueError("file_path required")
        fid = (
            session.fopen(file_path, access_type)
            if access_type
            else session.fopen(file_path)
        )
        return f"fopen ok, id={fid}"
    if action == "fclose":
        if not file_path:
            raise ValueError("file_path required")
        session.fclose(file_path)
        return f"closed {file_path!r}"
    if action == "fwrite":
        if not file_path or not type_name:
            raise ValueError("file_path and type_name required")
        session.fwrite(file_path, type_name, data)
        return "fwrite ok"
    if action == "write":
        if not file_path:
            raise ValueError("file_path required")
        session.eval(f'write("{file_path}","{data}");')
        return "write ok"
    if action == "writem":
        if not file_path or data is None:
            raise ValueError("file_path and data (matrix var name) required")
        session.eval(f'writem("{file_path}", {data});')
        return "writem ok"
    if action == "writeascii":
        if not file_path or not args:
            raise ValueError("file_path and args required")
        objs = ", ".join(str(a) for a in args)
        session.eval(f'writeascii("{file_path}", {objs});')
        return "writeascii ok"
    if action == "spwrite":
        if not file_path or data is None:
            raise ValueError("file_path and data (sparse var) required")
        session.eval(f'spwrite("{file_path}", {data}, "{sparse_format}");')
        return "spwrite ok"
    raise ValueError(f"unknown file_io action: {action}")


def dataset_query(
    session: Any,
    kind: str,
    var_name: str,
    name: Optional[str] = None,
) -> Any:
    """Query parameter/attribute on a workspace dataset variable.

    Works on local sessions (real objects) and attached daemons (via RPC).
    """
    kind = kind.strip().lower()
    if kind not in ("parameter", "attribute"):
        raise ValueError("kind must be parameter|attribute")

    # Attached proxy: dataset methods are not JSON-serializable; use RPC.
    if hasattr(session, "_rpc") and callable(getattr(session, "dataset_query", None)):
        return session.dataset_query(kind, var_name, name)  # type: ignore[misc]

    ds = session.getv(var_name)
    if kind == "parameter":
        return ds.getparameter() if name is None else ds.getparameter(name)
    return ds.getattribute() if name is None else ds.getattribute(name)
