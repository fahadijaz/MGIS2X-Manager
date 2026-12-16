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
        FLayer('Lindmark_2026_ruter.shp', [Poly([(0, 0), (10, 0), (10, 10)], 'P1'),
                                            Poly([(20, 0), (30, 0), (30, 10)], 'P2')], tbl),
        FLayer('Lindmark_2026_AB.shp', [Line([(0, 0), (30, 10)])]),
        FLayer('Granholt_2026_plots', [Poly([(0, 0), (1, 0), (1, 1)])]),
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
    assert names(view) == ['Lindmark_2026_ruter', 'Lindmark_2026_AB', 'Granholt_2026_plots', 'GCP', 'empty']
    assert len(view.table.body.controls) == 5
    assert view.btn_export.disabled
    assert set(view.filters.group_boxes) == {'lindmark_2026', 'granholt_2026', 'gcp', 'empty'}


def test_live_filters_and_counter(view):
    view.filters.tf_text.value = 'lindmark -ab'
    view.refresh()
    assert names(view) == ['Lindmark_2026_ruter']
    view.filters.reset()
    view.filters.cb_types['polygon'].value = False
    view.refresh()
    assert 'Lindmark_2026_ruter' not in names(view)
    view.filters.reset()
    view.filters.group_boxes['granholt_2026'].value = True
    view.refresh()
    assert names(view) == ['Granholt_2026_plots']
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
    view._on_group_action('lindmark_2026', 'expand')
    assert len(view.table.body.controls) == 6
    view._on_group_action('lindmark_2026', 'plots_ab')
    assert view.sel.indices == {0, 1}
    view._on_group_toggle('lindmark_2026', False)
    assert len(view.sel) == 0


def test_sort_by_header(view):
    view._on_sort('count')
    assert names(view)[0] == 'empty'
    view._on_sort('count')
    assert names(view)[0] == 'Lindmark_2026_ruter'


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
    view._set_group(2, 'lindmark_2026')
    assert view.session.layer(2).group == 'lindmark_2026'
    assert 'granholt_2026' not in view.filters.group_boxes
    assert view.state['group_overrides'] == {'Granholt_2026_plots': 'lindmark_2026'}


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
    fc = json.loads((tmp_path / 'out' / 'Lindmark_2026_ruter.geojson').read_text(encoding='utf-8'))
    assert fc['features'][0]['properties'] == {'Rute': 'A1', '_label': 'P1'}
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)  # result dialog
    assert view.state['export']['geojson_dir'] == str(tmp_path / 'out')


def test_export_dialog_validation():
    page = StubPage()
    t = common.Theme(page)
    d = ExportDialog(page, t, [], 25832, {'geojson': False, 'shp': True, 'shp_dir': ''}, on_run=lambda *a: None)
    assert d.btn_run.disabled and 'Shapefile folder' in d.summary.value
    d.ep_src.dd.value = 'other'
    d.ep_src.tf.value = 'abc'
    d._update()
    assert d.ep_src.tf.error_text == 'Whole number' and d.btn_run.disabled


def test_open_project_with_fake_loader(tmp_path):
    page = StubPage()
    (tmp_path / 'dll').mkdir()
    (tmp_path / 'dll' / 'Modell.dll').write_bytes(b'')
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


def test_app_window_reads_with_the_builtin_reader_by_default(tmp_path):
    from mgis_builder import build
    page = StubPage()
    proj = tmp_path / 'real.mgis2x'
    proj.write_bytes(build([{'name': 'Field A.shp', 'kind': 'polygon', 'columns': [], 'rows': [],
                             'objects': [{'coords': [(0, 0), (2, 0), (2, 6), (0, 6)], 'label': '1'}]}]))
    v = ProjectView(page, {'projects': {}}, None)  # no DLL folder, no loader passed
    v.build()
    v.runner = JobRunner(spawn=lambda fn: fn(), on_log=v._log, on_progress=v._progress, on_finish=v._finished)
    assert v.home.setup_card is None and not v.home.btn_open.disabled
    v.open_project(str(proj))
    assert v.session is not None and len(v.session.layers) > 0 and v.body.visible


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
    assert len(os.listdir(tmp_path / 'plots')) == 2 and dict(res.skipped)['Lindmark_2026_AB']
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
    assert d.ep_src.dd.value == 'other'  # project EPSG unknown: must be typed
    d.ep_src.tf.value = 'x'
    d._update()
    assert d.ep_src.tf.error_text == 'Whole number'


# --- M4: home, settings, EPSG picker, rebuild ------------------------------------

from mgis2x_manager.ui.epsg import EpsgPicker  # noqa: E402
from mgis2x_manager.ui.settings_dialog import SettingsDialog  # noqa: E402


def _dll_dir(tmp_path):
    d = tmp_path / 'dll'
    d.mkdir()
    (d / 'Modell.dll').write_bytes(b'')
    return str(d)


def test_home_first_run_then_recent(tmp_path):
    page = StubPage()
    settings = {'projects': {}, 'reader': 'dll'}  # the DLL folder is only asked for with this setting
    v = ProjectView(page, settings, None, loader=lambda d, p, ctx: read_session(_project(), path=p))
    v.build()
    v.runner = JobRunner(spawn=lambda fn: fn(), on_log=v._log, on_progress=v._progress, on_finish=v._finished)
    assert v.home.control.visible and not v.body.visible and not v.actions_row.visible
    assert v.home.setup_card is not None and v.home.btn_open.disabled and v.home.rows == []
    settings['mgis_dll'] = _dll_dir(tmp_path)
    v._settings_saved()
    assert v.home.setup_card is None and not v.home.btn_open.disabled
    proj = tmp_path / 'season.mgis2x'
    proj.write_bytes(b'x')
    v.open_project(str(proj))
    assert v.session is not None and v.body.visible and not v.home.control.visible and v.btn_home.visible
    assert settings['recent'][0]['path'] == str(proj) and settings['recent'][0]['layers'] == 5
    v.close_project()
    assert v.session is None and v.home.control.visible and len(v.home.rows) == 1
    assert v.title.value == 'MGIS2X Manager'
    v.home.rows[0].on_click(None)  # click the recent project
    assert v.session is not None
    v.close_project()
    proj.unlink()
    v.home.refresh()
    assert v.home.rows[0].on_click is None  # missing file: listed, not clickable
    v._remove_recent(str(proj))
    assert v.home.rows == [] and settings['recent'] == []


def test_open_blocked_without_modell_dll(tmp_path):
    page = StubPage()
    (tmp_path / 'empty').mkdir()
    proj = tmp_path / 'p.mgis2x'
    proj.write_bytes(b'x')
    v = ProjectView(page, {'mgis_dll': str(tmp_path / 'empty'), 'reader': 'dll'}, None, loader=lambda *a: 1 / 0)
    v.build()
    v.open_project(str(proj))
    assert isinstance(page.dialogs[-1], ft.SnackBar) and v.session is None


def test_settings_dialog_saves_and_regroups(view, tmp_path):
    view._on_toggle(0, True)
    view.open_settings()
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)
    d = SettingsDialog(view.page, view.t, view.settings, on_saved=view._settings_saved)
    assert 'Not needed' in d.dll_status.value and d.dd_reader.value == 'builtin'
    d.dd_reader.value = 'dll'
    d._check()
    assert 'No folder' in d.dll_status.value
    d.tf_regex.value = '('
    d._check()
    assert d.btn_save.disabled and d.tf_regex.error_text
    d.tf_regex.value = r'^(?P<field>[A-Za-z]+)_'
    d.tf_out.value = str(tmp_path / 'out')
    d.tf_tokens.value = 'ab, ruter'
    d.dd_theme.value = 'dark'
    d.tf_dll.value = _dll_dir(tmp_path)
    d._check()
    assert not d.btn_save.disabled and 'Modell.dll' in d.dll_status.value
    d._save()
    assert view.settings['group_role_tokens'] == ['ab', 'ruter'] and view.settings['theme'] == 'dark'
    assert view.settings['reader'] == 'dll'
    assert view.page.theme_mode == ft.ThemeMode.DARK
    assert set(view.groups) == {'lindmark', 'granholt', 'gcp', 'empty'}  # regrouped by the pattern
    assert view.sel.indices == {0}, 'selection survives the rebuild'
    assert view.body.visible and len(view.table.body.controls) == 5
    # default output folder is offered in both dialogs
    assert view._with_default_dir({}, ('out_dir',)) == {'out_dir': str(tmp_path / 'out')}
    assert view._with_default_dir({'out_dir': 'X'}, ('out_dir',)) == {'out_dir': 'X'}
    d2 = SettingsDialog(view.page, view.t, view.settings, on_saved=lambda: None)
    d2._reset_tokens()
    d2._save()
    assert view.settings['group_role_tokens'] is None


def test_theme_toggle_rebuild_keeps_state(view):
    view._on_toggle(0, True)
    view._on_sort('name')
    view._set_grouped(True)
    view._log('kept line')
    root = view.root
    view._toggle_theme()
    assert view.root is root and view.t.dark
    assert view.sel.indices == {0} and view.sort_key == 'name' and view.grouped
    assert any('kept line' in c.value for c in view.log_view.controls)
    assert view.sel_text.value == '1 layer selected'


def test_help_and_shortcuts(view):
    view._on_key(SimpleNamespace(key='F1', ctrl=False))
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)
    view._on_key(SimpleNamespace(key='O', ctrl=True))  # must not raise with the stub page


def test_epsg_picker():
    p = EpsgPicker('Source EPSG', 25832)
    assert p.get() == (25832, '') and not p.tf.visible
    p.set(32632)
    assert p.dd.value == 'other' and p.tf.visible and p.get() == (32632, '') and 'UTM zone 32N' in p.info.value
    p.tf.value = ''
    assert p.get() == (None, 'Enter an EPSG code.')
    q = EpsgPicker('Reproject to', None, allow_none=True)
    assert q.dd.value == 'none' and q.get() == (None, '')
    q.set('4326')
    assert q.get() == (4326, '')
    q.dd.value = 'other'
    q.tf.value = '999999'
    val, err = q.get()
    assert val is None and 'Unknown EPSG code 999999' in err  # pyproj is installed where Flet is


# --- M5: project report -------------------------------------------------------------

from mgis2x_manager.ui.report_dialog import ReportDialog  # noqa: E402


def test_project_report_dialog_and_job(view, tmp_path):
    view.open_report()
    assert isinstance(view.page.dialogs[-1], ft.AlertDialog)
    got = {}
    d = ReportDialog(view.page, view.t, 5, {}, on_run=lambda o, r: got.update(o=o, r=r))
    assert d.btn_run.disabled and 'output folder' in d.msg.value
    d.tf_dir.value = str(tmp_path / 'rep')
    d._update()
    assert not d.btn_run.disabled
    d._run()
    view._run_report(got['o'], got['r'])
    assert view.runner.last_result.status == 'ok', view.runner.last_result.error
    (f,) = os.listdir(tmp_path / 'rep')
    assert f.startswith('Season_2026_report_') and f.endswith('.html')
    assert view.settings['report']['out_dir'] == str(tmp_path / 'rep')


# --- M5: export presets -------------------------------------------------------------


def test_export_dialog_presets(view, tmp_path):
    view._on_toggle(0, True)
    targets = view._export_targets()
    persisted = []
    d = ExportDialog(view.page, view.t, targets, 25832, {}, on_run=lambda *a: None,
                     presets=(view.settings, lambda: persisted.append(1)))
    assert d.presets is not None and d.presets.dd.options == []
    d.tf_geo.value = str(tmp_path / 'g')
    d.cb_shp.value = True
    d.tf_shp.value = str(tmp_path / 's')
    d.ep_dst.set(4326)
    d.presets.save('Both 4326')
    assert persisted and view.settings['presets']['export']['Both 4326']['dst_epsg'] == 4326
    d.presets.save('')
    assert 'needs a name' in d.presets.status.value
    d.apply({})  # back to defaults
    assert not d.cb_shp.value and d.ep_dst.get() == (None, '')
    d.presets.load('Both 4326')
    assert d.cb_shp.value and d.tf_shp.value == str(tmp_path / 's') and d.ep_dst.get() == (4326, '')
    assert not d.btn_run.disabled
    # a new dialog lists the preset; delete removes it
    d2 = ExportDialog(view.page, view.t, targets, 25832, {}, on_run=lambda *a: None,
                      presets=(view.settings, lambda: None))
    assert [o.key for o in d2.presets.dd.options] == ['Both 4326']
    d2.presets.delete('Both 4326')
    assert view.settings['presets']['export'] == {}


def test_mymaps_dialog_presets(view, tmp_path):
    view._on_toggle(0, True)
    targets = view._export_targets()
    d = MyMapsDialog(view.page, view.t, targets, 'Season 2026', 25832, {}, on_run=lambda *a: None,
                     presets=(view.settings, lambda: None))
    d.rg_mode.value = 'outlines'
    d.dd_method.value = 'hull'
    d.tf_dir.value = str(tmp_path)
    d.tf_template.value = '{project}_outlines'
    d.dd_name.value = 'attr:Rute'
    d.presets.save('Outlines hull')
    d.apply({})
    assert d.rg_mode.value == 'plots' and d.tf_dir.value == ''
    d.presets.load('Outlines hull')
    assert d.rg_mode.value == 'outlines' and d.dd_method.value == 'hull' and d.outline_box.visible
    assert d.tf_template.value == '{project}_outlines' and not d.btn_run.disabled
    # the same preset in a selection without that attribute falls back to the label
    view._clear_selection()
    view._on_toggle(2, True)
    d2 = MyMapsDialog(view.page, view.t, view._export_targets(), 'Season 2026', 25832, {},
                      on_run=lambda *a: None, presets=(view.settings, lambda: None))
    d2.presets.load('Outlines hull')
    assert d2.dd_name.value == 'label'


def test_dialogs_from_view_show_presets(view):
    view._on_toggle(0, True)
    view.open_export()
    content = view.page.dialogs[-1].content.content.controls
    assert isinstance(content[0], ft.Row)  # preset row first


# ---------------------------------------------------------------------------
# experiment builder
# ---------------------------------------------------------------------------
from mgis2x_manager.ops import experiment as ex  # noqa: E402
from mgis2x_manager.ops import experiment_presets as ex_presets  # noqa: E402


@pytest.fixture
def builder(view):
    view.open_builder()
    return view.builder


def test_builder_replaces_the_layer_list_and_closes(view):
    assert not view.builder.control.visible and view.body.visible
    view.open_builder()
    assert view.builder.control.visible and not view.body.visible and not view.actions_row.visible
    assert view.builder.tf_epsg.value == '25832'          # from the open project
    view.close_builder()
    assert view.body.visible and view.actions_row.visible and not view.builder.control.visible
    view.close_project()
    view.open_builder()
    assert not view.home.control.visible
    view.close_builder()
    assert view.home.control.visible and not view.body.visible


def test_builder_starts_with_the_default_design(builder):
    assert builder.problem == '' and len(builder.experiment.parcels) == 50
    assert '50 plots' in builder.summary.value and '10 rows x 5 columns' in builder.summary.value
    assert isinstance(builder.canvas_box.content, cv.Canvas)


def test_every_starter_design_loads_unchanged(builder):
    for preset in ex_presets.starter_presets():
        assert builder.load_preset(preset.name)
        direct = ex.build(preset.pattern)
        assert builder.problem == '', preset.name
        assert [f.coords for f in builder.experiment.parcels] == [f.coords for f in direct.parcels]
        assert [f.coords for f in builder.experiment.lines] == [f.coords for f in direct.lines]
        assert len(builder.experiment.points) == len(direct.points)


def test_typing_rebuilds_and_bad_input_is_explained(builder):
    builder.tf_rows.value, builder.tf_width.value = '3', '8 4'
    builder._changed()
    assert len(builder.experiment.parcels) == 15
    assert builder.pattern.advanced_mode and builder.pattern.use_parcel_width_pattern
    assert ex.grid_size(builder.experiment)[0] == 8 + 4 + 8 + 4 + 8
    builder.tf_cols.value = 'many'
    builder._changed()
    assert builder.experiment is None and builder.message.value.startswith('Columns')
    assert builder.btn_export.disabled
    builder.tf_cols.value = '5'
    builder._changed()
    assert builder.experiment is not None and builder.message.value == ''


def test_sections_follow_their_switches(builder):
    assert not builder.spray_section.visible and not builder.machine_box.visible
    builder.seg_kind.selected = ['spray']
    builder.sw_machine.value = builder.sw_maint.value = True
    builder._changed()
    assert builder.spray_section.visible and builder.machine_box.visible and builder.maint_box.visible
    assert builder.pattern.irrigation_experiment and builder.experiment.points


def test_machine_mismatch_offers_the_fitting_width(builder):
    builder.sw_machine.value = True
    builder.tf_machine_width.value, builder.tf_sections.value = '3', '2'
    builder._changed()
    assert 'needs 1.5 m' in builder.machine_note.value and builder.btn_fit_width.visible
    builder._fit_width()
    assert builder.tf_width.value == '1.5' and builder.machine_note.value == ''


def test_design_is_saved_listed_and_deleted(view, builder):
    builder.tf_rows.value = '7'
    builder._changed()
    builder.tf_name.value, builder.tf_category.value = 'Oats 2027', 'Cereals'
    assert builder.save_design()
    saved = ex_presets.get_preset(view.settings, 'Oats 2027')
    assert saved.category == 'Cereals' and saved.pattern.rows == 7 and not saved.builtin
    assert 'Oats 2027' in builder.design_names
    builder.tf_search.value = 'cereal'
    builder._refresh_designs()
    assert builder.design_names == ['Oats 2027']
    builder.tf_search.value = ''
    builder.load_preset('Default')
    assert builder.tf_rows.value == '10'
    builder.load_preset('Oats 2027')
    assert builder.tf_rows.value == '7' and builder.tf_category.value == 'Cereals'
    builder.delete_design('Oats 2027')
    assert ex_presets.get_preset(view.settings, 'Oats 2027') is None
    builder.tf_name.value = ' '
    assert not builder.save_design()


def test_minigis_pattern_file_is_read_into_designs(view, builder, tmp_path):
    path = tmp_path / 'experiment_patterns.xml'
    path.write_text(ex_presets.write_experiment_patterns(
        [ex.ExperimentPattern(name='2 1 2', rows=4, cols=6)]), encoding='utf-8')
    assert builder.import_minigis_file(str(path)) == 1
    assert ex_presets.get_preset(view.settings, '2 1 2').category == 'From MiniGIS'
    assert builder.import_minigis_file(str(tmp_path / 'missing.xml')) == 0


def test_pasted_cells_name_the_plots_and_lock_the_counts(builder):
    builder.tf_data.value = 'A\tB\tC\nD\t\tF'
    assert builder.apply_data()
    assert builder.tf_rows.value == '2' and builder.tf_cols.value == '3' and builder.tf_rows.disabled
    names_ = sorted(f.attrs['NAME'] for f in builder.experiment.parcels)
    assert names_ == ['A', 'B', 'C', 'D', 'F']                  # the empty cell is no plot
    builder.clear_data()
    assert not builder.tf_rows.disabled and len(builder.experiment.parcels) == 6
    builder.tf_data.value = ''
    assert not builder.apply_data() and builder.data_status.value


def test_placement_moves_and_turns_the_experiment(builder):
    builder.tf_e.value, builder.tf_n.value, builder.tf_angle.value = '600000', '6600000', '90'
    builder.dd_corner.value = 'br'
    builder._changed()
    from mgis2x_manager.ops.experiment_place import corners
    c = corners(builder.experiment)
    assert c['br'] == pytest.approx((600000, 6600000))
    assert c['bl'] == pytest.approx((600000, 6600000 - 25))    # 25 m wide, turned a quarter
    assert builder.experiment.angle == pytest.approx(90)


def test_builder_exports_files(view, builder, tmp_path):
    assert builder.btn_export.disabled                         # no name, no folder
    builder.tf_exp_name.value, builder.tf_dir.value = 'Trial 1', str(tmp_path)
    builder._refresh_export()
    assert not builder.btn_export.disabled
    assert builder.export_note.value == 'Writes Trial 1.geojson, Trial 1_AB.geojson.'
    assert builder.export()
    assert view.runner.last_result.status == 'ok'
    assert sorted(os.listdir(tmp_path)) == ['Trial 1.geojson', 'Trial 1_AB.geojson']
    doc = json.loads((tmp_path / 'Trial 1.geojson').read_text(encoding='utf-8'))
    assert len(doc['features']) == 50


def test_theme_change_keeps_the_design_in_progress(view, builder):
    builder.tf_rows.value = '3'
    builder.tf_exp_name.value = 'Keep me'
    builder._changed()
    view._rebuild()
    assert view.builder is not builder and view.builder.control.visible
    assert view.builder.tf_rows.value == '3' and view.builder.tf_exp_name.value == 'Keep me'
    assert len(view.builder.experiment.parcels) == 15


def test_drawing_has_its_own_colours_and_a_key(view, builder):
    from mgis2x_manager.ui.experiment_builder import palette

    def labels():
        return [r.controls[1].value for r in builder.legend.content.controls]

    assert labels() == ['Plots', 'Guidance lines', 'Placement corner']
    builder.load_preset('Plots with maintenance lines')
    assert 'Maintenance lines' in labels()
    builder.load_preset('Spray trial 3 x 10 m')
    assert 'Lane points' in labels()
    light, spray = palette(view.t), palette(view.t, spray=True)
    assert light['fills'] != spray['fills'] and light['guide'] != light['maintenance']
    paints = {s.paint.color for s in builder.canvas_box.content.shapes}
    assert set(spray['fills']) <= paints and spray['guide'] in paints
    view.page.theme_mode = ft.ThemeMode.DARK
    assert palette(view.t)['fills'] != light['fills']


# --- a trial from the field planner into a copy of the project ----------------------

def test_add_a_trial_saves_a_new_project_beside_the_open_one(view, tmp_path):
    import json
    from mgis_builder import build
    from test_trial_file import FIELD, trial
    from mgis2x_manager.formats.mgis2x_native import read_native
    src = tmp_path / 'season.mgis2x'
    src.write_bytes(build([FIELD]))
    tr = tmp_path / 'oats.trial.json'
    tr.write_text(json.dumps(trial()), encoding='utf-8')
    assert not view.btn_trial.disabled
    view.add_trial(str(tr))
    r = view.runner.last_result
    assert r.status == 'ok' and not r.failed and r.done[0][0] == 'Oats 2027'
    new = tmp_path / 'season with Oats 2027.mgis2x'
    assert [l.source_name for l in read_native(new.read_bytes()).layers] == ['Oats 2027.shp', 'Oats 2027_AB.shp', 'Old field.shp']
    assert src.read_bytes() == build([FIELD])
    bad = tmp_path / 'x.json'
    bad.write_text('{}')
    view.add_trial(str(bad))
    assert view.runner.last_result.failed and 'not a trial file' in view.runner.last_result.failed[0][1]
