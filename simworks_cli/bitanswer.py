"""BitAnswer license data directory helpers for sandboxed / read-only homes."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Iterable, List, Optional

ENV_BITANSWER_ROOT = "SIMWORKS_BITANSWER_ROOT"
ENV_BITANSWER_ROOT_ALT = "BITANSWER_ROOT"


def _default_bitanswer_home() -> Path:
    """Default BitAnswer *data* directory (``~/BitAnswer``)."""
    return Path.home() / "BitAnswer"


def _path_is_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".simworks_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _app_support_root() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "simworks"
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "simworks"
    return Path.home() / ".local" / "share" / "simworks"


def _env_dir(key: str) -> Optional[Path]:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    return path if path.is_dir() else None


def _candidate_roots() -> List[Path]:
    """Possible ``Bit_SetRootPath`` roots (parent of ``BitAnswer``), best first.

    BitAnswer creates ``<root>/BitAnswer/...``. Normal default is ``$HOME``.
    Sandboxes often block ``$HOME``; prefer workspace / agent store / tmp.
    """
    out: List[Path] = []

    def add(path: Optional[Path]) -> None:
        if path is None:
            return
        resolved = path.expanduser()
        if resolved not in out:
            out.append(resolved)

    # Home-adjacent (when only ~/BitAnswer is broken, home still writable).
    add(Path.home() / ".simworks")
    add(_app_support_root())

    for key in (
        "CURSOR_PROJECT_DIR",
        "CURSOR_WORKSPACE_ROOT",
        "SIMWORKS_WORKSPACE",
        "PWD",
    ):
        base = _env_dir(key)
        if base is not None:
            add(base / ".simworks")

    agent_store = _env_dir("CURSOR_AGENT_STORE_FILES_DIR")
    if agent_store is not None:
        add(agent_store / "simworks")

    add(Path.cwd() / ".simworks")

    # Sandbox tmp is often writable when $HOME is not (Cursor / Codex).
    tmp = os.environ.get("TMPDIR") or os.environ.get("TMP") or tempfile.gettempdir()
    add(Path(tmp) / "simworks-bitanswer")

    add(Path.home() / ".cache" / "simworks")
    return out


def _pick_writable_root(candidates: Iterable[Path]) -> Optional[Path]:
    for root in candidates:
        if _path_is_writable(root):
            return root
    return None


def _seed_from_home(dest_bitanswer: Path, source_bitanswer: Path) -> None:
    """Copy ``~/BitAnswer`` -> ``<root>/BitAnswer`` when destination is empty."""
    if not source_bitanswer.is_dir():
        dest_bitanswer.mkdir(parents=True, exist_ok=True)
        return
    if dest_bitanswer.is_dir() and any(dest_bitanswer.iterdir()):
        return
    dest_bitanswer.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_bitanswer, dest_bitanswer, dirs_exist_ok=True)


def prepare_bitanswer_root() -> Optional[Path]:
    """Ensure BitAnswer can write license state; set ``SIMWORKS_BITANSWER_ROOT``.

    When ``~/BitAnswer`` is not writable (typical agent sandbox), mirror into a
    writable ``<root>/BitAnswer`` and set env to ``<root>`` for licensemanager
    ``Bit_SetRootPath``.

    Returns the ``Bit_SetRootPath`` root (parent of ``BitAnswer``), or ``None``
    when the default home path is fine.
    """
    existing = os.environ.get(ENV_BITANSWER_ROOT) or os.environ.get(ENV_BITANSWER_ROOT_ALT)
    if existing and existing.strip():
        root = Path(existing).expanduser()
        # Allow either parent root or a path ending in BitAnswer.
        if root.name == "BitAnswer":
            bitanswer_dir = root
            root = root.parent
        else:
            bitanswer_dir = root / "BitAnswer"
        if not _path_is_writable(root):
            raise PermissionError(
                f"{ENV_BITANSWER_ROOT}={existing} is not writable; "
                "pick a path inside the agent workspace (parent of BitAnswer)."
            )
        bitanswer_dir.mkdir(parents=True, exist_ok=True)
        os.environ[ENV_BITANSWER_ROOT] = str(root)
        return root

    home = _default_bitanswer_home()
    if _path_is_writable(home):
        return None

    root = _pick_writable_root(_candidate_roots())
    if root is None:
        raise PermissionError(
            "~/BitAnswer is not writable (sandbox?) and no fallback directory "
            f"is writable either. cd into a project workspace, set "
            f"{ENV_BITANSWER_ROOT} to a writable path, or run the CLI outside "
            "the sandbox."
        )
    _seed_from_home(root / "BitAnswer", home)
    os.environ[ENV_BITANSWER_ROOT] = str(root)
    return root
