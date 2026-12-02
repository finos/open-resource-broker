"""AWS machine metrics service: CloudWatch time series for one EC2 instance."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Optional

from botocore.exceptions import BotoCoreError, ClientError

from orb.domain.base.ports import LoggingPort
from orb.providers.base.strategy import ProviderOperation, ProviderResult

if TYPE_CHECKING:
    from orb.providers.aws.infrastructure.aws_client import AWSClient

_CACHE_TTL_SECONDS = 30.0
_CACHE_MAX_ENTRIES = 256
# A series whose newest datapoint is older than this many periods is delayed, not live.
_STALE_PERIODS = 3
_PERMISSION_CODES = {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation"}
_THROTTLE_CODES = {"Throttling", "ThrottlingException", "RequestLimitExceeded"}

# series name -> (namespace, metric, statistic). Memory is not an EC2 metric: it
# exists only when the CloudWatch agent publishes mem_used_percent.
_EC2_SERIES = {
    "cpu_percent": ("AWS/EC2", "CPUUtilization", "Average"),
    "network_in_bytes": ("AWS/EC2", "NetworkIn", "Sum"),
    "network_out_bytes": ("AWS/EC2", "NetworkOut", "Sum"),
}
_MEMORY_SERIES = "memory_percent"
_MEMORY_QUERY = ("CWAgent", "mem_used_percent", "Average")


def _reason_for(exc: Exception) -> str:
    code = exc.response.get("Error", {}).get("Code", "") if isinstance(exc, ClientError) else ""
    if code in _PERMISSION_CODES:
        return "permission"
    return "throttled" if code in _THROTTLE_CODES else "error"


class AWSMachineMetricsService:
    """Reads CPU, network and (agent-published) memory metrics from CloudWatch.

    One GetMetricData call covers every series, plus one ListMetrics call to find
    the dimension set the CloudWatch agent publishes memory under. Missing data
    is reported as an empty series with a reason, never as zero.
    """

    def __init__(self, aws_client: "AWSClient", logger: LoggingPort) -> None:
        """Bind the AWS client and logger."""
        self._aws_client = aws_client
        self._logger = logger
        self._cw: Any = None
        self._cache: OrderedDict[tuple[str, str], tuple[float, dict[str, Any]]] = OrderedDict()
        self._cache_lock = threading.Lock()

    def get_machine_metrics(self, operation: ProviderOperation) -> ProviderResult:
        """Return metrics for ``operation.parameters["machine"]``."""
        machine = operation.parameters.get("machine")
        if machine is None:
            return ProviderResult.error_result(
                "A machine is required for metrics", "MISSING_MACHINE"
            )
        window = int(operation.parameters.get("window_seconds", 3600))
        period = int(operation.parameters.get("period_seconds", 300))
        instance_id = str(machine.machine_id)
        key = (instance_id, f"{window}:{period}")

        cached = self._cache_get(key)
        if cached is None:
            cached, cacheable = self._query(instance_id, window, period)
            if cacheable:
                self._cache_put(key, cached)
        return ProviderResult.success_result(cached, {"operation": "get_machine_metrics"})

    def _cloudwatch(self) -> Any:
        """Build the CloudWatch client on first use, from the provider's own session."""
        if self._cw is None:
            self._cw = self._aws_client.session.client(
                "cloudwatch", config=self._aws_client.boto_config
            )
        return self._cw

    def _cache_get(self, key: tuple[str, str]) -> Optional[dict[str, Any]]:
        with self._cache_lock:
            hit = self._cache.get(key)
            if hit is None or hit[0] < time.monotonic():
                self._cache.pop(key, None)
                return None
            self._cache.move_to_end(key)
            return hit[1]

    def _cache_put(self, key: tuple[str, str], data: dict[str, Any]) -> None:
        with self._cache_lock:
            self._cache[key] = (time.monotonic() + _CACHE_TTL_SECONDS, data)
            self._cache.move_to_end(key)
            while len(self._cache) > _CACHE_MAX_ENTRIES:
                self._cache.popitem(last=False)

    def _query(self, instance_id: str, window: int, period: int) -> tuple[dict[str, Any], bool]:
        cw = self._cloudwatch()
        series: dict[str, dict[str, Any]] = {}
        base_dim = [{"Name": "InstanceId", "Value": instance_id}]

        memory_failed = False
        specs: dict[str, tuple[str, str, str, list[dict[str, str]]]] = {
            name: (ns, metric, stat, base_dim) for name, (ns, metric, stat) in _EC2_SERIES.items()
        }
        try:
            memory_dims = self._memory_dimensions(cw, instance_id)
        except Exception as exc:
            series[_MEMORY_SERIES] = {"points": [], "reason": _reason_for(exc)}
            memory_failed = True
            self._logger.warning("CloudWatch ListMetrics failed for memory: %s", _reason_for(exc))
        else:
            if memory_dims is None:
                series[_MEMORY_SERIES] = {"points": [], "reason": "no_agent"}
            else:
                specs[_MEMORY_SERIES] = (*_MEMORY_QUERY, memory_dims)

        end = int(time.time())
        start = (end - window) // period * period
        queries = [
            {
                "Id": f"m{i}",
                "MetricStat": {
                    "Metric": {"Namespace": ns, "MetricName": metric, "Dimensions": dims},
                    "Period": period,
                    "Stat": stat,
                },
                "ReturnData": True,
            }
            for i, (ns, metric, stat, dims) in enumerate(specs.values())
        ]
        ids = {f"m{i}": name for i, name in enumerate(specs)}

        collected: dict[str, dict[datetime, float]] = {name: {} for name in specs}
        try:
            token: Optional[str] = None
            while True:
                kwargs: dict[str, Any] = {
                    "MetricDataQueries": queries,
                    "StartTime": datetime.fromtimestamp(start, tz=timezone.utc),
                    "EndTime": datetime.fromtimestamp(end, tz=timezone.utc),
                    "ScanBy": "TimestampAscending",
                }
                if token:
                    kwargs["NextToken"] = token
                resp = cw.get_metric_data(**kwargs)
                for result in resp.get("MetricDataResults", []):
                    name = ids.get(result.get("Id", ""))
                    if name:
                        collected[name].update(zip(result["Timestamps"], result["Values"]))
                token = resp.get("NextToken")
                if not token:
                    break
        except (ClientError, BotoCoreError) as exc:
            reason = _reason_for(exc)
            self._logger.warning("CloudWatch GetMetricData failed: %s", reason)
            for name in (*_EC2_SERIES, _MEMORY_SERIES):
                series[name] = {"points": [], "reason": reason}
            return {"source": "unavailable", "reason": reason, "series": series}, False

        stale_before = end - _STALE_PERIODS * period
        for name, values in collected.items():
            if values and max(values).timestamp() < stale_before:
                series[name] = {"points": [], "reason": "stale"}
                continue
            points = [{"ts": ts.isoformat(), "value": float(v)} for ts, v in sorted(values.items())]
            series[name] = {"points": points, "reason": None if points else "no_data"}
        # A transient ListMetrics failure must not be pinned in the cache.
        return {"source": "cloudwatch", "series": series}, not memory_failed

    @staticmethod
    def _memory_dimensions(cw: Any, instance_id: str) -> Optional[list[dict[str, str]]]:
        """Find the exact dimension set the agent publishes mem_used_percent under.

        GetMetricData needs an exact dimension match, and the agent adds
        ImageId and InstanceType when so configured.
        """
        resp = cw.list_metrics(
            Namespace=_MEMORY_QUERY[0],
            MetricName=_MEMORY_QUERY[1],
            Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        )
        metrics = resp.get("Metrics") or []
        return metrics[0]["Dimensions"] if metrics else None
