"""Package metadata - works in both development and production."""

from pathlib import Path
from typing import Optional

from orb.infrastructure.logging.logger import get_logger

logger = get_logger(__name__)


def _get_from_project_yml() -> Optional[dict]:
    """Try to read from .project.yml (development mode)."""
    try:
        import yaml

        project_root = Path(__file__).parent.parent
        project_file = project_root / ".project.yml"
        if project_file.exists():
            with open(project_file) as f:
                return yaml.safe_load(f)  # type: ignore[no-any-return]
    except Exception as e:
        logger.debug("Failed to read project.yml: %s", e)
    return None


def _get_from_package_metadata() -> Optional[dict]:
    """Try to read from package metadata (installed mode)."""
    try:
        from importlib.metadata import metadata, version

        meta = metadata("orb-py")
        return {
            "project": {
                "name": meta["Name"],
                "short_name": "orb",  # Not in package metadata, hardcode this one
                "version": version("orb-py"),
                "description": meta["Summary"],
                "author": meta.get("Author") or "",
                "email": meta.get("Author-email") or "",
                "license": meta.get("License") or "",
            },
            "repository": {
                "org": "finos",  # Not in package metadata
                "name": "open-resource-broker",  # Not in package metadata
                "registry": "ghcr.io",  # Not in package metadata
            },
        }
    except Exception as e:
        logger.debug("Failed to read package metadata: %s", e)
    return None


# Try development first, then production
config = _get_from_project_yml() or _get_from_package_metadata()

if not config:
    # Final fallback - used when both .project.yml and package metadata are unavailable
    # This occurs in scenarios like: missing .project.yml file, corrupted package installation,
    # missing dependencies (PyYAML), or constrained deployment environments
    config = {
        "project": {
            "name": "orb-py",
            "short_name": "orb",
            # PEP 440 compliant development version - prevents PyPI normalization from "0.1.0-dev" to "0.1.0.dev0"
            # CI builds will override this with dynamic versions like "0.1.0.dev20250822145030+abc1234"
            "version": "0.1.0.dev0",
            "description": "Open Resource Broker (ORB) — unified API for orchestrating and provisioning compute capacity",
            "author": "Open Resource Broker Maintainers",
            "email": "open-resource-broker-maintainers@lists.finos.org",
            "license": "Apache-2.0",
        },
        "repository": {
            "org": "finos",
            "name": "open-resource-broker",
            "registry": "ghcr.io",
        },
    }

# Canonical package root — all path references should use this instead of hardcoding "src/orb"
PACKAGE_ROOT = Path((config or {}).get("build", {}).get("package_root", "src/orb"))
PACKAGE_ROOT_STR = str(PACKAGE_ROOT)

# Export the same interface
PACKAGE_NAME = config["project"]["name"]
PACKAGE_NAME_SHORT = config["project"]["short_name"]
__version__ = config["project"]["version"]
VERSION = __version__
DESCRIPTION = config["project"]["description"]
AUTHOR = config["project"]["author"]
EMAIL = config["project"]["email"]

# Repository metadata
REPO_ORG = config["repository"]["org"]
REPO_NAME = config["repository"]["name"]
CONTAINER_REGISTRY = config["repository"].get("registry", "ghcr.io")

# Derived values
PACKAGE_NAME_PYTHON = PACKAGE_NAME.replace("-", "_")
REPO_URL = f"https://github.com/{REPO_ORG}/{REPO_NAME}"
REPO_ISSUES_URL = f"{REPO_URL}/issues"
DOCS_URL = f"https://{REPO_ORG}.github.io/{REPO_NAME}"
CONTAINER_IMAGE = PACKAGE_NAME
