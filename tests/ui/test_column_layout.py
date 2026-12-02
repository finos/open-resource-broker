"""Column layout: stored value handling and the drag script's single commit per gesture."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import textwrap

import pytest

KEYS = ["request_id", "status", "template_id", "created_at"]


def test_empty_or_unreadable_layout_gives_the_defaults() -> None:
    from orb.ui.components.column_layout import merge_layout

    default = {"order": KEYS, "widths": {}}
    assert merge_layout("", KEYS) == default
    assert merge_layout("not json", KEYS) == default
    assert merge_layout("[1, 2]", KEYS) == default
    assert merge_layout('{"order": "x", "widths": []}', KEYS) == default


def test_unknown_keys_are_dropped_and_missing_ones_follow_in_default_order() -> None:
    from orb.ui.components.column_layout import merge_layout

    saved = json.dumps(
        {"order": ["created_at", "gone", "status", "status"], "widths": {"gone": 90, "status": 120}}
    )

    layout = merge_layout(saved, KEYS)

    assert layout["order"] == ["created_at", "status", "request_id", "template_id"]
    assert layout["widths"] == {"status": 120}


def test_widths_are_clamped_and_non_numbers_dropped() -> None:
    from orb.ui.components.column_layout import MAX_WIDTH, MIN_WIDTH, merge_layout

    saved = json.dumps(
        {"widths": {"request_id": 5, "status": 99999, "template_id": "wide", "created_at": True}}
    )

    assert merge_layout(saved, KEYS)["widths"] == {"request_id": MIN_WIDTH, "status": MAX_WIDTH}


def test_serialize_round_trips_through_merge() -> None:
    from orb.ui.components.column_layout import merge_layout, serialize_layout

    order = ["status", "request_id", "template_id", "created_at"]

    assert merge_layout(serialize_layout(order, {"status": 140}), KEYS) == {
        "order": order,
        "widths": {"status": 140},
    }


def test_layout_var_uses_the_per_page_key_pattern() -> None:
    from orb.ui.components.view_prefs import column_layout_var

    var = column_layout_var("machines")

    assert (
        getattr(var, "storage_name", None) or getattr(var, "name") == "orb-machines-column-layout"
    )
    assert str(var) == ""


_HARNESS = r"""
const handlers = {};
const dispatched = [];
let observed = 0;

class FakeEl {
  constructor(tag, attrs = {}, rect = null, parent = null) {
    this.tag = tag; this.attrs = attrs; this.rectv = rect; this.parent = parent;
    this.children = []; this.style = {}; this.classes = attrs.class ? attrs.class.split(' ') : [];
  }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  hasAttribute(n) { return n in this.attrs; }
  getBoundingClientRect() { return this.rectv || {left: 0, width: 0}; }
  matches(sel) {
    if (sel === 'th[data-col-key]') return this.tag === 'th' && 'data-col-key' in this.attrs;
    if (sel === 'table[data-orb-page]') return this.tag === 'table' && 'data-orb-page' in this.attrs;
    if (sel === '.orb-col-resize') return this.classes.includes('orb-col-resize');
    return false;
  }
  closest(sel) { let n = this; while (n) { if (n.matches(sel)) return n; n = n.parent; } return null; }
  get nextSibling() { const s = this.parent.children; return s[s.indexOf(this) + 1] || null; }
  insertBefore(c, ref) {
    const s = this.children; s.splice(s.indexOf(c), 1);
    s.splice(ref ? s.indexOf(ref) : s.length, 0, c);
  }
  querySelector(sel) { return sel === 'thead tr' ? this.headRow : null; }
  querySelectorAll(sel) { return sel === 'tr' ? [this.headRow, ...this.bodyRows] : []; }
}

const table = new FakeEl('table', {'data-orb-page': 'machines', 'data-orb-layout': ''});
table.headRow = new FakeEl('tr', {}, null, table);
table.bodyRows = [new FakeEl('tr', {}, null, table)];
const keys = ['a', 'b', 'c'];
const mk = (row, tag) => keys.map((k, i) => {
  const c = new FakeEl(tag, {'data-col-key': k}, {left: i * 100, width: 100}, row);
  row.children.push(c); return c;
});
const heads = mk(table.headRow, 'th');
mk(table.bodyRows[0], 'td');
const handle = new FakeEl('div', {class: 'orb-col-resize'}, null, heads[1]);
heads[1].children.push(handle);

const inputValue = {v: ''};
const input = {dispatchEvent(e) { dispatched.push(inputValue.v); return true; }};
const proto = {};
Object.defineProperty(proto, 'value', {set(v) { inputValue.v = v; }, get() { return inputValue.v; }});

global.window = {HTMLInputElement: {prototype: proto}};
global.Event = class { constructor(t) { this.type = t; } };
global.MutationObserver = class { observe() { observed += 1; } };
global.document = {
  body: {},
  addEventListener(t, fn) { (handlers[t] = handlers[t] || []).push(fn); },
  getElementById(id) { return id === 'orb-col-layout-machines' ? input : null; },
  querySelectorAll(sel) { return sel === 'table[data-orb-page]' ? [table] : []; },
};
eval(process.argv[1]);
const fire = (t, e) => (handlers[t] || []).forEach(fn => fn(e));
const ptr = (target, x) => ({target, clientX: x, button: 0, preventDefault() {}, stopPropagation() {}});
const result = {};

// resize column b: 40 pointermoves, then release
fire('pointerdown', ptr(handle, 200));
for (let i = 1; i <= 40; i++) fire('pointermove', ptr(handle, 200 + i));
result.resizeMoves = dispatched.length;
fire('pointerup', ptr(handle, 240));
result.resizeCommits = dispatched.length;
result.resizeLayout = JSON.parse(dispatched[0]);

// reorder: drag header a past c, 40 pointermoves, then release
dispatched.length = 0;
fire('pointerdown', ptr(heads[0], 10));
for (let i = 1; i <= 40; i++) fire('pointermove', ptr(heads[0], 10 + i * 7));
result.reorderMoves = dispatched.length;
fire('pointerup', ptr(heads[0], 290));
result.reorderCommits = dispatched.length;
result.reorderLayout = JSON.parse(dispatched[0]);

// a press and release without moving commits nothing
dispatched.length = 0;
fire('pointerdown', ptr(heads[2], 250));
fire('pointerup', ptr(heads[2], 250));
result.clickCommits = dispatched.length;
console.log(JSON.stringify(result));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_drag_sends_nothing_while_moving_and_one_commit_on_release() -> None:
    from orb.ui.components.column_layout import COLUMN_LAYOUT_JS

    out = subprocess.run(
        ["node", "-e", textwrap.dedent(_HARNESS), COLUMN_LAYOUT_JS],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    ).stdout
    result = json.loads(out.strip().splitlines()[-1])

    assert result["resizeMoves"] == 0 and result["reorderMoves"] == 0
    assert result["resizeCommits"] == 1 and result["reorderCommits"] == 1
    assert result["resizeLayout"]["widths"] == {"b": 140}
    assert result["reorderLayout"]["order"] == ["b", "c", "a"]
    assert result["clickCommits"] == 0


_PROBE = r"""
import json
import reflex as rx
from orb.ui.components.list_grid_view import ColumnDef, list_grid_view

class S(rx.State):
    rows: list[dict[str, str]] = []
    vis: str = ",a,b,"
    sk: str = ""
    sd: str = "asc"
    @rx.event
    def set_sort(self, key: str) -> None:
        self.sk = key

cols = [ColumnDef("_select", "", lockable=True), ColumnDef("a", "A", sortable=True), ColumnDef("b", "B")]
comp = list_grid_view(rows=S.rows, columns=cols, view_mode=S.sk, visible_columns=S.vis, sort_key=S.sk,
                      sort_dir=S.sd, card_renderer=lambda r: rx.text("x"), on_sort=S.set_sort, column_layout="probe")
seen = []
def walk(c):
    if not hasattr(c, "children"):
        return
    seen.append(c)
    for ch in c.children:
        walk(ch)
walk(comp)
out = {"tags": sorted({getattr(c, "tag", "") or "" for c in seen})}
out["th_keys"] = [dict(c.custom_attrs).get("data-col-key") for c in seen if getattr(c, "tag", "") == "Table.ColumnHeaderCell"]
out["triggers"] = sorted({k for c in seen for k in c.event_triggers})
out["handles"] = sum(1 for c in seen if "orb-col-resize" in str(getattr(c, "class_name", "")))
out["table_attrs"] = [sorted(dict(c.custom_attrs)) for c in seen if getattr(c, "tag", "") == "Table.Root"]
print(json.dumps(out))

"""


def _build_probe() -> dict:
    """Build a real list view in a fresh interpreter (this suite stubs reflex).

    The CI job installs the ``ui`` extra, so an unusable reflex there is a
    failure; elsewhere the probe is skipped.
    """
    unusable = pytest.fail if os.environ.get("CI") else pytest.skip
    try:
        result = subprocess.run(
            [sys.executable, "-c", _PROBE], capture_output=True, text=True, timeout=120
        )
    except subprocess.TimeoutExpired:
        unusable("reflex probe timed out")
    if result.returncode != 0:
        unusable(f"reflex is not usable here: {result.stderr[-200:]}")
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_every_column_header_carries_its_key() -> None:
    probe = _build_probe()

    assert probe["th_keys"] == ["_select", "a", "b"]


def test_only_movable_columns_get_a_resize_handle() -> None:
    assert _build_probe()["handles"] == 2


def test_no_pointer_or_mouse_move_event_reaches_the_server() -> None:
    triggers = _build_probe()["triggers"]

    # on_change is the hidden input a finished drag writes into; on_click is sorting
    assert [t for t in triggers if "move" in t or "drag" in t or "pointer" in t] == []
    assert "on_change" in triggers


def test_table_exposes_page_and_layout_to_the_script() -> None:
    assert _build_probe()["table_attrs"] == [["data-orb-layout", "data-orb-page"]]
