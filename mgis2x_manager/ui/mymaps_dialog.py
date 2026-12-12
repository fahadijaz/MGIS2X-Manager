"""Export for Google My Maps dialog (KML)."""
from __future__ import annotations

from datetime import datetime

import flet as ft

from ..ops.mymaps_job import (DEFAULT_TEMPLATES, NAME_LABEL, NAME_LAYER_N, MyMapsOptions,
                              plan_summary, polygon_layers)
from ..ops.naming import is_under_onedrive
from .common import close_dialog, hint, int_or_none, pick_folder
from .epsg import EpsgPicker
from .preset_bar import PresetBar

HOW_TO = 'In Google My Maps: Add layer → Import → choose the file. Each file becomes one layer.'


class MyMapsDialog:
    """``on_run(opts, remembered)`` starts the job."""

    def __init__(self, page, theme, layers, project_name, map_epsg, last: dict, on_run, presets=None):
        """``presets``: optional (settings, persist) to show the preset row."""
        self.page = page
        self.map_epsg = map_epsg
        self.t = theme
        self.layers = layers
        self.project = project_name
        self.on_run = on_run
        last = last or {}
        ch = lambda e: self._update()  # noqa: E731
        polys, _ = polygon_layers(layers)
        columns = []
        for l in polys:
            for c in l.columns:
                if c.name not in columns:
                    columns.append(c.name)

        self.rg_mode = ft.RadioGroup(value=last.get('mode', 'plots'), on_change=ch, content=ft.Column([
            ft.Radio(value='plots', label='Plots per field: one KML per layer with every plot polygon'),
            ft.Radio(value='outlines', label='Field outlines: one KML, one polygon per layer from its corners'),
        ], spacing=0))
        name_opts = [ft.dropdown.Option(NAME_LABEL, 'MiniGIS label'),
                     ft.dropdown.Option(NAME_LAYER_N, 'Layer name + number')]
        name_opts += [ft.dropdown.Option('attr:' + c, f'Attribute: {c}') for c in columns]
        keys = {o.key for o in name_opts}
        self._name_keys = keys
        self.dd_name = ft.Dropdown(label='Plot names from', dense=True, width=300, options=name_opts,
                                   value=last.get('name_from') if last.get('name_from') in keys else NAME_LABEL)
        self.dd_name.on_select = ch
        self.dd_method = ft.Dropdown(label='Outline shape', dense=True, width=300,
                                     value=last.get('method', 'corners'),
                                     options=[ft.dropdown.Option('corners', '4 corners (rotated rectangle)'),
                                              ft.dropdown.Option('hull', 'Convex hull (irregular fields)')])
        self.dd_method.on_select = ch
        self.tf_dir = ft.TextField(label='Output folder', value=last.get('out_dir', ''), dense=True, expand=True,
                                   on_change=ch)
        self.tf_template = ft.TextField(label='File name', value=last.get('template', ''), dense=True,
                                        on_change=ch, hint_text='{project} {layer} {field} {date} {time} {n}')
        self.cb_sub = ft.Checkbox(label='Put the files in a timestamped subfolder', value=last.get('subfolder', False),
                                  on_change=ch)
        self.ep_src = EpsgPicker('Source EPSG', last.get('src_epsg') or map_epsg, on_change=ch, theme=theme)
        self.tf_dec = ft.TextField(label='Decimals', value=str(last.get('decimals', 7)), dense=True, width=100,
                                   on_change=ch)
        self.cb_attrs = ft.Checkbox(label='Include attributes', value=last.get('include_attrs', True), on_change=ch)
        self.cb_kmz = ft.Checkbox(label='Zipped (.kmz)', value=last.get('kmz', False), on_change=ch)
        self.summary = ft.Text('', size=12)
        self.warn = ft.Text('', size=11, color=theme.warn(), visible=False)
        self.plots_box = ft.Row([self.dd_name], wrap=True)
        self.outline_box = ft.Row([self.dd_method], wrap=True)
        self.btn_run = ft.Button('Export', icon=ft.Icons.PLAY_ARROW, on_click=lambda e: self._run())
        self.presets = PresetBar('mymaps', presets[0], presets[1], self.remembered, self.apply) if presets else None

        async def _pick(e):
            p = await pick_folder(self.tf_dir.value)
            if p:
                self.tf_dir.value = p
                self._update()

        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text('Export for Google My Maps'),
            content=ft.Container(width=640, content=ft.Column(([self.presets.control] if self.presets else []) + [
                self.summary,
                self.rg_mode,
                self.plots_box,
                self.outline_box,
                ft.Row([self.tf_dir, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick)]),
                self.tf_template,
                self.cb_sub,
                self.warn,
                ft.ExpansionTile(title=ft.Text('Advanced', size=12), controls=[ft.Column([
                    self.ep_src.control,
                    ft.Row([self.tf_dec, self.cb_attrs, self.cb_kmz], wrap=True),
                    hint('Shapes are converted to WGS 84 (lon/lat) for My Maps. Source EPSG defaults to the '
                         'project\'s. 7 decimals ≈ 1 cm.', theme),
                ], spacing=8)], expanded=False),
                hint(HOW_TO, theme),
            ], spacing=10, tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton('Cancel', on_click=lambda e: close_dialog(page)), self.btn_run])
        self._update()

    def apply(self, d: dict) -> None:
        """Load a saved setup (a preset, or the project's last choices) into the fields.

        A plot-name attribute this selection does not have falls back to the label.
        """
        d = d or {}
        self.rg_mode.value = d.get('mode') if d.get('mode') in ('plots', 'outlines') else 'plots'
        self.dd_name.value = d.get('name_from') if d.get('name_from') in self._name_keys else NAME_LABEL
        self.dd_method.value = d.get('method') if d.get('method') in ('corners', 'hull') else 'corners'
        self.tf_dir.value = d.get('out_dir', '') or ''
        self.tf_template.value = d.get('template', '') or ''
        self.cb_sub.value = bool(d.get('subfolder', False))
        self.ep_src.set(d.get('src_epsg') or self.map_epsg)
        self.tf_dec.value = str(d.get('decimals', 7))
        self.cb_attrs.value = bool(d.get('include_attrs', True))
        self.cb_kmz.value = bool(d.get('kmz', False))
        self._update()

    def options(self):
        src, e1 = self.ep_src.get()
        dec, e2 = int_or_none(self.tf_dec.value)
        self.tf_dec.error_text = e2 or None
        if e2:
            return None, 'Decimals must be a whole number.'
        if e1 and e1 != 'Enter an EPSG code.':
            return None, e1
        opts = MyMapsOptions(mode=self.rg_mode.value or 'plots', out_dir=(self.tf_dir.value or '').strip(),
                             template=(self.tf_template.value or '').strip(), subfolder=bool(self.cb_sub.value),
                             name_from=self.dd_name.value or NAME_LABEL, method=self.dd_method.value or 'corners',
                             src_epsg=src, decimals=7 if dec is None else dec,
                             include_attrs=bool(self.cb_attrs.value), kmz=bool(self.cb_kmz.value))
        errs = opts.validate()
        if not polygon_layers(self.layers)[0]:
            errs.insert(0, 'No polygon layers selected: only polygon layers go to My Maps.')
        return (None, errs[0]) if errs else (opts, '')

    def _update(self):
        mode = self.rg_mode.value or 'plots'
        self.plots_box.visible = mode == 'plots'
        self.outline_box.visible = mode == 'outlines'
        self.tf_template.label = f'File name (default {DEFAULT_TEMPLATES[mode]})'
        opts, err = self.options()
        self.btn_run.disabled = opts is None
        preview_opts = opts or MyMapsOptions(mode=mode, template=(self.tf_template.value or '').strip(),
                                             kmz=bool(self.cb_kmz.value), method=self.dd_method.value or 'corners')
        text = plan_summary(self.layers, preview_opts, self.project, datetime.now())
        self.summary.value = text if opts else f'{err} {text}'
        od = bool(opts and is_under_onedrive(opts.out_dir))
        self.warn.value = ('This folder is under OneDrive; files written there can be truncated. '
                           'A local folder such as C:\\MGIS\\exports is safer.') if od else ''
        self.warn.visible = od
        try:
            self.page.update()
        except Exception:
            pass

    def remembered(self) -> dict:
        src = self.ep_src.get()[0]
        dec, _ = int_or_none(self.tf_dec.value)
        return {'mode': self.rg_mode.value, 'out_dir': self.tf_dir.value or '', 'template': self.tf_template.value or '',
                'subfolder': bool(self.cb_sub.value), 'name_from': self.dd_name.value,
                'method': self.dd_method.value, 'src_epsg': src, 'decimals': 7 if dec is None else dec,
                'include_attrs': bool(self.cb_attrs.value), 'kmz': bool(self.cb_kmz.value)}

    def _run(self):
        opts, err = self.options()
        if opts is None:
            self.summary.value = err
            return
        close_dialog(self.page)
        self.on_run(opts, self.remembered())

    def open(self):
        self.page.show_dialog(self.dialog)
