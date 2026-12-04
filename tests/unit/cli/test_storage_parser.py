"""Parser behaviour of the ``orb storage`` backup, restore, wipe and compact actions."""

from __future__ import annotations

import pytest

from orb.cli.args import build_parser


def _parse(*argv: str):
    parser, _ = build_parser()
    return parser.parse_args(["storage", *argv])


@pytest.mark.unit
class TestStorageActionParsing:
    def test_backup_requires_output(self, capsys) -> None:
        with pytest.raises(SystemExit):
            _parse("backup")
        assert _parse("backup", "--output", "b.json").output == "b.json"

    def test_restore_takes_a_file_and_confirmation_flags(self) -> None:
        dry = _parse("restore", "b.json")
        assert (dry.file, dry.yes, dry.force) == ("b.json", False, False)
        assert _parse("restore", "b.json", "--yes").yes is True
        assert _parse("restore", "b.json", "-y").yes is True
        assert _parse("restore", "b.json", "--force").force is True

    def test_restore_requires_a_file(self) -> None:
        with pytest.raises(SystemExit):
            _parse("restore")

    def test_wipe_confirmation_flags(self) -> None:
        dry = _parse("wipe")
        assert (dry.yes, dry.force) == (False, False)
        assert _parse("wipe", "--yes").yes is True
        assert _parse("wipe", "--force").force is True

    def test_compact_takes_no_confirmation(self) -> None:
        assert _parse("compact").action == "compact"
        with pytest.raises(SystemExit):
            _parse("compact", "--yes")
