"""Make the release scripts importable by name for the tests in this directory."""

import sys
from pathlib import Path

_RELEASE_TOOLS = str(Path(__file__).resolve().parents[3] / "dev-tools" / "release")
if _RELEASE_TOOLS not in sys.path:
    sys.path.insert(0, _RELEASE_TOOLS)
