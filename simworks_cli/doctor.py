"""Environment / path diagnostics without requiring a long-lived GUI session."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional

from simworks_cli.bootstrap import ensure_product, resolve_paths
from simworks_cli.config import ENV_HOME, get_product
from simworks_cli.products import MODULE_FILE, MODULE_NAME, Product


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


@dataclass
class DoctorReport:
    product: Product
    checks: List[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.checks)


def run_doctor(
    product: Optional[str] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
    *,
    probe_session: bool = False,
    hide: bool = True,
) -> DoctorReport:
    prod = get_product(product)
    report = DoctorReport(product=prod)

    try:
        resolved_prod, api, home = resolve_paths(product, cli_home, cli_python_api)
        report.checks.append(
            Check(
                "resolve_paths",
                True,
                f"product={resolved_prod} home={home} api={api}",
            )
        )
    except Exception as exc:  # noqa: BLE001
        report.checks.append(Check("resolve_paths", False, str(exc)))
        return report

    module = MODULE_FILE[prod]
    module_path = api / module
    report.checks.append(
        Check(
            "api_module_file",
            module_path.is_file(),
            str(module_path) if module_path.is_file() else f"missing {module} under {api}",
        )
    )

    bin_dir = _expected_bin_dir(home)
    report.checks.append(
        Check(
            "bin_dir",
            bin_dir.is_dir(),
            str(bin_dir) if bin_dir.is_dir() else f"missing bin under {home}",
        )
    )

    try:
        api_module, entry_cls, _ = ensure_product(
            product=prod, cli_home=str(home), cli_python_api=str(api)
        )
        report.checks.append(
            Check(
                "import_api",
                True,
                f"import {MODULE_NAME[prod]} OK; entry={entry_cls.__name__}",
            )
        )
    except Exception as exc:  # noqa: BLE001
        report.checks.append(Check("import_api", False, str(exc)))
        return report

    report.checks.append(Check("native_lib", *_probe_native_lib(api_module, home)))
    report.checks.append(
        Check(
            "SIMWORKS_HOME",
            os.environ.get(ENV_HOME) == str(home),
            f"{ENV_HOME}={os.environ.get(ENV_HOME)!r}",
        )
    )

    if probe_session:
        try:
            session = entry_cls(hide=hide, args={})
            try:
                names = [
                    name
                    for name in ("loadproject", "saveproject", "run", "addrect")
                    if callable(getattr(session, name, None))
                ]
                detail = (
                    f"session OK; sample commands: {', '.join(names) or '(none bound)'}"
                )
                report.checks.append(Check("session", True, detail))
            finally:
                session.close_session()
        except Exception as exc:  # noqa: BLE001
            report.checks.append(Check("session", False, str(exc)))

    report.checks.append(
        Check(
            "platform",
            True,
            f"{platform.system()} {platform.machine()} python={platform.python_version()}",
        )
    )
    return report


def _expected_bin_dir(home: Path) -> Path:
    if home.suffix == ".app":
        contents = home / "Contents"
        mac_bin = contents / "MacOS"
        return mac_bin if mac_bin.is_dir() else contents / "bin"
    return home / "bin"


def _probe_native_lib(api_module: Any, home: Path) -> tuple[bool, str]:
    resolve = getattr(api_module, "_resolve_product_dirs", None)
    if callable(resolve):
        try:
            bin_dir, lib_dir, lib_name = resolve()
        except Exception as exc:  # noqa: BLE001
            return False, f"_resolve_product_dirs failed: {exc}"
        if lib_name and os.path.isfile(lib_name):
            return True, f"{lib_name} (bin={bin_dir})"
        return False, f"native lib missing: {lib_name!r} (bin={bin_dir}, lib={lib_dir})"

    system = platform.system()
    if system == "Windows":
        candidates = [
            home / "bin" / "script_channel.dll",
            home / "lib" / "script_channel.dll",
        ]
    elif system == "Darwin":
        contents = home / "Contents" if home.suffix == ".app" else home
        candidates = [
            contents / "Frameworks" / "libscript_channel.dylib",
            contents / "lib" / "libscript_channel.dylib",
            contents / "lib" / "libscript_channeld.dylib",
        ]
    else:
        candidates = [
            home / "lib" / "libscript_channel.so",
            home / "Frameworks" / "libscript_channel.so",
        ]
    existing = [p for p in candidates if p.is_file()]
    if existing:
        return True, f"found {existing[0]}"
    return False, f"no native channel lib under {home}"
