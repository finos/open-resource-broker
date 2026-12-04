"""Every name the admin router takes from the init handler modules exists there."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

import orb.api.routers.admin as admin


@pytest.mark.unit
def test_names_imported_from_init_modules_exist() -> None:
    tree = ast.parse(Path(admin.__file__).read_text(encoding="utf-8"))
    imported = [
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module
        and node.module.startswith("orb.interface.init_")
        for alias in node.names
    ]

    assert imported, "the admin router no longer imports from the init modules"
    for module, name in imported:
        assert hasattr(importlib.import_module(module), name), f"{module}.{name}"
