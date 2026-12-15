"""Layer browser logic: field groups, filters, selection, export job, sketch, project state."""
import json

import pytest

from mgis2x_manager import settings as st
from mgis2x_manager.jobs import JobRunner
from mgis2x_manager.model import Column, Feature, Layer, ProjectSession
from mgis2x_manager.ops import groups as gr
from mgis2x_manager.ops.export_job import ExportOptions, plan_summary, run_export
from mgis2x_manager.ops.filter import LayerFilter, apply_filter, parse_query
from mgis2x_manager.ops.selection import Selection
from mgis2x_manager.ops.sketch import bounds, sketch


def L(i, raw, geom='polygon', count=3, db=0, first=''):
    from mgis2x_manager.ops.naming import layer_base_name
    return Layer(i, layer_base_name(raw), raw, geom, count, db_rows=db, first_type=first,
                 columns=[Column('Nr', 'System.Int32')] if db else [])


def _layers():
    return [L(0, 'Lindmark_2026_ruter.shp', 'polygon', 120, 120),
            L(1, 'Lindmark_2026_AB.shp', 'polyline', 8),
            L(2, 'Granholt 2026 plots.shp', 'polygon', 40, 40),
            L(3, 'Granholt-2026-ABlinjer', 'polyline', 4),
            L(4, 'GCP', 'point', 12),
            L(5, 'labels', 'point', 5, first='MiniGIS_V2.cGeolabel'),
            L(6, 'old_empty', 'empty', 0),
            L(7, 'Lindmark_2026_ruter_old', 'polygon', 120)]


# --- field groups ------------------------------------------------------------

def test_field_key_default_rules():
    assert gr.field_key('Lindmark_2026_ruter.shp') == 'lindmark_2026'
    assert gr.field_key('Lindmark_2026_AB.shp') == 'lindmark_2026'
    assert gr.field_key('Granholt 2026 plots') == gr.field_key('Granholt-2026-ABlinjer') == 'granholt_2026'
    assert gr.field_key('AB') == 'ab'  # only role words: keep the name


def test_field_key_regex_and_bad_regex():
    rules = gr.GroupRules(regex=r'^(?P<field>[A-Za-z]+)_')
    assert gr.field_key('Lindmark_2026_ruter', rules) == 'lindmark'
    assert gr.field_key('nounderscore', rules) == 'nounderscore'
    assert gr.field_key('Lindmark_AB', gr.GroupRules(regex='(')) == 'lindmark'


def test_assign_groups_roles_and_overrides():
    layers = _layers()
    groups = gr.assign_groups(layers, overrides={'Lindmark_2026_ruter_old': 'archive'})
    assert [l.index for l in groups['lindmark_2026']] == [0, 1]
    assert [l.index for l in groups['granholt_2026']] == [2, 3]
    assert layers[7].group == 'archive'
    assert [gr.layer_role(l) for l in layers[:5]] == ['plots', 'ab_lines', 'plots', 'ab_lines', 'points']
    assert gr.plots_and_ab(groups['lindmark_2026']) == [0, 1]
    assert gr.describe_group(groups['lindmark_2026']) == '2 layers: 1 Plots, 1 AB lines'


def test_rules_from_settings():
    r = gr.GroupRules.from_settings({'group_role_tokens': ['X'], 'group_regex': 'a'})
    assert r.role_tokens == ('x',) and r.regex == 'a'
    assert gr.GroupRules.from_settings({}).role_tokens == gr.DEFAULT_ROLE_TOKENS


# --- filters -------------------------------------------------------------------

def test_parse_query():
    assert parse_query('Lindmark  -old -') == (['lindmark'], ['old'])


def test_apply_filter():
    layers = _layers()
    gr.assign_groups(layers)
    ids = lambda f, **kw: [l.index for l in apply_filter(layers, f, **kw)]
    assert ids(LayerFilter()) == list(range(8))
    assert ids(LayerFilter(text='lindmark -old')) == [0, 1]
    assert ids(LayerFilter(types=frozenset({'polyline'}))) == [1, 3]
    assert ids(LayerFilter(types=frozenset({'label'}))) == [5]
    assert ids(LayerFilter(types=frozenset({'point'}))) == [4]
    assert ids(LayerFilter(groups=frozenset({'granholt_2026'}))) == [2, 3]
    assert ids(LayerFilter(min_count=12, max_count=40)) == [2, 4]
    assert ids(LayerFilter(has_attrs=True)) == [0, 2]
    assert ids(LayerFilter(only_selected=True), selected={3, 4}) == [3, 4]
    assert ids(LayerFilter(), sort='count', ascending=False)[:2] == [0, 7]
    assert ids(LayerFilter(), sort='name')[0] == 4  # 'gcp'


def test_filter_roundtrip_dict():
    f = LayerFilter(text='a', types=frozenset({'polygon'}), min_count=2, has_attrs=False)
    assert LayerFilter.from_dict(f.to_dict()) == f
    assert not LayerFilter().is_active() and f.is_active()
    assert LayerFilter.from_dict(None) == LayerFilter()


# --- selection -----------------------------------------------------------------

def test_selection_toggle_range_hidden():
    s = Selection()
    s.toggle(2)
    s.toggle(5)
    assert s.indices == {2, 5}
    order = [0, 2, 3, 4, 5, 7]
    assert s.select_range(order) == 2 and s.indices == {2, 3, 4, 5}
    assert s.hidden_count([2, 3]) == 2
    s.toggle(3, on=False)
    assert 3 not in s and len(s) == 3
    s.clear()
    assert len(s) == 0 and s.select_range(order) == 0


def test_selection_range_end_not_visible():
    s = Selection()
    s.toggle(1)
    s.toggle(9)
    assert s.select_range([1, 2, 3]) == 0


# --- export job ------------------------------------------------------------------

def _session():
    s = ProjectSession(map_epsg=25832, layers=[
        Layer(0, 'plots', 'plots.shp', 'polygon', 2, [Column('Nr', 'System.Int32')], 1),
        Layer(1, 'ab', 'ab.shp', 'polyline', 1),
        Layer(2, 'empty', 'empty', 'empty', 0),
    ])
    s.set_features(0, [Feature('polygon', [(0, 0), (1, 0), (1, 1)], {'Nr': 1}, 'P1'),
                       Feature('polygon', [(2, 0), (3, 0), (3, 1)], {}, 'P2')])
    s.set_features(1, [Feature('polyline', [(0, 0), (5, 5)])])
    return s


def test_plan_summary():
    s = _session()
    txt = plan_summary(s.layers, ExportOptions(geojson_dir='C:/out', src_epsg=25832, split_by_geom=True))
    assert txt.startswith('Export 2 layers (1 polygons'.replace('polygons', 'polygon'))
    assert 'GeoJSON in C:/out' in txt and 'subfolder per geometry type' in txt and 'EPSG 25832' in txt
    assert '1 empty or unsupported layer will be skipped' in txt
    assert ExportOptions().validate()


def test_run_export_geojson_split(tmp_path):
    s = _session()
    runner = JobRunner(spawn=lambda fn: fn())
    opts = ExportOptions(geojson_dir=str(tmp_path), src_epsg=25832, split_by_geom=True)
    runner.start('Export', lambda ctx: run_export(s, s.layers, opts, ctx))
    res = runner.last_result
    assert res.status == 'ok', res.error
    assert [d[0] for d in res.done] == ['plots', 'ab'] and [x[0] for x in res.skipped] == ['empty']
    fc = json.loads((tmp_path / 'polygon' / 'plots.geojson').read_text(encoding='utf-8'))
    assert fc['crs']['properties']['name'].endswith('25832')
    assert (tmp_path / 'polyline' / 'ab.geojson').exists()
    assert any('2 objects but 1 DB rows' in m for _, m, e in res.log if e)


def test_run_export_cancel(tmp_path):
    s = _session()
    runner = JobRunner(spawn=lambda fn: fn())

    def work(ctx):
        runner.cancel()
        run_export(s, s.layers, ExportOptions(geojson_dir=str(tmp_path)), ctx)
    runner.start('Export', work)
    assert runner.last_result.status == 'cancelled' and not runner.last_result.done


def test_run_export_shp(tmp_path):
    pytest.importorskip('shapefile')
    s = _session()
    runner = JobRunner(spawn=lambda fn: fn())
    runner.start('Export', lambda ctx: run_export(s, s.layers[:1], ExportOptions(shp_dir=str(tmp_path), src_epsg=25832), ctx))
    assert runner.last_result.status == 'ok'
    assert (tmp_path / 'plots.shp').exists() and (tmp_path / 'plots.prj').exists()


# --- sketch ------------------------------------------------------------------------

def test_sketch_fits_box_and_flips_y():
    feats = [Feature('polygon', [(100, 200), (300, 200), (300, 300)]), Feature('point', [(200, 250)]),
             Feature('polyline', [])]
    assert bounds(feats) == (100, 200, 300, 300)
    shapes = sketch(feats, 220, 120, pad=10)
    assert [k for k, _ in shapes] == ['polygon', 'point']
    xs = [x for _, pts in shapes for x, _ in pts]
    ys = [y for _, pts in shapes for _, y in pts]
    assert min(xs) >= 10 - 1e-9 and max(xs) <= 210 + 1e-9 and min(ys) >= 10 - 1e-9 and max(ys) <= 110 + 1e-9
    poly = shapes[0][1]
    assert poly[0][1] > poly[2][1]  # y=200 (south) drawn below y=300 (north)
    assert sketch([], 10, 10) == []


# --- per-project settings --------------------------------------------------------

def test_project_state_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv('MGIS2X_SETTINGS', str(tmp_path / 's.json'))
    s = st.load_settings()
    state = st.get_project_state(s, 'C:/p/a.mgis2x')
    assert state['selection_sets'] == {} and state['filter'] == {}
    state['selection_sets']['spray'] = ['a.shp']
    st.set_project_state(s, 'C:/p/a.mgis2x', state)
    st.save_settings(s)
    again = st.get_project_state(st.load_settings(), 'C:/p/a.mgis2x')
    assert again['selection_sets'] == {'spray': ['a.shp']}
    assert st.get_project_state(s, 'C:/p/other.mgis2x')['selection_sets'] == {}
