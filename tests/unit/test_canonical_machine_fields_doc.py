"""The canonical machine field page must cite files and fields that exist."""

from __future__ import annotations

import re
from pathlib import Path

from orb.domain.machine.aggregate import Machine
from orb.infrastructure.scheduler.base.canonical_fields import CANONICAL_FIELDS

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs/root/architecture/canonical-machine-fields.md"
CITED_PATH = re.compile(r"`((?:src|tests)/[A-Za-z0-9_./<>-]+\.py)`")


def _cited_paths() -> list[str]:
    return sorted(set(CITED_PATH.findall(PAGE.read_text())))


def test_page_cites_paths() -> None:
    assert len(_cited_paths()) >= 8


def test_every_cited_file_exists() -> None:
    missing = []
    for cited in _cited_paths():
        if "<provider>" in cited:
            matches = list(ROOT.glob(cited.replace("<provider>", "*")))
            if not matches:
                missing.append(cited)
        elif not (ROOT / cited).is_file():
            missing.append(cited)
    assert not missing


def test_machine_record_vocabulary_names_real_fields() -> None:
    section = PAGE.read_text().split("### Machine-record vocabulary")[1].split("###")[0]
    rows = re.findall(r"^\| [^|]+ \| `([a-z_]+)` \|", section, re.MULTILINE)
    assert rows
    assert [r for r in rows if r not in Machine.model_fields] == []


def test_canonical_names_match_table() -> None:
    assert "### Canonical names" in PAGE.read_text()
    section = PAGE.read_text().split("### Canonical names")[1].split("###")[0]
    rows = re.findall(r"^\| [^|]+ \| `([a-z_]+)`", section, re.MULTILINE)
    assert set(rows) == set(CANONICAL_FIELDS.values())
