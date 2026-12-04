"""compact_database VACUUMs SQLite/PostgreSQL and skips every other dialect."""

from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, text

from orb.infrastructure.storage.exceptions import StorageError
from orb.infrastructure.storage.sql.compaction import compact_database


def _mock_engine(dialect: str) -> MagicMock:
    engine = MagicMock()
    engine.url.get_dialect.return_value.name = dialect
    engine.url.database = None
    return engine


def test_unsupported_dialect_returns_none_without_connecting():
    engine = _mock_engine("mysql")

    assert compact_database(engine) is None
    engine.connect.assert_not_called()


def test_sqlite_file_is_compacted(tmp_path):
    db = tmp_path / "orb.db"
    engine = create_engine(f"sqlite:///{db}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE t (v TEXT)"))
        conn.execute(text("INSERT INTO t VALUES (:v)"), [{"v": "x" * 1000}] * 200)
        conn.execute(text("DELETE FROM t"))

    try:
        result = compact_database(engine)
    finally:
        engine.dispose()

    assert result is not None
    assert result["dialect"] == "sqlite"
    assert result["bytes_after"] == db.stat().st_size
    assert result["bytes_after"] < result["bytes_before"]


def test_vacuum_failure_is_wrapped_in_storage_error():
    engine = _mock_engine("sqlite")
    original = RuntimeError("disk I/O error")
    conn = engine.connect.return_value.execution_options.return_value.__enter__.return_value
    conn.exec_driver_sql.side_effect = original

    with pytest.raises(StorageError, match="Failed to compact the database") as excinfo:
        compact_database(engine)

    assert excinfo.value.__cause__ is original
