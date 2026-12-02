"""Column resize and reorder for list views.

Dragging happens entirely in the browser. While a pointer moves, a small script
changes the header cell width or marks the dragged header and sends nothing to the
server. When the pointer is released it writes the new layout, once, into a hidden
input whose ``on_change`` fires one state event; that event stores the layout in a
``LocalStorage`` var (see ``view_prefs.column_layout_var``) so it persists across
sessions. The var is also exposed on the table as ``data-orb-layout`` and the script
re-applies it whenever it changes or rows are re-rendered.

The stored value is JSON: ``{"order": [column keys], "widths": {key: pixels}}``. An
empty value means the defaults. Locked columns (selection, row actions) are never
moved or resized.
"""

from __future__ import annotations

import json
from typing import Any

import reflex as rx

from .view_prefs import column_layout_var

MIN_WIDTH = 60
MAX_WIDTH = 800


def merge_layout(saved: str, keys: list[str]) -> dict[str, Any]:
    """The layout for ``keys`` given the stored JSON in ``saved``.

    Stored keys that are no longer columns are dropped, columns the stored order
    does not name follow in their default order, widths are clamped and anything
    unreadable falls back to the defaults.
    """
    try:
        stored = json.loads(saved) if saved else {}
    except ValueError:
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    stored_order = stored.get("order") if isinstance(stored.get("order"), list) else []
    order = [k for k in dict.fromkeys(stored_order) if k in keys]
    order += [k for k in keys if k not in order]
    stored_widths = stored.get("widths") if isinstance(stored.get("widths"), dict) else {}
    widths = {}
    for key, width in stored_widths.items():
        if key in keys and isinstance(width, (int, float)) and not isinstance(width, bool):
            widths[key] = max(MIN_WIDTH, min(MAX_WIDTH, round(width)))
    return {"order": order, "widths": widths}


def serialize_layout(order: list[str], widths: dict[str, int]) -> str:
    """The JSON stored in the layout var."""
    return json.dumps({"order": order, "widths": widths}, separators=(",", ":"), sort_keys=True)


_states: dict[str, type] = {}


def column_layout_state(page: str) -> type:
    """The state class that holds and stores the column layout of ``page``.

    One class per page keeps each page's layout under its own
    ``orb-<page>-column-layout`` key.
    """
    if page in _states:
        return _states[page]

    class _ColumnLayout(rx.State):
        """Holds the stored column layout of one page."""

        layout: str = column_layout_var(page)

        @rx.event
        def commit_layout(self, value: str) -> None:
            """Store the layout a drag ended with (one event per drag)."""
            self.layout = value

    _ColumnLayout.__name__ = _ColumnLayout.__qualname__ = f"ColumnLayout_{page}"
    setattr(_ColumnLayout, "page", page)
    _states[page] = _ColumnLayout
    return _ColumnLayout


def commit_input(state: Any) -> rx.Component:
    """The hidden input the script writes the finished layout into."""
    return rx.el.input(
        id=f"orb-col-layout-{state.page}",
        type="text",
        value=state.layout,
        on_change=state.commit_layout,
        display="none",
        aria_hidden="true",
    )


def resize_handle() -> rx.Component:
    """The strip at the right edge of a header cell that starts a resize."""
    return rx.box(
        class_name="orb-col-resize",
        position="absolute",
        top="0",
        right="0",
        width="6px",
        height="100%",
        cursor="col-resize",
        user_select="none",
        touch_action="none",
        _hover={"background": rx.color("blue", 6)},
    )


COLUMN_LAYOUT_JS = r"""
(function () {
  if (window.__orbColumnLayout) { window.__orbColumnLayout.applyAll(); return; }
  var MIN = %(min)d, MAX = %(max)d, DRAG_PX = 4;
  var drag = null, suppressClick = false;

  function parse(text) {
    try {
      var v = JSON.parse(text || '{}');
      return {
        order: Array.isArray(v.order) ? v.order : [],
        widths: v.widths && typeof v.widths === 'object' ? v.widths : {}
      };
    } catch (e) { return {order: [], widths: {}}; }
  }
  function clamp(w) { return Math.max(MIN, Math.min(MAX, Math.round(w))); }
  function keyOf(cell) { return cell.getAttribute('data-col-key'); }
  function movable(cell) { return keyOf(cell) && !cell.hasAttribute('data-col-locked'); }
  function setWidth(cell, w) {
    cell.style.width = w + 'px'; cell.style.minWidth = w + 'px'; cell.style.maxWidth = w + 'px';
  }
  function rows(table) { return Array.prototype.slice.call(table.querySelectorAll('tr')); }
  function movableCells(row) { return Array.prototype.filter.call(row.children, movable); }
  function headerKeys(table) {
    var head = table.querySelector('thead tr');
    return head ? movableCells(head).map(keyOf) : [];
  }

  function apply(table) {
    var layout = parse(table.getAttribute('data-orb-layout'));
    var rank = {};
    layout.order.forEach(function (k, i) { rank[k] = i; });
    rows(table).forEach(function (row) {
      var cells = movableCells(row);
      cells.forEach(function (c) {
        var w = layout.widths[keyOf(c)];
        if (w) setWidth(c, clamp(w));
      });
      if (!cells.length) return;
      var sorted = cells.slice().sort(function (a, b) {
        var ra = rank[keyOf(a)], rb = rank[keyOf(b)];
        return (ra === undefined ? 1e6 : ra) - (rb === undefined ? 1e6 : rb);
      });
      var same = sorted.every(function (c, i) { return c === cells[i]; });
      if (same) return;
      var ref = cells[cells.length - 1].nextSibling;
      sorted.forEach(function (c) { row.insertBefore(c, ref); });
    });
  }
  function applyAll() {
    Array.prototype.forEach.call(document.querySelectorAll('table[data-orb-page]'), apply);
  }

  // The one place a drag reaches the server: write the layout into the hidden input
  // and fire its input event, which becomes a single state event.
  function commit(table, layout) {
    var input = document.getElementById('orb-col-layout-' + table.getAttribute('data-orb-page'));
    if (!input) return;
    var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(input, JSON.stringify(layout));
    input.dispatchEvent(new Event('input', {bubbles: true}));
  }

  function targetIndex(table, x, key) {
    var head = table.querySelector('thead tr');
    var others = movableCells(head).filter(function (c) { return keyOf(c) !== key; });
    var index = 0;
    others.forEach(function (c) {
      var r = c.getBoundingClientRect();
      if (x > r.left + r.width / 2) index += 1;
    });
    return index;
  }

  function closest(el, selector) { return el && el.closest ? el.closest(selector) : null; }

  document.addEventListener('pointerdown', function (e) {
    if (e.button !== 0) return;
    var th = closest(e.target, 'th[data-col-key]');
    var table = closest(th, 'table[data-orb-page]');
    if (!table || th.hasAttribute('data-col-locked')) return;
    if (closest(e.target, '.orb-col-resize')) {
      drag = {type: 'resize', th: th, table: table, startX: e.clientX,
              startW: th.getBoundingClientRect().width, width: null};
      e.preventDefault();
    } else {
      drag = {type: 'reorder', th: th, table: table, startX: e.clientX, moved: false};
    }
  });

  // Moving only touches the DOM; nothing is sent while the pointer moves.
  document.addEventListener('pointermove', function (e) {
    if (!drag) return;
    if (drag.type === 'resize') {
      drag.width = clamp(drag.startW + e.clientX - drag.startX);
      setWidth(drag.th, drag.width);
    } else if (Math.abs(e.clientX - drag.startX) > DRAG_PX) {
      drag.moved = true;
      drag.th.style.opacity = '0.5';
    }
  });

  document.addEventListener('pointerup', function (e) {
    if (!drag) return;
    var d = drag; drag = null;
    d.th.style.opacity = '';
    var layout = parse(d.table.getAttribute('data-orb-layout'));
    var keys = headerKeys(d.table);
    if (d.type === 'resize') {
      if (d.width === null) return;
      layout.widths[keyOf(d.th)] = d.width;
      layout.order = keys;
      suppressClick = true;
      commit(d.table, layout);
    } else if (d.moved) {
      var key = keyOf(d.th);
      var order = keys.filter(function (k) { return k !== key; });
      order.splice(targetIndex(d.table, e.clientX, key), 0, key);
      layout.order = order;
      suppressClick = true;
      commit(d.table, layout);
    }
  });

  document.addEventListener('pointercancel', function () {
    if (!drag) return;
    var table = drag.table; drag.th.style.opacity = ''; drag = null; apply(table);
  });

  // A finished drag must not also sort the column it started on.
  document.addEventListener('click', function (e) {
    if (!suppressClick) return;
    suppressClick = false;
    e.stopPropagation(); e.preventDefault();
  }, true);

  var observer = new MutationObserver(applyAll);
  observer.observe(document.body, {childList: true, subtree: true, attributes: true,
                                   attributeFilter: ['data-orb-layout']});
  window.__orbColumnLayout = {applyAll: applyAll, apply: apply};
  applyAll();
})();
""" % {"min": MIN_WIDTH, "max": MAX_WIDTH}
