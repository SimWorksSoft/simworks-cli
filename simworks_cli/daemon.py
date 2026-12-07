"""Background process that holds a live product session for attach/exec."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import traceback
from typing import Any, Optional

from simworks_cli.config import CONFIG_DIR, get_product
from simworks_cli.runtime import _WRAPPER_METHODS, clear_state, state_path
from simworks_cli.util import to_jsonable


def _write_state(product: str, host: str, port: int, hide: bool) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": os.getpid(),
        "host": host,
        "port": port,
        "product": product,
        "hide": hide,
        "ready": True,
    }
    state_path(product).write_text(  # type: ignore[arg-type]
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


def _list_commands(session: Any) -> list[str]:
    names: list[str] = []
    for name in dir(session):
        if name.startswith("_") or name in _WRAPPER_METHODS:
            continue
        attr = getattr(session, name, None)
        if callable(attr):
            names.append(name)
    return sorted(set(names))


def _handle(session: Any, req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op")
    try:
        if op == "ping":
            return {"ok": True, "result": "pong"}
        if op == "shutdown":
            return {"ok": True, "result": "bye", "shutdown": True}
        if op == "eval":
            session.eval(str(req.get("script") or ""))
            return {"ok": True, "result": None}
        if op == "getv":
            return {"ok": True, "result": to_jsonable(session.getv(str(req["name"])))}
        if op == "putv":
            session.putv(str(req["name"]), req.get("value"))
            return {"ok": True, "result": None}
        if op == "dir":
            return {"ok": True, "result": _list_commands(session)}
        if op == "invoke":
            name = str(req["name"])
            method = getattr(session, name, None)
            if method is None or not callable(method):
                raise AttributeError(f"unknown CAD command: {name}")
            result = method(*list(req.get("args") or []))
            return {"ok": True, "result": to_jsonable(result)}
        if op == "dataset":
            kind = str(req.get("kind") or "")
            var_name = str(req["var"])
            name = req.get("name")
            ds = session.getv(var_name)
            if kind == "parameter":
                result = ds.getparameter() if name is None else ds.getparameter(name)
            elif kind == "attribute":
                result = ds.getattribute() if name is None else ds.getattribute(name)
            else:
                raise ValueError("dataset kind must be parameter|attribute")
            return {"ok": True, "result": to_jsonable(result)}
        raise ValueError(f"unknown op: {op!r}")
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "trace": traceback.format_exc(),
        }


def serve(
    product: str,
    port: int,
    *,
    hide: bool = True,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
) -> int:
    from simworks_cli.session import open_session

    prod = get_product(product)
    host = "127.0.0.1"
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen(8)

    with open_session(
        product=prod,
        hide=hide,
        cli_home=cli_home,
        cli_python_api=cli_python_api,
    ) as session:
        _write_state(prod, host, port, hide)
        try:
            while True:
                conn, _addr = server.accept()
                with conn:
                    raw = b""
                    while True:
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        raw += chunk
                        if b"\n" in raw:
                            break
                    if not raw.strip():
                        continue
                    try:
                        req = json.loads(raw.decode("utf-8").strip().splitlines()[0])
                    except json.JSONDecodeError as exc:
                        resp = {"ok": False, "error": f"bad json: {exc}"}
                        conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
                        continue
                    if not isinstance(req, dict):
                        resp = {"ok": False, "error": "request must be a JSON object"}
                        conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
                        continue
                    resp = _handle(session, req)
                    conn.sendall(
                        (json.dumps(resp, ensure_ascii=False, default=str) + "\n").encode(
                            "utf-8"
                        )
                    )
                    if resp.get("shutdown"):
                        break
        finally:
            clear_state(prod)
            server.close()
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="simworks-cli-daemon")
    parser.add_argument("--product", default="fd")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--hide", action="store_true", default=False)
    parser.add_argument("--home", default=None)
    parser.add_argument("--python-api", default=None)
    args = parser.parse_args(argv)
    try:
        return serve(
            args.product,
            args.port,
            hide=args.hide,
            cli_home=args.home,
            cli_python_api=args.python_api,
        )
    except Exception:  # noqa: BLE001
        traceback.print_exc(file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
