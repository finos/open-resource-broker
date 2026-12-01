"""CloudWatch-backed machine metrics: moto for data mapping, mocks for failure paths."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from orb.domain.base.operations import OperationType
from orb.providers.aws.services import machine_metrics_service as mms
from orb.providers.aws.services.machine_metrics_service import AWSMachineMetricsService
from orb.providers.base.strategy import ProviderOperation

pytestmark = pytest.mark.unit

IID = "i-0123456789abcdef0"


def _op(instance_id: str = IID, window: int = 3600, period: int = 300) -> ProviderOperation:
    return ProviderOperation(
        operation_type=OperationType.GET_MACHINE_METRICS,
        parameters={
            "machine": SimpleNamespace(machine_id=instance_id),
            "window_seconds": window,
            "period_seconds": period,
        },
    )


def _service(cw) -> AWSMachineMetricsService:
    return AWSMachineMetricsService(
        SimpleNamespace(session=SimpleNamespace(client=lambda *a, **k: cw), boto_config=None),
        MagicMock(),
    )


def _put(cw, namespace, name, dims, values, unit="None"):
    now = datetime.now(timezone.utc)
    cw.put_metric_data(
        Namespace=namespace,
        MetricData=[
            {
                "MetricName": name,
                "Dimensions": dims,
                "Timestamp": now - timedelta(minutes=10 * (len(values) - i)),
                "Value": v,
                "Unit": unit,
            }
            for i, v in enumerate(values)
        ],
    )


def _iid(extra=()):
    return [{"Name": "InstanceId", "Value": IID}, *extra]


@pytest.fixture
def cw():
    with mock_aws():
        yield boto3.client("cloudwatch", region_name="us-east-1")


def _client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "GetMetricData")


class TestDataMapping:
    def test_ec2_series_mapped_ascending(self, cw):
        _put(cw, "AWS/EC2", "CPUUtilization", _iid(), [10.0, 20.0, 30.0], "Percent")
        _put(cw, "AWS/EC2", "NetworkIn", _iid(), [100.0], "Bytes")
        _put(cw, "AWS/EC2", "NetworkOut", _iid(), [200.0], "Bytes")

        data = _service(cw).get_machine_metrics(_op()).data

        assert data["source"] == "cloudwatch"
        cpu = data["series"]["cpu_percent"]["points"]
        assert [p["value"] for p in cpu] == [10.0, 20.0, 30.0]
        assert [p["ts"] for p in cpu] == sorted(p["ts"] for p in cpu)
        assert data["series"]["network_in_bytes"]["points"][0]["value"] == 100.0
        assert data["series"]["network_out_bytes"]["points"][0]["value"] == 200.0

    def test_missing_metric_is_unavailable_not_zero(self, cw):
        _put(cw, "AWS/EC2", "CPUUtilization", _iid(), [5.0])

        series = _service(cw).get_machine_metrics(_op()).data["series"]

        assert series["network_in_bytes"] == {"points": [], "reason": "no_data"}
        assert series["network_out_bytes"] == {"points": [], "reason": "no_data"}

    def test_no_datapoints_at_all_is_cloudwatch_with_empty_series(self, cw):
        data = _service(cw).get_machine_metrics(_op()).data
        assert data["source"] == "cloudwatch"
        assert all(s["points"] == [] for s in data["series"].values())

    def test_other_instances_data_is_not_returned(self, cw):
        _put(cw, "AWS/EC2", "CPUUtilization", [{"Name": "InstanceId", "Value": "i-other"}], [99.0])
        series = _service(cw).get_machine_metrics(_op()).data["series"]
        assert series["cpu_percent"]["points"] == []


class TestStaleData:
    @staticmethod
    def _series(newest_age_seconds):
        cw = MagicMock()
        cw.list_metrics.return_value = {"Metrics": []}
        ts = datetime.now(timezone.utc) - timedelta(seconds=newest_age_seconds)
        cw.get_metric_data.return_value = {
            "MetricDataResults": [{"Id": "m0", "Timestamps": [ts], "Values": [42.0]}]
        }
        return _service(cw).get_machine_metrics(_op(period=300)).data["series"]["cpu_percent"]

    def test_fresh_series_is_live(self):
        s = self._series(600)
        assert s["reason"] is None and len(s["points"]) == 1

    def test_stale_series_is_unavailable_with_reason(self):
        assert self._series(1200) == {"points": [], "reason": "stale"}

    def test_empty_series_is_no_data(self):
        assert _service(TestCache._cw()).get_machine_metrics(_op()).data["series"][
            "cpu_percent"
        ] == {
            "points": [],
            "reason": "no_data",
        }


class TestMemoryFromCloudWatchAgent:
    def test_no_agent_reports_memory_unavailable(self, cw):
        _put(cw, "AWS/EC2", "CPUUtilization", _iid(), [5.0])
        series = _service(cw).get_machine_metrics(_op()).data["series"]
        assert series["memory_percent"] == {"points": [], "reason": "no_agent"}

    def test_agent_publishing_instance_id_only(self, cw):
        _put(cw, "CWAgent", "mem_used_percent", _iid(), [41.5], "Percent")
        series = _service(cw).get_machine_metrics(_op()).data["series"]
        assert [p["value"] for p in series["memory_percent"]["points"]] == [41.5]

    def test_agent_publishing_instance_id_image_and_type(self, cw):
        dims = _iid(
            [
                {"Name": "ImageId", "Value": "ami-1"},
                {"Name": "InstanceType", "Value": "t3.micro"},
            ]
        )
        _put(cw, "CWAgent", "mem_used_percent", dims, [63.0], "Percent")
        wrapped = MagicMock(wraps=cw)

        series = _service(wrapped).get_machine_metrics(_op()).data["series"]

        assert [p["value"] for p in series["memory_percent"]["points"]] == [63.0]
        queries = wrapped.get_metric_data.call_args.kwargs["MetricDataQueries"]
        mem = [q for q in queries if q["MetricStat"]["Metric"]["Namespace"] == "CWAgent"][0]
        sent = {d["Name"] for d in mem["MetricStat"]["Metric"]["Dimensions"]}
        assert sent == {"InstanceId", "ImageId", "InstanceType"}

    def test_one_list_metrics_and_one_get_metric_data_call(self, cw):
        _put(cw, "CWAgent", "mem_used_percent", _iid(), [1.0])
        wrapped = MagicMock(wraps=cw)
        _service(wrapped).get_machine_metrics(_op())
        assert wrapped.list_metrics.call_count == 1
        assert wrapped.get_metric_data.call_count == 1

    def test_list_metrics_denied_leaves_other_series_intact(self):
        cw = MagicMock()
        cw.list_metrics.side_effect = _client_error("AccessDenied")
        cw.get_metric_data.return_value = {"MetricDataResults": []}
        data = _service(cw).get_machine_metrics(_op()).data
        assert data["source"] == "cloudwatch"
        assert data["series"]["memory_percent"]["reason"] == "permission"


class TestFailureModes:
    @pytest.mark.parametrize(
        "code, reason",
        [("AccessDenied", "permission"), ("Throttling", "throttled"), ("InternalFailure", "error")],
    )
    def test_get_metric_data_failure_is_unavailable_with_reason(self, code, reason):
        cw = MagicMock()
        cw.list_metrics.return_value = {"Metrics": []}
        cw.get_metric_data.side_effect = _client_error(code)

        result = _service(cw).get_machine_metrics(_op())

        assert result.success is True
        assert result.data["source"] == "unavailable"
        assert {s["reason"] for s in result.data["series"].values()} == {reason}
        assert all(s["points"] == [] for s in result.data["series"].values())

    def test_missing_machine_is_an_error_result(self):
        op = ProviderOperation(operation_type=OperationType.GET_MACHINE_METRICS, parameters={})
        assert _service(MagicMock()).get_machine_metrics(op).success is False

    def test_pagination_follows_next_token(self):
        cw = MagicMock()
        cw.list_metrics.return_value = {"Metrics": []}
        t2 = datetime.now(timezone.utc) - timedelta(minutes=5)
        t1 = t2 - timedelta(minutes=5)
        cw.get_metric_data.side_effect = [
            {
                "MetricDataResults": [{"Id": "m0", "Timestamps": [t2], "Values": [2.0]}],
                "NextToken": "tok",
            },
            {"MetricDataResults": [{"Id": "m0", "Timestamps": [t1], "Values": [1.0]}]},
        ]

        series = _service(cw).get_machine_metrics(_op()).data["series"]

        assert cw.get_metric_data.call_args_list[1].kwargs["NextToken"] == "tok"
        assert [p["value"] for p in series["cpu_percent"]["points"]] == [1.0, 2.0]

    def test_period_and_window_are_sent_without_zero_fill(self):
        cw = MagicMock()
        cw.list_metrics.return_value = {"Metrics": []}
        cw.get_metric_data.return_value = {"MetricDataResults": []}
        _service(cw).get_machine_metrics(_op(window=7 * 86400, period=3600))
        kwargs = cw.get_metric_data.call_args.kwargs
        assert {q["MetricStat"]["Period"] for q in kwargs["MetricDataQueries"]} == {3600}
        assert (kwargs["EndTime"] - kwargs["StartTime"]).days in (6, 7)
        assert not any("Expression" in q for q in kwargs["MetricDataQueries"])
        assert kwargs["StartTime"].timestamp() % 3600 == 0


class TestCache:
    @staticmethod
    def _cw():
        cw = MagicMock()
        cw.list_metrics.return_value = {"Metrics": []}
        cw.get_metric_data.return_value = {"MetricDataResults": []}
        return cw

    def test_second_call_within_ttl_is_served_from_cache(self):
        cw = self._cw()
        svc = _service(cw)
        svc.get_machine_metrics(_op())
        svc.get_machine_metrics(_op())
        assert cw.get_metric_data.call_count == 1

    def test_different_range_is_a_different_entry(self):
        cw = self._cw()
        svc = _service(cw)
        svc.get_machine_metrics(_op())
        svc.get_machine_metrics(_op(window=7 * 86400, period=3600))
        assert cw.get_metric_data.call_count == 2

    def test_failures_are_not_cached(self):
        cw = self._cw()
        cw.get_metric_data.side_effect = _client_error("AccessDenied")
        svc = _service(cw)
        svc.get_machine_metrics(_op())
        svc.get_machine_metrics(_op())
        assert cw.get_metric_data.call_count == 2

    def test_memory_lookup_failure_is_not_cached(self):
        cw = self._cw()
        cw.list_metrics.side_effect = _client_error("Throttling")
        svc = _service(cw)
        svc.get_machine_metrics(_op())
        svc.get_machine_metrics(_op())
        assert cw.get_metric_data.call_count == 2

    def test_expired_entry_is_refetched(self, monkeypatch):
        cw = self._cw()
        svc = _service(cw)
        svc.get_machine_metrics(_op())
        real = mms.time.monotonic()
        monkeypatch.setattr(mms.time, "monotonic", lambda: real + mms._CACHE_TTL_SECONDS + 1)
        svc.get_machine_metrics(_op())
        assert cw.get_metric_data.call_count == 2

    def test_cache_size_is_bounded_and_evicts_oldest(self, monkeypatch):
        monkeypatch.setattr(mms, "_CACHE_MAX_ENTRIES", 3)
        cw = self._cw()
        svc = _service(cw)
        for i in range(5):
            svc.get_machine_metrics(_op(f"i-{i}"))
        assert len(svc._cache) == 3
        assert ("i-0", "3600:300") not in svc._cache
        assert ("i-4", "3600:300") in svc._cache
