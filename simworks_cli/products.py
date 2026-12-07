"""Supported SimWorks products for the shared CLI."""

from __future__ import annotations

from typing import Literal

Product = Literal["fd", "interconnect"]

PRODUCTS: tuple[str, ...] = ("fd", "interconnect")

# Module file expected under python_api directory.
MODULE_FILE = {
    "fd": "simworks.py",
    "interconnect": "interconnect.py",
}

# import name / entry class
MODULE_NAME = {
    "fd": "simworks",
    "interconnect": "interconnect",
}

ENTRY_CLASS = {
    "fd": "FD",
    "interconnect": "Interconnect",
}

DEFAULT_PRODUCT: Product = "fd"
