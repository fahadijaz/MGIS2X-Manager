"""Preset row for the export dialogs: load, save as, delete."""
from __future__ import annotations

import flet as ft

from ..ops.presets import delete_preset, get_preset, preset_names, save_preset


class PresetBar:
    """``get_values()`` returns the dialog's current setup; ``apply_values(d)`` loads one;
    ``persist()`` writes the settings file."""

    def __init__(self, kind, settings, persist, get_values, apply_values):
        self.kind = kind
        self.settings = settings
        self.persist = persist
        self.get_values = get_values
        self.apply_values = apply_values
        self.dd = ft.Dropdown(label='Preset', dense=True, width=230, options=[])
        self.dd.on_select = lambda e: self.load(self.dd.value)
        self.tf = ft.TextField(label='Save this setup as', dense=True, width=200,
                               on_submit=lambda e: self.save(self.tf.value))
        self.status = ft.Text('', size=10)
        self.control = ft.Row([
            self.dd,
            ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip='Delete the chosen preset',
                          on_click=lambda e: self.delete(self.dd.value)),
            self.tf,
            ft.IconButton(ft.Icons.SAVE, tooltip='Save the current setup as a preset (all projects)',
                          on_click=lambda e: self.save(self.tf.value)),
            self.status,
        ], spacing=4, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self._refresh()

    def _refresh(self, value=None):
        names = preset_names(self.settings, self.kind)
        self.dd.options = [ft.dropdown.Option(n) for n in names]
        self.dd.value = value if value in names else None
        self.dd.hint_text = None if names else 'No presets yet'

    def load(self, name):
        vals = get_preset(self.settings, self.kind, name) if name else None
        if vals is None:
            return
        self.apply_values(vals)
        self.status.value = f'Loaded "{name}".'

    def save(self, name):
        try:
            name = save_preset(self.settings, self.kind, name, self.get_values())
        except ValueError as ex:
            self.status.value = str(ex)
            return
        self._persist()
        self.tf.value = ''
        self._refresh(name)
        self.status.value = f'Saved "{name}".'

    def delete(self, name):
        if not name:
            return
        delete_preset(self.settings, self.kind, name)
        self._persist()
        self._refresh()
        self.status.value = f'Deleted "{name}".'

    def _persist(self):
        if callable(self.persist):
            try:
                self.persist()
            except Exception:
                pass
