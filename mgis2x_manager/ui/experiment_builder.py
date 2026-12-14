"""Experiment builder screen: designs on the left, live drawing, settings on the right.

Replaces MiniGIS's "Editor parcel experiment". Everything that is typed is
applied at once: the drawing and the summary always show what would be
exported. All rules live in ``ops/experiment*.py``; this file only reads
controls into an :class:`ExperimentPattern` and shows the result.
"""
from __future__ import annotations

import os
from dataclasses import replace

import flet as ft
import flet.canvas as cv

from ..ops import experiment as ex
from ..ops import experiment_import as imp
from ..ops import experiment_place as pl
from ..ops import experiment_presets as pr
from ..ops.experiment import ExperimentError, ExperimentPattern, MachinePattern, ValuesPattern
from ..ops.experiment_export import (ExperimentExportOptions, planned_files,
                                     run_experiment_export)
from .common import hint, pick_file, pick_folder, section_title, show_snack

CANVAS_W, CANVAS_H = 620, 560
MAX_DRAWN_PLOTS = 4000
CORNER_LABELS = {'bl': 'Bottom left (row 1, column 1)', 'br': 'Bottom right',
                 'tr': 'Top right', 'tl': 'Top left'}


def palette(theme, spray=False) -> dict:
    """Colours of the drawing, for the light or the dark theme.

    These are the builder's own colours. The colours MiniGIS gives its layers
    (``ops.experiment.COLOR_*``) are kept for writing projects, not for the screen.
    """
    dark = theme.dark
    if spray:
        fills = ('#1E4A6B', '#255B82') if dark else ('#CFE6FA', '#B4D7F5')
        edge = '#5AA9E6' if dark else '#3B82C4'
    else:
        fills = ('#1F5546', '#276955') if dark else ('#CDEEDD', '#B2E3CB')
        edge = '#4CC9A0' if dark else '#2E9D78'
    return {'fills': fills, 'edge': edge,
            'guide': '#A5B4FC' if dark else '#4F46E5',
            'maintenance': '#FBBF24' if dark else '#D97706',
            'anchor': '#F472B6' if dark else '#DB2777',
            'background': '#10161D' if dark else '#F7F9FB'}


def legend_row(theme, spray=False, maintenance=True, points=False):
    """Colour key under the drawing."""
    pal = palette(theme, spray)

    def item(mark, label):
        return ft.Row([mark, ft.Text(label, size=11, color=theme.muted())], spacing=5, tight=True)

    def line(color):
        return ft.Container(width=18, height=3, bgcolor=color, border_radius=2)

    items = [item(ft.Container(width=14, height=14, bgcolor=pal['fills'][1], border_radius=3,
                               border=ft.Border.all(1, pal['edge'])), 'Plots'),
             item(line(pal['guide']), 'Guidance lines')]
    if maintenance:
        items.append(item(ft.Row([ft.Container(width=5, height=3, bgcolor=pal['maintenance'])
                                  for _ in range(3)], spacing=2, tight=True),
                          'Maintenance lines'))
    if points:
        items.append(item(ft.Container(width=8, height=8, bgcolor=pal['guide'], border_radius=4),
                          'Lane points'))
    items.append(item(ft.Container(width=12, height=12, border_radius=6,
                                   border=ft.Border.all(2.5, pal['anchor'])), 'Placement corner'))
    return ft.Row(items, spacing=16, wrap=True)


def draw_experiment(exp, theme, width=CANVAS_W, height=CANVAS_H, pad=14, anchor=None):
    """Canvas with the plots, lines and lane points of ``exp``.

    ``anchor`` (a corner key) is marked with a ring: the point the experiment
    is placed by and turns around.
    """
    minx, miny, maxx, maxy = exp.extent
    w, h = max(maxx - minx, 1e-9), max(maxy - miny, 1e-9)
    scale = min((width - 2 * pad) / w, (height - 2 * pad) / h)
    ox = pad + ((width - 2 * pad) - w * scale) / 2
    oy = pad + ((height - 2 * pad) - h * scale) / 2

    def to_screen(p):
        return (ox + (p[0] - minx) * scale, oy + (maxy - p[1]) * scale)

    def path(points, paint, close=False):
        pts = [to_screen(p) for p in points]
        elems = [cv.Path.MoveTo(*pts[0])] + [cv.Path.LineTo(x, y) for x, y in pts[1:]]
        if close:
            elems.append(cv.Path.Close())
        return cv.Path(elems, paint=paint)

    pal = palette(theme, spray=exp.parcel_role == ex.ROLE_IRRIGATION_EXPERIMENT)
    fills = [ft.Paint(color=c, style=ft.PaintingStyle.FILL) for c in pal['fills']]
    edge = ft.Paint(color=pal['edge'], stroke_width=1, style=ft.PaintingStyle.STROKE,
                    stroke_join=ft.StrokeJoin.ROUND)
    shapes = []
    if len(exp.parcels) <= MAX_DRAWN_PLOTS:
        for f in exp.parcels:       # rows alternate between two tones
            fill = fills[int(f.attrs.get('ROW', 1)) % 2]
            shapes.append(path(f.coords[:4], fill, close=True))
            shapes.append(path(f.coords[:4], edge, close=True))
    else:   # too many to draw one by one: the outline of the grid
        c = pl.corners(exp)
        ring = [c['bl'], c['br'], c['tr'], c['tl']]
        shapes += [path(ring, fills[0], close=True), path(ring, edge, close=True)]
    guide = ft.Paint(color=pal['guide'], stroke_width=1.6, style=ft.PaintingStyle.STROKE,
                     stroke_cap=ft.StrokeCap.ROUND)
    maint = ft.Paint(color=pal['maintenance'], stroke_width=1.4, style=ft.PaintingStyle.STROKE,
                     stroke_dash_pattern=[5, 4])
    for f, kind in zip(exp.lines, exp.line_types):
        shapes.append(path(f.coords, maint if kind.startswith('maintenance') else guide))
    dot = ft.Paint(color=pal['guide'], style=ft.PaintingStyle.FILL)
    halo = ft.Paint(color=pal['background'], style=ft.PaintingStyle.FILL)
    for f in exp.points:
        x, y = to_screen(f.coords[0])
        shapes += [cv.Circle(x, y, 4.5, paint=halo), cv.Circle(x, y, 3, paint=dot)]
    if anchor in pl.CORNERS:
        x, y = to_screen(pl.corners(exp)[anchor])
        shapes.append(cv.Circle(x, y, 7, paint=halo))
        shapes.append(cv.Circle(x, y, 6, paint=ft.Paint(
            color=pal['anchor'], stroke_width=2.5, style=ft.PaintingStyle.STROKE)))
        shapes.append(cv.Circle(x, y, 2, paint=ft.Paint(
            color=pal['anchor'], style=ft.PaintingStyle.FILL)))
    return cv.Canvas(shapes=shapes, width=width, height=height)


def summary_text(exp) -> str:
    w, h = ex.grid_size(exp)
    n = len(exp.parcels)
    area = sum(f.attrs['AREA'] for f in exp.parcels)
    parts = [f'{n} plot{"s" if n != 1 else ""}',
             f'{exp.pattern.rows} row{"s" if exp.pattern.rows != 1 else ""} x {exp.pattern.cols} '
             f'column{"s" if exp.pattern.cols != 1 else ""}',
             f'grid {w:g} x {h:g} m', f'plot area {area:,.0f} m²'.replace(',', ' ')]
    if exp.lines:
        parts.append(f'{len(exp.lines)} lines')
    return ' · '.join(parts)


class ExperimentBuilderView:
    """``runner()`` gives the app's JobRunner; ``persist()`` writes the settings file;
    ``on_close()`` leaves the builder; ``map_epsg()`` gives the open project's EPSG or None."""

    def __init__(self, page, theme, settings, persist, runner, on_close, map_epsg=None):
        self.page, self.t, self.settings = page, theme, settings
        self.persist, self._runner, self.on_close = persist, runner, on_close
        self.map_epsg = map_epsg or (lambda: None)
        self.pattern = ExperimentPattern()
        self.import_data = None
        self.experiment = None       # the placed experiment, or None when invalid
        self.problem = ''
        self._loading = False
        self._build()
        self.load_preset('Default')

    # ------------------------------------------------------------------
    # controls
    # ------------------------------------------------------------------
    def _field(self, label, width=150, suffix=None, tooltip=None):
        tf = ft.TextField(label=label, dense=True, width=width, suffix=suffix,
                          tooltip=tooltip, on_change=lambda e: self._changed())
        return tf

    def _section(self, title, controls, note=None):
        t = self.t
        items = [section_title(title, t)] + ([hint(note, t)] if note else []) + controls
        return ft.Container(ft.Column(items, spacing=8, tight=True), padding=12,
                            border_radius=10, bgcolor=t.surface(),
                            border=ft.Border.all(1, t.border()))

    def _build(self):
        t = self.t
        ch = lambda e: self._changed()  # noqa: E731

        # left: designs
        self.tf_search = ft.TextField(label='Find a design', dense=True,
                                      prefix_icon=ft.Icons.SEARCH,
                                      on_change=lambda e: self._refresh_designs())
        self.design_list = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        self.tf_name = ft.TextField(label='Design name', dense=True)
        self.tf_category = ft.TextField(label='Category', dense=True,
                                        hint_text=pr.CATEGORY_CUSTOM)
        left = ft.Container(width=300, padding=ft.Padding.only(right=10), content=ft.Column([
            section_title('Designs', t), self.tf_search, self.design_list,
            ft.Divider(height=1), section_title('Save this design', t),
            self.tf_name, self.tf_category,
            ft.Row([ft.Button('Save design', icon=ft.Icons.SAVE,
                              on_click=lambda e: self.save_design()),
                    ft.TextButton('From MiniGIS…', icon=ft.Icons.FILE_OPEN,
                                  tooltip='Read designs from a MiniGIS experiment_patterns.xml',
                                  on_click=self._pick_minigis)], wrap=True),
        ], spacing=8, expand=True))

        # middle: drawing
        self.canvas_box = ft.Container(width=CANVAS_W, height=CANVAS_H, border_radius=10,
                                       bgcolor=palette(t)['background'],
                                       border=ft.Border.all(1, t.border()))
        self.summary = ft.Text('', size=12, color=t.text(), selectable=True)
        self.message = ft.Text('', size=12, color=t.error())
        self.machine_note = ft.Text('', size=11, color=t.warn())
        self.legend = ft.Container(legend_row(t))
        middle = ft.Column([self.canvas_box, self.legend, self.summary, self.message,
                            self.machine_note],
                           spacing=6, expand=True, scroll=ft.ScrollMode.AUTO)

        # right: settings
        self.seg_kind = ft.SegmentedButton(
            segments=[ft.Segment(value='plot', label=ft.Text('Plot experiment')),
                      ft.Segment(value='spray', label=ft.Text('Spray experiment'))],
            selected=['plot'], on_change=ch)
        self.tf_rows = self._field('Rows', 110)
        self.tf_cols = self._field('Columns', 110)
        size_tip = ('One number for all, or a repeating sequence: "8 4" alternates 8 m and '
                    '4 m, "3x1.5 6" is three of 1.5 m then one of 6 m.')
        self.tf_width = self._field('Plot width', 170, 'm', size_tip)
        self.tf_length = self._field('Plot length', 170, 'm', size_tip)
        self.tf_way = self._field('Way between rows', 170, 'm', size_tip)
        self.tf_base = self._field('Path between columns', 170, 'm', size_tip)
        self.tf_first_way = self._field('First line offset', 170, 'm',
                                        'Optional. Width of the way below row 1, used only '
                                        'for where the guidance lines start. Needs a way '
                                        'sequence.')
        self.sw_machine = ft.Switch(label='Plots follow a machine', on_change=ch)
        self.dd_machine = ft.Dropdown(label='Saved machines', dense=True, width=230, options=[])
        self.dd_machine.on_select = lambda e: self._pick_machine()
        self.tf_machine_name = ft.TextField(label='Machine name', dense=True, width=230,
                                            on_change=ch)
        self.tf_machine_width = self._field('Working width', 150, 'm')
        self.tf_sections = self._field('Sections', 110)
        self.btn_fit_width = ft.TextButton('Set plot width to fit', visible=False,
                                           on_click=lambda e: self._fit_width())
        self.machine_box = ft.Column([
            ft.Row([self.dd_machine,
                    ft.IconButton(ft.Icons.SAVE, tooltip='Save this machine',
                                  on_click=lambda e: self.save_machine())], spacing=4),
            self.tf_machine_name,
            ft.Row([self.tf_machine_width, self.tf_sections], spacing=8),
        ], spacing=8, visible=False)
        self.sw_maint = ft.Switch(label='Maintenance lines', on_change=ch)
        self.tf_maint = self._field('Distance to plots', 150, 'm')
        self.cb_maint_in = ft.Checkbox(label='Also where the gap is narrower than the distance',
                                       on_change=ch)
        self.maint_box = ft.Column([self.tf_maint, self.cb_maint_in], spacing=6, visible=False)
        self.tf_pre_start = self._field('Run-in before row 1', 170, 'm')
        self.tf_pre_end = self._field('Run-out after last row', 170, 'm')
        self.tf_lane = self._field('Lane to plots', 170, 'm',
                                  'Distance from the plots to the lane the sprayer drives in.')
        self.spray_box = ft.Column([ft.Row([self.tf_pre_start, self.tf_pre_end], spacing=8),
                                    self.tf_lane], spacing=8, visible=False)

        self.dd_import = ft.Dropdown(label='Data layout', dense=True, width=230,
                                     value='Clipboard',
                                     options=[ft.dropdown.Option(p.name)
                                              for p in imp.builtin_patterns()])
        self.tf_data = ft.TextField(label='Paste cells or file text here', dense=True,
                                    multiline=True, min_lines=3, max_lines=6, text_size=11)
        self.data_status = ft.Text('', size=11, color=t.muted())

        self.tf_exp_name = ft.TextField(label='Experiment name', dense=True, width=300,
                                        on_change=lambda e: self._refresh_export())
        self.tf_e = self._field('Easting', 150, 'm')
        self.tf_n = self._field('Northing', 150, 'm')
        self.tf_angle = self._field('Turned by', 110, '°',
                                    'Degrees counter-clockwise. 0 = rows run west to east.')
        self.dd_corner = ft.Dropdown(label='Corner at that position', dense=True, width=300,
                                     value='bl',
                                     options=[ft.dropdown.Option(k, v)
                                              for k, v in CORNER_LABELS.items()])
        self.dd_corner.on_select = ch
        self.tf_epsg = self._field('EPSG', 170, None,
                                  'Coordinate system of the easting and northing, for example '
                                  '25832 for UTM zone 32N.')
        self.tf_out_epsg = ft.TextField(label='Convert to EPSG', dense=True, width=170,
                                        hint_text='keep',
                                        on_change=lambda e: self._refresh_export())
        self.tf_dir = ft.TextField(label='Output folder', dense=True, expand=True,
                                   value=self.settings.get('default_out_dir', ''),
                                   on_change=lambda e: self._refresh_export())
        self.cb_geojson = ft.Checkbox(label='GeoJSON', value=True,
                                      on_change=lambda e: self._refresh_export())
        self.cb_shp = ft.Checkbox(label='Shapefile', value=False,
                                  on_change=lambda e: self._refresh_export())
        self.export_note = ft.Text('', size=11, color=t.muted())
        self.btn_export = ft.Button('Export experiment', icon=ft.Icons.SAVE_ALT,
                                    on_click=lambda e: self.export())

        async def _pick_dir(e):
            p = await pick_folder(self.tf_dir.value)
            if p:
                self.tf_dir.value = p
                self._refresh_export()

        right = ft.Container(width=420, padding=ft.Padding.only(left=10), content=ft.Column([
            self._section('Layout', [self.seg_kind,
                                     ft.Row([self.tf_rows, self.tf_cols], spacing=8)]),
            self._section('Sizes', [ft.Row([self.tf_width, self.tf_length], spacing=8),
                                    ft.Row([self.tf_way, self.tf_base], spacing=8),
                                    self.tf_first_way],
                          'Metres. One number, or a sequence that repeats (hover a field).'),
            self._section('Machine', [self.sw_machine, self.machine_box, self.btn_fit_width],
                          'Guidance lines follow the machine\'s passes.'),
            self._section('Maintenance', [self.sw_maint, self.maint_box],
                          'Extra lines beside the rows and columns, for mowing or spraying.'),
            ft.Container(self._section('Spray lane', [self.spray_box]), visible=True),
            self._section('Plot data', [
                ft.Row([self.dd_import,
                        ft.TextButton('Load file…', icon=ft.Icons.FILE_OPEN,
                                      on_click=self._pick_data_file)], spacing=4),
                self.tf_data,
                ft.Row([ft.Button('Apply data', icon=ft.Icons.DOWNLOAD_DONE,
                                  on_click=lambda e: self.apply_data()),
                        ft.TextButton('Remove data', on_click=lambda e: self.clear_data())]),
                self.data_status],
                'Names and attributes per plot. Copy a block of cells from a spreadsheet: '
                'the top line is the top row, an empty cell means no plot.'),
            self._section('Place and export', [
                self.tf_exp_name,
                ft.Row([self.tf_e, self.tf_n, ], spacing=8),
                ft.Row([self.tf_angle, self.tf_epsg], spacing=8),
                self.dd_corner,
                ft.Row([self.tf_dir, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_dir)]),
                ft.Row([self.cb_geojson, self.cb_shp, self.tf_out_epsg], spacing=8),
                self.export_note, self.btn_export],
                'Until the map view is ready, type where the chosen corner goes.'),
        ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
        self.spray_section = right.content.controls[4]

        header = ft.Row([
            ft.IconButton(ft.Icons.ARROW_BACK, tooltip='Back', on_click=lambda e: self.on_close()),
            ft.Text('Experiment builder', size=18, weight=ft.FontWeight.BOLD, color=t.text()),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.control = ft.Column([
            header,
            ft.Row([left, ft.VerticalDivider(width=1), ft.Container(middle, expand=True,
                                                                     padding=10),
                    ft.VerticalDivider(width=1), right],
                   expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        ], spacing=6, expand=True, visible=False)
        self._refresh_designs()
        self._refresh_machines()

    def project_changed(self):
        """Take the open project's coordinate system when none was typed."""
        if not (self.tf_epsg.value or '').strip() and self.map_epsg():
            self.tf_epsg.value = str(self.map_epsg())
            self._refresh_export(update=False)

    def restore(self, other: 'ExperimentBuilderView'):
        """Take over what was typed in ``other`` (the screen is rebuilt on a theme change)."""
        self._loading = True
        for key, mine in vars(self).items():
            theirs = getattr(other, key, None)
            if isinstance(mine, ft.SegmentedButton):
                mine.selected = list(theirs.selected or [])
            elif isinstance(mine, (ft.TextField, ft.Switch, ft.Checkbox, ft.Dropdown)):
                mine.value = theirs.value
        self.import_data = other.import_data
        self.data_status.value = other.data_status.value
        self.pattern = other.pattern
        self._loading = False
        self._refresh_designs()
        self._changed()

    def _update(self):
        try:
            self.page.update()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # designs
    # ------------------------------------------------------------------
    def _refresh_designs(self):
        t = self.t
        needle = (self.tf_search.value or '').strip().lower()
        presets = [p for p in pr.all_presets(self.settings)
                   if needle in (p.name + ' ' + p.category + ' ' + p.description).lower()]
        rows = []
        for cat in pr.categories(presets):
            rows.append(ft.Text(cat, size=11, weight=ft.FontWeight.BOLD, color=t.muted()))
            for p in (x for x in presets if x.category == cat):
                current = p.name == self.pattern.name
                trailing = [] if p.builtin else [ft.IconButton(
                    ft.Icons.DELETE_OUTLINE, icon_size=16, tooltip='Delete this saved design',
                    on_click=lambda e, n=p.name: self.delete_design(n))]
                rows.append(ft.Container(
                    ft.Row([ft.Column([
                        ft.Text(p.name, size=12, weight=ft.FontWeight.BOLD, color=t.text()),
                        ft.Text(p.description or f'{p.pattern.rows} x {p.pattern.cols} plots',
                                size=10, color=t.muted(), max_lines=2,
                                overflow=ft.TextOverflow.ELLIPSIS),
                    ], spacing=0, tight=True, expand=True)] + trailing, spacing=2),
                    padding=8, border_radius=8, data=p.name,
                    bgcolor=t.selected() if current else t.surface(),
                    border=ft.Border.all(1, t.accent() if current else t.border()),
                    on_click=lambda e, n=p.name: self.load_preset(n)))
        self.design_list.controls = rows or [hint('No design matches.', t)]
        self.design_names = [p.name for p in presets]
        self._update()

    def load_preset(self, name: str) -> bool:
        preset = pr.get_preset(self.settings, name)
        if preset is None:
            return False
        self.import_data = None
        self.data_status.value = ''
        self.tf_name.value = preset.name
        self.tf_category.value = '' if preset.builtin else preset.category
        self.set_pattern(replace(preset.pattern))
        self._refresh_designs()
        return True

    def save_design(self) -> bool:
        if self.experiment is None:
            show_snack(self.page, 'Fix the design first: ' + self.problem, ft.Colors.RED_700)
            return False
        name = (self.tf_name.value or '').strip()
        if not name:
            show_snack(self.page, 'Give the design a name.', ft.Colors.RED_700)
            return False
        self.pattern.name = name
        pr.save_preset(self.settings, self.pattern, self.tf_category.value or '')
        self.persist()
        self._refresh_designs()
        show_snack(self.page, f'Saved "{name}".')
        return True

    def delete_design(self, name: str):
        if pr.delete_preset(self.settings, name):
            self.persist()
            self._refresh_designs()

    async def _pick_minigis(self, e=None):
        path = await pick_file(('xml',))
        if path:
            self.import_minigis_file(path)

    def import_minigis_file(self, path: str) -> int:
        try:
            with open(path, encoding='utf-8-sig') as fh:
                patterns = pr.read_experiment_patterns(fh.read())
        except (OSError, UnicodeError, ExperimentError) as err:
            show_snack(self.page, f'Could not read the file: {err}', ft.Colors.RED_700)
            return 0
        for p in patterns:
            pr.save_preset(self.settings, p, 'From MiniGIS')
        self.persist()
        self._refresh_designs()
        show_snack(self.page, f'{len(patterns)} design(s) read from MiniGIS.')
        return len(patterns)

    # ------------------------------------------------------------------
    # machines
    # ------------------------------------------------------------------
    def _refresh_machines(self):
        names = [m.name for m in pr.machines(self.settings)]
        self.dd_machine.options = [ft.dropdown.Option(n) for n in names]
        self.dd_machine.hint_text = None if names else 'None saved yet'

    def _pick_machine(self):
        for m in pr.machines(self.settings):
            if m.name == self.dd_machine.value:
                self.tf_machine_name.value = m.name
                self.tf_machine_width.value = ex.values_to_text(m.working_width)
                self.tf_sections.value = str(m.section_count)
                self._changed()

    def save_machine(self) -> bool:
        m = self.pattern.machine_pattern
        if m is None or not m.name.strip():
            show_snack(self.page, 'Give the machine a name.', ft.Colors.RED_700)
            return False
        pr.save_machine(self.settings, m)
        self.persist()
        self._refresh_machines()
        return True

    def _fit_width(self):
        need = ex.machine_width_mismatch(self.pattern)
        if need is not None:
            self.tf_width.value = ex.values_to_text(need)
            self._changed()

    # ------------------------------------------------------------------
    # pattern <-> controls
    # ------------------------------------------------------------------
    def set_pattern(self, p: ExperimentPattern):
        """Show ``p`` in the controls and rebuild."""
        self._loading = True
        adv = p.advanced_mode

        def size(fixed, use, pat):
            return ex.values_to_text(pat if (use and pat is not None) else fixed)

        self.seg_kind.selected = ['spray' if p.irrigation_experiment else 'plot']
        self.tf_rows.value, self.tf_cols.value = str(p.rows), str(p.cols)
        self.tf_width.value = size(p.parcel_width, adv and p.use_parcel_width_pattern,
                                   p.parcel_width_pattern)
        self.tf_length.value = size(p.parcel_length, adv and p.use_parcel_length_pattern,
                                    p.parcel_length_pattern)
        self.tf_way.value = size(p.way_width, p.use_way_width_pattern, p.way_width_pattern)
        self.tf_base.value = size(p.base_width if adv else 0.0,
                                  adv and p.use_base_width_pattern, p.base_width_pattern)
        way = p.way_width_pattern if p.use_way_width_pattern else None
        self.tf_first_way.value = (ex.values_to_text(way.special_value)
                                   if way is not None and way.special_value_active else '')
        m = p.machine_pattern
        self.sw_machine.value = bool(p.use_machine_pattern and m is not None)
        self.tf_machine_name.value = m.name if m else ''
        self.tf_machine_width.value = ex.values_to_text(m.working_width) if m else '3'
        self.tf_sections.value = str(m.section_count) if m else '1'
        self.sw_maint.value = p.maintenance_ways
        self.tf_maint.value = ex.values_to_text(p.maintenance_ways_distance_to_parcels)
        self.cb_maint_in.value = p.maintenance_ways_allow_in_parcels
        self.tf_pre_start.value = ex.values_to_text(p.irrigation_pre_bed_start)
        self.tf_pre_end.value = ex.values_to_text(p.irrigation_pre_bed_end)
        self.tf_lane.value = ex.values_to_text(p.irrigation_distance_to_swath)
        for tf, default in ((self.tf_e, '0'), (self.tf_n, '0'), (self.tf_angle, '0')):
            if not (tf.value or '').strip():
                tf.value = default
        if not (self.tf_epsg.value or '').strip() and self.map_epsg():
            self.tf_epsg.value = str(self.map_epsg())
        self.pattern = p
        self._loading = False
        self._changed()

    def _read_pattern(self) -> ExperimentPattern:
        """The controls as a pattern. Raises ExperimentError naming the field."""
        def number(tf, label, whole=False):
            text = (tf.value or '').strip()
            try:
                return int(text) if whole else float(text.replace(',', '.'))
            except ValueError:
                kind = 'a whole number' if whole else 'a number'
                raise ExperimentError(f'{label}: type {kind}.') from None

        def size(tf, label):
            try:
                return ex.values_from_text(tf.value or '')
            except ExperimentError as err:
                raise ExperimentError(f'{label}: {err}') from None

        p = ExperimentPattern(name=self.pattern.name)
        p.irrigation_experiment = 'spray' in (self.seg_kind.selected or [])
        p.rows, p.cols = number(self.tf_rows, 'Rows', True), number(self.tf_cols, 'Columns', True)
        for tf, label, fixed, use, pat in (
                (self.tf_width, 'Plot width', 'parcel_width', 'use_parcel_width_pattern',
                 'parcel_width_pattern'),
                (self.tf_length, 'Plot length', 'parcel_length', 'use_parcel_length_pattern',
                 'parcel_length_pattern'),
                (self.tf_way, 'Way between rows', 'way_width', 'use_way_width_pattern',
                 'way_width_pattern'),
                (self.tf_base, 'Path between columns', 'base_width', 'use_base_width_pattern',
                 'base_width_pattern')):
            v = size(tf, label)
            if isinstance(v, ValuesPattern):
                setattr(p, use, True)
                setattr(p, pat, v)
                setattr(p, fixed, v.counts_and_values[0].value)
            else:
                setattr(p, fixed, v)
        # MiniGIS's "advanced" switch is implied by what was typed
        p.advanced_mode = bool(p.use_parcel_width_pattern or p.use_parcel_length_pattern
                               or p.use_base_width_pattern or p.base_width)
        first = (self.tf_first_way.value or '').strip()
        if first:
            if not p.use_way_width_pattern:
                p.use_way_width_pattern = True
                p.way_width_pattern = ValuesPattern(
                    ex.values_to_text(p.way_width),
                    [ex.CountAndValue(1, p.way_width)])
            p.way_width_pattern.special_value_active = True
            p.way_width_pattern.special_value = number(self.tf_first_way, 'First line offset')
        if self.sw_machine.value:
            p.use_machine_pattern = True
            p.machine_pattern = MachinePattern(
                (self.tf_machine_name.value or '').strip() or 'Machine',
                number(self.tf_machine_width, 'Working width'),
                number(self.tf_sections, 'Sections', True))
        if self.sw_maint.value:
            p.maintenance_ways = True
            p.maintenance_ways_distance_to_parcels = number(self.tf_maint, 'Distance to plots')
            p.maintenance_ways_allow_in_parcels = bool(self.cb_maint_in.value)
        if p.irrigation_experiment:
            p.irrigation_pre_bed_start = number(self.tf_pre_start, 'Run-in')
            p.irrigation_pre_bed_end = number(self.tf_pre_end, 'Run-out')
            p.irrigation_distance_to_swath = number(self.tf_lane, 'Lane distance')
        return p

    def placement(self) -> tuple:
        """((easting, northing), angle, corner) from the controls; zeros when empty."""
        def number(tf, label):
            text = (tf.value or '').strip()
            if not text:
                return 0.0
            try:
                return float(text.replace(',', '.'))
            except ValueError:
                raise ExperimentError(f'{label}: type a number.') from None
        return ((number(self.tf_e, 'Easting'), number(self.tf_n, 'Northing')),
                number(self.tf_angle, 'Turned by'), self.dd_corner.value or 'bl')

    # ------------------------------------------------------------------
    # rebuild
    # ------------------------------------------------------------------
    def _changed(self):
        if self._loading:
            return
        spray = 'spray' in (self.seg_kind.selected or [])
        self.machine_box.visible = bool(self.sw_machine.value)
        self.maint_box.visible = bool(self.sw_maint.value)
        self.spray_box.visible = self.spray_section.visible = spray
        locked = self.import_data is not None
        self.tf_rows.disabled = self.tf_cols.disabled = locked
        dims = self.import_data.overrides if locked else ex.Overrides()
        self.tf_width.disabled = bool(dims.parcel_widths)
        self.tf_length.disabled = bool(dims.parcel_lengths)
        self.tf_way.disabled = bool(dims.way_widths)
        self.tf_base.disabled = bool(dims.base_widths)
        self.experiment, self.problem = None, ''
        self.machine_note.value = ''
        self.btn_fit_width.visible = False
        try:
            p = self._read_pattern()
            if locked:
                p = imp.sized_pattern(p, self.import_data)
            need = ex.machine_width_mismatch(p)
            if need is not None:
                self.machine_note.value = (
                    f'The plot width ({p.parcel_width:g} m) does not fit the machine: '
                    f'{p.machine_pattern.working_width:g} m in '
                    f'{p.machine_pattern.section_count} section(s) needs {need:g} m plots.')
                self.btn_fit_width.visible = True
            built = ex.build(p, overrides=dims)
            if locked:
                built = imp.apply(built, self.import_data)
            position, angle, corner = self.placement()
            self.pattern = p
            self.experiment = pl.place(built, position, angle, corner)
        except ExperimentError as err:
            self.problem = str(err)
        if self.experiment is not None:
            self.canvas_box.content = draw_experiment(self.experiment, self.t, anchor=corner)
            self.summary.value = summary_text(self.experiment)
            kinds = self.experiment.line_types
            self.legend.content = legend_row(
                self.t, spray=self.experiment.parcel_role == ex.ROLE_IRRIGATION_EXPERIMENT,
                maintenance=any(k.startswith('maintenance') for k in kinds),
                points=bool(self.experiment.points))
        self.message.value = self.problem
        self._refresh_export(update=False)
        self._update()

    # ------------------------------------------------------------------
    # plot data
    # ------------------------------------------------------------------
    async def _pick_data_file(self, e=None):
        path = await pick_file(('csv', 'txt'))
        if path:
            self.load_data_file(path)

    def load_data_file(self, path: str) -> bool:
        try:
            with open(path, encoding='utf-8-sig', errors='replace') as fh:
                self.tf_data.value = fh.read()
        except OSError as err:
            show_snack(self.page, f'Could not read the file: {err}', ft.Colors.RED_700)
            return False
        if (self.dd_import.value or 'Clipboard') == 'Clipboard':
            ext = os.path.splitext(path)[1].lower()
            self.dd_import.value = 'Schlingmann' if ext == '.txt' else 'Haldrup'
        return self.apply_data()

    def apply_data(self) -> bool:
        layout = next((p for p in imp.builtin_patterns()
                       if p.name == (self.dd_import.value or 'Clipboard')), None)
        try:
            if layout is None or layout.assignment == imp.CLIPBOARD:
                data = imp.read_clipboard(self.tf_data.value or '')
            else:
                data = imp.read_table(self.tf_data.value or '', layout)
        except ExperimentError as err:
            self.data_status.value = str(err)
            self.data_status.color = self.t.error()
            self._update()
            return False
        self.import_data = data
        self.tf_rows.value, self.tf_cols.value = str(data.rows), str(data.cols)
        self.data_status.color = self.t.ok()
        self.data_status.value = (
            f'{len(data.values)} plots with data, {data.rows} rows x {data.cols} columns'
            + ('; sizes come from the file.' if data.carries_dimensions else '.'))
        self._changed()
        return self.experiment is not None

    def clear_data(self):
        self.import_data = None
        self.data_status.value = ''
        self._changed()

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def export_options(self) -> ExperimentExportOptions:
        def epsg(tf):
            text = (tf.value or '').strip()
            return int(text) if text.isdigit() else None
        return ExperimentExportOptions(
            name=(self.tf_exp_name.value or '').strip(), out_dir=(self.tf_dir.value or '').strip(),
            geojson=bool(self.cb_geojson.value), shp=bool(self.cb_shp.value),
            src_epsg=epsg(self.tf_epsg), dst_epsg=epsg(self.tf_out_epsg))

    def _refresh_export(self, update=True):
        opts = self.export_options()
        errs = ([self.problem] if self.experiment is None else []) + opts.validate()
        self.btn_export.disabled = bool(errs) or self._runner().busy
        if errs:
            self.export_note.value = errs[0] if self.experiment is not None else ''
        else:
            files = planned_files(self.experiment, opts)
            self.export_note.value = 'Writes ' + ', '.join(files) + '.'
        if update:
            self._update()

    def export(self) -> bool:
        opts = self.export_options()
        if self.experiment is None or opts.validate() or self._runner().busy:
            return False
        exp = self.experiment
        return self._runner().start('Export experiment',
                                 lambda ctx: run_experiment_export(exp, opts, ctx))
