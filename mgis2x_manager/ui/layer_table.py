"""Layer table: one row per layer, flat or grouped by field.

Rows are built once per project and reused; filtering and sorting only
change which rows are listed, in what order, and their selected state.
"""
from __future__ import annotations

import flet as ft

from ..ops.filter import layer_type_key
from ..ops.groups import describe_group
from .common import TYPE_ICONS, TYPE_LABELS

# (key, title, width or None for expand); key matches ops.filter.SORT_KEYS
COLUMNS = (
    ('index', '#', 46),
    ('name', 'Layer', None),
    ('type', 'Type', 104),
    ('count', 'Objects', 74),
    ('cols', 'Attrs', 56),
    ('group', 'Field group', 170),
)
CHECK_W = 40


class LayerTable:
    """Callbacks:

    - ``on_toggle(index, value)``: a row checkbox changed.
    - ``on_open(index)``: a row was clicked (preview).
    - ``on_group_toggle(key, value)``: a group checkbox changed.
    - ``on_group_action(key, action)``: 'plots_ab' or 'all'.
    - ``on_sort(key)``: a column header was clicked.
    - ``on_select_visible(value)``: the header checkbox changed.
    """

    def __init__(self, theme, on_toggle, on_open, on_group_toggle, on_group_action,
                 on_sort, on_select_visible):
        self.t = theme
        self.on_toggle = on_toggle
        self.on_open = on_open
        self.on_group_toggle = on_group_toggle
        self.on_group_action = on_group_action
        self.on_sort = on_sort
        self.on_select_visible = on_select_visible
        self._rows = {}       # index -> (container, checkbox, layer)
        self._expanded = set()
        self.sort_key = 'index'
        self.ascending = True
        self.cb_all = ft.Checkbox(value=False, tooltip='Select / clear all shown layers',
                                  on_change=lambda e: self.on_select_visible(bool(e.control.value)))
        self.header = ft.Row(spacing=0)
        self.body = ft.ListView(spacing=0, expand=True)
        self.empty_hint = ft.Text('Open a project to list its layers.', size=11, italic=True,
                                  color=theme.muted())
        self.control = ft.Column([
            ft.Container(self.header, padding=ft.Padding.only(left=4, right=4, bottom=2),
                         border=ft.Border.only(bottom=ft.BorderSide(1, theme.border()))),
            ft.Container(self.empty_hint, padding=12),
            self.body,
        ], spacing=0, expand=True)
        self._build_header()

    # ------------------------------------------------------------------
    def _build_header(self):
        cells = [ft.Container(self.cb_all, width=CHECK_W)]
        for key, title, width in COLUMNS:
            arrow = ''
            if key == self.sort_key:
                arrow = ' ▲' if self.ascending else ' ▼'
            txt = ft.Text(title + arrow, size=11, weight=ft.FontWeight.BOLD, color=self.t.text())
            cells.append(ft.Container(txt, width=width, expand=width is None, padding=ft.Padding.only(left=4),
                                      on_click=lambda e, k=key: self.on_sort(k),
                                      tooltip=f'Sort by {title.lower()}'))
        self.header.controls = cells

    def set_sort(self, key, ascending):
        self.sort_key, self.ascending = key, ascending
        self._build_header()

    def set_layers(self, layers):
        """Build the row controls for a newly opened project."""
        self._rows = {}
        self._expanded = set()
        for lyr in layers:
            self._rows[lyr.index] = self._make_row(lyr)
        self.empty_hint.visible = not layers

    def _cell(self, content, width):
        return ft.Container(content, width=width, expand=width is None, padding=ft.Padding.only(left=4))

    def _make_row(self, lyr):
        usable = lyr.exportable
        color = self.t.text() if usable else self.t.disabled()
        tkey = layer_type_key(lyr)
        cb = ft.Checkbox(value=False, disabled=not usable,
                         tooltip=None if usable else 'Empty or unsupported layer: nothing to export',
                         on_change=lambda e, i=lyr.index: self.on_toggle(i, bool(e.control.value)))
        cols = ', '.join(c.name for c in lyr.columns)
        row = ft.Row([
            ft.Container(cb, width=CHECK_W),
            self._cell(ft.Text(str(lyr.index), size=11, color=color), 46),
            self._cell(ft.Text(lyr.name, size=12, color=color, max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS, tooltip=lyr.source_name), None),
            self._cell(ft.Row([ft.Icon(TYPE_ICONS.get(tkey, ft.Icons.HELP_OUTLINE), size=14, color=color),
                               ft.Text(TYPE_LABELS.get(tkey, tkey), size=11, color=color)], spacing=4), 104),
            self._cell(ft.Text(str(lyr.count), size=11, color=color), 74),
            self._cell(ft.Text(str(len(lyr.columns)) if lyr.columns else '', size=11, color=color,
                               tooltip=cols or None), 56),
            self._cell(ft.Text(lyr.group or '', size=11, color=self.t.muted(), max_lines=1,
                               overflow=ft.TextOverflow.ELLIPSIS, tooltip=lyr.group or None), 170),
        ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        cont = ft.Container(row, padding=ft.Padding.only(left=4, right=4, top=1, bottom=1),
                            border_radius=4, on_click=lambda e, i=lyr.index: self.on_open(i))
        return (cont, cb, lyr)

    # ------------------------------------------------------------------
    def _paint(self, index, selected):
        cont, cb, lyr = self._rows[index]
        cb.value = index in selected
        cont.bgcolor = self.t.selected() if index in selected else None
        return cont

    def toggle_expanded(self, key):
        if key in self._expanded:
            self._expanded.discard(key)
        else:
            self._expanded.add(key)

    def _group_header(self, key, members, visible_members, selected):
        usable = [l.index for l in members if l.exportable]
        all_sel = bool(usable) and all(i in selected for i in usable)
        expanded = key in self._expanded
        cb = ft.Checkbox(value=all_sel, disabled=not usable, tooltip='Select / clear every layer of this field',
                         on_change=lambda e, k=key: self.on_group_toggle(k, bool(e.control.value)))
        btn = ft.IconButton(ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE, icon_size=18,
                            tooltip='Collapse' if expanded else 'Expand',
                            on_click=lambda e, k=key: self.on_group_action(k, 'expand'))
        shown = '' if len(visible_members) == len(members) else f' ({len(visible_members)} shown)'
        row = ft.Row([
            ft.Container(cb, width=CHECK_W),
            btn,
            ft.Text(key, size=12, weight=ft.FontWeight.BOLD, color=self.t.text()),
            ft.Text(describe_group(members) + shown, size=11, color=self.t.muted(),
                    expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ft.TextButton('Plots + AB lines', tooltip='Select this field\'s plot polygons and AB lines',
                          on_click=lambda e, k=key: self.on_group_action(k, 'plots_ab')),
            ft.TextButton('All', tooltip='Select every layer of this field',
                          on_click=lambda e, k=key: self.on_group_action(k, 'all')),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return ft.Container(row, bgcolor=self.t.group_bg(), border_radius=4,
                            padding=ft.Padding.only(left=4, right=4, top=2, bottom=2))

    def refresh(self, visible, selected, grouped=False, groups=None):
        """Show ``visible`` layers (already filtered and sorted).

        In grouped mode ``groups`` maps key -> all member layers; a group is
        listed when at least one member is visible.
        """
        selected = set(selected)
        usable_visible = [l.index for l in visible if l.exportable]
        self.cb_all.value = bool(usable_visible) and all(i in selected for i in usable_visible)
        if not grouped:
            self.body.controls = [self._paint(l.index, selected) for l in visible]
            return
        vis_ids = {l.index for l in visible}
        out = []
        order = []
        for l in visible:  # groups in the order of their first visible member
            if l.group not in order:
                order.append(l.group)
        for key in order:
            members = (groups or {}).get(key, [])
            vm = [l for l in visible if l.group == key]
            out.append(self._group_header(key, members, vm, selected))
            if key in self._expanded:
                out.extend(self._paint(l.index, selected) for l in vm if l.index in vis_ids)
        self.body.controls = out
