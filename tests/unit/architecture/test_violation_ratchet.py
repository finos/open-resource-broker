"""Task 1748: Violation ratchet counter test.

Counts current violations for each boundary category and asserts the count
has not increased beyond the stored ceiling in violation_counts.json.

This allows incremental cleanup: as violations are fixed, update
violation_counts.json to the new (lower) count to lock in the improvement.
"""

from __future__ import annotations

import ast
import collections
import io
import json
import re
import tokenize
from pathlib import Path

import pytest

from tests.unit.architecture.conftest import (
    EXCEPTION_PATHS,
    SRC_ORB,
    collect_python_files,
    extract_imports,
)

_COUNTS_FILE = Path(__file__).parent / "violation_counts.json"

_TOP_PACKAGES = frozenset(
    [
        "domain",
        "application",
        "infrastructure",
        "interface",
        "api",
        "cli",
        "providers",
        "config",
        "mcp",
        "monitoring",
        "sdk",
    ]
)


def _load_ceilings() -> dict[str, int]:
    return json.loads(_COUNTS_FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Counters
# ---------------------------------------------------------------------------


def _count_domain_forbidden() -> int:
    forbidden = ("orb.infrastructure", "orb.providers", "orb.interface", "orb.api", "orb.cli")
    count = 0
    for f in collect_python_files(SRC_ORB / "domain"):
        for imp in extract_imports(f):
            if any(imp == p or imp.startswith(p + ".") for p in forbidden):
                count += 1
    return count


def _count_application_forbidden() -> int:
    forbidden = ("orb.infrastructure", "orb.providers", "orb.interface", "orb.api", "orb.cli")
    count = 0
    for f in collect_python_files(SRC_ORB / "application"):
        for imp in extract_imports(f):
            if any(imp == p or imp.startswith(p + ".") for p in forbidden):
                count += 1
    return count


def _count_provider_leaks() -> int:
    providers_dir = SRC_ORB / "providers"
    count = 0
    for f in collect_python_files(SRC_ORB):
        if f.is_relative_to(providers_dir) or str(f) in EXCEPTION_PATHS:
            continue
        for imp in extract_imports(f):
            if imp == "orb.providers" or imp.startswith("orb.providers."):
                count += 1
    return count


def _count_scheduler_leaks() -> int:
    scheduler_dir = SRC_ORB / "infrastructure" / "scheduler"
    keywords = ("apscheduler", "backgroundscheduler", "asyncioscheduler")
    count = 0
    for f in collect_python_files(SRC_ORB):
        if f.is_relative_to(scheduler_dir) or str(f) in EXCEPTION_PATHS:
            continue
        for imp in extract_imports(f):
            if any(kw in imp.lower() for kw in keywords):
                count += 1
    return count


def _count_storage_leaks() -> int:
    storage_dir = SRC_ORB / "infrastructure" / "storage"
    providers_dir = SRC_ORB / "providers"
    fragments = ("boto3.dynamodb", "boto3.resources", "botocore.exceptions", "sqlalchemy")
    count = 0
    for f in collect_python_files(SRC_ORB):
        if (
            f.is_relative_to(storage_dir)
            or f.is_relative_to(providers_dir)
            or str(f) in EXCEPTION_PATHS
        ):
            continue
        for imp in extract_imports(f):
            if any(imp == frag or imp.startswith(frag + ".") for frag in fragments):
                count += 1
    return count


def _count_interface_provider() -> int:
    iface_dirs = [SRC_ORB / "interface", SRC_ORB / "api", SRC_ORB / "cli"]
    count = 0
    for d in iface_dirs:
        for f in collect_python_files(d):
            for imp in extract_imports(f):
                if imp == "orb.providers" or imp.startswith("orb.providers."):
                    count += 1
    return count


def _count_cycles() -> int:
    graph: dict[str, set[str]] = collections.defaultdict(set)
    for f in collect_python_files(SRC_ORB):
        parts = f.relative_to(SRC_ORB).parts
        if not parts:
            continue
        src_pkg = parts[0]
        if src_pkg not in _TOP_PACKAGES:
            continue
        for imp in extract_imports(f):
            if imp.startswith("orb."):
                rest = imp[4:].split(".")[0]
                if rest in _TOP_PACKAGES and rest != src_pkg:
                    graph[src_pkg].add(rest)

    cycles: list[list[str]] = []
    visited: set[str] = set()
    rec_stack: set[str] = set()
    path: list[str] = []
    seen_keys: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        rec_stack.add(node)
        path.append(node)
        for neighbor in sorted(graph.get(node, [])):
            if neighbor not in visited:
                dfs(neighbor)
            elif neighbor in rec_stack:
                start = path.index(neighbor)
                cycle = path[start:] + [neighbor]
                key = tuple(sorted(set(cycle)))
                if key not in seen_keys:
                    seen_keys.add(key)
                    cycles.append(cycle)
        path.pop()
        rec_stack.discard(node)

    for node in sorted(graph.keys()):
        if node not in visited:
            dfs(node)
    return len(cycles)


def _count_cli_infrastructure() -> int:
    count = 0
    for f in collect_python_files(SRC_ORB / "cli"):
        for imp in extract_imports(f):
            if imp == "orb.infrastructure" or imp.startswith("orb.infrastructure."):
                count += 1
    return count


_LOCATOR_METHODS = frozenset({"get", "has", "get_optional"})
_LOCATOR_FUNCTIONS = frozenset({"get_container", "get_event_bus", "get_logger_port"})


def _is_container_expr(node: ast.expr) -> bool:
    """True for ``container``, ``self.container``, ``self._container`` and similar."""
    if isinstance(node, ast.Name):
        return node.id.lower().endswith("container")
    if isinstance(node, ast.Attribute):
        return node.attr.lower().endswith("container")
    return False


def _mentions_container_port(annotation: ast.expr | None) -> bool:
    if annotation is None:
        return False
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        return "ContainerPort" in annotation.value
    return any(
        (isinstance(n, ast.Name) and n.id == "ContainerPort")
        or (isinstance(n, ast.Attribute) and n.attr == "ContainerPort")
        for n in ast.walk(annotation)
    )


def _locator_sites_in_source(source: str) -> int:
    count = 0
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            if (
                isinstance(func, ast.Attribute)
                and func.attr in _LOCATOR_METHODS
                and _is_container_expr(func.value)
            ):
                count += 1
            elif isinstance(func, ast.Name) and func.id in _LOCATOR_FUNCTIONS:
                count += 1
        elif isinstance(node, ast.arg) and _mentions_container_port(node.annotation):
            count += 1
    return count


def _count_application_service_locators() -> int:
    """Count service-locator uses under ``application/``.

    Counted: ``<container>.get/has/get_optional(...)`` calls, calls to the
    ``get_container``/``get_event_bus``/``get_logger_port`` helpers, and any
    function parameter typed ``ContainerPort`` (constructor or module-level
    helper), which would let a container be passed through and defeat the
    call check.
    """
    count = 0
    for f in collect_python_files(SRC_ORB / "application"):
        try:
            count += _locator_sites_in_source(f.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
    return count


def _count_interface_service_locators() -> int:
    """Count service-locator uses under ``interface/`` (same rules as ``application/``)."""
    count = 0
    for f in collect_python_files(SRC_ORB / "interface"):
        try:
            count += _locator_sites_in_source(f.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
    return count


def _container_parameters_in_source(source: str) -> int:
    """Count parameters named ``*container`` (ignoring ``self``) in functions and lambdas."""
    return sum(
        1
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.arg)
        and node.arg != "self"
        and node.arg.lower().endswith("container")
    )


def _container_attribute_reads_in_source(source: str) -> int:
    """Count ``<x>._container`` reads outside ``self`` and ``getattr(x, "_container", ...)``."""
    count = 0
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "_container"
            and isinstance(node.ctx, ast.Load)
            and not (isinstance(node.value, ast.Name) and node.value.id == "self")
        ):
            count += 1
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "getattr"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "_container"
        ):
            count += 1
    return count


def _count_interface(counter) -> int:
    total = 0
    for f in collect_python_files(SRC_ORB / "interface"):
        try:
            total += counter(f.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
    return total


def _count_interface_container_parameters() -> int:
    """Count container-typed or container-named parameters under ``interface/``."""
    return _count_interface(_container_parameters_in_source)


def _count_interface_args_container_reads() -> int:
    """Count ``args._container`` style reads under ``interface/``."""
    return _count_interface(_container_attribute_reads_in_source)


_SUPPRESSION = re.compile(
    r"#\s*(?:type:\s*ignore|pyright:\s*ignore|noqa|nosec)\b"
    r"(?:\s*\[[^\]]*\]|\s*:\s*[A-Za-z]+\d+(?:\s*,\s*[A-Za-z]+\d+)*)?"
    r"(?P<rest>.*)$"
)


def _reasonless_suppressions_in_source(source: str) -> int:
    """Count suppression comments that carry no explanation.

    Only real comments are examined (``tokenize``), so strings that mention a
    directive do not count. A reason is any text left after the directive and
    its optional bracket or code list, ignoring separators.
    """
    count = 0
    # An untokenizable file raises, so a broken file cannot silently count as zero.
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        match = _SUPPRESSION.search(tok.string)
        if match and not match.group("rest").strip(" \t#-:;,\u2013\u2014"):
            count += 1
    return count


def _count_reasonless_suppressions() -> int:
    count = 0
    for f in collect_python_files(SRC_ORB):
        count += _reasonless_suppressions_in_source(f.read_text(encoding="utf-8"))
    return count


_PATCH_OK = re.compile(r"#\s*patch-ok:\s*\S")
_TESTS_ROOT = SRC_ORB.parents[1] / "tests"


def _module_level_names(dotted: str) -> frozenset[str] | None:
    """Functions and classes defined at module level in ``dotted``, or ``None`` if not a module."""
    base = SRC_ORB.parent.joinpath(*dotted.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            tree = ast.parse(candidate.read_text(encoding="utf-8"))
            return frozenset(
                node.name
                for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            )
    return None


def _patched_own_symbols_in_source(
    source: str, module_stem: str, names_of=_module_level_names
) -> int:
    """Count ``patch("orb.<...>.<module_stem>.<name>")`` where ``name`` is defined in that module.

    Patching a function or class of the module under test replaces the thing the
    test is meant to exercise. Collaborators imported into the module are not
    counted, and a ``# patch-ok: <reason>`` comment on the call's line opts a
    site out.
    """
    lines = source.splitlines()
    count = 0
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and node.args):
            continue
        func = node.func
        if not (
            (isinstance(func, ast.Name) and func.id == "patch")
            or (isinstance(func, ast.Attribute) and func.attr == "patch")
        ):
            continue
        target = node.args[0]
        if not (isinstance(target, ast.Constant) and isinstance(target.value, str)):
            continue
        parts = target.value.split(".")
        if len(parts) < 3 or parts[0] != "orb" or parts[-2] != module_stem:
            continue
        if _PATCH_OK.search(lines[node.lineno - 1]):
            continue
        defined = names_of(".".join(parts[:-1]))
        if defined is not None and parts[-1] in defined:
            count += 1
    return count


def _count_tests_patching_module_under_test() -> int:
    files = [
        *(_TESTS_ROOT / "unit").rglob("test_*.py"),
        *_TESTS_ROOT.glob("providers/*/unit/**/test_*.py"),
    ]
    return sum(
        _patched_own_symbols_in_source(f.read_text(encoding="utf-8"), f.stem.removeprefix("test_"))
        for f in files
    )


_STDLIB_LOGGER_EXEMPT = (
    SRC_ORB / "api",
    SRC_ORB / "cli",
    SRC_ORB / "infrastructure" / "logging",
    SRC_ORB / "k8s_legacy",
)


def _silent_broad_handlers(source: str) -> int:
    """Count ``except Exception``, ``except BaseException`` and bare ``except`` handlers
    whose body is only ``pass`` or ``continue``."""
    count = 0
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ExceptHandler):
            continue
        broad = node.type is None or (
            isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}
        )
        if broad and all(isinstance(stmt, (ast.Pass, ast.Continue)) for stmt in node.body):
            count += 1
    return count


def _count_silent_broad_handlers() -> int:
    """Count broad handlers that swallow an error without logging it.

    The remaining baseline sits in the configuration layer, which cannot import
    infrastructure logging.
    """
    total = 0
    for f in collect_python_files(SRC_ORB):
        if f.is_relative_to(SRC_ORB / "k8s_legacy"):
            continue
        try:
            total += _silent_broad_handlers(f.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
    return total


def _uses_stdlib_logging(source: str) -> bool:
    """True when *source* imports ``logging`` (at any depth) or calls ``getLogger``."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import) and any(a.name == "logging" for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == "logging":
            return True
        if isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Attribute) and func.attr == "getLogger") or (
                isinstance(func, ast.Name) and func.id == "getLogger"
            ):
                return True
    return False


def _count_stdlib_logger_files() -> int:
    """Count files that use the stdlib logger outside the logging boundary.

    Code should receive a ``LoggingPort`` rather than build its own logger.
    ``api/`` and ``cli/`` are process entry points, ``infrastructure/logging``
    implements the port, and ``k8s_legacy`` is maintenance-mode.
    """
    count = 0
    for f in collect_python_files(SRC_ORB):
        if any(f.is_relative_to(d) for d in _STDLIB_LOGGER_EXEMPT):
            continue
        try:
            if _uses_stdlib_logging(f.read_text(encoding="utf-8")):
                count += 1
        except (SyntaxError, UnicodeDecodeError):
            continue
    return count


# Modules that define or wire the composite stay on it by design.
_CONFIGURATION_PORT_EXEMPT = {
    "domain/base/ports/configuration_port.py",
    "domain/base/ports/__init__.py",
    "infrastructure/adapters/configuration_adapter.py",
    "bootstrap/port_registrations.py",
    "infrastructure/di/container.py",
}


def _references_configuration_port(tree: ast.AST) -> bool:
    """Whether a module names ``ConfigurationPort`` outside its docstrings.

    A name, attribute, import alias or string annotation equal to ``ConfigurationPort``
    counts; a docstring that merely mentions it does not.
    """
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    return any(
        (isinstance(n, ast.Name) and n.id == "ConfigurationPort")
        or (isinstance(n, ast.Attribute) and n.attr == "ConfigurationPort")
        or (isinstance(n, ast.alias) and n.name.split(".")[-1] == "ConfigurationPort")
        or (
            isinstance(n, ast.Constant)
            and n.value == "ConfigurationPort"
            and id(n) not in docstrings
        )
        for n in ast.walk(tree)
    )


def _count_configuration_port_consumers() -> int:
    """Count modules that still depend on the deprecated ``ConfigurationPort`` composite.

    Consumers depend on the narrow ports (ProviderConfigPort, ConfigSectionsPort,
    ConfigPathsPort, ConfigValuePort, ConfigLifecyclePort) for what they call.
    """
    count = 0
    for f in collect_python_files(SRC_ORB):
        if f.relative_to(SRC_ORB).as_posix() in _CONFIGURATION_PORT_EXEMPT:
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        if _references_configuration_port(tree):
            count += 1
    return count


# ---------------------------------------------------------------------------
# Ratchet tests
# ---------------------------------------------------------------------------

_COUNTERS = {
    "domain_forbidden_imports": _count_domain_forbidden,
    "application_forbidden_imports": _count_application_forbidden,
    "provider_leaks_non_di": _count_provider_leaks,
    "scheduler_leaks": _count_scheduler_leaks,
    "storage_leaks_non_storage": _count_storage_leaks,
    "interface_provider_direct_imports": _count_interface_provider,
    "circular_dependency_cycles": _count_cycles,
    "cli_infrastructure_direct_imports": _count_cli_infrastructure,
    "application_service_locator_sites": _count_application_service_locators,
    "stdlib_logger_files_outside_boundary": _count_stdlib_logger_files,
    "silent_broad_handlers": _count_silent_broad_handlers,
    "interface_service_locator_sites": _count_interface_service_locators,
    "interface_container_parameters": _count_interface_container_parameters,
    "interface_args_container_reads": _count_interface_args_container_reads,
    "reasonless_suppressions": _count_reasonless_suppressions,
    "tests_patching_module_under_test": _count_tests_patching_module_under_test,
    "configuration_port_consumers": _count_configuration_port_consumers,
}


@pytest.mark.parametrize("category", list(_COUNTERS.keys()))
@pytest.mark.unit
@pytest.mark.architecture
def test_violation_count_has_not_increased(category: str) -> None:
    """Violation count for *category* must not exceed the stored ceiling."""
    ceilings = _load_ceilings()
    ceiling = ceilings[category]
    current = _COUNTERS[category]()
    assert current <= ceiling, (
        f"Violation ratchet breached for '{category}': "
        f"current={current} > ceiling={ceiling}. "
        f"Fix the new violations or update violation_counts.json if this is intentional."
    )


@pytest.mark.unit
@pytest.mark.architecture
def test_service_locator_counter_detects_each_form() -> None:
    """The locator counter must see every form it is meant to ratchet."""
    source = """
from orb.domain.base.ports import ContainerPort


def _resolve(container: ContainerPort):
    return container.get(object)


class Handler:
    def __init__(self, container: "ContainerPort"):
        self._container = container

    def run(self):
        if self._container.has(int):
            return self._container.get(int)
        return get_container().get_optional(int)
"""
    # two ContainerPort params, get + has + get on containers, get_container call
    assert _locator_sites_in_source(source) == 6
    assert _locator_sites_in_source("def f(port):\n    return port.get(1)\n") == 0


@pytest.mark.unit
@pytest.mark.architecture
def test_container_parameter_counter_detects_each_form() -> None:
    """Parameters named ``*container`` count in functions, methods, keyword-only and lambdas."""
    source = """
def helper(console, container):
    return container


class Handler:
    def __init__(self, *, di_container, port):
        self._container = di_container

    def run(self, self_container=None):
        return lambda c, container: container
"""
    assert _container_parameters_in_source(source) == 4
    assert _container_parameters_in_source("def f(self, port):\n    return port\n") == 0


@pytest.mark.unit
@pytest.mark.architecture
def test_args_container_read_counter_detects_each_form() -> None:
    """``args._container`` reads and ``getattr(args, "_container")`` count; ``self`` and stores do not."""
    source = """
def a(args):
    container = args._container
    return getattr(args, "_container", None), getattr(args, "other", None)


class Handler:
    def run(self, args):
        self._container = args.container
        args._container = None
        return self._container
"""
    assert _container_attribute_reads_in_source(source) == 2


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "source",
    [
        "import logging\n",
        "from logging import getLogger\n",
        "x = getLogger('a')\n",
        "def f():\n    import logging as _l\n    return _l.getLogger('a')\n",
    ],
)
def test_stdlib_logger_counter_detects_each_form(source: str) -> None:
    assert _uses_stdlib_logging(source)


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "source",
    [
        "try:\n    f()\nexcept Exception:\n    pass\n",
        "try:\n    f()\nexcept BaseException:\n    pass\n",
        "try:\n    f()\nexcept:\n    pass\n",
        "for x in y:\n    try:\n        f()\n    except Exception:\n        continue\n",
    ],
)
def test_silent_broad_handler_counter_detects_each_form(source: str) -> None:
    assert _silent_broad_handlers(source) == 1


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "source",
    [
        "try:\n    f()\nexcept ValueError:\n    pass\n",
        "try:\n    f()\nexcept Exception:\n    log.debug('x')\n",
        "try:\n    f()\nexcept Exception:\n    raise\n",
    ],
)
def test_silent_broad_handler_counter_ignores_specific_or_logged_handlers(source: str) -> None:
    assert _silent_broad_handlers(source) == 0


@pytest.mark.unit
@pytest.mark.architecture
def test_stdlib_logger_counter_ignores_unrelated_source() -> None:
    assert not _uses_stdlib_logging("def f(logger):\n    logger.info('x')\n")


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        "x = 1  # type: ignore",
        "x = 1  # type: ignore[attr-defined]",
        "x = 1  # pyright: ignore",
        "x = 1  # pyright: ignore[reportGeneralTypeIssues]",
        "x = 1  # noqa",
        "x = 1  # noqa: E501",
        "x = 1  # noqa: E501, F401",
        "x = 1  # nosec",
        "x = 1  # nosec - ",
    ],
)
def test_reasonless_suppression_counter_detects_each_form(line: str) -> None:
    assert _reasonless_suppressions_in_source(line + "\n") == 1


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        "x = 1  # type: ignore[attr-defined]  # stub has no attribute",
        "x = 1  # noqa: E501 - long URL",
        "x = 1  # noqa: F401  re-exported for callers",
        "x = 1  # type: ignore  # third-party stubs are incomplete",
        "x = 'a  # noqa'",
        "x = 1  # an ordinary comment",
    ],
)
def test_reasonless_suppression_counter_ignores_explained_and_non_comments(line: str) -> None:
    assert _reasonless_suppressions_in_source(line + "\n") == 0


@pytest.mark.unit
@pytest.mark.architecture
def test_reasonless_suppression_counter_raises_on_untokenizable_source() -> None:
    with pytest.raises((tokenize.TokenError, IndentationError, SyntaxError)):
        _reasonless_suppressions_in_source("x = (1,\n")


_FAKE_MODULE_NAMES = {"orb.pkg.m": frozenset({"f", "Klass"})}


def _fake_names(dotted: str) -> frozenset[str] | None:
    return _FAKE_MODULE_NAMES.get(dotted)


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        'with patch("orb.pkg.m.f"):\n    pass',
        'with mock.patch("orb.pkg.m.Klass"):\n    pass',
        '@patch("orb.pkg.m.f")\ndef test_x(m):\n    pass',
    ],
)
def test_patch_own_module_counter_flags_functions_and_classes_of_the_module(line: str) -> None:
    assert _patched_own_symbols_in_source(line + "\n", "m", _fake_names) == 1


_INTERFACE_CONTAINER_KEYS = (
    "interface_service_locator_sites",
    "interface_container_parameters",
    "interface_args_container_reads",
)


@pytest.mark.unit
@pytest.mark.architecture
def test_interface_container_use_is_zero() -> None:
    """The interface layer takes no container: counted and recorded values are both zero."""
    ceilings = _load_ceilings()
    counted = {
        "interface_service_locator_sites": _count_interface_service_locators(),
        "interface_container_parameters": _count_interface_container_parameters(),
        "interface_args_container_reads": _count_interface_args_container_reads(),
    }
    assert counted == dict.fromkeys(_INTERFACE_CONTAINER_KEYS, 0)
    assert {key: ceilings[key] for key in _INTERFACE_CONTAINER_KEYS} == counted
    assert ceilings["cli_infrastructure_direct_imports"] == _count_cli_infrastructure() == 9


def _foreign_container_accesses(source: str) -> int:
    """Count ``<x>._container`` loads and stores and ``getattr/setattr(x, "_container")``.

    ``self._container`` is skipped. Unlike the ratchet reader above this also sees stores,
    so ``args._container = ...`` cannot come back unnoticed.
    """
    count = 0
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Attribute)
            and node.attr == "_container"
            and not (isinstance(node.value, ast.Name) and node.value.id == "self")
        ):
            count += 1
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"getattr", "setattr", "hasattr"}
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Constant)
            and node.args[1].value == "_container"
        ):
            count += 1
    return count


@pytest.mark.unit
@pytest.mark.architecture
def test_no_source_passes_a_container_through_args() -> None:
    files = [*collect_python_files(SRC_ORB / "interface"), SRC_ORB / "cli" / "router.py"]
    offenders = {
        str(f.relative_to(SRC_ORB)): n
        for f in files
        if (n := _foreign_container_accesses(f.read_text(encoding="utf-8")))
    }
    assert offenders == {}


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        "args._container = c",
        "x = args._container",
        "getattr(args, '_container', None)",
        "setattr(args, '_container', c)",
        "hasattr(args, '_container')",
    ],
)
def test_foreign_container_access_detector_sees_each_form(line: str) -> None:
    assert _foreign_container_accesses(line + "\n") == 1
    assert _foreign_container_accesses("self._container = c\n") == 0


# Receivers that own a real ``_container`` attribute: the SDK, Application and test classes.
_ALLOWED_CONTAINER_RECEIVER = re.compile(r"(self|sdk|handler|client\w*|app\d*)")


def _test_container_accesses(source: str) -> int:
    """Count test-side ways of passing a container through ``args``.

    Covers attribute loads and stores, ``getattr/setattr/hasattr``, the ``_container=``
    keyword of any call, and ``vars(x)["_container"]`` / ``x.__dict__["_container"]``.
    """

    def is_container_literal(node: ast.AST) -> bool:
        return isinstance(node, ast.Constant) and node.value == "_container"

    def allowed(receiver: ast.AST) -> bool:
        return isinstance(receiver, ast.Name) and bool(
            _ALLOWED_CONTAINER_RECEIVER.fullmatch(receiver.id)
        )

    count = 0
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr == "_container":
            count += not allowed(node.value)
        elif isinstance(node, ast.keyword) and node.arg == "_container":
            count += 1
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"getattr", "setattr", "hasattr"}
            and len(node.args) >= 2
            and is_container_literal(node.args[1])
        ):
            count += not allowed(node.args[0])
        elif isinstance(node, ast.Subscript) and is_container_literal(node.slice):
            target = node.value
            is_vars = (
                isinstance(target, ast.Call)
                and isinstance(target.func, ast.Name)
                and target.func.id == "vars"
            )
            is_dict = isinstance(target, ast.Attribute) and target.attr == "__dict__"
            count += is_vars or is_dict
    return count


@pytest.mark.unit
@pytest.mark.architecture
def test_no_test_sets_or_reads_args_container() -> None:
    """Tests hand the container to the handler; they never ride it on the parsed arguments."""
    tests_root = Path(__file__).resolve().parents[2]
    offenders = {
        str(f.relative_to(tests_root)): n
        for f in collect_python_files(tests_root)
        if (n := _test_container_accesses(f.read_text(encoding="utf-8")))
    }
    assert offenders == {}


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        "args._container = c",
        "x = args._container",
        "app_args._container = c",
        "apply_args._container = c",
        "getattr(args, '_container', None)",
        "setattr(args, '_container', c)",
        "hasattr(args, '_container')",
        "Namespace(a=1, _container=c)",
        "SimpleNamespace(_container=c)",
        "MagicMock(_container=c)",
        "vars(args)['_container']",
        "args.__dict__['_container']",
    ],
)
def test_test_container_detector_sees_each_form(line: str) -> None:
    assert _test_container_accesses(line + "\n") == 1


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        "self._container = c",
        "sdk._container",
        "app1._container",
        "client_a._container",
        "handler._container",
        "getattr(app, '_container')",
        "'_container' not in vars(args)",
    ],
)
def test_test_container_detector_allows_owners_of_the_attribute(line: str) -> None:
    assert _test_container_accesses(line + "\n") == 0


@pytest.mark.unit
@pytest.mark.architecture
def test_the_format_selection_wrapper_is_gone() -> None:
    name = "select_" + "formatter"
    tests_root = Path(__file__).resolve().parents[2]
    offenders = [
        str(f)
        for root in (SRC_ORB, tests_root)
        for f in collect_python_files(root)
        if name in f.read_text(encoding="utf-8")
    ]
    assert offenders == []


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        'with patch("orb.pkg.m.imported_collaborator"):\n    pass',
        'with patch("orb.pkg.other.f"):\n    pass',
        'with patch("orb.pkg.m.f"):  # patch-ok: the test targets the caller, not f\n    pass',
        'with patch("os.path.exists"):\n    pass',
        'with patch.object(obj, "f"):\n    pass',
    ],
)
def test_patch_own_module_counter_ignores_collaborators_and_opt_outs(line: str) -> None:
    assert _patched_own_symbols_in_source(line + "\n", "m", _fake_names) == 0


_STUB_REASON = "# protocol stub: body intentionally empty"
_ABSTRACT_BASES = frozenset({"Protocol", "ABC"})


def _base_name(base: ast.expr) -> str | None:
    if isinstance(base, ast.Subscript):
        base = base.value
    if isinstance(base, ast.Attribute):
        return base.attr
    return base.id if isinstance(base, ast.Name) else None


def _stub_reasons_on_non_stubs(source: str) -> list[int]:
    """Lines carrying the stub reason on a function that is not an empty Protocol/ABC stub."""
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    lines = source.splitlines()
    bad = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        header = range(fn.lineno, fn.body[0].lineno + 1)
        marked = [n for n in header if _STUB_REASON in lines[n - 1]]
        if not marked:
            continue
        empty = all(
            isinstance(stmt, ast.Pass)
            or (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant))
            for stmt in fn.body
        )
        owner = parents.get(fn)
        in_abstract_class = isinstance(owner, ast.ClassDef) and any(
            _base_name(base) in _ABSTRACT_BASES for base in owner.bases
        )
        abstract = any(_base_name(d) == "abstractmethod" for d in fn.decorator_list)
        if not (empty and (in_abstract_class or abstract)):
            bad.extend(marked)
    return bad


@pytest.mark.unit
@pytest.mark.architecture
def test_stub_reason_only_on_empty_protocol_or_abstract_methods() -> None:
    """The bulk stub reason must not be pasted onto methods that do real work."""
    offenders = []
    for f in collect_python_files(SRC_ORB):
        source = f.read_text(encoding="utf-8")
        if _STUB_REASON in source:
            offenders += [f"{f}:{n}" for n in _stub_reasons_on_non_stubs(source)]
    assert offenders == []


@pytest.mark.unit
@pytest.mark.architecture
def test_format_invalidation_goes_through_the_selector() -> None:
    """Callers drop cached strategies through ``FormatSelector.invalidate``, not a container helper."""
    offenders = [
        str(f.relative_to(SRC_ORB))
        for f in collect_python_files(SRC_ORB)
        if "invalidate_formats" in f.read_text(encoding="utf-8")
    ]
    assert offenders == []
    for rel in ("cli/main.py", "api/routers/admin.py"):
        assert ".get(FormatSelector).invalidate()" in (SRC_ORB / rel).read_text(encoding="utf-8")
    for rel in ("cli/main.py", "cli/handler_wiring.py"):
        assert "orb.infrastructure.scheduler" not in (SRC_ORB / rel).read_text(encoding="utf-8")


@pytest.mark.unit
@pytest.mark.architecture
def test_stub_reason_check_rejects_a_method_with_a_real_body() -> None:
    source = (
        "from typing import Protocol\n"
        "class P(Protocol):\n"
        f"    def f(self) -> int:  # type: ignore[return]  {_STUB_REASON}\n"
        "        return compute()\n"
    )
    assert _stub_reasons_on_non_stubs(source) == [3]


@pytest.mark.unit
@pytest.mark.architecture
def test_stub_reason_check_rejects_a_one_line_method_with_a_real_body() -> None:
    source = (
        "from typing import Protocol\n"
        "class P(Protocol):\n"
        f"    def f(self) -> int: return compute()  # type: ignore[return]  {_STUB_REASON}\n"
    )
    assert _stub_reasons_on_non_stubs(source) == [3]


@pytest.mark.unit
@pytest.mark.architecture
def test_stub_reason_check_accepts_an_empty_protocol_method() -> None:
    source = (
        "from typing import Protocol\n"
        "class P(Protocol):\n"
        f"    def f(self) -> int:  # type: ignore[return]  {_STUB_REASON}\n"
        '        """Doc."""\n'
    )
    assert _stub_reasons_on_non_stubs(source) == []


def _suppression_reasons_in_source(source: str) -> list[tuple[int, str, str]]:
    """Return (line, directive, reason) for each suppression comment in the source."""
    found = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type != tokenize.COMMENT:
            continue
        match = _SUPPRESSION.search(tok.string)
        if match:
            directive = tok.string[: match.start("rest")]
            found.append((tok.start[0], directive, match.group("rest").strip(" \t#-:;,–—")))
    return found


def _weak_suppression_reasons(source: str) -> list[int]:
    """Lines whose reason is shorter than 10 characters or only repeats the directive."""
    weak = []
    for line, directive, reason in _suppression_reasons_in_source(source):
        codes = re.findall(
            r"[\w-]+", directive.split("ignore")[-1] if "ignore" in directive else directive
        )
        if len(reason) < 10 or reason.lower() in {c.lower() for c in codes}:
            weak.append(line)
    return weak


@pytest.mark.unit
@pytest.mark.architecture
def test_every_suppression_reason_explains_something() -> None:
    offenders = []
    for f in collect_python_files(SRC_ORB):
        source = f.read_text(encoding="utf-8")
        offenders += [f"{f}:{n}" for n in _weak_suppression_reasons(source)]
    assert not offenders, f"suppression reasons must be at least 10 characters: {offenders}"


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    "line",
    [
        "x = 1  # type: ignore[attr-defined]  # stub",
        "x = 1  # type: ignore[attr-defined]  # attr-defined",
        "x = 1  # noqa: E402  # E402",
    ],
)
def test_weak_suppression_reason_is_detected(line: str) -> None:
    assert _weak_suppression_reasons(line + "\n") == [1]


@pytest.mark.unit
@pytest.mark.architecture
def test_run_embedded_foreground_has_no_unknown_mode_fallback() -> None:
    source = (SRC_ORB / "interface" / "server_runtime.py").read_text(encoding="utf-8")
    assert "Unknown UI mode" not in source
    assert source.count("run_api_foreground(") == 1  # the definition only


@pytest.mark.unit
@pytest.mark.architecture
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('"""ConfigurationPort"""\nx = 1\n', False),
        ('"""Uses the ConfigurationPort for reads."""\nx = 1\n', False),
        ('class A:\n    """ConfigurationPort"""\n', False),
        ('def f():\n    """ConfigurationPort"""\n', False),
        ('def f(x: "ConfigurationPort"): ...\n', True),
        ("from orb.domain.base.ports import ConfigurationPort\n", True),
        ("x = ports.ConfigurationPort\n", True),
        ("def f(c):\n    return c.get(ConfigurationPort)\n", True),
        ("x = 1\n", False),
    ],
)
def test_configuration_port_reference_detector(source: str, expected: bool) -> None:
    assert _references_configuration_port(ast.parse(source)) is expected
