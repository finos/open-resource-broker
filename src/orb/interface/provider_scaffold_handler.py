"""Handler for ``orb providers scaffold``: write a provider package skeleton."""

import keyword
import re
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import Any

from orb.infrastructure.error.decorators import handle_interface_exceptions

_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
_DEFAULT_OUTPUT_DIR = Path("src") / "orb" / "providers"
_TEMPLATE_PACKAGE = "orb.providers.base.scaffold_templates"

# (template file, path inside the provider package); empty template = empty file.
SCAFFOLD_FILES: tuple[tuple[str, str], ...] = (
    ("", "__init__.py"),
    ("provider_plugin.py.tmpl", "provider_plugin.py"),
    ("registration.py.tmpl", "registration.py"),
    ("", "configuration/__init__.py"),
    ("config.py.tmpl", "configuration/config.py"),
    ("", "strategy/__init__.py"),
    ("strategy.py.tmpl", "strategy/${name}_provider_strategy.py"),
    ("", "cli/__init__.py"),
    ("cli_spec.py.tmpl", "cli/${name}_cli_spec.py"),
    ("defaults_loader.py.tmpl", "defaults_loader.py"),
    ("", "scheduler/__init__.py"),
    ("field_mapping.py.tmpl", "scheduler/hostfactory_field_mapping.py"),
    ("", "domain/__init__.py"),
    ("", "domain/template/__init__.py"),
    ("template_aggregate.py.tmpl", "domain/template/${name}_template_aggregate.py"),
    ("template_dto_config.py.tmpl", "domain/template/${name}_template_dto_config.py"),
)


def _error(message: str) -> dict[str, Any]:
    return {"error": True, "message": message, "exit_code": 1}


def _class_name(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))


def render_scaffold(name: str) -> dict[str, str]:
    """Return ``{path inside the package: file content}`` for provider ``name``."""
    values = {
        "name": name,
        "NAME": name.upper(),
        "Class": _class_name(name),
    }
    templates = files(_TEMPLATE_PACKAGE)
    return {
        Template(path).substitute(values): (
            Template(templates.joinpath(template).read_text(encoding="utf-8")).substitute(values)
            if template
            else ""
        )
        for template, path in SCAFFOLD_FILES
    }


@handle_interface_exceptions(context="provider_scaffold", interface_type="cli")
async def handle_provider_scaffold(args) -> dict[str, Any]:
    """Handle orb providers scaffold command."""
    name = getattr(args, "provider_name", None) or ""
    if not _NAME_PATTERN.match(name) or keyword.iskeyword(name):
        return _error(
            f"Invalid provider name '{name}': use lowercase letters, digits and single "
            "underscores, starting with a letter."
        )

    output_dir = Path(getattr(args, "output_dir", None) or _DEFAULT_OUTPUT_DIR)
    if not output_dir.is_dir():
        return _error(f"Output directory '{output_dir}' does not exist; pass --output-dir.")
    target = output_dir / name
    if target.exists():
        return _error(f"'{target}' already exists; nothing was written.")

    rendered = render_scaffold(name)
    for relative, content in rendered.items():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    plugin = _class_name(name) + "Plugin"
    return {
        "message": f"Created provider skeleton in {target}",
        "files": sorted(rendered),
        "entry_point": (
            f'{name} = "orb.providers.{name}.provider_plugin:{plugin}.register_plugin"'
        ),
        "next_steps": [
            'Add the entry_point line under [project.entry-points."orb.providers"] in pyproject.toml.',
            "Add the provider to KNOWN_PROVIDERS, MINIMAL_VALIDATOR_CONFIG and EXEMPT in "
            "tests/providers/contract/test_provider_conformance.py.",
            "Replace each NotImplementedError with the provider's cloud logic.",
        ],
    }
