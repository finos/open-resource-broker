"""Shared provider health-check flow."""

from unittest.mock import MagicMock, patch

import pytest

from orb.providers.base.health import run_health_check, run_health_check_async

_DRY = "orb.providers.base.health.is_dry_run_active"


def _args(**extra):
    return {
        "dry_run_message": "dry",
        "healthy_message": lambda result, _elapsed: f"ok {result}",
        **extra,
    }


@pytest.mark.unit
def test_healthy_probe_reports_its_message_and_elapsed_time() -> None:
    with patch(_DRY, return_value=False):
        status = run_health_check(lambda: "x", **_args())
    assert status.is_healthy
    assert status.status_message == "ok x"
    assert status.response_time_ms is not None


@pytest.mark.unit
def test_dry_run_skips_the_probe() -> None:
    probe = MagicMock()
    with patch(_DRY, return_value=True):
        status = run_health_check(probe, **_args())
    assert status.is_healthy
    assert status.status_message == "dry"
    probe.assert_not_called()


@pytest.mark.unit
def test_probe_error_is_reported_with_details_and_logged() -> None:
    logger = MagicMock()
    with patch(_DRY, return_value=False):
        status = run_health_check(
            MagicMock(side_effect=RuntimeError("boom")),
            **_args(
                failure_message="check failed",
                failure_details={"region": "r1"},
                logger=logger,
                log_label="Demo check",
            ),
        )
    assert not status.is_healthy
    assert status.status_message == "check failed: boom"
    assert status.error_details["error"] == "boom"
    assert status.error_details["region"] == "r1"
    assert "response_time_ms" in status.error_details
    logger.warning.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_async_probe_error_is_reported() -> None:
    async def probe() -> None:
        raise RuntimeError("late")

    with patch(_DRY, return_value=False):
        status = await run_health_check_async(probe, **_args())
    assert status.status_message == "Health check error: late"


@pytest.mark.unit
def test_healthy_details_are_attached_to_a_healthy_status() -> None:
    with patch(_DRY, return_value=False):
        status = run_health_check(
            lambda: "x",
            **_args(healthy_details=lambda result, elapsed: {"probe": result, "ms": elapsed}),
        )
    assert status.is_healthy
    assert status.error_details["probe"] == "x"
    assert status.error_details["ms"] == status.response_time_ms


@pytest.mark.unit
def test_healthy_status_has_no_details_by_default() -> None:
    with patch(_DRY, return_value=False):
        status = run_health_check(lambda: "x", **_args())
    assert status.error_details is None


@pytest.mark.unit
def test_redacted_error_keeps_the_exception_text_out_of_the_status() -> None:
    logger = MagicMock()
    with patch(_DRY, return_value=False):
        status = run_health_check(
            MagicMock(side_effect=ConnectionError("token=secret")),
            **_args(
                failure_message="unreachable",
                failure_details={"region": "r1"},
                redact_error=True,
                logger=logger,
                log_label="Demo check",
            ),
        )
    assert not status.is_healthy
    assert status.status_message == "unreachable"
    assert "error" not in status.error_details
    assert status.error_details["error_type"] == "ConnectionError"
    assert status.error_details["region"] == "r1"
    assert "response_time_ms" in status.error_details
    assert logger.warning.call_args.args[0] == "%s failed: %s"
    assert logger.warning.call_args.args[1:] == ("Demo check", logger.warning.call_args.args[2])


@pytest.mark.unit
@pytest.mark.asyncio
async def test_async_healthy_details_and_redaction() -> None:
    async def ok() -> str:
        return "x"

    async def bad() -> str:
        raise ConnectionError("secret")

    with patch(_DRY, return_value=False):
        healthy = await run_health_check_async(
            ok, **_args(healthy_details=lambda result, _elapsed: {"probe": result})
        )
        broken = await run_health_check_async(
            bad, **_args(failure_message="down", redact_error=True)
        )
    assert healthy.error_details == {"probe": "x"}
    assert broken.status_message == "down"
    assert broken.error_details["error_type"] == "ConnectionError"
    assert "error" not in broken.error_details
