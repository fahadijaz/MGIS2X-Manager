"""Backend tests. Run without .NET or the MiniGIS DLLs (see fakes.py)."""
import json
import os

import pytest

from mgis2x_manager import export as ex
from fakes import (Poly, Line, Point, Weird, Table, Layer, Project, Log)


# --- carried over from FlightHub tests/test_pm96a_mgis_export.py ----------

def test_module_imports_cleanly():
    assert ex.MGISUnavailableError is not None
    assert ex.PRJ_25832 is not None


def test_prj_constant_has_epsg_25832():
    assert '25832' in ex.PRJ_25832
    assert 'ETRS89' in ex.PRJ_25832
    assert 'Transverse_Mercator' in ex.PRJ_25832


def test_safe_name_replaces_illegal_chars():
    assert ex.safe_name('a<b>c:d"e/f\\g|h?i*j') == 'a_b_c_d_e_f_g_h_i_j'
    assert ex.safe_name('ok_layer') == 'ok_layer'
    assert ex.safe_name('') == ''


def test_strip_shp_extension():
    assert ex.strip_shp_extension('foo.shp') == 'foo'
    assert ex.strip_shp_extension('foo.SHP') == 'foo'
    assert ex.strip_shp_extension('foo') == 'foo'


def test_is_available_returns_tuple():
    ok, why = ex.is_available()
    assert isinstance(ok, bool) and isinstance(why, str)
    assert ok or why


# --- helpers ---------------------------------------------------------------

def test_dbf_field_names_dedupes_after_truncation():
    names = ex.dbf_field_names(['Behandling1', 'Behandling2', 'Rute', '_label', 'Behandling'])
    assert names[0] == 'Behandling'
    assert len(set(n.lower() for n in names)) == len(names)
    assert all(len(n) <= 10 for n in names)
    assert names[2] == 'Rute'
    assert names[3] != '_label'  # reserved for the label field


def test_dbf_field_spec():
    assert ex.dbf_field_spec('System.Int16')[0] == 'N'
    assert ex.dbf_field_spec('System.Int32')[0] == 'N'
    assert ex.dbf_field_spec('System.Byte')[0] == 'N'
    assert ex.dbf_field_spec('System.Decimal')[0] == 'F'
    assert ex.dbf_field_spec('System.Double') == ('F', 50, 6)
    assert ex.dbf_field_spec('System.String') == ('C', 254, 0)
    assert ex.dbf_field_spec('System.DateTime')[0] == 'C'


def test_output_epsg():
    assert ex.output_epsg(25832, None) == 25832
    assert ex.output_epsg(25832, 4326) == 4326
    assert ex.output_epsg(None, 4326) is None  # no SRC -> no reprojection
    assert ex.output_epsg(None, None) is None


def test_prj_for_epsg():
    assert ex.prj_for_epsg(25832) == ex.PRJ_25832
    assert ex.prj_for_epsg(None) == ''


def test_is_under_onedrive(monkeypatch, tmp_path):
    root = tmp_path / 'Sync'
    monkeypatch.setenv('OneDrive', str(root))
    monkeypatch.delenv('OneDriveCommercial', raising=False)
    monkeypatch.delenv('OneDriveConsumer', raising=False)
    assert ex.is_under_onedrive(str(root / 'exports'))
    assert not ex.is_under_onedrive(str(tmp_path / 'local'))
    assert ex.is_under_onedrive(str(tmp_path / 'OneDrive - Northlab' / 'x'))
    assert not ex.is_under_onedrive('')


# --- scan / select -----------------------------------------------------------

def _project():
    tbl = Table([('Rute', 'System.String'), ('Nr', 'System.Int32')],
                [{'Rute': 'A1', 'Nr': 1}, {'Rute': 'A2', 'Nr': 2}])
    return Project([
        Layer('plots.shp', [Poly([(0, 0), (10, 0), (10, 10), (0, 10)], 'P1'),
                            Poly([(20, 0), (30, 0), (30, 10)], None)], tbl),
        Layer('road', [Line([(0, 0), (5, 5)])]),
        Layer('gcp', [Point(1, 2, 'G1'), Point(3, 4), Point(5, 6)]),
        Layer('empty', []),
        Layer('odd', [Weird()]),
    ])


def test_scan_layers():
    scan = ex.scan_layers(_project())
    assert [(e['name'], e['geom'], e['count'], e['has_db']) for e in scan] == [
        ('plots', 'polygon', 2, True),
        ('road', 'polyline', 1, False),
        ('gcp', 'point', 3, False),
        ('empty', 'empty', 0, False),
        ('odd', 'unknown', 1, False),
    ]


def test_select_layers_matches_flighthub_semantics():
    scan = ex.scan_layers(_project())
    allg = {'point', 'polyline', 'polygon'}
    names = lambda sel: [e['name'] for e in sel]
    assert names(ex.select_layers(scan, allg)) == ['plots', 'road', 'gcp']
    assert names(ex.select_layers(scan, {'point'})) == ['gcp']
    assert names(ex.select_layers(scan, allg, name_filter='RO')) == ['road']
    # strictly greater / strictly less
    assert names(ex.select_layers(scan, allg, min_objects=1)) == ['plots', 'gcp']
    assert names(ex.select_layers(scan, allg, max_objects=3)) == ['plots', 'road']
    assert names(ex.select_layers(scan, allg, only_db_rows=True)) == ['plots']


# --- GeoJSON writer ------------------------------------------------------------

def test_geojson_polygon_layer(tmp_path):
    log = Log()
    st, msg = ex.export_layer_to_geojson(_project(), 0, str(tmp_path), 25832, None, 25832, log)
    assert st == 'ok', msg
    fc = json.loads((tmp_path / 'plots.geojson').read_text(encoding='utf-8'))
    assert fc['name'] == 'plots'
    assert fc['crs']['properties']['name'] == 'urn:ogc:def:crs:EPSG::25832'
    assert len(fc['features']) == 2
    f0 = fc['features'][0]
    ring = f0['geometry']['coordinates'][0]
    assert f0['geometry']['type'] == 'Polygon'
    assert ring[0] == ring[-1] and len(ring) == 5  # ring closed
    assert f0['properties'] == {'Rute': 'A1', 'Nr': 1, '_label': 'P1'}
    assert fc['features'][1]['properties']['_label'] == ''
    assert not log.errors()


def test_geojson_point_and_line(tmp_path):
    proj = _project()
    assert ex.export_layer_to_geojson(proj, 1, str(tmp_path), None, None, None, Log())[0] == 'ok'
    assert ex.export_layer_to_geojson(proj, 2, str(tmp_path), None, None, None, Log())[0] == 'ok'
    road = json.loads((tmp_path / 'road.geojson').read_text())
    gcp = json.loads((tmp_path / 'gcp.geojson').read_text())
    assert 'crs' not in road
    assert road['features'][0]['geometry'] == {'type': 'LineString', 'coordinates': [[0, 0], [5, 5]]}
    assert gcp['features'][0]['geometry'] == {'type': 'Point', 'coordinates': [1.0, 2.0]}
    assert gcp['features'][0]['properties'] == {'_label': 'G1'}


def test_geojson_skips_empty_and_fails_unknown(tmp_path):
    proj = _project()
    assert ex.export_layer_to_geojson(proj, 3, str(tmp_path), None, None, None, Log())[0] == 'skipped'
    assert ex.export_layer_to_geojson(proj, 4, str(tmp_path), None, None, None, Log())[0] == 'failed'
    assert not os.listdir(tmp_path)


def test_degenerate_geometries_dropped(tmp_path):
    proj = Project([Layer('bad', [Poly([(0, 0), (1, 1)]), Poly([(0, 0), (1, 0), (1, 1)])])])
    ex.export_layer_to_geojson(proj, 0, str(tmp_path), None, None, None, Log())
    fc = json.loads((tmp_path / 'bad.geojson').read_text())
    assert len(fc['features']) == 1


def test_row_count_mismatch_warns(tmp_path):
    tbl = Table([('Nr', 'System.Int32')], [{'Nr': 1}])
    proj = Project([Layer('m', [Point(0, 0), Point(1, 1)], tbl)])
    log = Log()
    ex.export_layer_to_geojson(proj, 0, str(tmp_path), None, None, None, log)
    assert any('2 objects but 1 DB rows' in m for m in log.errors())
    fc = json.loads((tmp_path / 'm.geojson').read_text())
    assert fc['features'][1]['properties'] == {'_label': ''}


def test_reprojection_uses_pyproj(tmp_path):
    pytest.importorskip('pyproj')
    proj = Project([Layer('p', [Point(500000, 6600000)])])
    ex.export_layer_to_geojson(proj, 0, str(tmp_path), 25832, 4326, 4326, Log())
    lon, lat = json.loads((tmp_path / 'p.geojson').read_text())['features'][0]['geometry']['coordinates']
    assert abs(lon - 9.0) < 1e-6 and 59 < lat < 60


# --- Shapefile writer (needs pyshp) ----------------------------------------------

def test_shp_polygon_layer(tmp_path):
    shapefile = pytest.importorskip('shapefile')
    tbl = Table([('Behandling1', 'System.String'), ('Behandling2', 'System.Int16')],
                [{'Behandling1': 'a', 'Behandling2': 3}])
    proj = Project([Layer('plots.shp', [Poly([(0, 0), (1, 0), (1, 1)], 'L')], tbl)])
    st, _ = ex.export_layer_to_shp(proj, 0, str(tmp_path), None, None, ex.PRJ_25832, Log())
    assert st == 'ok'
    r = shapefile.Reader(str(tmp_path / 'plots'))
    names = [f[0] for f in r.fields[1:]]
    assert names == ['Behandling', 'Behandlin1', '_label']
    rec = r.record(0)
    assert rec[0] == 'a' and rec[1] == 3 and rec[2] == 'L'
    assert (tmp_path / 'plots.prj').read_text(encoding='utf-8') == ex.PRJ_25832.strip()
    r.close()
