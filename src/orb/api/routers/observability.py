"""Observability API routes — machine metrics, request timeline, and telemetry status."""

import asyncio
from typing import Any, Optional

from orb.domain.base.exceptions import EntityNotFoundError
from orb.domain.base.ports import ConfigValuePort

try:
    from fastapi import APIRouter, Depends, Query
    from fastapi.responses import JSONResponse
except ImportError:
    raise ImportError("FastAPI routing requires: pip install orb-py[api]") from None

from orb.api.dependencies import (
    get_event_log_repository,
    get_machine_metrics_orchestrator,
    get_machine_orchestrator,
    get_provisioning_stats_orchestrator,
    get_request_correlation_orchestrator,
    get_request_formatter,
    get_request_status_orchestrator,
    require_role,
)
from orb.api.rest_render import render_rest
from orb.application.services.orchestration.dtos import (
    GetMachineInput,
    GetMachineMetricsInput,
    GetProvisioningStatsInput,
    GetRequestCorrelationInput,
    GetRequestStatusInput,
)
from orb.application.services.request_timeline import build_request_timeline, machine_history
from orb.infrastructure.error.decorators import handle_rest_exceptions
from orb.infrastructure.logging.logger import get_logger

router = APIRouter(prefix="", tags=["Observability"])

# Module-level dependency variables to avoid B008 warnings
GET_MACHINE_ORCHESTRATOR = Depends(get_machine_orchestrator)
GET_MACHINE_METRICS_ORCHESTRATOR = Depends(get_machine_metrics_orchestrator)
GET_REQUEST_STATUS_ORCHESTRATOR = Depends(get_request_status_orchestrator)
GET_EVENT_LOG = Depends(get_event_log_repository)
GET_PROVISIONING_STATS_ORCHESTRATOR = Depends(get_provisioning_stats_orchestrator)
GET_REQUEST_CORRELATION_ORCHESTRATOR = Depends(get_request_correlation_orchestrator)
FORMATTER = Depends(get_request_formatter)

_VALID_RANGES = {"1h", "6h", "24h", "7d"}


@router.get(
    "/machines/{machine_id}/metrics",
    operation_id="getMachineMetrics",
    summary="Get Machine Metrics",
    description=(
        "Return time-series metrics for a machine: CPU, network in/out and memory. "
        "On AWS the data comes from CloudWatch (``source`` is ``cloudwatch``); memory "
        "needs the CloudWatch agent on the instance. A series with no datapoints is "
        "``available: false`` with a ``reason`` and is never filled with zeros. When "
        "the machine's provider cannot supply metrics ``source`` is ``unavailable``."
    ),
)
@handle_rest_exceptions(endpoint="/api/v1/machines/{machine_id}/metrics", method="GET")
async def get_machine_metrics(
    machine_id: str,
    range: str = Query("1h", description="Time range — one of: 1h, 6h, 24h, 7d"),
    orchestrator=GET_MACHINE_METRICS_ORCHESTRATOR,
    _user=Depends(require_role("viewer")),
) -> JSONResponse:
    """
    Return time-series metrics for a specific machine.

    The ``range`` parameter controls the window of data requested.
    Valid values: ``1h``, ``6h``, ``24h``, ``7d``; any other value is treated as ``1h``.
    """
    if range not in _VALID_RANGES:
        range = "1h"

    result = await orchestrator.execute(GetMachineMetricsInput(machine_id=machine_id, range=range))
    if result.metrics is None:
        return JSONResponse(
            content={"detail": f"Machine {machine_id} not found"},
            status_code=404,
        )

    metrics = result.metrics
    return JSONResponse(
        content={
            "machine_id": metrics.machine_id,
            "range": metrics.range,
            "series": metrics.series,
            "source": metrics.source,
        }
    )


@router.get(
    "/requests/{request_id}/timeline",
    operation_id="getRequestTimeline",
    summary="Get Request Timeline",
    description=(
        "Return the lifecycle events of a request, oldest first. Recorded events are "
        "used when there are any; otherwise the timeline is synthesised from the "
        "timestamps stored on the request. An event's type is the recorded status, "
        "with in_progress reported as started and complete as completed, the "
        "names the synthesised timeline uses."
    ),
)
@handle_rest_exceptions(endpoint="/api/v1/requests/{request_id}/timeline", method="GET")
async def get_request_timeline(
    request_id: str,
    orchestrator=GET_REQUEST_STATUS_ORCHESTRATOR,
    event_log=GET_EVENT_LOG,
    _user=Depends(require_role("viewer")),
) -> JSONResponse:
    """
    Return a chronological list of lifecycle events for a request.

    Recorded events are returned when the request has any, with the points of
    the synthesised timeline that precede them when the creation was not
    recorded. With nothing recorded, events are synthesised from the timestamp
    fields of the request (``created_at``, ``started_at``, ``first_status_check``,
    ``last_status_check``, ``completed_at``); entries whose timestamp is ``None``
    are omitted and a terminal ``failed`` or ``partial`` event is appended when
    the final status indicates failure.
    """
    result = await orchestrator.execute(
        GetRequestStatusInput(request_ids=[request_id], verbose=True)
    )

    requests_list = result.requests
    if not requests_list:
        return JSONResponse(
            content={"detail": f"Request {request_id} not found"},
            status_code=404,
        )

    req = requests_list[0]

    # Guard: orchestrator may return an error dict when the ID is unknown.
    if "error" in req and len(req) <= 2:
        return JSONResponse(
            content={"detail": f"Request {request_id} not found"},
            status_code=404,
        )

    try:
        entries = await asyncio.to_thread(event_log.list_for, "request", request_id)
    except Exception as e:
        # The log is diagnostic: an unreadable log leaves the synthesised timeline.
        get_logger(__name__).warning("Event log unreadable: %s", e)
        entries = []
    return JSONResponse(
        content={"request_id": request_id, "events": build_request_timeline(req, entries)}
    )


@router.get(
    "/requests/{request_id}/correlation",
    operation_id="getRequestCorrelation",
    summary="Get Request Correlation",
    description=(
        "Return one request joined with the logs, traces and metrics recorded for it. "
        "Each source reports ``available``, a ``reason`` when it is not, and its ``items``; "
        "without a telemetry backend the sources are unavailable and the request is still returned."
    ),
)
@handle_rest_exceptions(endpoint="/api/v1/requests/{request_id}/correlation", method="GET")
async def get_request_correlation(
    request_id: str,
    orchestrator=GET_REQUEST_CORRELATION_ORCHESTRATOR,
    formatter=FORMATTER,
    _user=Depends(require_role("viewer")),
) -> JSONResponse:
    """Return a request with its telemetry."""
    try:
        result = await orchestrator.execute(GetRequestCorrelationInput(request_id=request_id))
    except EntityNotFoundError:
        return JSONResponse(content={"detail": f"Request {request_id} not found"}, status_code=404)
    return render_rest("get_request_correlation", formatter, result)


@router.get(
    "/stats/provisioning",
    operation_id="getProvisioningStats",
    summary="Get Provisioning Statistics",
    description=(
        "Return provisioning duration statistics for completed requests, grouped by "
        "provider and template: count, average, p50 and p95 in whole seconds, measured "
        "from processing start to completion. Only completed requests inside the window "
        "(``1h`` to ``30d``) are counted. At most the newest 10000 are used and "
        "``truncated`` says when rows were left out."
    ),
)
@handle_rest_exceptions(endpoint="/api/v1/stats/provisioning", method="GET")
async def get_provisioning_stats(
    window: str = Query(
        "24h", description="Window ending now, for example 1h, 24h or 7d (max 30d)"
    ),
    provider_name: Optional[str] = Query(None, description="Only this provider instance"),
    template_id: Optional[str] = Query(None, description="Only this template"),
    orchestrator=GET_PROVISIONING_STATS_ORCHESTRATOR,
    formatter=FORMATTER,
    _user=Depends(require_role("viewer")),
) -> JSONResponse:
    """Return duration statistics for completed requests."""
    result = await orchestrator.execute(
        GetProvisioningStatsInput(
            window=window, provider_name=provider_name, template_id=template_id
        )
    )
    return render_rest("get_provisioning_stats", formatter, result)


@router.get(
    "/machines/{machine_id}/history",
    operation_id="getMachineHistory",
    summary="Get Machine History",
    description=(
        "Return the recorded status changes of a machine, oldest first, each with its "
        "time and reason. The list is empty when nothing was recorded. The history is "
        "diagnostic and best-effort, not an audit trail."
    ),
)
@handle_rest_exceptions(endpoint="/api/v1/machines/{machine_id}/history", method="GET")
async def get_machine_history(
    machine_id: str,
    orchestrator=GET_MACHINE_ORCHESTRATOR,
    event_log=GET_EVENT_LOG,
    _user=Depends(require_role("viewer")),
) -> JSONResponse:
    """Return the recorded status changes of a machine."""
    result = await orchestrator.execute(GetMachineInput(machine_id=machine_id))
    if result.machine is None:
        return JSONResponse(
            content={"detail": f"Machine {machine_id} not found"},
            status_code=404,
        )

    entries = await asyncio.to_thread(event_log.list_for, "machine", machine_id)
    return JSONResponse(
        content={
            "machine_id": machine_id,
            "events": [e.to_dict() for e in machine_history(entries)],
        }
    )


@router.get(
    "/observability/telemetry",
    operation_id="getTelemetryStatus",
    summary="Get Telemetry Status",
    description=(
        "Return the current OpenTelemetry instrumentation status — whether telemetry "
        "is enabled, which metric and trace exporters are active, the service name, "
        "and which auto-instrumentors have been wired.  Read-only; no auth-sensitive "
        "configuration detail is included."
    ),
)
async def get_telemetry_status(
    _user=Depends(require_role("viewer")),
) -> JSONResponse:
    """
    Return OpenTelemetry instrumentation status.

    The response shape is::

        {
          "enabled": true,
          "service_name": "orb",
          "metrics_exporters": ["prometheus"],
          "traces_exporter": null,
          "logs_exporter": null,
          "traces_sample_rate": 0.1,
          "instrumentors": {
            "fastapi": true,
            "sqlalchemy": true,
            "botocore": true,
            "click": true,
            "system_metrics": true,
            "logging": true
          }
        }

    When telemetry is disabled or the SDK is not installed the response is::

        {"enabled": false}
    """
    try:
        from orb.config.schemas.app_schema import AppConfig
        from orb.infrastructure.di.container import get_container

        config_port = get_container().get(ConfigValuePort)
        app_config: AppConfig = config_port.get_typed(AppConfig)  # type: ignore[arg-type]  # ConfigValuePort.get_typed(key, expected_type) differs from the concrete get_typed(config_type) called here
        otel_cfg = app_config.observability
    except Exception:
        return JSONResponse(content={"enabled": False})

    if not otel_cfg.enabled:
        return JSONResponse(content={"enabled": False})

    payload: dict[str, Any] = {
        "enabled": True,
        "service_name": otel_cfg.service_name,
        "metrics_exporters": otel_cfg.metrics_exporters,
        "traces_exporter": otel_cfg.traces_exporter,
        "logs_exporter": otel_cfg.logs_exporter,
        "traces_sample_rate": otel_cfg.traces_sample_rate,
        "instrumentors": {
            "fastapi": otel_cfg.instrument_fastapi,
            "sqlalchemy": otel_cfg.instrument_sqlalchemy,
            "botocore": otel_cfg.instrument_botocore,
            "click": otel_cfg.instrument_click,
            "system_metrics": otel_cfg.instrument_system_metrics,
            "logging": otel_cfg.instrument_logging,
        },
    }
    return JSONResponse(content=payload)
