"""Helpers for tests that read workflow files: loading, steps and a small expression evaluator."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
ACTIONS = ROOT / ".github" / "actions"


def load(path: Path) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text())
    # PyYAML reads the bare key `on` as boolean True.
    doc["on"] = doc.pop(True, doc.get("on"))
    return doc


def workflow(name: str) -> dict[str, Any]:
    return load(WORKFLOWS / name)


def all_workflows() -> dict[str, dict[str, Any]]:
    return {p.name: load(p) for p in sorted(WORKFLOWS.glob("*.yml"))}


def env_names(job: dict[str, Any]) -> set[str]:
    env = job.get("environment")
    if env is None:
        return set()
    return {env} if isinstance(env, str) else {env["name"]}


def needs(job: dict[str, Any]) -> set[str]:
    value = job.get("needs") or []
    return {value} if isinstance(value, str) else set(value)


def effective_permissions(wf: dict[str, Any], job: dict[str, Any]) -> dict[str, str]:
    perms = job.get("permissions", wf.get("permissions", {}))
    return perms if isinstance(perms, dict) else {}


def step_text(step: dict[str, Any]) -> str:
    return str(step.get("run", ""))


def job_text(job: dict[str, Any]) -> str:
    return "\n".join(step_text(s) for s in job.get("steps", []))


class _Ctx:
    """Attribute access over nested dicts; a missing key reads as an empty string, as in Actions."""

    def __init__(self, data: dict[str, Any] | None = None):
        self._data = data or {}

    def __getattr__(self, name: str) -> Any:
        return self[name]

    def __getitem__(self, name: str) -> Any:
        value = self._data.get(name, "")
        return _Ctx(value) if isinstance(value, dict) else value


def _format(template: str, *args: Any) -> str:
    return re.sub(r"\{(\d+)\}", lambda m: str(args[int(m.group(1))]), template)


def evaluate(expression: Any, **contexts: dict[str, Any]) -> Any:
    """Evaluate a GitHub expression against plain dict contexts (inputs, needs, github, env)."""
    if isinstance(expression, bool):
        return expression
    text = str(expression).strip()
    match = re.fullmatch(r"\$\{\{(.*)\}\}", text, re.S)
    if match and "${{" not in match.group(1):
        text = match.group(1).strip()
    elif "${{" in text:
        return re.sub(
            r"\$\{\{(.*?)\}\}", lambda m: str(evaluate(m.group(0), **contexts)), text, flags=re.S
        )
    parts = re.split(r"('(?:[^']|'')*')", text)
    for i in range(0, len(parts), 2):  # outside the quoted strings
        chunk = parts[i]
        chunk = re.sub(r"\btrue\b", "True", chunk)
        chunk = re.sub(r"\bfalse\b", "False", chunk)
        chunk = re.sub(r"\bnull\b", "None", chunk)
        chunk = chunk.replace("&&", " and ").replace("||", " or ")
        chunk = re.sub(r"!(?!=)", " not ", chunk)
        # `needs.release-pr.result`: a hyphenated name is an item, not a subtraction.
        parts[i] = re.sub(r"\.([A-Za-z_]\w*(?:-\w+)+)", r'["\1"]', chunk)
    text = "".join(parts)
    scope = {
        "format": _format,
        "always": lambda: True,
        "success": lambda: True,
        "failure": lambda: False,
        "cancelled": lambda: False,
        **{name: _Ctx(data) for name, data in contexts.items()},
    }
    for name in ("github", "inputs", "needs", "env"):
        scope.setdefault(name, _Ctx())
    return eval(text, {"__builtins__": {}}, scope)  # noqa: S307
