"""Path helpers that tolerate Windows quoting and slash styles."""

from __future__ import annotations

from pathlib import Path

from simworks_cli.config import normalize_path


def coerce_path(path: str | Path) -> Path:
    """Strip quotes / normalize slashes; do not require the path to exist."""
    text = str(path).strip().strip('"').strip("'")
    return Path(text).expanduser()


def optional_path(path: str | Path | None) -> str | None:
    """Normalize an existing path for CLI overrides; ``None`` stays ``None``."""
    if path is None:
        return None
    return str(normalize_path(path))


def require_dir(path: str | Path, *, label: str = "directory") -> Path:
    resolved = normalize_path(path)
    if not resolved.is_dir():
        raise NotADirectoryError(f"{label} is not a directory: {resolved}")
    return resolved


def require_file(path: str | Path, *, label: str = "file") -> Path:
    resolved = normalize_path(path)
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved
