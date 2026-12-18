"""Exercise sizing through native HostFactory files, DTOs and template storage."""

import json
from unittest.mock import Mock

import pytest

from orb.infrastructure.registry.template_extension_registry import TemplateExtensionRegistry
from orb.infrastructure.scheduler.hostfactory.field_mapping_registry import FieldMappingRegistry
from orb.infrastructure.scheduler.hostfactory.hostfactory_strategy import (
    HostFactorySchedulerStrategy,
)
from orb.infrastructure.template.factories import TemplateDTOFactory
from orb.infrastructure.template.services.template_storage_service import TemplateStorageService
from orb.providers.oci.configuration.template_extension import OCITemplateExtensionConfig
from orb.providers.oci.domain.template import OCITemplate
from orb.providers.oci.scheduler.hostfactory_field_mapping import OCIFieldMapping


@pytest.fixture
def hostfactory(monkeypatch, tmp_path):
    registry = Mock()
    registry.select_active_provider.return_value.provider_type = "oci"
    registry.resolve_api_alias.side_effect = lambda provider, api: api
    strategy = HostFactorySchedulerStrategy(provider_registry_service=registry, logger=Mock())
    path = tmp_path / "templates.json"
    monkeypatch.setattr(strategy, "get_template_paths", lambda: [str(path)])
    monkeypatch.setitem(FieldMappingRegistry._store, "oci", OCIFieldMapping())
    monkeypatch.setitem(TemplateExtensionRegistry._extensions, "oci", OCITemplateExtensionConfig)
    return strategy, path


def load_and_list(strategy, path):
    (row,) = strategy.load_templates_from_path(str(path), provider_override="oci-default")
    dto = TemplateDTOFactory().from_domain(OCITemplate.model_validate(row))
    (listed,) = strategy.format_templates_response([dto])["templates"]
    return dto, listed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cpu_override", [None, "2", "4"], ids=["automatic", "limited", "matches-initial-size"]
)
async def test_native_save_reload_and_resize(hostfactory, cpu_override):
    strategy, path = hostfactory
    row = {
        "templateId": "e5",
        "providerType": "oci",
        "providerApi": "OCICompute",
        "vmType": "VM.Standard.E5.Flex",
        "ocpus": 2,
        "memoryInGBs": 16,
        "provider_data": {"other": "preserve"},
    }
    custom = {"license": ["String", "team"]}
    if cpu_override is not None:
        custom["ncpus"] = ["Numeric", cpu_override]
        row["attributes"] = custom
    path.write_text(json.dumps({"templates": [row]}), encoding="utf-8")
    storage = TemplateStorageService(strategy, Mock())
    for _ in range(2):
        dto, listed = load_and_list(strategy, path)
        assert listed["attributes"]["ncpus"] == ["Numeric", cpu_override or "4"]
        assert listed["attributes"]["nram"] == ["Numeric", "16384"]
        assert listed["vmTypes"] == {"VM.Standard.E5.Flex": 1}
        await storage.save_template(dto)
        disk = json.loads(path.read_text(encoding="utf-8"))
        saved = disk["templates"][0]
        assert saved["provider_data"]["other"] == "preserve"
        assert saved["attributes"] == listed["attributes"]
        if cpu_override is not None:
            assert saved["attributes"]["license"] == custom["license"]
    saved.update(ocpus=4, memoryInGBs=32)
    path.write_text(json.dumps(disk), encoding="utf-8")
    _, resized = load_and_list(strategy, path)
    assert resized["attributes"]["ncpus"] == ["Numeric", cpu_override or "8"]
    assert resized["attributes"]["ncores"] == ["Numeric", "4"]
    assert resized["attributes"]["nram"] == ["Numeric", "32768"]
    if cpu_override is not None:
        assert resized["attributes"]["license"] == custom["license"]

    # Edit one previously automatic field on disk and leave the CPU policy alone.
    saved["attributes"]["nram"] = ["Numeric", "4096"]
    saved["attributes"]["license"] = ["String", "updated"]
    path.write_text(json.dumps(disk), encoding="utf-8")
    dto, edited = load_and_list(strategy, path)
    await storage.save_template(dto)
    _, reloaded = load_and_list(strategy, path)
    assert edited == reloaded
    assert reloaded["attributes"]["nram"] == ["Numeric", "4096"]
    assert reloaded["attributes"]["license"] == ["String", "updated"]


def test_fractional_arm_size_preserves_custom_attributes(hostfactory):
    strategy, _ = hostfactory
    template = OCITemplate(
        template_id="arm",
        shape="VM.Standard.A1.Flex",
        ocpus=0.5,
        memory_gbs=4,
        attributes={"license": ["String", "team"]},
    )
    dto = TemplateDTOFactory().from_domain(template)
    (row,) = strategy.format_templates_response([dto])["templates"]
    assert row["attributes"] == {
        "type": ["String", "AARCH64"],
        "nram": ["Numeric", "4096"],
        "license": ["String", "team"],
    }


@pytest.mark.parametrize("shape", ["VM.Standard.E5.Flex", "VM.Unknown.Flex"])
def test_unresolved_size_does_not_advertise_placeholder_capacity(hostfactory, shape):
    strategy, _ = hostfactory
    template = OCITemplate(template_id="unresolved", shape=shape)
    dto = TemplateDTOFactory().from_domain(template)
    (row,) = strategy.format_templates_response([dto])["templates"]
    assert row["attributes"] == {}
