"""EPSG picker: common codes in a dropdown, any other code in a checked field."""
from __future__ import annotations

import flet as ft

from ..formats.crs import check_epsg
from .common import int_or_none

PRESETS = ((25832, 'ETRS89 / UTM 32N'), (25833, 'ETRS89 / UTM 33N'),
           (4326, 'WGS 84 (lon/lat)'), (3857, 'Web Mercator'))


class EpsgPicker:
    """``get()`` returns (code or None, error text). With ``allow_none`` an
    extra first choice (``none_label``) means "no code"."""

    def __init__(self, label, value=None, allow_none=False, none_label='No reprojection',
                 on_change=None, theme=None):
        self.allow_none = allow_none
        self._on_change = on_change
        opts = [ft.dropdown.Option('none', none_label)] if allow_none else []
        opts += [ft.dropdown.Option(str(c), f'{c} · {n}') for c, n in PRESETS]
        opts.append(ft.dropdown.Option('other', 'Other EPSG…'))
        self.dd = ft.Dropdown(label=label, dense=True, width=250, options=opts)
        self.dd.on_select = self._changed
        self.tf = ft.TextField(label='EPSG code', dense=True, width=120, visible=False, on_change=self._changed)
        self.info = ft.Text('', size=10, color=theme.muted() if theme else None)
        self.control = ft.Row([self.dd, self.tf, self.info], wrap=True, spacing=6,
                              vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.set(value)

    def set(self, value) -> None:
        try:
            value = int(value) if value not in (None, '') else None
        except (TypeError, ValueError):
            value = None
        if value is None:
            self.dd.value = 'none' if self.allow_none else 'other'
            self.tf.value = ''
        elif value in dict(PRESETS):
            self.dd.value = str(value)
        else:
            self.dd.value = 'other'
            self.tf.value = str(value)
        self.get()

    def get(self) -> tuple:
        other = self.dd.value == 'other'
        self.tf.visible = other
        self.tf.error_text = None
        self.info.value = ''
        if self.dd.value == 'none':
            return None, ''
        if not other:
            return int(self.dd.value), ''
        v, err = int_or_none(self.tf.value)
        if err:
            self.tf.error_text = err
            return None, 'EPSG must be a whole number.'
        if v is None:
            return None, 'Enter an EPSG code.'
        ok, name = check_epsg(v)
        if not ok:
            self.tf.error_text = name
            return None, f'Unknown EPSG code {v}.'
        self.info.value = name
        return v, ''

    def _changed(self, e=None):
        self.get()
        if self._on_change is not None:
            self._on_change(e)
