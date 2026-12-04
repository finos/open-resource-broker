"""``orb providers scaffold`` writes a provider skeleton and refuses unsafe input."""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

import pytest

from orb.cli.args import build_parser
from orb.interface.provider_scaffold_handler import SCAFFOLD_FILES, handle_provider_scaffold


def _args(name: str, output_dir: Path) -> argparse.Namespace:
    return argparse.Namespace(provider_name=name, output_dir=str(output_dir))


def _tree(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


@pytest.mark.asyncio
async def test_scaffold_writes_expected_files_that_compile(tmp_path: Path) -> None:
    result = await handle_provider_scaffold(_args("demo", tmp_path))

    assert not result.get("error")
    assert (
        'demo = "orb.providers.demo.provider_plugin:DemoPlugin.register_plugin"'
        == (result["entry_point"])
    )
    written = sorted(
        str(p.relative_to(tmp_path / "demo")) for p in (tmp_path / "demo").rglob("*.py")
    )
    assert written == sorted(result["files"])
    assert len(written) == len(SCAFFOLD_FILES)
    for path in (tmp_path / "demo").rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"))
    assert "logging.getLogger" not in "".join(
        p.read_text(encoding="utf-8") for p in (tmp_path / "demo").rglob("*.py")
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["Demo", "1demo", "de-mo", "demo_", "a__b", "class", ""])
async def test_bad_name_is_rejected_and_nothing_written(tmp_path: Path, name: str) -> None:
    result = await handle_provider_scaffold(_args(name, tmp_path))

    assert result["error"] is True
    assert result["exit_code"] == 1
    assert _tree(tmp_path) == []


@pytest.mark.asyncio
async def test_existing_target_is_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "keep.txt").write_text("keep")

    result = await handle_provider_scaffold(_args("demo", tmp_path))

    assert result["exit_code"] == 1
    assert _tree(tmp_path) == ["demo", "demo/keep.txt"]


@pytest.mark.asyncio
async def test_missing_output_dir_is_reported(tmp_path: Path) -> None:
    result = await handle_provider_scaffold(_args("demo", tmp_path / "nope"))

    assert result["exit_code"] == 1


def test_scaffold_command_parses() -> None:
    args = build_parser()[0].parse_args(["providers", "scaffold", "demo", "--output-dir", "x"])

    assert (args.resource, args.action) == ("providers", "scaffold")
    assert (args.provider_name, args.output_dir) == ("demo", "x")
