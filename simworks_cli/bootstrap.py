"""Locate the product Python API and prepare ``import simworks`` / ``import interconnect``."""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from typing import Any, Optional, Tuple

from simworks_cli.config import (
    ENV_HOME,
    get_home,
    get_product,
    get_python_api,
)
from simworks_cli.products import ENTRY_CLASS, MODULE_FILE, MODULE_NAME, Product

_bootstrapped_for: Optional[str] = None


def _pycache_root() -> Path:
    """User-writable bytecode cache (never write ``__pycache__`` into a signed .app)."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "simworks" / "pycache"
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "simworks" / "pycache"
    return Path.home() / ".local" / "share" / "simworks" / "pycache"


def _redirect_pycache() -> None:
    """Send ``.pyc`` to Application Support (or platform equivalent).

    Importing ``simworks`` / ``interconnect`` from ``Something.app/Contents/api/python``
    would otherwise create ``__pycache__`` inside the bundle and break codesign /
    integrity (IG1401). ``sys.pycache_prefix`` applies to this process; the env var
    covers child daemons started later.
    """
    root = _pycache_root()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    prefix = str(root)
    os.environ["PYTHONPYCACHEPREFIX"] = prefix
    # Runtime switch (env alone is only read at interpreter start).
    sys.pycache_prefix = prefix


def _contents_root(home: Path) -> Path:
    if home.suffix == ".app" and (home / "Contents").is_dir():
        return home / "Contents"
    return home


def _is_python_api_dir(path: Path, product: Product) -> bool:
    return path.is_dir() and (path / MODULE_FILE[product]).is_file()


def _install_root_from_python_api(python_api: Path) -> Optional[Path]:
    if python_api.name.lower() == "python" and python_api.parent.name.lower() == "api":
        return python_api.parent.parent
    return None


def _candidate_python_api_from_home(home: Path, product: Product) -> Optional[Path]:
    from simworks_cli.config import _auto_python_api

    return _auto_python_api(home, product)


def resolve_paths(
    product: Optional[str] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
) -> Tuple[Product, Path, Path]:
    """Return ``(product, python_api_dir, install_root)``."""
    prod = get_product(product)

    python_api: Optional[Path] = None
    api_raw = get_python_api(prod, cli_python_api)
    if api_raw:
        python_api = Path(api_raw).expanduser().resolve()

    home: Optional[Path] = None
    home_raw = get_home(prod, cli_home)
    if home_raw:
        home = Path(home_raw).expanduser().resolve()

    if python_api is None and home is not None:
        python_api = _candidate_python_api_from_home(home, prod)

    if home is None and python_api is not None:
        inferred = _install_root_from_python_api(python_api)
        if inferred is not None:
            home = inferred

    module = MODULE_FILE[prod]
    if python_api is None or not _is_python_api_dir(python_api, prod):
        raise FileNotFoundError(
            f"Cannot locate {prod} Python API ({module}).\n"
            f"  simworks-cli --product {prod} config set-python-api <api/python>\n"
            f"Examples:\n"
            f"  macOS fd:     .../SimWorks FD Solutions.app/Contents/api/python\n"
            f"  Windows fd:   C:\\Program Files\\SimWorks\\SimWorks FD Solutions*\\api\\python\n"
            f"  develop:      .../fdsolutions-python  or  .../interconnect-python"
        )

    if home is None:
        raise FileNotFoundError(
            f"Cannot locate {prod} install root for native libraries.\n"
            f"  simworks-cli --product {prod} config set-home <install-root>\n"
            f"Examples:\n"
            f"  macOS:   /Applications/SimWorks FD Solutions.app\n"
            f"  Windows: C:\\Program Files\\SimWorks\\SimWorks FD Solutions beta"
        )

    return prod, python_api, home


def bootstrap(
    product: Optional[str] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
) -> Tuple[Product, Path, Path]:
    """Put the product API on ``sys.path`` and set ``SIMWORKS_HOME``."""
    global _bootstrapped_for
    prod, python_api, home = resolve_paths(
        product=product, cli_home=cli_home, cli_python_api=cli_python_api
    )

    # Before importing API modules that may live inside a signed .app.
    _redirect_pycache()

    # Group/individual BitAnswer state under ~/BitAnswer needs write access;
    # sandboxed agents often cannot write there — mirror + set env for FD.
    from simworks_cli.bitanswer import prepare_bitanswer_root

    prepare_bitanswer_root()

    api_str = str(python_api)
    if api_str not in sys.path:
        sys.path.insert(0, api_str)

    # Product APIs resolve native libs via SIMWORKS_HOME when set.
    os.environ[ENV_HOME] = str(home)

    if sys.platform == "win32":
        contents = _contents_root(home)
        for dll_dir in (contents / "bin", home / "bin"):
            if dll_dir.is_dir() and hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(dll_dir))
                break

    _bootstrapped_for = prod
    return prod, python_api, home


def ensure_product(
    product: Optional[str] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
) -> Tuple[Any, Any, Product]:
    """Bootstrap and return ``(api_module, entry_class, product)``."""
    prod = get_product(product)
    if _bootstrapped_for != prod:
        bootstrap(product=prod, cli_home=cli_home, cli_python_api=cli_python_api)

    module_name = MODULE_NAME[prod]
    try:
        api_module = importlib.import_module(module_name)
    except Exception as exc:
        raise ImportError(
            f"Failed to import {module_name} for product={prod!r}. "
            "Check set-home / set-python-api."
        ) from exc

    entry_name = ENTRY_CLASS[prod]
    entry_cls = getattr(api_module, entry_name, None)
    if entry_cls is None:
        raise AttributeError(f"{module_name} has no class {entry_name}")
    return api_module, entry_cls, prod
