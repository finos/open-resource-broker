"""Read the defaults file a provider ships inside its package."""

from __future__ import annotations

import json
from importlib.resources import files

from orb.infrastructure.logging.logger import get_logger


def load_bundled_defaults(package: str, filename: str) -> dict:
    """Return the parsed JSON file ``filename`` from ``package``.

    The file is optional: when it is missing or unreadable the error is logged
    and an empty dict is returned so callers can proceed without defaults.
    """
    try:
        return json.loads(files(package).joinpath(filename).read_text(encoding="utf-8"))
    except Exception as exc:
        get_logger(__name__).warning("Could not load %s from %s: %s", filename, package, exc)
        return {}
