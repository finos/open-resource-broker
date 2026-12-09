"""The AWS mocked tests share one logger, config port, client builder and request builder.

Local copies drift from tests/providers/aws/conftest.py, so a fix to the shared
helper silently misses them.
"""

import ast
from pathlib import Path

MOCKED = Path(__file__).resolve().parent
PREFIXES = (
    "_make_logger",
    "_make_config_port",
    "_make_aws_client",
    "_make_moto_aws_client",
    "_make_cleanup_config_port",
    "_make_request",
)


def _defs(tree: ast.Module):
    return ast.walk(tree)


def test_mocked_tests_do_not_redefine_shared_helpers():
    offenders = []
    for path in sorted(MOCKED.glob("*.py")):
        if path.name == "conftest.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        offenders.extend(
            f"{path.name}:{n.lineno} {n.name}"
            for n in _defs(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name.startswith(PREFIXES)
        )
    assert not offenders, f"use the helpers in tests/providers/aws/conftest.py: {offenders}"
