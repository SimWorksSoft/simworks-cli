"""Product session helpers (FD Solutions / Interconnect)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Optional


def build_session_args(
    host: Optional[str] = None,
    port: Optional[int] = None,
) -> dict:
    """Build kwargs for product entry classes (``FD`` / ``Interconnect``)."""
    args: dict = {}
    if host:
        args["hostname"] = host
        if port is not None:
            args["port"] = port
    elif port is not None:
        raise ValueError("--port requires --host for remote mode")
    return args


@contextmanager
def open_session(
    product: Optional[str] = None,
    hide: bool = False,
    host: Optional[str] = None,
    port: Optional[int] = None,
    cli_home: Optional[str] = None,
    cli_python_api: Optional[str] = None,
) -> Iterator[Any]:
    """Bootstrap the selected product API and open a session."""
    from simworks_cli.bootstrap import ensure_product

    _api, entry_cls, _prod = ensure_product(
        product=product,
        cli_home=cli_home,
        cli_python_api=cli_python_api,
    )
    args = build_session_args(host=host, port=port)
    session = entry_cls(hide=hide, args=args)
    try:
        yield session
    finally:
        session.close_session()


# Back-compat name
open_fd = open_session
