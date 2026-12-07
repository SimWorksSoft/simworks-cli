"""Persistent CLI configuration (per-product home + python API path)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Optional

from simworks_cli.products import DEFAULT_PRODUCT, MODULE_FILE, PRODUCTS, Product

ENV_HOME = "SIMWORKS_HOME"
ENV_PYTHON_API = "SIMWORKS_PYTHON_API"
ENV_PRODUCT = "SIMWORKS_PRODUCT"
ENV_FDSOLUTIONS_HOME = "FDSOLUTIONS_HOME"
ENV_FDSOLUTIONS_PYTHON_API = "FDSOLUTIONS_PYTHON_API"

CONFIG_DIR = Path.home() / ".config" / "simworks"
LEGACY_CONFIG_DIR = Path.home() / ".config" / "simworksfd"
CONFIG_FILE = CONFIG_DIR / "config.json"
LEGACY_CONFIG_FILE = LEGACY_CONFIG_DIR / "config.json"


def _ensure_config_migrated() -> Path:
    """Prefer ~/.config/simworks; copy once from legacy simworksfd when possible.

    Returns the config file path that should be read (new or legacy).
    """
    if CONFIG_FILE.is_file():
        return CONFIG_FILE
    if not LEGACY_CONFIG_FILE.is_file():
        return CONFIG_FILE
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LEGACY_CONFIG_FILE, CONFIG_FILE)
        legacy_history = LEGACY_CONFIG_DIR / "history"
        if legacy_history.is_file() and not (CONFIG_DIR / "history").is_file():
            shutil.copy2(legacy_history, CONFIG_DIR / "history")
        return CONFIG_FILE
    except OSError:
        # Fall back to reading legacy in place (e.g. restricted environments).
        return LEGACY_CONFIG_FILE


def config_path() -> Path:
    return _ensure_config_migrated()


def load_config() -> dict[str, Any]:
    path = _ensure_config_migrated()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return _migrate_config(data)


def _migrate_config(data: dict[str, Any]) -> dict[str, Any]:
    """Lift legacy flat home/python_api into products.fd."""
    if "products" not in data and ("home" in data or "python_api" in data):
        products = dict(data.get("products") or {})
        fd_prof = dict(products.get("fd") or {})
        if "home" in data and "home" not in fd_prof:
            fd_prof["home"] = data["home"]
        if "python_api" in data and "python_api" not in fd_prof:
            fd_prof["python_api"] = data["python_api"]
        products["fd"] = fd_prof
        data = {**data, "products": products}
        data.setdefault("product", DEFAULT_PRODUCT)
    return data


def save_config(data: dict[str, Any]) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        target = CONFIG_FILE
    except OSError:
        LEGACY_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        target = LEGACY_CONFIG_FILE
    target.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def normalize_path(path: str | Path) -> Path:
    # Strip quotes that PowerShell/cmd users often paste with the path.
    text = str(path).strip().strip('"').strip("'")
    # Accept forward slashes from docs / Git Bash on Windows.
    resolved = Path(text).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"path does not exist: {resolved}")
    return resolved


def normalize_product(product: Optional[str]) -> Product:
    if not product:
        return DEFAULT_PRODUCT
    value = str(product).strip().lower()
    aliases = {"fdsolutions": "fd", "fd_solutions": "fd", "ic": "interconnect"}
    value = aliases.get(value, value)
    if value not in PRODUCTS:
        raise ValueError(f"unsupported product {product!r}; choose from {PRODUCTS}")
    return value  # type: ignore[return-value]


def get_product(cli_product: Optional[str] = None) -> Product:
    if cli_product:
        return normalize_product(cli_product)
    env = os.environ.get(ENV_PRODUCT, "").strip()
    if env:
        return normalize_product(env)
    configured = load_config().get("product")
    if configured:
        return normalize_product(str(configured))
    return DEFAULT_PRODUCT


def set_product(product: str) -> Product:
    value = normalize_product(product)
    data = load_config()
    data["product"] = value
    save_config(data)
    os.environ[ENV_PRODUCT] = value
    return value


def _product_profile(product: Product) -> dict[str, Any]:
    products = load_config().get("products") or {}
    profile = products.get(product) or {}
    return profile if isinstance(profile, dict) else {}


def _save_product_profile(product: Product, profile: dict[str, Any]) -> None:
    data = load_config()
    products = dict(data.get("products") or {})
    products[product] = profile
    data["products"] = products
    # Keep legacy flat keys in sync for fd during transition.
    if product == "fd":
        if "home" in profile:
            data["home"] = profile["home"]
        if "python_api" in profile:
            data["python_api"] = profile["python_api"]
    save_config(data)


def get_home(product: Product, cli_home: Optional[str] = None) -> Optional[str]:
    if cli_home:
        return str(normalize_path(cli_home))
    if product == "fd":
        for key in (ENV_HOME, ENV_FDSOLUTIONS_HOME):
            env = os.environ.get(key, "").strip()
            if env:
                return str(Path(env).expanduser())
    else:
        env = os.environ.get(ENV_HOME, "").strip()
        if env:
            return str(Path(env).expanduser())
    profile = _product_profile(product)
    if profile.get("home"):
        return str(Path(str(profile["home"])).expanduser())
    # Legacy flat key fallback for fd
    if product == "fd":
        configured = load_config().get("home")
        if configured:
            return str(Path(str(configured)).expanduser())
    return None


def get_python_api(product: Product, cli_python_api: Optional[str] = None) -> Optional[str]:
    if cli_python_api:
        return str(normalize_path(cli_python_api))
    if product == "fd":
        for key in (ENV_PYTHON_API, ENV_FDSOLUTIONS_PYTHON_API):
            env = os.environ.get(key, "").strip()
            if env:
                return str(Path(env).expanduser())
    else:
        env = os.environ.get(ENV_PYTHON_API, "").strip()
        if env:
            return str(Path(env).expanduser())
    profile = _product_profile(product)
    if profile.get("python_api"):
        return str(Path(str(profile["python_api"])).expanduser())
    if product == "fd":
        configured = load_config().get("python_api")
        if configured:
            return str(Path(str(configured)).expanduser())
    return None


def _is_usable_python_api(path: Optional[str | Path], product: Product) -> bool:
    if not path:
        return False
    api = Path(str(path)).expanduser()
    try:
        api = api.resolve()
    except OSError:
        return False
    return api.is_dir() and (api / MODULE_FILE[product]).is_file()


def _auto_python_api(home: Path, product: Product) -> Optional[Path]:
    """Find ``api/python`` under an install root (macOS .app or Windows layout)."""
    module = MODULE_FILE[product]
    contents = home / "Contents" if home.suffix == ".app" else home
    candidates = [
        contents / "api" / "python",
        home / "api" / "python",
    ]
    # Windows often installs under e.g.
    #   C:\Program Files\SimWorks\SimWorks FD Solutions beta\
    # Users may set-home to the parent ``SimWorks`` folder.
    try:
        children = sorted(home.iterdir())
    except OSError:
        children = []
    for child in children:
        if child.is_dir():
            candidates.append(child / "api" / "python")
            if (child / "Contents").is_dir():
                candidates.append(child / "Contents" / "api" / "python")

    for candidate in candidates:
        if (candidate / module).is_file():
            return candidate.resolve()
    return None


def _prefer_install_root(home: Path, product: Product) -> Path:
    """If home is a vendor parent dir, prefer the child that contains the API."""
    module = MODULE_FILE[product]
    if (home / "api" / "python" / module).is_file():
        return home
    if home.suffix == ".app" and (home / "Contents" / "api" / "python" / module).is_file():
        return home
    try:
        children = sorted(p for p in home.iterdir() if p.is_dir())
    except OSError:
        return home
    matches = [
        child
        for child in children
        if (child / "api" / "python" / module).is_file()
        or (child / "Contents" / "api" / "python" / module).is_file()
    ]
    if len(matches) == 1:
        return matches[0].resolve()
    return home


def set_home(path: str | Path, product: Optional[str] = None) -> str:
    prod = normalize_product(product) if product else get_product()
    home_path = _prefer_install_root(normalize_path(path), prod)
    home = str(home_path)
    profile = _product_profile(prod)
    profile["home"] = home
    auto = _auto_python_api(home_path, prod)
    existing_api = profile.get("python_api")
    # Refresh python_api when missing or pointing at a dead/wrong path.
    if auto is not None and not _is_usable_python_api(existing_api, prod):
        profile["python_api"] = str(auto)
    elif auto is not None and existing_api:
        # If previous api is outside the new home tree, refresh it.
        try:
            existing = Path(str(existing_api)).resolve()
            if home_path.resolve() not in existing.parents and existing != home_path.resolve():
                profile["python_api"] = str(auto)
        except OSError:
            profile["python_api"] = str(auto)
    _save_product_profile(prod, profile)
    os.environ[ENV_HOME] = home
    if profile.get("python_api"):
        os.environ[ENV_PYTHON_API] = str(profile["python_api"])
        if prod == "fd":
            os.environ[ENV_FDSOLUTIONS_PYTHON_API] = str(profile["python_api"])
    return home


def set_python_api(path: str | Path, product: Optional[str] = None) -> str:
    prod = normalize_product(product) if product else get_product()
    api = normalize_path(path)
    module = MODULE_FILE[prod]
    if not (api / module).is_file():
        raise FileNotFoundError(f"{module} not found under: {api}")
    api_str = str(api)
    profile = _product_profile(prod)
    profile["python_api"] = api_str
    _save_product_profile(prod, profile)
    os.environ[ENV_PYTHON_API] = api_str
    if prod == "fd":
        os.environ[ENV_FDSOLUTIONS_PYTHON_API] = api_str
    return api_str


def clear_home(product: Optional[str] = None) -> None:
    prod = normalize_product(product) if product else get_product()
    profile = _product_profile(prod)
    profile.pop("home", None)
    _save_product_profile(prod, profile)
    if prod == get_product():
        os.environ.pop(ENV_HOME, None)


def clear_python_api(product: Optional[str] = None) -> None:
    prod = normalize_product(product) if product else get_product()
    profile = _product_profile(prod)
    profile.pop("python_api", None)
    _save_product_profile(prod, profile)
    if prod == get_product():
        os.environ.pop(ENV_PYTHON_API, None)
