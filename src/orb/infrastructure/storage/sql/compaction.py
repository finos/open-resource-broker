"""Database compaction (VACUUM) for the SQL storage backend."""

import os
from typing import Any, Optional

from sqlalchemy.engine import Engine

from orb.infrastructure.storage.exceptions import StorageError


def compact_database(engine: Engine) -> Optional[dict[str, Any]]:
    """VACUUM the whole database; ``None`` on dialects other than SQLite and PostgreSQL."""
    dialect = engine.url.get_dialect().name
    if dialect not in ("sqlite", "postgresql"):
        return None

    def size(conn: Any) -> Optional[int]:
        """Return the database size in bytes, or None when unsupported."""
        if dialect == "postgresql":
            return int(conn.exec_driver_sql("SELECT pg_database_size(current_database())").scalar())
        path = engine.url.database
        return os.path.getsize(path) if path and path != ":memory:" else None

    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            before = size(conn)
            conn.exec_driver_sql("VACUUM")
            after = size(conn)
    except Exception as e:
        raise StorageError(f"Failed to compact the database: {e}") from e
    return {"dialect": dialect, "bytes_before": before, "bytes_after": after}
