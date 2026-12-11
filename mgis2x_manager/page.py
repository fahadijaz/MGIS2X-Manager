'''MGIS2X Manager main page (Flet).

Ported from FlightHub's ``mgis_page.py``. Backend logic lives in
:mod:`mgis2x_manager.export`. Windows-only at runtime; when pythonnet,
pyshp, pyproj or .NET is missing the page shows an informational card
with the fix instead of the full UI.

Changes from FlightHub:

- Header (title, theme toggle, Clear Log, Run Export) stays fixed while
  the body scrolls (FlightHub open task F1).
- Layers card: the scan result as a table, with a Preview button that
  marks which layers the current filters select.
- Progress bars use Flet's 0-1 scale (FlightHub mixed 0-1 and 0-100, so
  the bars sat at full).
- .prj and GeoJSON CRS follow the output EPSG by default, so changing
  DST EPSG no longer leaves files labelled 25832.
- Warning when an output folder is under OneDrive.
- 'Unknown' and 'Empty' geometry checkboxes removed: those layers can
  only ever fail or be skipped. The scan summary still counts them.
- Import of the MGIS paths from a FlightHub settings file (read-only).
'''
import os
import threading
from datetime import datetime

import flet as ft

from .export import (PRJ_25832, is_available, load_all_dlls, load_project,
    export_layer_to_shp, export_layer_to_geojson, scan_layers, select_layers,
    output_epsg, prj_for_epsg, is_under_onedrive, INSTALL_HINT)
from .settings import import_flighthub_settings

GEOM_ORDER = ('point', 'polyline', 'polygon', 'unknown', 'empty')


class MGISPage:
    def __init__(self, page, settings, save_settings):
        self.page = page
        self.settings = settings
        self.save_settings = save_settings
        self._loaded_project = None
        self._scan = None
        self._busy = False
        self._stop_event = threading.Event()
        self._failed = []
        self._skipped = []
        self.mgis_log_view = ft.ListView(height=200, spacing=2, auto_scroll=True,
            controls=[ft.Text('(no log lines yet)', size=10, italic=True, color=ft.Colors.GREY_600)])

    # ------------------------------------------------------------------
    # small helpers
    # ------------------------------------------------------------------
    def _is_dark(self):
        if self.page.theme_mode == ft.ThemeMode.DARK:
            return True
        if self.page.theme_mode == ft.ThemeMode.SYSTEM:
            try:
                return self.page.platform_brightness == ft.Brightness.DARK
            except Exception:
                return False
        return False

    def _update(self):
        try: self.page.update()
        except Exception: pass

    def _snack(self, m, c=None):
        try: self.page.show_dialog(ft.SnackBar(ft.Text(m), bgcolor=c or ft.Colors.GREY_700))
        except Exception: pass

    def _log(self, m, is_error=False):
        try:
            t = datetime.now().strftime('%H:%M:%S')
            if is_error:
                c = ft.Colors.RED_400 if self._is_dark() else ft.Colors.RED_800
            else:
                c = ft.Colors.GREY_300 if self._is_dark() else ft.Colors.GREY_800
            self.mgis_log_view.controls.append(ft.Text('[' + t + '] ' + str(m), size=10, color=c, selectable=True))
            if len(self.mgis_log_view.controls) > 500:
                self.mgis_log_view.controls = self.mgis_log_view.controls[-500:]
            self._update()
        except Exception: pass

    async def _pdir(self, tf):
        try:
            p = await ft.FilePicker().get_directory_path(initial_directory=tf.value or os.getcwd())
            if p:
                tf.value = p
                self._on_out_change()
                self._update()
        except Exception as ex: self._snack('Picker: ' + str(ex), ft.Colors.RED_700)

    async def _pfile(self, tf, exts=('mgis2x',)):
        try:
            fs = await ft.FilePicker().pick_files(allowed_extensions=list(exts), allow_multiple=False)
            if fs:
                tf.value = fs[0].path
                self._update()
        except Exception as ex: self._snack('Picker: ' + str(ex), ft.Colors.RED_700)

    def _persist(self):
        try:
            self.settings['mgis_dll'] = self.tf_dll.value or ''
            self.settings['mgis_proj'] = self.tf_mgis.value or ''
            self.settings['mgis_shp'] = self.tf_shp.value or ''
            self.settings['mgis_geo'] = self.tf_geo.value or ''
            if callable(self.save_settings): self.save_settings(self.settings)
        except Exception as ex:
            self._log('[WARN] Could not save settings: ' + str(ex), True)

    def _set_a(self, t):
        self.lbl.value = 'Current action: ' + t
        self._update()

    def _set_proj(self, t, ok=None):
        '''Inline status in the Project card. ok: True green, False red, None neutral.'''
        try:
            self.proj_status.value = t
            if ok is True:
                self.proj_status.color = ft.Colors.GREEN_400 if self._is_dark() else ft.Colors.GREEN_800
            elif ok is False:
                self.proj_status.color = ft.Colors.RED_400 if self._is_dark() else ft.Colors.RED_800
            else:
                self.proj_status.color = ft.Colors.GREY_500 if self._is_dark() else ft.Colors.GREY_700
            self._update()
        except Exception: pass

    def _set_busy(self, busy, exporting=False):
        self._busy = busy
        for b in (self.btn_run, self.btn_load, self.btn_scan):
            b.disabled = busy
        self.btn_c.disabled = not (busy and exporting)
        self._update()

    def _on_out_change(self, _e=None):
        warn = []
        if self.cb_shp.value and is_under_onedrive(self.tf_shp.value or ''):
            warn.append('SHP')
        if self.cb_geo.value and is_under_onedrive(self.tf_geo.value or ''):
            warn.append('GeoJSON')
        if warn:
            self.out_warn.value = (' and '.join(warn) + ' folder is under OneDrive. Writes there can fail '
                                   'or be truncated; pick a local folder (e.g. C:\\MGIS\\exports).')
            self.out_warn.visible = True
        else:
            self.out_warn.visible = False
        self._update()

    def _on_auto_prj(self, _e=None):
        self.tf_prj.disabled = bool(self.cb_auto_prj.value)
        self._update()

    def _toggle_theme(self, _e=None):
        dark = not self._is_dark()
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.settings['theme'] = 'dark' if dark else 'light'
        self.btn_theme.icon = ft.Icons.LIGHT_MODE if dark else ft.Icons.DARK_MODE
        try:
            if callable(self.save_settings): self.save_settings(self.settings)
        except Exception: pass
        self._update()

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------
    def _do_clear(self, _e=None):
        self.mgis_log_view.controls = [ft.Text('(log cleared)', size=10, italic=True, color=ft.Colors.GREY_600)]
        self._update()

    def _do_cancel(self, _e=None):
        self._stop_event.set()
        self._log('[USER] Cancel requested (stops after the current layer)', True)

    async def _do_import_fh(self, _e=None):
        try:
            fs = await ft.FilePicker().pick_files(allowed_extensions=['json'], allow_multiple=False)
        except Exception as ex:
            self._snack('Picker: ' + str(ex), ft.Colors.RED_700); return
        if not fs: return
        try:
            got = import_flighthub_settings(fs[0].path)
        except Exception as ex:
            self._snack('Import failed: ' + str(ex), ft.Colors.RED_700); return
        if not got:
            self._snack('No MGIS paths found in that file', ft.Colors.AMBER_800); return
        fields = {'mgis_dll': self.tf_dll, 'mgis_proj': self.tf_mgis,
                  'mgis_shp': self.tf_shp, 'mgis_geo': self.tf_geo}
        for k, v in got.items():
            fields[k].value = v
        self._persist()
        self._on_out_change()
        self._log('[OK] Imported from FlightHub settings: ' + ', '.join(sorted(got)))
        self._snack('Imported ' + str(len(got)) + ' path(s) from FlightHub', ft.Colors.GREEN_700)

    def _do_load(self, _e=None):
        if self._busy: return
        dll = (self.tf_dll.value or '').strip()
        proj = (self.tf_mgis.value or '').strip()
        if not dll or not os.path.isdir(dll):
            self._snack('DLL folder invalid', ft.Colors.RED_700); return
        if not proj or not os.path.isfile(proj):
            self._snack('Project file invalid', ft.Colors.RED_700); return
        self._persist()
        self._set_busy(True)
        def _w():
            try:
                self._set_a('Loading DLLs')
                self._set_proj('Loading DLLs...')
                load_all_dlls(dll, self._log)
                self._set_a('Loading project')
                self._set_proj('Loading project...')
                self._loaded_project = load_project(proj, self._log)
                self._scan = None
                self._fill_table()
                try:
                    _n = self._loaded_project.Map.Layer.Count
                except Exception:
                    _n = 0
                self._set_proj('Loaded: ' + os.path.basename(proj) + ' (' + str(_n) + ' layers). Scan to see geometry types.', ok=True)
                self._log('[OK] Project loaded.')
                self._set_a('Project loaded')
            except Exception as ex:
                self._log('[ERROR] ' + str(ex), True)
                self._set_a('Load failed')
                self._set_proj('Failed: ' + str(ex)[:160], ok=False)
            finally:
                self._set_busy(False)
        self.page.run_thread(_w)

    def _run_scan(self):
        '''Scan in the current (worker) thread; updates table and status.'''
        self._set_a('Scanning layers')
        self._set_proj('Scanning layers...')
        self._scan = scan_layers(self._loaded_project)
        by = {}
        for e in self._scan:
            by[e['geom']] = by.get(e['geom'], 0) + 1
        parts = [g + ': ' + str(by[g]) for g in GEOM_ORDER if g in by]
        summary = (' - ' + ', '.join(parts)) if parts else ''
        self._set_proj('Scanned ' + str(len(self._scan)) + ' layers' + summary, ok=True)
        self._log('[OK] Scan complete. ' + str(len(self._scan)) + ' layers' + summary)
        self._fill_table()

    def _do_scan(self, _e=None):
        if self._busy: return
        if self._loaded_project is None:
            self._snack('Load a project first', ft.Colors.RED_700); return
        self._set_busy(True)
        def _w():
            try:
                self._run_scan()
                self._set_a('Scan complete')
            except Exception as ex:
                self._log('[ERROR] ' + str(ex), True)
                self._set_a('Scan failed')
                self._set_proj('Scan failed: ' + str(ex)[:160], ok=False)
            finally:
                self._set_busy(False)
        self.page.run_thread(_w)

    def _read_filters(self):
        '''Validate the option/filter fields. Returns a dict, or None after a snack.'''
        allowed = set()
        if self.cb_pt.value: allowed.add('point')
        if self.cb_ln.value: allowed.add('polyline')
        if self.cb_pg.value: allowed.add('polygon')
        if not allowed:
            self._snack('No geometry types selected', ft.Colors.RED_700); return None
        try:
            def _int(tf):
                v = (tf.value or '').strip()
                return int(v) if v else None
            vals = dict(src=_int(self.tf_src), dst=_int(self.tf_dst), gcrs=_int(self.tf_gcrs),
                        min_o=_int(self.tf_min), max_o=_int(self.tf_max))
        except ValueError:
            self._snack('EPSG/object filters must be whole numbers', ft.Colors.RED_700); return None
        vals.update(allowed=allowed, name=(self.tf_name.value or '').strip(),
                    only_db=bool(self.cb_db.value), split=bool(self.cb_split.value))
        return vals

    def _select(self, f):
        return select_layers(self._scan or [], f['allowed'], f['name'],
                             f['min_o'], f['max_o'], f['only_db'])

    def _do_preview(self, _e=None):
        if self._scan is None:
            self._snack('Scan the project first', ft.Colors.RED_700); return
        f = self._read_filters()
        if f is None: return
        sel = self._select(f)
        self._fill_table({e['index'] for e in sel})
        self._log('[INFO] Preview: ' + str(len(sel)) + ' of ' + str(len(self._scan)) + ' layers match the filters')

    def _fill_table(self, selected=None):
        rows = []
        for e in (self._scan or []):
            match = '' if selected is None else ('✓' if e['index'] in selected else '')
            rows.append(ft.DataRow(cells=[
                ft.DataCell(ft.Text(match, size=11)),
                ft.DataCell(ft.Text(str(e['index']), size=11)),
                ft.DataCell(ft.Text(e['name'], size=11, selectable=True)),
                ft.DataCell(ft.Text(e['geom'], size=11)),
                ft.DataCell(ft.Text(str(e['count']), size=11)),
                ft.DataCell(ft.Text('yes' if e['has_db'] else '', size=11)),
            ]))
        self.table.rows = rows
        self.table_hint.visible = not rows
        self._update()

    def _do_export(self, _e=None):
        if self._busy: return
        if self._loaded_project is None:
            self._snack('Load a project first', ft.Colors.RED_700); return
        f = self._read_filters()
        if f is None: return
        do_shp = bool(self.cb_shp.value)
        do_geo = bool(self.cb_geo.value)
        if not do_shp and not do_geo:
            self._snack('No export type selected', ft.Colors.RED_700); return
        shp_dir = (self.tf_shp.value or '').strip()
        geo_dir = (self.tf_geo.value or '').strip()
        if do_shp and not shp_dir:
            self._snack('SHP folder missing', ft.Colors.RED_700); return
        if do_geo and not geo_dir:
            self._snack('GeoJSON folder missing', ft.Colors.RED_700); return
        self._persist()
        for on, d, lab in ((do_shp, shp_dir, 'SHP'), (do_geo, geo_dir, 'GeoJSON')):
            if not on: continue
            try: os.makedirs(d, exist_ok=True)
            except Exception as ex:
                self._snack('Cannot create ' + lab + ' folder: ' + str(ex), ft.Colors.RED_700); return
            if is_under_onedrive(d):
                self._log('[WARN] ' + lab + ' folder is under OneDrive; output may be truncated: ' + d, True)

        src, dst = f['src'], f['dst']
        out_epsg = output_epsg(src, dst)
        gcrs = f['gcrs'] if f['gcrs'] is not None else out_epsg
        if self.cb_auto_prj.value:
            wkt = prj_for_epsg(out_epsg)
            if do_shp and out_epsg is not None and not wkt:
                self._log('[WARN] No WKT available for EPSG ' + str(out_epsg) + '; .prj files will be skipped', True)
        else:
            wkt = self.tf_prj.value or ''
        if gcrs is not None and out_epsg is not None and gcrs != out_epsg:
            self._log('[WARN] GeoJSON CRS label ' + str(gcrs) + ' differs from output EPSG ' + str(out_epsg), True)

        self._stop_event.clear(); self._failed = []; self._skipped = []
        self.pb_t.value = 0; self.pb_l.value = 0
        self._set_busy(True, exporting=True)

        def _w():
            try:
                if self._scan is None:
                    self._run_scan()
                sel = self._select(f)
                self._fill_table({e['index'] for e in sel})
                self._log('[INFO] ' + str(len(sel)) + ' layers selected'
                          + ('' if out_epsg is None else ', output EPSG ' + str(out_epsg)))
                if not sel:
                    self._set_a('No layers matched filters'); return

                def sub(base, g):
                    if not f['split']: return base
                    d = os.path.join(base, g); os.makedirs(d, exist_ok=True); return d

                n = len(sel)
                steps = int(do_shp) + int(do_geo)
                for k, e in enumerate(sel):
                    if self._stop_event.is_set():
                        self._log('[STOP] Cancelled', True); break
                    i, lname, g = e['index'], e['name'], e['geom']
                    self._set_a('Export ' + str(k + 1) + '/' + str(n) + ': ' + lname)
                    self.pb_t.value = k / n; self.pb_l.value = 0
                    self._update()
                    done = 0
                    try:
                        if do_shp:
                            st, msg = export_layer_to_shp(self._loaded_project, i, sub(shp_dir, g), src, dst, wkt, self._log)
                            if st == 'failed': self._failed.append((i, lname, msg))
                            elif st == 'skipped': self._skipped.append((i, lname, msg))
                            done += 1; self.pb_l.value = done / steps; self._update()
                        if do_geo:
                            st, msg = export_layer_to_geojson(self._loaded_project, i, sub(geo_dir, g), src, dst, gcrs, self._log)
                            if st == 'failed': self._failed.append((i, lname, msg))
                            elif st == 'skipped': self._skipped.append((i, lname, msg))
                            done += 1; self.pb_l.value = done / steps; self._update()
                    except Exception as ex:
                        self._failed.append((i, lname, str(ex)))
                        self._log('[ERROR] ' + lname + ': ' + str(ex), True)
                else:
                    self.pb_t.value = 1; self.pb_l.value = 1
                if self._failed:
                    self._log('[SUMMARY] ' + str(len(self._failed)) + ' failed: '
                              + ', '.join(x[1] for x in self._failed[:10]), True)
                if self._skipped:
                    self._log('[SUMMARY] ' + str(len(self._skipped)) + ' skipped', True)
                if not self._failed and not self._skipped and not self._stop_event.is_set():
                    self._log('[OK] All layers exported')
                self._set_a('Export cancelled' if self._stop_event.is_set() else 'Export finished')
            except Exception as ex:
                self._log('[FATAL] ' + str(ex), True)
                self._set_a('Export failed')
            finally:
                self._set_busy(False)
        self.page.run_thread(_w)

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------
    def _muted(self):
        return ft.Colors.GREY_500 if self._is_dark() else ft.Colors.GREY_700

    def _unavailable(self, why):
        return ft.Column([
            ft.Text('MGIS2X Manager', size=24, weight=ft.FontWeight.BOLD),
            ft.Container(padding=20, border_radius=8, bgcolor=ft.Colors.AMBER_100,
                content=ft.Column([
                    ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.AMBER_800),
                        ft.Text('MGIS2X export unavailable', size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.AMBER_900)]),
                    ft.Text(why, size=12, selectable=True, color=ft.Colors.BLACK),
                    ft.Text(
                        'Fix:\n'
                        '  1. pip install --upgrade --upgrade-strategy eager -e .\n'
                        '  2. winget install Microsoft.DotNet.Runtime.8\n'
                        '  3. Restart MGIS2X Manager\n'
                        'Windows + .NET 7+ required (MiniGIS vendor DLLs use '
                        'System.Runtime.CompilerServices.Unsafe, a type-forward '
                        'introduced in .NET 7). See README.',
                        size=11, selectable=True, color=ft.Colors.BLACK),
                ], spacing=6))], scroll=ft.ScrollMode.ADAPTIVE, expand=True)

    def build(self):
        ok, why = is_available()
        if not ok:
            return self._unavailable(why)

        s = self.settings
        self.tf_dll = ft.TextField(label='DLL folder', value=s.get('mgis_dll', ''), expand=True, dense=True)
        self.tf_mgis = ft.TextField(label='.mgis2x project', value=s.get('mgis_proj', ''), expand=True, dense=True)
        self.tf_shp = ft.TextField(label='SHP folder', value=s.get('mgis_shp', ''), expand=True, dense=True, on_blur=self._on_out_change)
        self.tf_geo = ft.TextField(label='GeoJSON folder', value=s.get('mgis_geo', ''), expand=True, dense=True, on_blur=self._on_out_change)
        self.cb_shp = ft.Checkbox(label='SHP', value=False, on_change=self._on_out_change)
        self.cb_geo = ft.Checkbox(label='GeoJSON', value=True, on_change=self._on_out_change)
        self.out_warn = ft.Text('', size=10, color=ft.Colors.AMBER_800, visible=False)
        self.tf_src = ft.TextField(label='SRC EPSG', value='25832', width=110, dense=True)
        self.tf_dst = ft.TextField(label='DST EPSG', width=110, dense=True)
        self.tf_gcrs = ft.TextField(label='GeoJSON CRS', hint_text='= output', width=140, dense=True)
        self.cb_pt = ft.Checkbox(label='Point', value=True)
        self.cb_ln = ft.Checkbox(label='Polyline', value=True)
        self.cb_pg = ft.Checkbox(label='Polygon', value=True)
        self.cb_split = ft.Checkbox(label='Split by geometry type')
        self.cb_db = ft.Checkbox(label='Only layers with DB rows')
        self.tf_min = ft.TextField(label='> X objects', width=160, dense=True)
        self.tf_max = ft.TextField(label='< X objects', width=160, dense=True)
        self.tf_name = ft.TextField(label='Name contains', dense=True)
        self.cb_auto_prj = ft.Checkbox(label='Generate from output EPSG (recommended)', value=True, on_change=self._on_auto_prj)
        self.tf_prj = ft.TextField(label='.PRJ WKT', value=PRJ_25832, multiline=True, min_lines=5, max_lines=7, disabled=True)
        self.pb_t = ft.ProgressBar(value=0)
        self.pb_l = ft.ProgressBar(value=0)
        self.lbl = ft.Text('Current action: idle', size=11)
        self.btn_c = ft.Button('Cancel', icon=ft.Icons.CANCEL, disabled=True, bgcolor=ft.Colors.RED_700, color=ft.Colors.WHITE, on_click=self._do_cancel)
        self.btn_run = ft.Button('Run Export', icon=ft.Icons.PLAY_ARROW, on_click=self._do_export, bgcolor=ft.Colors.GREEN_700, color=ft.Colors.WHITE)
        self.btn_load = ft.Button('Load Project', icon=ft.Icons.FOLDER_OPEN, on_click=self._do_load, bgcolor=ft.Colors.BLUE_700, color=ft.Colors.WHITE)
        self.btn_scan = ft.Button('Scan Geometry', icon=ft.Icons.SEARCH, on_click=self._do_scan, bgcolor=ft.Colors.TEAL_700, color=ft.Colors.WHITE)
        btn_x = ft.Button('Clear Log', icon=ft.Icons.CLEAR_ALL, on_click=self._do_clear, bgcolor=ft.Colors.GREY_700, color=ft.Colors.WHITE)
        btn_fh = ft.TextButton('Import paths from FlightHub…', icon=ft.Icons.DOWNLOAD, on_click=self._do_import_fh)
        btn_prev = ft.Button('Preview selection', icon=ft.Icons.FILTER_ALT, on_click=self._do_preview)
        self.btn_theme = ft.IconButton(ft.Icons.LIGHT_MODE if self._is_dark() else ft.Icons.DARK_MODE,
                                       tooltip='Toggle light/dark', on_click=self._toggle_theme)

        def pr(tf, isf=False):
            async def _b(_e):
                if isf: await self._pfile(tf)
                else: await self._pdir(tf)
            return ft.Row([tf, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_b, icon_size=20)], spacing=5)

        # Theme-aware visual helpers: no hardcoded hex at a render site.
        def _border_c():
            return ft.Colors.GREY_800 if self._is_dark() else ft.Colors.GREY_300
        def _surface():
            return (ft.Colors.with_opacity(0.04, ft.Colors.WHITE) if self._is_dark()
                    else ft.Colors.with_opacity(0.02, ft.Colors.BLACK))
        def _accent():
            return ft.Colors.BLUE_300 if self._is_dark() else ft.Colors.BLUE_800

        def _section_header(icon, title, subtitle):
            return ft.Row([
                ft.Icon(icon, size=16, color=_accent()),
                ft.Column([
                    ft.Text(title, size=12, weight=ft.FontWeight.BOLD),
                    ft.Text(subtitle, size=10, color=self._muted()),
                ], spacing=0, tight=True),
            ], spacing=8)

        def _card(children):
            return ft.Container(
                content=ft.Column(children, spacing=8),
                padding=14, border_radius=8,
                bgcolor=_surface(),
                border=ft.Border.all(1, _border_c()),
            )

        def _sub_col(title, subtitle, children):
            return ft.Column([
                ft.Text(title, size=11, weight=ft.FontWeight.BOLD),
                ft.Text(subtitle, size=9, color=self._muted()),
                *children,
            ], spacing=4, tight=True, expand=True)

        def _hint(t):
            return ft.Text(t, size=9, italic=True, color=self._muted())

        async def _pick_shp(_e):
            await self._pdir(self.tf_shp)
        async def _pick_geo(_e):
            await self._pdir(self.tf_geo)

        self.proj_status = ft.Text('No project loaded.', size=11, italic=True, color=ft.Colors.GREY_500)

        header = ft.Container(
            padding=ft.Padding.only(bottom=8),
            border=ft.Border.only(bottom=ft.BorderSide(1, _border_c())),
            content=ft.Row([
                ft.Column([
                    ft.Text('MGIS2X Manager', size=24, weight=ft.FontWeight.BOLD),
                    ft.Text('MiniGIS V2 project → Shapefile / GeoJSON', size=11, color=self._muted()),
                ], spacing=0, tight=True),
                ft.Row([self.btn_theme, btn_x, self.btn_run], spacing=6),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN))

        project_card = _card([
            _section_header(ft.Icons.FOLDER_OPEN, 'Project',
                            'Point at the MiniGIS DLLs and a .mgis2x project, then Load and Scan.'),
            _hint('Folder with the MiniGIS vendor DLLs (Modell.dll, protobuf-net.dll, etc.).'),
            pr(self.tf_dll),
            _hint('The .mgis2x project file. Holds the layers and their attribute tables. Opened read-only.'),
            pr(self.tf_mgis, True),
            ft.Row([self.btn_load, self.btn_scan, btn_fh], spacing=6, wrap=True),
            self.proj_status,
        ])

        outputs_card = _card([
            _section_header(ft.Icons.SAVE_ALT, 'Outputs',
                            'Enable one or both formats and pick a folder for each.'),
            _hint('SHP: ESRI shapefile (sidecars .shp/.shx/.dbf/.prj). One set per layer.'),
            ft.Row([self.cb_shp, self.tf_shp,
                    ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_shp, icon_size=20)], spacing=6),
            _hint('GeoJSON: one .geojson FeatureCollection per layer.'),
            ft.Row([self.cb_geo, self.tf_geo,
                    ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_geo, icon_size=20)], spacing=6),
            self.out_warn,
        ])

        options_card = _card([
            _section_header(ft.Icons.TUNE, 'Options',
                            'Geometry types, coordinate systems, output layout.'),
            ft.Row([
                _sub_col('Geometry types', 'Shapes to export.',
                         [ft.Column([self.cb_pt, self.cb_ln, self.cb_pg], spacing=2, tight=True)]),
                _sub_col('Coordinate systems',
                         'SRC reads, DST writes (blank = no reprojection). GeoJSON CRS label defaults to the output EPSG.',
                         [ft.Row([self.tf_src, self.tf_dst, self.tf_gcrs], spacing=6, wrap=True)]),
                _sub_col('Output layout', 'Split by shape or restrict to DB-backed layers.',
                         [ft.Row([self.cb_split, self.cb_db], spacing=8, wrap=True)]),
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.START),
        ])

        filters_card = _card([
            _section_header(ft.Icons.FILTER_ALT, 'Filters',
                            'Optional. Leave a field blank to skip that filter.'),
            _hint('Object count: keep layers with MORE than the first value and FEWER than the second.'),
            ft.Row([self.tf_min, self.tf_max], spacing=6, wrap=True),
            _hint('Name filter: case-insensitive substring match on the layer filename.'),
            self.tf_name,
        ])

        self.table = ft.DataTable(
            columns=[ft.DataColumn(ft.Text('Match')), ft.DataColumn(ft.Text('#'), numeric=True),
                     ft.DataColumn(ft.Text('Layer')), ft.DataColumn(ft.Text('Geometry')),
                     ft.DataColumn(ft.Text('Objects'), numeric=True), ft.DataColumn(ft.Text('DB rows'))],
            rows=[], heading_row_height=32, data_row_min_height=26, data_row_max_height=30,
            column_spacing=18)
        self.table_hint = _hint('Load and scan a project to list its layers.')
        layers_card = _card([
            _section_header(ft.Icons.LAYERS, 'Layers',
                            'Scan result. Preview marks the layers the current options and filters will export.'),
            ft.Row([btn_prev], spacing=6),
            self.table_hint,
            ft.Container(height=260, content=ft.Column([ft.Row([self.table], scroll=ft.ScrollMode.AUTO)],
                                                       scroll=ft.ScrollMode.AUTO)),
        ])

        prj_card = _card([
            _section_header(ft.Icons.DESCRIPTION, '.PRJ WKT',
                            'WKT written as the .prj sidecar for each .shp output.'),
            self.cb_auto_prj,
            self.tf_prj,
        ])

        progress_card = _card([
            _section_header(ft.Icons.SPEED, 'Progress',
                            'Overall and per-layer. Cancel stops between layers.'),
            self.pb_t, self.pb_l, self.lbl,
            ft.Row([self.btn_c], spacing=6, wrap=True),
        ])

        log_card = ft.ExpansionTile(
            title=ft.Text('Live log', size=12, weight=ft.FontWeight.BOLD),
            subtitle=ft.Text('progress and errors', size=10, color=self._muted()),
            controls=[ft.Container(content=self.mgis_log_view, padding=6,
                                   border=ft.Border.all(1, _border_c()), border_radius=6)],
            expanded=True)

        body = ft.Column([
            project_card, outputs_card, options_card, filters_card,
            layers_card, prj_card, progress_card, log_card,
        ], spacing=12, scroll=ft.ScrollMode.ADAPTIVE, expand=True)

        self._on_out_change()
        # Fixed header + scrolling body. expand=True is safe here because this
        # Column is the page's only child and the page itself does not scroll.
        return ft.Column([header, body], spacing=8, expand=True)


def create_page(page, settings, save_settings=None):
    '''Build the main MGIS2X Manager control.'''
    return MGISPage(page, settings, save_settings).build()
