"""``ProviderStrategy`` is composed of capability interfaces without changing its contract."""

from __future__ import annotations

import inspect

import pytest

from orb.providers.base.strategy.capabilities import (
    ProviderCliMetadata,
    ProviderCredentials,
    ProviderExecution,
    ProviderLifecycle,
    ProviderNaming,
)
from orb.providers.base.strategy.provider_strategy import (
    ProviderCapabilities,
    ProviderHealthStatus,
    ProviderResult,
    ProviderStrategy,
)

_ABSTRACT = {
    "check_health",
    "cleanup",
    "execute_operation",
    "generate_provider_name",
    "get_capabilities",
    "get_provider_name_pattern",
    "initialize",
    "parse_provider_name",
    "provider_type",
}

_OWNERS = {
    ProviderLifecycle: [
        "provider_type",
        "is_initialized",
        "initialize",
        "cleanup",
        "release_init_resources",
        "__enter__",
        "__exit__",
    ],
    ProviderExecution: [
        "execute_operation",
        "execute_operation_async",
        "get_capabilities",
        "check_health",
        "register_health_checks",
        "resolve_api_alias",
    ],
    ProviderNaming: [
        "generate_provider_name",
        "parse_provider_name",
        "get_provider_name_pattern",
        "get_resource_id_pattern",
    ],
    ProviderCredentials: [
        "get_available_credential_sources",
        "test_credentials",
        "get_credential_requirements",
        "get_operational_requirements",
    ],
    ProviderCliMetadata: [
        "get_ui_column_schema",
        "get_cli_extra_config_keys",
        "get_cli_provider_config",
        "get_cli_infrastructure_defaults",
    ],
}


@pytest.mark.unit
def test_the_abstract_contract_is_unchanged() -> None:
    assert ProviderStrategy.__abstractmethods__ == _ABSTRACT


@pytest.mark.unit
@pytest.mark.parametrize(("capability", "names"), list(_OWNERS.items()))
def test_each_capability_owns_its_methods(capability: type, names: list[str]) -> None:
    assert issubclass(ProviderStrategy, capability)
    assert capability in ProviderStrategy.__mro__
    for name in names:
        assert name in vars(capability)
        assert name not in vars(ProviderStrategy)


@pytest.mark.unit
def test_the_strategy_keeps_its_own_members() -> None:
    assert {"__init__", "start_daemon_services"} <= set(vars(ProviderStrategy))
    assert (
        str(inspect.signature(ProviderStrategy.__init__))
        == "(self, config: 'BaseProviderConfig') -> 'None'"
    )


class _Minimal(ProviderStrategy):
    cleaned = 0

    @property
    def provider_type(self) -> str:
        return "minimal"

    def initialize(self) -> bool:
        self._initialized = True
        return True

    async def execute_operation(self, operation):  # type: ignore[override]  # unused in these tests
        return ProviderResult.success_result({})

    def get_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(provider_type="minimal", supported_operations=[])

    def check_health(self) -> ProviderHealthStatus:
        return ProviderHealthStatus.healthy()

    @classmethod
    def generate_provider_name(cls, config: dict) -> str:
        return "minimal"

    def parse_provider_name(self, provider_name: str) -> dict[str, str]:
        return {}

    def get_provider_name_pattern(self) -> str:
        return "minimal"

    def cleanup(self) -> None:
        type(self).cleaned += 1


@pytest.mark.unit
def test_a_strategy_with_only_the_abstract_members_works_as_a_context_manager() -> None:
    strategy = _Minimal(config=object())  # type: ignore[arg-type]  # config is not read
    assert not strategy.is_initialized
    before = _Minimal.cleaned

    with strategy as entered:
        assert entered is strategy
        assert strategy.is_initialized

    assert _Minimal.cleaned == before + 1
    assert _Minimal.get_ui_column_schema() == []
    assert _Minimal.get_available_credential_sources() == []
    _Minimal.release_init_resources()


@pytest.mark.unit
def test_omitting_an_abstract_member_still_fails_to_instantiate() -> None:
    class _NoCleanup(ProviderStrategy):
        @property
        def provider_type(self) -> str:
            return "x"

    with pytest.raises(TypeError):
        _NoCleanup(config=object())  # type: ignore[abstract,arg-type]


@pytest.mark.parametrize("module", ["capabilities", "types"])
def test_value_type_modules_do_not_import_provider_strategy(module):
    import ast
    from pathlib import Path

    import orb.providers.base.strategy as pkg

    tree = ast.parse((Path(pkg.__file__).parent / f"{module}.py").read_text())
    named = [
        node
        for node in ast.walk(tree)
        if (isinstance(node, ast.ImportFrom) and "provider_strategy" in (node.module or ""))
        or (
            isinstance(node, ast.Import)
            and any("provider_strategy" in alias.name for alias in node.names)
        )
    ]
    assert not named
