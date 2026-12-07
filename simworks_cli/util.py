"""Value parsing and pretty-printing helpers for the CLI."""

from __future__ import annotations

import ast
import json
from typing import Any

import numpy as np


def parse_value(raw: str) -> Any:
    """Parse a CLI argument into a Python value.

    Order: JSON → Python literal → keep as string.
    """
    text = raw.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError):
        pass

    return text


def parse_args(raw_args: list[str]) -> list[Any]:
    return [parse_value(item) for item in raw_args]


def format_value(value: Any) -> str:
    """Render API values for terminal output."""
    if isinstance(value, np.ndarray):
        if value.dtype == object:
            return repr(value.tolist())
        with np.printoptions(threshold=100, edgeitems=5, linewidth=120):
            return str(value)
    if isinstance(value, (np.floating, np.integer, np.complexfloating)):
        return str(value.item())
    if isinstance(value, dict):
        try:
            return json.dumps(_to_jsonable(value), indent=2, ensure_ascii=False)
        except TypeError:
            return repr(value)
    if isinstance(value, (list, tuple)):
        try:
            return json.dumps(_to_jsonable(value), indent=2, ensure_ascii=False)
        except TypeError:
            return repr(value)
    return repr(value) if isinstance(value, str) else str(value)


def to_jsonable(value: Any) -> Any:
    """Convert API values into JSON-serializable structures."""
    return _to_jsonable(value)


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, np.complexfloating):
        return {"real": float(value.real), "imag": float(value.imag)}
    if isinstance(value, complex):
        return {"real": value.real, "imag": value.imag}
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    return value
