"""Project view: the main screen.

Top: project facts, open bar, actions. Left: filters, field groups,
selection sets. Centre: layer table. Right: preview. Bottom: selection
count, progress, cancel, log.
"""
from __future__ import annotations

import inspect
import os
from datetime import datetime

import flet as ft

from ..jobs import JobRunner
from ..ops.export_job import run_export
from ..ops.mymaps_job import output_dir, run_mymaps
from ..ops.report import run_report
from ..ops.filter import LayerFilter, apply_filter
from ..ops.groups import GroupRules, assign_groups, describe_group, plots_and_ab
from ..ops.selection import Selection
from ..settings import add_recent, get_project_state, remove_recent, set_project_state, uses_dlls
from ..vendor.clr import check_dll_dir
from .common import Theme, close_dialog, hint, open_folder, pick_file, show_snack
from .experiment_builder import ExperimentBuilderView
from .export_dialog import ExportDialog
from .mymaps_dialog import HOW_TO, MyMapsDialog
from .filter_panel import FilterPanel
from .home import HomeView
from .layer_table import LayerTable
from .preview import PreviewPanel
from .report_dialog import ReportDialog
from .settings_dialog import SettingsDialog

THEME_MODES = {'light': ft.ThemeMode.LIGHT, 'dark': ft.ThemeMode.DARK, 'system': ft.ThemeMode.SYSTEM}

SHORTCUTS = (('Ctrl+O', 'Open a project'), ('Ctrl+F', 'Jump to the name filter'),
             ('Ctrl+A', 'Select every shown layer'), ('Ctrl+E', 'Export (Shapefile / GeoJSON)'),
             ('Ctrl+M', 'Export for Google My Maps'), ('Esc', 'Close the preview'), ('F1', 'This list'))


class ProjectView:
    """``loader(dll_dir, path, ctx) -> ProjectSession``; tests pass a fake."""

    def __init__(self, page, settings, save_settings, loader=None, runner=None):
        self.page = page
        self.settings = settings
        self._save_settings = save_settings
        self.loader = loader or self._load
        self.t = Theme(page)
        self.session = None
        self.groups = {}
        self.state = {}
        self.sel = Selection()
        self.visible = []
        self.sort_key, self.ascending = 'index', True
        self.grouped = False
        self._typing = False
        self._last_folders = []
        self._last_note = ''
        self.runner = runner or JobRunner(spawn=self._spawn, on_log=self._log,
                                          on_progress=self._progress, on_finish=self._finished)

    def _spawn(self, fn):
        try:
            self.page.run_thread(fn)
        except Exception:
            JobRunner._thread(fn)

    # ------------------------------------------------------------------
    # plumbing
    # ------------------------------------------------------------------
    def _update(self):
        try:
            self.page.update()
        except Exception:
            pass

    def _persist_settings(self):
        if callable(self._save_settings):
            try:
                self._save_settings(self.settings)
            except Exception as ex:
                self._log(f'[WARN] Could not save settings: {ex}', True)

    def _save_state(self):
        if self.session is not None and self.session.path:
            set_project_state(self.settings, self.session.path, self.state)
            self._persist_settings()

    def _log(self, msg, is_error=False):
        t = datetime.now().strftime('%H:%M:%S')
        color = self.t.error() if is_error else self.t.muted()
        self.log_view.controls.append(ft.Text(f'[{t}] {msg}', size=10, color=color, selectable=True))
        if len(self.log_view.controls) > 1000:
            self.log_view.controls = self.log_view.controls[-1000:]
        if is_error and not self.log_box.visible:
            self.log_box.visible = True
        self._update()

    def _progress(self, fraction, label=''):
        self.pb.value = fraction
        if label:
            self.action.value = label
        self._update()

    def _set_busy(self, busy):
        self.btn_open.disabled = busy
        self.btn_export.disabled = busy or not self._export_targets()
        self.btn_mymaps.disabled = busy or not self._polygon_targets()
        self.btn_report.disabled = busy
        self.btn_trial.disabled = busy
        self.btn_cancel.visible = busy
        self.pb.visible = busy
        self.builder._refresh_export(update=False)
        self._update()

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------
    def build(self):
        s = self.settings
        t = self.t
        self.title = ft.Text('MGIS2X Manager', size=20, weight=ft.FontWeight.BOLD, color=t.text())
        self.subtitle = ft.Text('No project open', size=11, color=t.muted())
        self.btn_theme = ft.IconButton(ft.Icons.LIGHT_MODE if t.dark else ft.Icons.DARK_MODE,
                                       tooltip='Light / dark', on_click=lambda e: self._toggle_theme())
        self.btn_home = ft.IconButton(ft.Icons.HOME_OUTLINED, visible=self.session is not None,
                                      tooltip='Close the project and go to the start screen',
                                      on_click=lambda e: self.close_project())
        self.btn_open = ft.Button('Open…', icon=ft.Icons.FOLDER_OPEN, on_click=self._pick_and_open,
                                  tooltip='Open a .mgis2x project, read-only (Ctrl+O)')
        self.btn_builder = ft.Button('Experiment builder', icon=ft.Icons.GRID_ON,
                                     on_click=lambda e: self.open_builder(),
                                     tooltip='Design a plot or spray experiment and export it')
        btn_settings = ft.IconButton(ft.Icons.SETTINGS, tooltip='Settings', on_click=lambda e: self.open_settings())
        btn_help = ft.IconButton(ft.Icons.KEYBOARD, tooltip='Keyboard shortcuts (F1)',
                                 on_click=lambda e: self.open_help())
        self.home = HomeView(t, self.settings, on_open_path=self.open_project, on_pick=self._pick_and_open,
                             on_settings=self.open_settings, on_remove=self._remove_recent)
        self.home.control.visible = self.session is None

        self.btn_export = ft.Button('Export…', icon=ft.Icons.SAVE_ALT, disabled=True,
                                    on_click=lambda e: self.open_export(),
                                    tooltip='Export the selected layers to Shapefile / GeoJSON (Ctrl+E)')
        self.btn_mymaps = ft.Button('Export for Google My Maps…', icon=ft.Icons.MAP_OUTLINED, disabled=True,
                                    on_click=lambda e: self.open_mymaps(),
                                    tooltip='KML of the selected polygon layers: plots per field, or field outlines (Ctrl+M)')
        self.btn_report = ft.Button('Project report…', icon=ft.Icons.SUMMARIZE_OUTLINED,
                                    on_click=lambda e: self.open_report(),
                                    tooltip='Write a summary of every layer and field group to a file')
        self.btn_trial = ft.Button('Add a trial…', icon=ft.Icons.ADD_BOX_OUTLINED,
                                   on_click=self._pick_and_add_trial,
                                   tooltip='Put a trial from the field planner into a new copy of this project')
        later = 'Coming in a later version'
        self.actions_row = ft.Row([
            self.btn_export,
            self.btn_mymaps,
            self.btn_report,
            self.btn_trial,
            ft.Button('Rename layers…', icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE, disabled=True, tooltip=later),
            ft.Button('Rebuild project…', icon=ft.Icons.BUILD_OUTLINED, disabled=True, tooltip=later),
            ft.VerticalDivider(width=12),
            ft.Switch(label='Group by field', value=self.grouped, on_change=lambda e: self._set_grouped(bool(e.control.value))),
            ft.TextButton('Select range', icon=ft.Icons.UNFOLD_MORE,
                          tooltip='Select every shown layer between the last two you ticked',
                          on_click=lambda e: self._select_range()),
            ft.TextButton('Clear selection', icon=ft.Icons.DESELECT, on_click=lambda e: self._clear_selection()),
        ], spacing=6, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        header = ft.Container(
            padding=ft.Padding.only(bottom=6),
            border=ft.Border.only(bottom=ft.BorderSide(1, t.border())),
            content=ft.Column([
                ft.Row([self.btn_home, ft.Column([self.title, self.subtitle], spacing=0, tight=True, expand=True),
                        self.btn_builder, self.btn_open, btn_settings, btn_help, self.btn_theme],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.actions_row,
            ], spacing=6))

        self.filters = FilterPanel(t, on_change=self.refresh, on_load_set=self._load_set,
                                   on_save_set=self._save_set, on_delete_set=self._delete_set)
        self.filters.tf_text.on_focus = lambda e: setattr(self, '_typing', True)
        self.filters.tf_text.on_blur = lambda e: setattr(self, '_typing', False)
        self.table = LayerTable(t, on_toggle=self._on_toggle, on_open=self._on_open,
                                on_group_toggle=self._on_group_toggle, on_group_action=self._on_group_action,
                                on_sort=self._on_sort, on_select_visible=self._on_select_visible)
        self.preview = PreviewPanel(t, on_close=self._close_preview, on_set_group=self._set_group)
        self.body = ft.Row([
            self.filters.control,
            ft.VerticalDivider(width=1),
            ft.Container(self.table.control, expand=True, padding=ft.Padding.only(left=6, right=6)),
            self.preview.control,
        ], expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

        self.sel_text = ft.Text('No layers selected', size=11, color=t.text())
        self.action = ft.Text('', size=11, color=t.muted(), max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self.pb = ft.ProgressBar(value=0, width=220, visible=False)
        self.btn_cancel = ft.TextButton('Cancel', icon=ft.Icons.CANCEL, visible=False,
                                        on_click=lambda e: self._cancel())
        self.log_view = ft.ListView(spacing=1, auto_scroll=True, expand=True)
        self.log_box = ft.Container(self.log_view, height=170, visible=False, padding=6, border_radius=6,
                                    border=ft.Border.all(1, t.border()))
        footer = ft.Container(
            padding=ft.Padding.only(top=4),
            border=ft.Border.only(top=ft.BorderSide(1, t.border())),
            content=ft.Row([
                self.sel_text,
                ft.Container(self.action, expand=True, padding=ft.Padding.only(left=12)),
                self.pb, self.btn_cancel,
                ft.TextButton('Log', icon=ft.Icons.TERMINAL, on_click=lambda e: self._toggle_log(),
                              tooltip='Show or hide the log'),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        try:
            self.page.on_keyboard_event = self._on_key
        except Exception:
            pass
        self.body.visible = self.actions_row.visible = self.session is not None
        keep = getattr(self, 'builder', None)
        self.builder = ExperimentBuilderView(
            self.page, t, self.settings, self._persist_settings, lambda: self.runner,
            on_close=self.close_builder,
            map_epsg=lambda: self.session.map_epsg if self.session is not None else None)
        if keep is not None:     # a rebuild (theme change) keeps the design being worked on
            self.builder.restore(keep)
        self.root = ft.Column([header, self.home.control, self.body, self.builder.control, self.log_box, footer],
                              spacing=6, expand=True)
        return self.root

    # ------------------------------------------------------------------
    # opening a project
    # ------------------------------------------------------------------
    def _load(self, dll, path, ctx):
        """Read a project with the reader chosen in Settings (built-in unless set to the DLLs)."""
        if uses_dlls(self.settings):
            from ..vendor.reader import load_session
        else:
            from ..formats.mgis2x_native import load_session
        return load_session(dll, path, ctx)

    async def _pick_and_open(self, e=None):
        p = await pick_file(('mgis2x',))
        if p:
            self.open_project(p)

    def open_project(self, path=None):
        """Open ``path`` (default: the last project) in the background."""
        if self.runner.busy:
            return
        dll = (self.settings.get('mgis_dll') or '').strip()
        path = (path or self.settings.get('mgis_proj') or '').strip()
        if uses_dlls(self.settings):
            ok, msg = check_dll_dir(dll)
            if not ok:
                show_snack(self.page, f'MiniGIS DLL folder: {msg} Set it in Settings, or choose the built-in '
                                      f'reader there.', ft.Colors.RED_700)
                return
        if not path or not os.path.isfile(path):
            show_snack(self.page, 'Choose an existing .mgis2x file.', ft.Colors.RED_700)
            return
        self.settings['mgis_proj'] = path
        self._persist_settings()
        self._pending = None
        self.action.value = f'Opening {os.path.basename(path)}'

        def work(ctx):
            self._pending = self.loader(dll, path, ctx)
            ctx.done(os.path.basename(path), f'{len(self._pending.layers)} layers')

        self._set_busy(True)
        self.runner.start('Open project', work)

    def show_session(self, session):
        """Show a loaded project (also used by tests with a fake session)."""
        self.session = session
        self.state = get_project_state(self.settings, session.path) if session.path else get_project_state({}, '')
        self.sel = Selection()
        if session.path:
            add_recent(self.settings, session.path, session.name, len(session.layers))
            self._persist_settings()
        self._populate()

    def _populate(self):
        """Fill the view from ``self.session`` (after opening, a rebuild or a rules change)."""
        session = self.session
        self.groups = assign_groups(session.layers, GroupRules.from_settings(self.settings),
                                    self.state.get('group_overrides'))
        n_usable = sum(1 for l in session.layers if l.exportable)
        self.title.value = session.name or os.path.basename(session.path or '') or 'Project'
        facts = [f'{len(session.layers)} layers ({n_usable} with geometry)', f'{len(self.groups)} field groups']
        if session.map_epsg:
            facts.insert(0, f'EPSG {session.map_epsg}')
        if session.path:
            facts.append(session.path)
        self.subtitle.value = ' · '.join(facts)
        self.filters.set_groups(list(self.groups), {k: describe_group(v) for k, v in self.groups.items()})
        self.filters.set_sets(list(self.state['selection_sets']))
        self.filters.load(LayerFilter.from_dict(self.state.get('filter')))
        self.table.set_layers(session.layers)
        self.table.set_sort(self.sort_key, self.ascending)
        self.preview.hide()
        self.builder.control.visible = False
        self.btn_builder.disabled = False
        self.home.control.visible = False
        self.body.visible = self.actions_row.visible = self.btn_home.visible = True
        self.refresh(save=False)

    def close_project(self):
        """Back to the start screen. Nothing is written to the project."""
        if self.runner.busy:
            return
        self.session = None
        self.sel = Selection()
        self.visible = []
        self.builder.control.visible = False
        self.btn_builder.disabled = False
        self.title.value = 'MGIS2X Manager'
        self.subtitle.value = 'No project open'
        self.body.visible = self.actions_row.visible = self.btn_home.visible = False
        self.preview.hide()
        self.home.refresh()
        self.home.control.visible = True
        self.sel_text.value = 'No layers selected'
        self._update()

    # ------------------------------------------------------------------
    # experiment builder
    # ------------------------------------------------------------------
    def _show_builder(self, on):
        has_project = self.session is not None
        self.builder.control.visible = on
        self.btn_builder.disabled = on
        self.home.control.visible = not on and not has_project
        self.body.visible = self.actions_row.visible = not on and has_project

    def open_builder(self):
        """Show the experiment builder in place of the start screen or the layer list."""
        self._show_builder(True)
        self.builder.project_changed()
        self._update()

    def close_builder(self):
        self._show_builder(False)
        self._update()

    def _remove_recent(self, path):
        remove_recent(self.settings, path)
        self._persist_settings()
        self.home.refresh()
        self._update()

    def open_settings(self):
        if not self.runner.busy:
            SettingsDialog(self.page, self.t, self.settings, on_saved=self._settings_saved).open()

    def _settings_saved(self):
        self._persist_settings()
        self.page.theme_mode = THEME_MODES.get(self.settings.get('theme', 'system'), ft.ThemeMode.SYSTEM)
        self._rebuild()

    def open_help(self):
        rows = [ft.Row([ft.Container(ft.Text(k, size=12, weight=ft.FontWeight.BOLD), width=90), ft.Text(v, size=12)])
                for k, v in SHORTCUTS]
        self.page.show_dialog(ft.AlertDialog(
            title=ft.Text('Keyboard shortcuts'),
            content=ft.Container(width=420, content=ft.Column(rows, tight=True, spacing=6)),
            actions=[ft.Button('Close', on_click=lambda e: close_dialog(self.page))]))

    def _rebuild(self):
        """Build the controls again (theme colours are fixed when built); keeps project, selection and log."""
        old = self.root
        in_builder = self.builder.control.visible
        logs, log_visible = list(self.log_view.controls), self.log_box.visible
        new = self.build()
        self.log_view.controls, self.log_box.visible = logs, log_visible
        old.controls = new.controls
        self.root = old
        if self.session is not None:
            self._populate()
        if in_builder:
            self._show_builder(True)
        self._set_busy(self.runner.busy)

    # ------------------------------------------------------------------
    # filtering, selection
    # ------------------------------------------------------------------
    def refresh(self, save=True):
        if self.session is None:
            self._update()
            return
        f = self.filters.value()
        self.visible = apply_filter(self.session.layers, f, self.sel.indices, self.sort_key, self.ascending)
        self.table.refresh(self.visible, self.sel.indices, self.grouped, self.groups)
        hidden = self.sel.hidden_count([l.index for l in self.visible])
        self.filters.set_counter(len(self.visible), len(self.session.layers), len(self.sel), hidden)
        n = len(self.sel)
        self.sel_text.value = (f'{n} layer{"s" if n != 1 else ""} selected'
                               + (f' ({hidden} hidden by filters)' if hidden else '')) if n else 'No layers selected'
        self.btn_export.disabled = self.runner.busy or not self._export_targets()
        self.btn_mymaps.disabled = self.runner.busy or not self._polygon_targets()
        if save:
            self.state['filter'] = f.to_dict()
            self._save_state()
        self._update()

    def _usable(self, indices):
        return [i for i in indices if self.session.layer(i).exportable]

    def _on_toggle(self, index, value):
        self.sel.toggle(index, value)
        self.refresh(save=False)

    def _on_select_visible(self, value):
        self.sel.set_many(self._usable(l.index for l in self.visible), value)
        self.refresh(save=False)

    def _on_group_toggle(self, key, value):
        self.sel.set_many(self._usable(l.index for l in self.groups.get(key, [])), value)
        self.refresh(save=False)

    def _on_group_action(self, key, action):
        members = self.groups.get(key, [])
        if action == 'expand':
            self.table.toggle_expanded(key)
        elif action == 'plots_ab':
            self.sel.set_many(self._usable(plots_and_ab(members)))
        elif action == 'all':
            self.sel.set_many(self._usable(l.index for l in members))
        self.refresh(save=False)

    def _on_sort(self, key):
        if key == self.sort_key:
            self.ascending = not self.ascending
        else:
            self.sort_key, self.ascending = key, True
        self.table.set_sort(self.sort_key, self.ascending)
        self.refresh(save=False)

    def _set_grouped(self, value):
        self.grouped = value
        self.refresh(save=False)

    def _select_range(self):
        if self.session is None:
            return
        added = self.sel.select_range([l.index for l in self.visible if l.exportable])
        if not added and (self.sel.anchor is None or self.sel.last is None):
            show_snack(self.page, 'Tick two layers first: the range runs between the last two you ticked.')
        self.refresh(save=False)

    def _clear_selection(self):
        self.sel.clear()
        self.refresh(save=False)

    def select_all_shown(self):
        if self.session is not None:
            self._on_select_visible(True)

    # selection sets -----------------------------------------------------
    def _save_set(self, name):
        if self.session is None or not len(self.sel):
            show_snack(self.page, 'Select some layers first.')
            return
        self.state['selection_sets'][name] = [self.session.layer(i).source_name for i in sorted(self.sel.indices)]
        self._save_state()
        self.filters.set_sets(list(self.state['selection_sets']))
        self.filters.dd_sets.value = name
        self.filters.tf_set.value = ''
        show_snack(self.page, f'Saved "{name}" ({len(self.sel)} layers).')
        self._update()

    def _load_set(self, name):
        if self.session is None:
            return
        wanted = self.state['selection_sets'].get(name, [])
        by_name = {l.source_name: l.index for l in self.session.layers}
        found = [by_name[n] for n in wanted if n in by_name]
        self.sel.replace(self._usable(found))
        missing = len(wanted) - len(found)
        show_snack(self.page, f'Loaded "{name}": {len(found)} layers'
                   + (f', {missing} no longer in this project' if missing else '') + '.')
        self.refresh(save=False)

    def _delete_set(self, name):
        self.state['selection_sets'].pop(name, None)
        self._save_state()
        self.filters.set_sets(list(self.state['selection_sets']))
        self._update()

    # preview and group overrides -----------------------------------------
    def _on_open(self, index):
        if self.session is None:
            return
        lyr = self.session.layer(index)
        try:
            feats = self.session.features(index)
        except Exception as ex:
            feats = []
            self._log(f'[ERROR] Could not read {lyr.name}: {ex}', True)
        self.preview.show(lyr, feats, self.session.map_epsg)
        self._update()

    def _close_preview(self):
        self.preview.hide()
        self._update()

    def _set_group(self, index, key):
        lyr = self.session.layer(index)
        self.state['group_overrides'][lyr.source_name] = key
        self._save_state()
        self.groups = assign_groups(self.session.layers, GroupRules.from_settings(self.settings),
                                    self.state['group_overrides'])
        current = self.filters.value()
        self.filters.set_groups(list(self.groups), {k: describe_group(v) for k, v in self.groups.items()})
        self.filters.load(LayerFilter(text=current.text, types=current.types, min_count=current.min_count,
                                      max_count=current.max_count, has_attrs=current.has_attrs,
                                      only_selected=current.only_selected,
                                      groups=frozenset(g for g in current.groups if g in self.groups)))
        expanded = set(self.table._expanded)
        self.table.set_layers(self.session.layers)
        self.table._expanded = expanded
        show_snack(self.page, f'{lyr.name} is now in field group "{key}".')
        self.refresh(save=False)

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def _export_targets(self):
        if self.session is None:
            return []
        return [self.session.layer(i) for i in sorted(self.sel.indices) if self.session.layer(i).exportable]

    def open_export(self):
        targets = self._export_targets()
        if not targets or self.runner.busy:
            return
        ExportDialog(self.page, self.t, targets, self.session.map_epsg,
                     self._with_default_dir(self.state.get('export'), ('geojson_dir', 'shp_dir')),
                     on_run=lambda opts, remembered: self._run_export(targets, opts, remembered),
                     presets=(self.settings, self._persist_settings)).open()

    def _run_export(self, layers, opts, remembered):
        self.state['export'] = remembered
        self._save_state()
        self._last_folders = [(label, d) for d, label in ((opts.geojson_dir, 'Open GeoJSON folder'),
                                                         (opts.shp_dir, 'Open Shapefile folder')) if d]
        self._last_note = ''
        session = self.session
        self._set_busy(True)
        self.runner.start('Export', lambda ctx: run_export(session, layers, opts, ctx))

    def _with_default_dir(self, last, keys):
        """Dialog choices with the default output folder filled in where none is remembered."""
        last = dict(last or {})
        d = self.settings.get('default_out_dir') or ''
        for k in keys:
            if d and not last.get(k):
                last[k] = d
        return last

    def _polygon_targets(self):
        return [l for l in self._export_targets() if l.geom_type == 'polygon']

    def open_mymaps(self):
        targets = self._export_targets()
        if not self._polygon_targets() or self.runner.busy:
            return
        name = self.session.name or os.path.splitext(os.path.basename(self.session.path or ''))[0] or 'project'
        MyMapsDialog(self.page, self.t, targets, name, self.session.map_epsg,
                     self._with_default_dir(self.state.get('mymaps'), ('out_dir',)),
                     on_run=lambda opts, remembered: self._run_mymaps(targets, opts, remembered),
                     presets=(self.settings, self._persist_settings)).open()

    def _run_mymaps(self, layers, opts, remembered):
        self.state['mymaps'] = remembered
        self._save_state()
        now = datetime.now()
        self._last_folders = [('Open folder', output_dir(opts, now))]
        self._last_note = HOW_TO
        session = self.session
        self._set_busy(True)
        self.runner.start('My Maps export', lambda ctx: run_mymaps(session, layers, opts, ctx, now=now))

    def open_report(self):
        if self.session is None or self.runner.busy:
            return
        ReportDialog(self.page, self.t, len(self.session.layers),
                     self._with_default_dir(self.settings.get('report'), ('out_dir',)),
                     on_run=self._run_report).open()

    def _run_report(self, opts, remembered):
        self.settings['report'] = remembered
        self._persist_settings()
        self._last_folders = [('Open folder', opts.out_dir)]
        self._last_note = ''
        session, groups = self.session, self.groups
        self._set_busy(True)
        self.runner.start('Project report', lambda ctx: run_report(session, groups, opts, ctx))

    async def _pick_and_add_trial(self, e=None):
        if self.session is None or self.runner.busy:
            return
        p = await pick_file(('json',))
        if p:
            self.add_trial(p)

    def add_trial(self, trial_path: str):
        """Save a copy of the open project with a trial from the field planner added."""
        if self.session is None or self.runner.busy:
            return
        project = self.session.path
        self._last_folders = [('Open folder', os.path.dirname(os.path.abspath(project)))]
        self._last_note = ('The project that is open was not changed. The trial is in a new file beside it; '
                           'open that file in MiniGIS to check it.')
        self._set_busy(True)

        def work(ctx):
            from ..ops.trial_file import TrialFileError, add_trial_to_project
            try:
                done = add_trial_to_project(project, trial_path, '', ctx)
            except TrialFileError as ex:
                ctx.fail(os.path.basename(trial_path), str(ex))
                return
            ctx.done(done['name'], f'{done["plots"]} plots and {done["lines"]} lines, saved as {done["path"]}')

        self.runner.start('Add a trial', work)

    # ------------------------------------------------------------------
    # job end
    # ------------------------------------------------------------------
    def _cancel(self):
        self.runner.cancel()
        self.action.value = 'Cancelling after the current layer…'
        self._update()

    def _finished(self, result):
        self.action.value = result.summary()
        self._set_busy(False)
        if result.name == 'Open project':
            if result.status == 'ok' and getattr(self, '_pending', None) is not None:
                self.show_session(self._pending)
                self._log(f'[OK] Opened: {len(self._pending.layers)} layers')
            elif result.status == 'failed':
                self._result_dialog(result, 'Could not open the project')
            return
        self._result_dialog(result)
        self.refresh(save=False)

    def _result_dialog(self, result, title=None):
        title = title or f'{result.name} ' + {'ok': 'finished', 'cancelled': 'cancelled',
                                               'failed': 'failed'}.get(result.status, '')
        items = [ft.Text(result.summary(), size=12, selectable=True)]
        for label, entries, color in (('Failed', result.failed, self.t.error()),
                                      ('Check', result.warnings, self.t.warn()),
                                      ('Skipped', result.skipped, self.t.muted())):
            if entries:
                items.append(ft.Text(label, size=12, weight=ft.FontWeight.BOLD, color=color))
                items += [ft.Text(f'{n}: {why}', size=11, selectable=True) for n, why in entries[:30]]
                if len(entries) > 30:
                    items.append(hint(f'… {len(entries) - 30} more in the log.', self.t))
        if self._last_note and result.status == 'ok':
            items.append(hint(self._last_note, self.t))
        actions = []
        if result.name != 'Open project':
            for label, d in self._last_folders:
                actions.append(ft.TextButton(label, icon=ft.Icons.FOLDER_OPEN,
                                             on_click=lambda e, p=d: open_folder(p)))
        log_text = '\n'.join(m for _, m, _ in result.log)
        actions.append(ft.TextButton('Copy log', icon=ft.Icons.CONTENT_COPY,
                                     on_click=lambda e: self._copy(log_text)))
        actions.append(ft.Button('Close', on_click=lambda e: close_dialog(self.page)))
        dlg = ft.AlertDialog(modal=True, title=ft.Text(title),
                             content=ft.Container(width=560, content=ft.Column(items, tight=True, spacing=4,
                                                                                scroll=ft.ScrollMode.AUTO)),
                             actions=actions)
        try:
            self.page.show_dialog(dlg)
        except Exception:
            pass

    def _copy(self, text):
        try:
            self.page.set_clipboard(text)
            show_snack(self.page, 'Log copied.')
        except Exception:
            pass

    # ------------------------------------------------------------------
    # misc
    # ------------------------------------------------------------------
    def _toggle_log(self):
        self.log_box.visible = not self.log_box.visible
        self._update()

    def _toggle_theme(self):
        dark = not self.t.dark
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.settings['theme'] = 'dark' if dark else 'light'
        self._persist_settings()
        self._rebuild()

    def _on_key(self, e):
        key = (getattr(e, 'key', '') or '').upper()
        if getattr(e, 'ctrl', False):
            if key == 'A' and not self._typing:
                self.select_all_shown()
            elif key == 'E':
                self.open_export()
            elif key == 'M':
                self.open_mymaps()
            elif key == 'O':
                try:
                    self.page.run_task(self._pick_and_open)
                except Exception:
                    pass
            elif key == 'F':
                async def _focus():
                    r = self.filters.tf_text.focus()
                    if inspect.isawaitable(r):
                        await r
                try:
                    self.page.run_task(_focus)
                except Exception:
                    pass
        elif key == 'F1':
            self.open_help()
        elif key == 'ESCAPE' and self.preview.index is not None:
            self._close_preview()
