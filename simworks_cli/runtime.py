"""Ephemeral or attached (daemon) product sessions."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from simworks_cli.config import CONFIG_DIR, get_product
from simworks_cli.products import Product
from simworks_cli.util import to_jsonable

_WRAPPER_METHODS = frozenset(
    {
        "eval",
        "getv",
        "putv",
        "close_session",
        "get_path_separator",
    }
)


def state_path(product: Product) -> Path:
    return CONFIG_DIR / f"session-{product}.json"


def load_state(product: Product) -> Optional[dict[str, Any]]:
    env_port = os.environ.get("SIMWORKS_GUI_PORT", "").strip()
    if env_port.isdigit():
        return {
            "pid": os.getppid(),
            "host": "127.0.0.1",
            "port": int(env_port),
            "product": product,
            "hide": False,
            "ready": True,
        }
    path = state_path(product)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def clear_state(product: Product) -> None:
    path = state_path(product)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def is_attached(product: Optional[str] = None) -> bool:
    prod = get_product(product)
    state = load_state(prod)
    if not state:
        return False
    pid = int(state.get("pid") or 0)
    if not _pid_alive(pid):
        clear_state(prod)
        return False
    try:
        RemoteSession(state).ping()
        return True
    except Exception:  # noqa: BLE001
        return False


def session_info(product: Optional[str] = None) -> dict[str, Any]:
    prod = get_product(product)
    state = load_state(prod)
    attached = is_attached(prod)
    info: dict[str, Any] = {
        "product": prod,
        "attached": attached,
        "state_file": str(state_path(prod)),
    }
    if state:
        info.update(
            {
                "pid": state.get("pid"),
                "host": state.get("host"),
                "port": state.get("port"),
                "hide": state.get("hide"),
            }
        )
    return info


class RemoteSession:
    """Proxy that talks to an attached daemon over TCP."""

    def __init__(self, state: dict[str, Any]) -> None:
        self._host = str(state.get("host") or "127.0.0.1")
        self._port = int(state["port"])
        self.product = str(state.get("product") or "fd")

    def _rpc(self, payload: dict[str, Any]) -> Any:
        raw = json.dumps(payload, ensure_ascii=False, default=str) + "\n"
        with socket.create_connection((self._host, self._port), timeout=600) as sock:
            sock.sendall(raw.encode("utf-8"))
            chunks: list[bytes] = []
            while True:
                buf = sock.recv(65536)
                if not buf:
                    break
                chunks.append(buf)
        text = b"".join(chunks).decode("utf-8").strip()
        if not text:
            raise RuntimeError("empty response from attached session")
        # Daemon may emit one JSON object (possibly pretty); take last non-empty line
        # if multiple, else parse whole.
        line = text.splitlines()[-1]
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            data = json.loads(text)
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "attached session error")
        return data.get("result")

    def ping(self) -> Any:
        return self._rpc({"op": "ping"})

    def shutdown(self) -> Any:
        return self._rpc({"op": "shutdown"})

    def eval(self, script: str) -> Any:
        return self._rpc({"op": "eval", "script": script})

    def getv(self, name: str) -> Any:
        return self._rpc({"op": "getv", "name": name})

    def putv(self, name: str, value: Any) -> None:
        self._rpc({"op": "putv", "name": name, "value": to_jsonable(value)})

    def list_commands(self) -> list[str]:
        result = self._rpc({"op": "dir"})
        return list(result or [])

    def dataset_query(
        self, kind: str, var_name: str, name: Optional[str] = None
    ) -> Any:
        return self._rpc(
            {"op": "dataset", "kind": kind, "var": var_name, "name": name}
        )

    def close_session(self) -> None:
        # Attached sessions stay alive until detach.
        return None

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)

        def _method(*args: Any) -> Any:
            return self._rpc(
                {
                    "op": "invoke",
                    "name": name,
                    "args": [to_jsonable(a) for a in args],
                }
            )

        _method.__name__ = name
        return _method


def list_cad_commands(session: Any) -> list[str]:
    if isinstance(session, RemoteSession):
        return session.list_commands()
    names: list[str] = []
    for name in dir(session):
        if name.startswith("_") or name in _WRAPPER_METHODS:
            continue
        attr = getattr(session, name, None)
        if callable(attr):
            names.append(name)
    return sorted(set(names))


@contextmanager
def open_runtime_session(
    product: Optional[str] = None,
    hide: bool = False,
    host: Optional[str] = None,
    port: Optional[int] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
    *,
    prefer_attached: bool = True,
    force_ephemeral: bool = False,
) -> Iterator[Any]:
    """Yield an attached proxy when available, otherwise a fresh local session."""
    prod = get_product(product)
    gui_port = os.environ.get("SIMWORKS_GUI_PORT", "").strip()
    if gui_port.isdigit():
        # Running inside the live FD GUI: NEVER fall back to spawning a new FD process.
        remote = RemoteSession(
            {"pid": os.getppid(), "host": "127.0.0.1", "port": int(gui_port), "product": prod}
        )
        remote.ping()
        yield remote
        return

    if prefer_attached and not force_ephemeral and not host:
        state = load_state(prod)
        if state and _pid_alive(int(state.get("pid") or 0)):
            try:
                remote = RemoteSession(state)
                remote.ping()
                yield remote
                return
            except Exception:  # noqa: BLE001
                clear_state(prod)

    from simworks_cli.session import open_session

    with open_session(
        product=prod,
        hide=hide,
        host=host,
        port=port,
        cli_home=cli_home,
        cli_python_api=cli_python_api,
    ) as session:
        yield session


def attach_session(
    product: Optional[str] = None,
    hide: bool = True,
    host: Optional[str] = None,
    port: Optional[int] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
    *,
    timeout_s: float = 120.0,
) -> dict[str, Any]:
    """Start a background daemon that holds a live product session."""
    if host:
        raise ValueError("attach does not support --host remote mode yet")
    prod = get_product(product)
    if is_attached(prod):
        return session_info(prod)

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    # Bind ephemeral port in parent so child can inherit the chosen port.
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    listen_port = probe.getsockname()[1]
    probe.close()

    cmd = [
        sys.executable,
        "-m",
        "simworks_cli.daemon",
        "--product",
        prod,
        "--port",
        str(listen_port),
    ]
    if hide:
        cmd.append("--hide")
    if cli_home:
        cmd.extend(["--home", cli_home])
    if cli_python_api:
        cmd.extend(["--python-api", cli_python_api])

    # Detach from parent; child writes state file when ready.
    kwargs: dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
        "start_new_session": True,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]

    subprocess.Popen(cmd, **kwargs)

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if is_attached(prod):
            return session_info(prod)
        time.sleep(0.2)
    raise TimeoutError(
        f"timed out waiting for attached {prod} session on port {listen_port}"
    )


def detach_session(product: Optional[str] = None) -> bool:
    prod = get_product(product)
    state = load_state(prod)
    if not state:
        return False
    try:
        RemoteSession(state).shutdown()
    except Exception:  # noqa: BLE001
        pid = int(state.get("pid") or 0)
        if pid and _pid_alive(pid):
            try:
                os.kill(pid, 15)
            except OSError:
                pass
    clear_state(prod)
    return True
