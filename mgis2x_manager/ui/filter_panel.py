"""Left panel: live filters, field groups and saved selection sets."""
from __future__ import annotations

import flet as ft

from ..ops.filter import TYPE_CHOICES, LayerFilter
from .common import TYPE_LABELS, hint, int_or_none, section_title

_ATTR_OPTIONS = (('any', 'Any'), ('yes', 'With attributes'), ('no', 'Without attributes'))


class FilterPanel:
    """Callbacks:

    - ``on_change()``: any filter changed (read :meth:`value`).
    - ``on_load_set(name)`` / ``on_save_set(name)`` / ``on_delete_set(name)``.
    """

    def __init__(self, theme, on_change, on_load_set, on_save_set, on_delete_set):
        self.t = theme
        self._on_change = on_change
        self._suspend = False
        ch = lambda e: self._changed()  # noqa: E731
        self.tf_text = ft.TextField(label='Name contains', dense=True, on_change=ch,
                                    hint_text='words; -word excludes')
        self.cb_types = {k: ft.Checkbox(label=TYPE_LABELS[k], value=True, on_change=ch) for k in TYPE_CHOICES}
        self.tf_min = ft.TextField(label='Min objects', dense=True, width=112, on_change=ch)
        self.tf_max = ft.TextField(label='Max objects', dense=True, width=112, on_change=ch)
        self.dd_attrs = ft.Dropdown(label='Attributes', dense=True, value='any',
                                    options=[ft.dropdown.Option(k, t) for k, t in _ATTR_OPTIONS])
        self.dd_attrs.on_select = ch
        self.sw_selected = ft.Switch(label='Only selected', value=False, on_change=ch)
        self.group_boxes = {}
        self.group_col = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, height=170)
        self.group_hint = hint('None ticked = all fields.', theme)
        self.counter = ft.Text('', size=11, color=theme.muted())
        self.dd_sets = ft.Dropdown(label='Selection sets', dense=True, options=[])
        self.tf_set = ft.TextField(label='Save selection as', dense=True)
        self.control = ft.Container(
            width=268, padding=ft.Padding.only(right=8),
            content=ft.Column([
                ft.Row([section_title('Filters', theme),
                        ft.TextButton('Clear', icon=ft.Icons.FILTER_ALT_OFF, on_click=lambda e: self.reset(notify=True))],
                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                self.counter,
                self.tf_text,
                hint('Types', theme),
                ft.Row([self.cb_types[k] for k in TYPE_CHOICES], wrap=True, spacing=0, run_spacing=0),
                ft.Row([self.tf_min, self.tf_max], spacing=8),
                self.dd_attrs,
                self.sw_selected,
                ft.Divider(height=8),
                section_title('Field groups', theme),
                self.group_hint,
                self.group_col,
                ft.Divider(height=8),
                section_title('Selection sets', theme),
                self.dd_sets,
                ft.Row([ft.TextButton('Load', icon=ft.Icons.DOWNLOAD,
                                      on_click=lambda e: self.dd_sets.value and on_load_set(self.dd_sets.value)),
                        ft.TextButton('Delete', icon=ft.Icons.DELETE_OUTLINE,
                                      on_click=lambda e: self.dd_sets.value and on_delete_set(self.dd_sets.value))],
                       spacing=0),
                ft.Row([ft.Container(self.tf_set, expand=True),
                        ft.IconButton(ft.Icons.SAVE, tooltip='Save the current selection under this name',
                                      on_click=lambda e: (self.tf_set.value or '').strip()
                                      and on_save_set(self.tf_set.value.strip()))], spacing=4),
            ], spacing=6, scroll=ft.ScrollMode.AUTO, expand=True))

    def _changed(self):
        if not self._suspend:
            self._on_change()

    # ------------------------------------------------------------------
    def set_groups(self, keys, labels=None):
        labels = labels or {}
        ch = lambda e: self._changed()  # noqa: E731
        self.group_boxes = {k: ft.Checkbox(label=k, value=False, on_change=ch,
                                           tooltip=labels.get(k)) for k in keys}
        self.group_col.controls = list(self.group_boxes.values())

    def set_sets(self, names):
        self.dd_sets.options = [ft.dropdown.Option(n) for n in sorted(names)]
        if self.dd_sets.value not in names:
            self.dd_sets.value = None

    def set_counter(self, shown, total, selected, hidden):
        txt = f'Showing {shown} of {total} layers · {selected} selected'
        if hidden:
            txt += f' ({hidden} hidden by filters)'
        self.counter.value = txt

    def value(self) -> LayerFilter:
        lo, e1 = int_or_none(self.tf_min.value)
        hi, e2 = int_or_none(self.tf_max.value)
        self.tf_min.error_text = e1 or None
        self.tf_max.error_text = e2 or None
        types = frozenset(k for k, cb in self.cb_types.items() if cb.value)
        if len(types) == len(TYPE_CHOICES):
            types = frozenset()  # all ticked = no type filter
        elif not types:
            types = frozenset({'__none__'})  # nothing ticked = nothing shown
        groups = frozenset(k for k, cb in self.group_boxes.items() if cb.value)
        attrs = {'yes': True, 'no': False}.get(self.dd_attrs.value)
        return LayerFilter(text=self.tf_text.value or '', types=types, groups=groups,
                           min_count=lo, max_count=hi, has_attrs=attrs,
                           only_selected=bool(self.sw_selected.value))

    def load(self, f: LayerFilter, notify=False):
        """Show a saved filter in the fields."""
        self._suspend = True
        try:
            self.tf_text.value = f.text
            for k, cb in self.cb_types.items():
                cb.value = (not f.types) or (k in f.types)
            self.tf_min.value = '' if f.min_count is None else str(f.min_count)
            self.tf_max.value = '' if f.max_count is None else str(f.max_count)
            self.dd_attrs.value = {True: 'yes', False: 'no'}.get(f.has_attrs, 'any')
            self.sw_selected.value = f.only_selected
            for k, cb in self.group_boxes.items():
                cb.value = k in f.groups
        finally:
            self._suspend = False
        if notify:
            self._on_change()

    def reset(self, notify=False):
        self.load(LayerFilter(), notify=notify)
