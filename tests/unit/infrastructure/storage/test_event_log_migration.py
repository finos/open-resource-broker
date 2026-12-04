"""The event_logs migration: one head, upgrade creates the table, downgrade drops it."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import alembic.command
import alembic.config
import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

import orb

INI = os.path.join(
    os.path.dirname(os.path.abspath(orb.__file__)),
    "infrastructure",
    "storage",
    "sql",
    "migrations",
    "alembic.ini",
)


@pytest.fixture(autouse=True)
def keep_logging_config():
    """alembic's env.py reconfigures logging and disables existing loggers."""
    loggers = [
        logger
        for logger in logging.root.manager.loggerDict.values()
        if isinstance(logger, logging.Logger)
    ]
    state = [(logger, logger.disabled, logger.level, logger.propagate) for logger in loggers]
    root_level, root_handlers = logging.root.level, list(logging.root.handlers)
    yield
    for logger, disabled, level, propagate in state:
        logger.disabled, logger.level, logger.propagate = disabled, level, propagate
    logging.root.setLevel(root_level)
    logging.root.handlers[:] = root_handlers


def test_alembic_has_a_single_head() -> None:
    heads = ScriptDirectory.from_config(alembic.config.Config(INI)).get_heads()

    assert len(heads) == 1


def test_upgrade_creates_and_downgrade_drops_event_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'orb.db'}"
    monkeypatch.setenv("ORB_SQL_URL", url)
    config = alembic.config.Config(INI)

    alembic.command.upgrade(config, "head")
    inspector = inspect(create_engine(url))
    assert "event_logs" in inspector.get_table_names()
    assert {i["name"] for i in inspector.get_indexes("event_logs")} == {
        "ix_event_logs_subject",
        "ix_event_logs_occurred_at",
    }

    alembic.command.downgrade(config, "b7d41c9e2a60")
    assert "event_logs" not in inspect(create_engine(url)).get_table_names()
