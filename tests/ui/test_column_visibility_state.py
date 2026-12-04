"""Visible-column preference: each page writes a JSON array and reads older stored values."""

from __future__ import annotations

import json

import pytest


def _state(page: str, visible: str):
    if page == "machines":
        from orb.ui.pages.machines import MachinesState as cls
    elif page == "requests":
        from orb.ui.pages.requests import RequestsState as cls
    elif page == "templates":
        from orb.ui.pages.templates import TemplatesState as cls
    else:
        from orb.ui.pages.dashboard import DashboardState as cls
    s = cls.__new__(cls)
    s.visible_columns = visible
    return cls, s


# A column each page lets the user toggle.
_PAGES = {
    "machines": "private_ip",
    "requests": "template_id",
    "templates": "instance_type",
    "dashboard": "status",
}


@pytest.mark.parametrize("page", _PAGES)
def test_default_is_a_json_array_of_keys(page):
    cls, _ = _state(page, "")
    keys = json.loads(str(cls.visible_columns))
    assert isinstance(keys, list) and keys
    assert all(isinstance(k, str) for k in keys)


@pytest.mark.parametrize("page", _PAGES)
def test_toggle_off_and_on_writes_json(page):
    cls, s = _state(page, json.dumps(["a", _PAGES[page]], separators=(",", ":")))

    cls.toggle_column(s, _PAGES[page], False)
    assert s.visible_columns == '["a"]'

    cls.toggle_column(s, _PAGES[page], True)
    assert s.visible_columns == f'["a","{_PAGES[page]}"]'


@pytest.mark.parametrize("page", _PAGES)
@pytest.mark.parametrize("legacy", [",a,b,", "a,b"])
def test_toggle_reads_an_older_comma_string(page, legacy):
    cls, s = _state(page, legacy)

    cls.toggle_column(s, "c", True)

    assert s.visible_columns == '["a","b","c"]'


@pytest.mark.parametrize("page", ["machines", "requests", "templates"])
def test_normalizer_rewrites_a_legacy_value_once(page):
    cls, s = _state(page, ",a,b,")

    cls._normalize_visible_columns(s)
    assert s.visible_columns == '["a","b"]'

    cls._normalize_visible_columns(s)
    assert s.visible_columns == '["a","b"]'


def test_a_column_name_inside_another_is_not_matched():
    from orb.ui.components.view_prefs import column_token

    cls, s = _state("templates", '["key_name"]')

    assert column_token("name") not in s.visible_columns
    assert column_token("key_name") in s.visible_columns
