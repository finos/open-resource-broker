"""Source conventions that were cleaned up and must stay clean."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[3] / "src" / "orb"
_FILES = [p for p in sorted(_SRC.rglob("*.py")) if "k8s_legacy" not in p.parts]
_SUFFIXED_CLASS = re.compile(r"^class \w+(Impl|Interface)\b", re.MULTILINE)
_INTERFACE_ALIAS = re.compile(r"\bas \w+Interface\b")
_BANNER = re.compile(r"^\s*# ={5,}", re.MULTILINE)


def _offenders(pattern: re.Pattern[str]) -> list[str]:
    return [
        str(p.relative_to(_SRC)) for p in _FILES if pattern.search(p.read_text(encoding="utf-8"))
    ]


@pytest.mark.unit
@pytest.mark.architecture
def test_no_class_is_named_with_an_impl_or_interface_suffix() -> None:
    assert _offenders(_SUFFIXED_CLASS) == []


@pytest.mark.unit
@pytest.mark.architecture
def test_no_import_is_aliased_to_an_interface_name() -> None:
    assert _offenders(_INTERFACE_ALIAS) == []


@pytest.mark.unit
@pytest.mark.architecture
def test_no_comment_banners() -> None:
    assert _offenders(_BANNER) == []
