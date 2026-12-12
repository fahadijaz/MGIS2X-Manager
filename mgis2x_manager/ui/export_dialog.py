"""Export dialog: Shapefile / GeoJSON for the selected layers."""
from __future__ import annotations

import flet as ft

from ..formats.crs import PRJ_25832
from ..ops.export_job import ExportOptions, plan_summary
from ..ops.naming import is_under_onedrive
from .common import close_dialog, pick_folder
from .epsg import EpsgPicker
from .preset_bar import PresetBar

class ExportDialog:
    """Build with the layers to export and the last choices; ``on_run(opts)`` starts the job."""

    def __init__(self, page, theme, layers, map_epsg, last: dict, on_run, presets=None):
        """``presets``: optional (settings, persist) to show the preset row."""
        self.page = page
        self.map_epsg = map_epsg
        self.t = theme
        self.layers = layers
        self.on_run = on_run
        last = last or {}
        ch = lambda e: self._update()  # noqa: E731
        self.cb_geo = ft.Checkbox(label='GeoJSON', value=last.get('geojson', True), on_change=ch)
        self.tf_geo = ft.TextField(label='GeoJSON folder', value=last.get('geojson_dir', ''), dense=True,
                                   expand=True, on_change=ch)
        self.cb_shp = ft.Checkbox(label='Shapefile', value=last.get('shp', False), on_change=ch)
        self.tf_shp = ft.TextField(label='Shapefile folder', value=last.get('shp_dir', ''), dense=True,
                                   expand=True, on_change=ch)
        self.ep_src = EpsgPicker('Source EPSG', last.get('src_epsg') or map_epsg or 25832, on_change=ch, theme=theme)
        self.ep_dst = EpsgPicker('Reproject to', last.get('dst_epsg'), allow_none=True, on_change=ch, theme=theme)
        self.cb_split = ft.Checkbox(label='Subfolder per geometry type', value=last.get('split', False),
                                    on_change=ch)
        self.cb_auto_prj = ft.Checkbox(label='Generate .prj from the output EPSG (recommended)', value=True,
                                       on_change=ch)
        self.tf_prj = ft.TextField(label='.prj text', value=PRJ_25832, multiline=True, min_lines=4, max_lines=6,
                                   disabled=True)
        self.summary = ft.Text('', size=12)
        self.warn = ft.Text('', size=11, color=theme.warn(), visible=False)
        self.btn_run = ft.Button('Export', icon=ft.Icons.PLAY_ARROW, on_click=lambda e: self._run())
        self.presets = PresetBar('export', presets[0], presets[1], self.remembered, self.apply) if presets else None

        async def _pick(tf):
            p = await pick_folder(tf.value)
            if p:
                tf.value = p
                self._update()

        async def _pick_geo(e):
            await _pick(self.tf_geo)

        async def _pick_shp(e):
            await _pick(self.tf_shp)

        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text('Export layers'),
            content=ft.Container(width=620, content=ft.Column(([self.presets.control] if self.presets else []) + [
                self.summary,
                ft.Row([self.cb_geo, self.tf_geo, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_geo)]),
                ft.Row([self.cb_shp, self.tf_shp, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_shp)]),
                self.warn,
                ft.ExpansionTile(title=ft.Text('Advanced', size=12), controls=[ft.Column([
                    self.ep_src.control,
                    self.ep_dst.control,
                    self.cb_split,
                    self.cb_auto_prj,
                    self.tf_prj,
                ], spacing=8)], expanded=False),
            ], spacing=10, tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton('Cancel', on_click=lambda e: close_dialog(page)), self.btn_run])
        self._update()

    # ------------------------------------------------------------------
    def apply(self, d: dict) -> None:
        """Load a saved setup (a preset, or the project's last choices) into the fields."""
        d = d or {}
        self.cb_geo.value = bool(d.get('geojson', True))
        self.tf_geo.value = d.get('geojson_dir', '') or ''
        self.cb_shp.value = bool(d.get('shp', False))
        self.tf_shp.value = d.get('shp_dir', '') or ''
        self.ep_src.set(d.get('src_epsg') or self.map_epsg or 25832)
        self.ep_dst.set(d.get('dst_epsg'))
        self.cb_split.value = bool(d.get('split', False))
        self._update()

    def options(self):
        """(ExportOptions or None, error text)."""
        src, e1 = self.ep_src.get()
        dst, e2 = self.ep_dst.get()
        if e1 or e2:
            return None, e1 or e2
        opts = ExportOptions(
            geojson_dir=(self.tf_geo.value or '').strip() if self.cb_geo.value else '',
            shp_dir=(self.tf_shp.value or '').strip() if self.cb_shp.value else '',
            src_epsg=src, dst_epsg=dst, split_by_geom=bool(self.cb_split.value),
            prj_wkt=None if self.cb_auto_prj.value else (self.tf_prj.value or ''))
        if self.cb_geo.value and not opts.geojson_dir:
            return None, 'Choose a GeoJSON folder.'
        if self.cb_shp.value and not opts.shp_dir:
            return None, 'Choose a Shapefile folder.'
        errs = opts.validate()
        if errs:
            return None, errs[0]
        return opts, ''

    def _update(self):
        self.tf_prj.disabled = bool(self.cb_auto_prj.value)
        self.tf_geo.disabled = not self.cb_geo.value
        self.tf_shp.disabled = not self.cb_shp.value
        opts, err = self.options()
        self.btn_run.disabled = opts is None
        self.summary.value = plan_summary(self.layers, opts) if opts else err
        od = [n for n, d in (('GeoJSON', opts.geojson_dir if opts else ''), ('Shapefile', opts.shp_dir if opts else ''))
              if d and is_under_onedrive(d)]
        self.warn.value = (' and '.join(od) + ' folder is under OneDrive; writes there can fail or be truncated. '
                           'A local folder such as C:\\MGIS\\exports is safer.') if od else ''
        self.warn.visible = bool(od)
        try:
            self.page.update()
        except Exception:
            pass

    def remembered(self) -> dict:
        """Choices to save for next time."""
        src, dst = self.ep_src.get()[0], self.ep_dst.get()[0]
        return {'geojson': bool(self.cb_geo.value), 'geojson_dir': self.tf_geo.value or '',
                'shp': bool(self.cb_shp.value), 'shp_dir': self.tf_shp.value or '',
                'src_epsg': src, 'dst_epsg': dst,
                'split': bool(self.cb_split.value)}

    def _run(self):
        opts, err = self.options()
        if opts is None:
            self.summary.value = err
            return
        close_dialog(self.page)
        self.on_run(opts, self.remembered())

    def open(self):
        self.page.show_dialog(self.dialog)
