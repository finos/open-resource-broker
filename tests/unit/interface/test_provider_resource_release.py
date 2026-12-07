"""ProviderInitResourceReleaser drops provider-held resources without failing the command."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from orb.interface.provider_resource_release import ProviderInitResourceReleaser


def _registry(strategies: dict[str, MagicMock]) -> MagicMock:
    registry = MagicMock()
    registry._get_type_registration.side_effect = lambda t: MagicMock(strategy_class=strategies[t])
    return registry


@pytest.mark.unit
class TestRelease:
    def test_each_provider_type_is_released_once(self) -> None:
        aws, gcp = MagicMock(), MagicMock()
        registry = _registry({"aws": aws, "gcp": gcp})

        ProviderInitResourceReleaser(lambda: registry).release({"gcp", "aws"})

        aws.release_init_resources.assert_called_once_with()
        gcp.release_init_resources.assert_called_once_with()

    def test_an_unresolvable_registry_is_swallowed(self) -> None:
        def broken() -> MagicMock:
            raise RuntimeError("registry unavailable")

        ProviderInitResourceReleaser(broken).release({"aws"})

    def test_a_failing_release_does_not_stop_the_others(self) -> None:
        failing, other = MagicMock(), MagicMock()
        failing.release_init_resources.side_effect = RuntimeError("boom")
        registry = _registry({"aws": failing, "gcp": other})

        ProviderInitResourceReleaser(lambda: registry).release({"aws", "gcp"})

        other.release_init_resources.assert_called_once_with()

    def test_the_registry_is_not_resolved_until_something_is_released(self) -> None:
        resolved = MagicMock()

        ProviderInitResourceReleaser(resolved).release(set())

        resolved.assert_not_called()


@pytest.mark.unit
class TestResolveStrategyClass:
    def test_returns_the_registered_class(self) -> None:
        strategy = MagicMock()
        registry = _registry({"aws": strategy})

        assert (
            ProviderInitResourceReleaser(lambda: registry).resolve_strategy_class("aws") is strategy
        )

    def test_an_unresolvable_registry_gives_none(self) -> None:
        def broken() -> MagicMock:
            raise RuntimeError("registry unavailable")

        assert ProviderInitResourceReleaser(broken).resolve_strategy_class("aws") is None
