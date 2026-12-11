"""UI tests against real Flet (skipped where Flet is not installed).

The page is a stub; jobs run synchronously; projects come from fakes.
"""
import json
import os
from types import SimpleNamespace

import pytest

ft = pytest.importorskip('flet')
import flet.canvas as cv  # noqa: E402

from mgis2x_manager.jobs import JobRunner  # noqa: E402
from mgis2x_manager.ui import common  # noqa: E402
from mgis2x_manager.ui.export_dialog import ExportDialog  # noqa: E402
from mgis2x_manager.ui.project_view import ProjectView  # noqa: E402
from mgis2x_manager.vendor.reader import read_session  # noqa: E402
from fakes import Line, Point, Poly, Project, Table, Layer as FLayer  # noqa: E402


class StubPage:
    theme_mode = ft.ThemeMode.LIGHT
    platform_brightness = None

    def __init__(self):
        self.dialogs = []
        self.clipboard = None
        self.on_keyboard_event = None

    def update(self):
        pass

    def run_thread(self, fn, *a):
        fn(*a)

    def run_task(self, fn, *a):
        pass

    def show_dialog(self, d):
        self.dialogs.append(d)

    def pop_dialog(self):
        pass

    def set_clipboard(self, text):
        self.clipboard = text


def _project():
    tbl = Table([('Rute', 'System.String')], [{'Rute': 'A1'}, {'Rute': 'A2'}])
    return Project([
        FLayer('Vollebekk_2026_ruter.shp', [Poly([(0, 0), (10, 0), (10, 10)], 'P1'),
                                            Poly([(20, 0), (30, 0), (30, 10)], 'P2')], tbl),
        FLayer('Vollebekk_2026_AB.shp', [Line([(0, 0), (30, 10)])]),
        FLayer('Staur_2026_plots', [Poly([(0, 0), (1, 0), (1, 1)])]),
        FLayer('GCP', [Point(1, 2, 'G1')]),
        FLayer('empty', []),
    ], name='Season 2026', epsg=25832)


@pytest.fixture
def view(tmp_path):
    page = StubPage()
    saved = []
    v = ProjectView(page, {'projects': {}}, saved.append)
    v.build()
    v.runner = JobRunner(spawn=lambda fn: fn(), on_log=v._log, on_progress=v._progress, on_finish=v._finished)
    v.saved = saved
    v.show_session(read_session(_project(), path=str(tmp_path / 'season.mgis2x')))
    return v


def names(v):
    return [l.name for l in v.visible]


def test_builds_and_shows_session(view):
    assert view.title.value == 'Season 2026'
    assert 'EPSG 25832' in view.subtitle.value and '5 layers' in view.subtitle.value
    assert names(view) == ['Vollebekk_2026_ruter', 'Vollebekk_2026_AB', 'Staur_2026_plots', 'GCP', 'empty']
    assert len(view.table.body.controls) == 5
    assert view.btn_export.disabled
    assert set(view.filters.group_boxes) == {'vollebekk_2026', 'staur_2026', 'gcp', 'empty'}


def test_live_filters_and_counter(view):
    view.filters.tf_text.value = 'vollebekk -ab'
    view.refresh()
    assert names(view) == ['Vollebekk_2026_ruter']
    view.filters.reset()
    view.filters.cb_types['polygon'].value = False
    view.refresh()
    assert 'Vollebekk_2026_ruter' not in names(view)
    view.filters.reset()
    view.filters.group_boxes['staur_2026'].value = True
    view.refresh()
    assert names(view) == ['Staur_2026_plots']
    assert view.filters.counter.value.startswith('Showing 1 of 5 layers')
    view.filters.tf_min.value = 'x'
    view.refresh()
    assert view.filters.tf_min.error_text == 'Whole number'
    assert view.saved, 'filter changes are saved per project'


def test_selection_hidden_count_and_export_button(view):
    view._on_toggle(0, True)
    view._on_toggle(3, True)
    assert not view.btn_export.disabled
    view.filters.tf_text.value = 'gcp'
    view.refresh()
    assert view.sel_text.value == '2 layers selected (1 hidden by filters)'
    view._clear_selection()
    assert view.sel_text.value == 'No layers selected' and view.btn_export.disabled


def test_select_all_range_and_keyboard(view):
    view._on_key(SimpleNamespace(key='A', ctrl=True))
    assert view.sel.indices == {0, 1, 2, 3}  # empty layer is never selectable
    view._clear_selection()
    view._on_toggle(0, True)
    view._on_toggle(3, True)
    view._select_range()
    assert view.sel.indices == {0, 1, 2, 3}
    view._typing = True
    view._clear_selection()
    view._on_key(SimpleNamespace(key='a', ctrl=True))
    assert len(view.sel) == 0


def test_grouped_view_and_group_actions(view):
    view._set_grouped(True)
    headers = view.table.body.controls
    assert len(headers) == 4  # one per group, collapsed
    view._on_group_action('vollebekk_2026', 'expand')
    assert len(view.table.body.controls) == 6
    view._on_group_action('vollebekk_2026', 'plots_ab')
    assert view.sel.indices == {0, 1}
    view._on_group_toggle('vollebekk_2026', False)
    assert len(view.sel) == 0


def test_sort_by_header(view):
    view._on_sort('count')
    assert names(view)[0] == 'empty'
    view._on_sort('count')
    assert names(view)[0] == 'Vollebekk_2026_ruter'


def test_preview_draws_sketch_and_attributes(view):
    view._on_open(0)
    assert view.preview.control.visible
    assert isinstance(view.preview.sketch_box.content, cv.Canvas)
    assert len(view.preview.sketch_box.content.shapes) >= 2
    assert 'P1, P2' in view.preview.labels.value
    tbl = view.preview.table_box.controls[0].controls[0]
    assert isinstance(tbl, ft.DataTable) and len(tbl.rows) == 2
    view._on_open(3)
    view._on_key(SimpleNamespace(key='Escape', ctrl=False))
    assert not view.preview.control.visible


def test_group_override(view):
    view._set_group(2, 'vollebekk_2026')
    assert view.session.layer(2).group == 'vollebekk_2026'
    assert 'staur_2026' not in view.filters.group_boxes
    assert view.state['group_overrides'] == {'Staur_2026_plots': 'vollebekk_2026'}


def test_selection_sets(view):
    view._on_toggle(0, True)
    view._on_toggle(1, True)
    view._save_set('spray')
    view._clear_selection()
    view._load_set('spray')
    assert view.sel.indices == {0, 1}
    view._delete_set('spray')
    assert view.state['selection_sets'] == {}


def test_export_dialog_and_job(view, tmp_path):
    view._on_toggle(0, True)
    view._on_toggle(1, True)
    view.open_export()
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)
    got = {}
    dlg = ExportDialog(view.page, view.t, view._export_targets(), 25832, {},
                       on_run=lambda o, r: got.update(opts=o, rem=r))
    assert dlg.btn_run.disabled  # no folder yet
    dlg.tf_geo.value = str(tmp_path / 'out')
    dlg._update()
    assert not dlg.btn_run.disabled and dlg.summary.value.startswith('Export 2 layers')
    dlg._run()
    view._run_export(view._export_targets(), got['opts'], got['rem'])
    assert view.runner.last_result.status == 'ok'
    fc = json.loads((tmp_path / 'out' / 'Vollebekk_2026_ruter.geojson').read_text(encoding='utf-8'))
    assert fc['features'][0]['properties'] == {'Rute': 'A1', '_label': 'P1'}
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)  # result dialog
    assert view.state['export']['geojson_dir'] == str(tmp_path / 'out')


def test_export_dialog_validation():
    page = StubPage()
    t = common.Theme(page)
    d = ExportDialog(page, t, [], 25832, {'geojson': False, 'shp': True, 'shp_dir': ''}, on_run=lambda *a: None)
    assert d.btn_run.disabled and 'Shapefile folder' in d.summary.value
    d.tf_src.value = 'abc'
    d._update()
    assert d.tf_src.error_text == 'Whole number'


def test_open_project_with_fake_loader(tmp_path):
    page = StubPage()
    (tmp_path / 'dll').mkdir()
    proj = tmp_path / 'p.mgis2x'
    proj.write_bytes(b'x')
    v = ProjectView(page, {'mgis_dll': str(tmp_path / 'dll'), 'mgis_proj': str(proj), 'projects': {}}, None,
                    loader=lambda d, p, ctx: read_session(_project(), path=p))
    v.build()
    v.runner = JobRunner(spawn=lambda fn: fn(), on_log=v._log, on_progress=v._progress, on_finish=v._finished)
    v.open_project()
    assert v.session is not None and len(v.session.layers) == 5
    v.loader = lambda d, p, ctx: (_ for _ in ()).throw(RuntimeError('broken file'))
    v.open_project()
    assert v.runner.last_result.status == 'failed'
    assert isinstance(page.dialogs[-1], ft.AlertDialog)


def test_open_project_validates_paths():
    page = StubPage()
    v = ProjectView(page, {'mgis_dll': '', 'mgis_proj': ''}, None, loader=lambda *a: None)
    v.build()
    v.open_project()
    assert isinstance(page.dialogs[-1], ft.SnackBar) and v.session is None


def test_theme_toggle_and_log(view):
    view._toggle_theme()
    assert view.page.theme_mode == ft.ThemeMode.DARK and view.settings['theme'] == 'dark'
    view._log('boom', True)
    assert view.log_box.visible


def test_unavailable_card():
    assert isinstance(common.unavailable_card('pythonnet not installed'), ft.Column)


# --- Export for Google My Maps --------------------------------------------------

from mgis2x_manager.ui.mymaps_dialog import MyMapsDialog  # noqa: E402


def test_mymaps_button_needs_polygon_layers(view):
    assert view.btn_mymaps.disabled
    view._on_toggle(1, True)  # AB lines only
    assert view.btn_mymaps.disabled
    view._on_toggle(0, True)
    assert not view.btn_mymaps.disabled
    view._on_key(SimpleNamespace(key='M', ctrl=True))
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)


def test_mymaps_dialog_plots_and_outlines(view, tmp_path):
    view._on_toggle(0, True)
    view._on_toggle(1, True)
    view._on_toggle(2, True)
    targets = view._export_targets()
    got = {}
    d = MyMapsDialog(view.page, view.t, targets, 'Season 2026', 25832, {}, on_run=lambda o, r: got.update(o=o, r=r))
    assert d.btn_run.disabled and 'Choose an output folder' in d.summary.value
    assert '1 line layer (AB lines) ignored' in d.summary.value
    assert d.plots_box.visible and not d.outline_box.visible
    assert any(o.key == 'attr:Rute' for o in d.dd_name.options)
    d.tf_dir.value = str(tmp_path / 'plots')
    d._update()
    assert not d.btn_run.disabled
    d._run()
    view._run_mymaps(targets, got['o'], got['r'])
    res = view.runner.last_result
    assert res.status == 'ok', res.error
    assert len(os.listdir(tmp_path / 'plots')) == 2 and dict(res.skipped)['Vollebekk_2026_AB']
    assert view.state['mymaps']['out_dir'] == str(tmp_path / 'plots')

    d = MyMapsDialog(view.page, view.t, targets, 'Season 2026', 25832, view.state['mymaps'],
                     on_run=lambda o, r: got.update(o=o, r=r))
    d.rg_mode.value = 'outlines'
    d.tf_dir.value = str(tmp_path / 'outlines')
    d._update()
    assert d.outline_box.visible and not d.plots_box.visible
    assert 'Write 1 KML file with 2 field outlines' in d.summary.value
    d._run()
    view._run_mymaps(targets, got['o'], got['r'])
    assert view.runner.last_result.status == 'ok'
    (f,) = os.listdir(tmp_path / 'outlines')
    assert f.startswith('Season_2026_field_outlines_') and f.endswith('.kml')


def test_mymaps_dialog_without_polygons_and_bad_epsg():
    page = StubPage()
    t = common.Theme(page)
    from mgis2x_manager.model import Layer
    d = MyMapsDialog(page, t, [Layer(0, 'ab', 'ab', 'polyline', 1)], 'P', None, {}, on_run=lambda *a: None)
    assert d.btn_run.disabled and 'No polygon layers selected' in d.summary.value
    d.tf_src.value = 'x'
    d._update()
    assert d.tf_src.error_text == 'Whole number'
