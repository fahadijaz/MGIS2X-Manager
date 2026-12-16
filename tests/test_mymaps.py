"""KML export for Google My Maps: outline geometry, KML writer, templates, job."""
import math
import os
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

import pytest

from mgis2x_manager.formats import kml
from mgis2x_manager.jobs import JobRunner
from mgis2x_manager.model import Column, Feature, Layer, ProjectSession
from mgis2x_manager.ops import outline as ol
from mgis2x_manager.ops.mymaps_job import MyMapsOptions, plan_summary, run_mymaps
from mgis2x_manager.ops.naming import render_template, unique_stem

NS = {'k': 'http://www.opengis.net/kml/2.2'}
NOW = datetime(2026, 12, 11, 14, 30)


def rot(x, y, deg, ox=500000.0, oy=6600000.0):
    a = math.radians(deg)
    return (ox + x * math.cos(a) - y * math.sin(a), oy + x * math.sin(a) + y * math.cos(a))


def plot_grid(deg, cols=6, rows=4, w=10.0, h=5.0, gap=1.0):
    """Rectangular trial layout rotated by ``deg``; returns (features, the 4 outer corners)."""
    feats = []
    for c in range(cols):
        for r in range(rows):
            x0, y0 = c * (w + gap), r * (h + gap)
            ring = [rot(x0, y0, deg), rot(x0 + w, y0, deg), rot(x0 + w, y0 + h, deg), rot(x0, y0 + h, deg)]
            feats.append(Feature('polygon', ring, {'Nr': c * rows + r + 1}, f'P{c * rows + r + 1}'))
    W, H = cols * (w + gap) - gap, rows * (h + gap) - gap
    return feats, [rot(0, 0, deg), rot(W, 0, deg), rot(W, H, deg), rot(0, H, deg)]


def same_ring(a, b, tol=1e-6):
    return all(any(abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol for q in b) for p in a) and len(a) == len(b)


# --- outline geometry ------------------------------------------------------------

@pytest.mark.parametrize('deg', [0, 17, 45, 90])
def test_corners_of_rotated_grid(deg):
    feats, expected = plot_grid(deg)
    o = ol.field_outline(feats, 'corners')
    assert same_ring(o.corners, expected)
    assert o.plot_count == 24 and not o.flags
    assert o.ratio == pytest.approx((65 * 23) / (24 * 50))


def test_hull_and_stray_plot_flag():
    feats, _ = plot_grid(17)
    stray = [rot(300, 300, 17), rot(302, 300, 17), rot(302, 302, 17)]
    feats.append(Feature('polygon', stray))
    o = ol.field_outline(feats, 'corners')
    assert o.flags and 'stray plots' in o.flags[0] and 'hull' in o.flags[0]
    h = ol.field_outline(feats, 'hull')
    assert len(h.corners) > 4 and h.outline_area < o.outline_area


def test_outline_degenerate_and_errors():
    assert ol.field_outline([Feature('polygon', [(0, 0), (1, 1)])]) is None
    assert ol.field_outline([Feature('polygon', [(0, 0), (1, 1), (2, 2)])]) is None  # collinear
    with pytest.raises(ValueError):
        ol.field_outline([], 'bbox')
    assert ol.polygon_area([(0, 0), (2, 0), (2, 3), (0, 3), (0, 0)]) == 6


# --- KML writer -------------------------------------------------------------------

def test_kml_color():
    assert kml.kml_color('#1565C0') == 'ffc06515'
    assert kml.kml_color('#E65100', 0x30) == '300051e6'
    assert kml.kml_color('bad') == 'ffc06515'


def test_placemark_escaping_and_structure():
    pm = kml.placemark('Rute <1> & æøå', [(10.1, 59.6), (10.2, 59.6), (10.2, 59.7)], 'plot', 5,
                       'label "x"', {'Navn': 'Ås & Ø', 'n': 3, 'empty': None})
    doc = kml.document('Lindmark', [kml.style('plot', '#1565C0', 1.5, 0x40)], [pm])
    root = ET.fromstring(doc.encode('utf-8'))
    p = root.find('k:Document/k:Placemark', NS)
    assert p.find('k:name', NS).text == 'Rute <1> & æøå'
    assert p.find('k:description', NS).text == 'label "x"'
    data = {d.get('name'): (d.find('k:value', NS).text or '') for d in p.iter('{%s}Data' % NS['k'])}
    assert data == {'Navn': 'Ås & Ø', 'n': '3', 'empty': ''}
    coords = p.find('.//k:coordinates', NS).text.split()
    assert coords[0] == coords[-1] == '10.10000,59.60000' and len(coords) == 4
    assert root.find('k:Document/k:Style', NS).get('id') == 'plot'


def test_chunk_by_count_and_size():
    pms = [kml.placemark(f'p{i}', [(0, 0), (1, 0), (1, 1)], 's') for i in range(7)]
    docs = kml.chunk(pms, 'L', [], max_features=3)
    assert [d.count('<Placemark>') for d in docs] == [3, 3, 1]
    assert 'part 1 of 3' in docs[0]
    one = len(pms[0].encode())
    docs = kml.chunk(pms, 'L', [], max_bytes=len(kml.document('L', [], []).encode()) + 64 + 2 * one + 1)
    assert all(d.count('<Placemark>') <= 2 for d in docs) and sum(d.count('<Placemark>') for d in docs) == 7
    assert len(kml.chunk([], 'L', [])) == 1


def test_write_documents_kml_and_kmz(tmp_path):
    docs = kml.chunk([kml.placemark('a', [(0, 0), (1, 0), (1, 1)], 's')] * 3, 'L', [], max_features=2)
    out = kml.write_documents(docs, str(tmp_path), 'stem')
    assert [os.path.basename(p) for p, _, _ in out] == ['stem_part1.kml', 'stem_part2.kml']
    out = kml.write_documents(docs[:1], str(tmp_path), 'z', kmz=True)
    with zipfile.ZipFile(out[0][0]) as z:
        assert z.namelist() == ['doc.kml'] and b'<Placemark>' in z.read('doc.kml')


# --- filename templates -------------------------------------------------------------

def test_render_template_and_unique():
    assert render_template('{project}_{layer}_{date}_{time}', now=NOW, project='Season 2026',
                           layer='Lindmark_2026_ruter') == 'Season_2026_Lindmark_2026_ruter_20261211_1430'
    assert render_template('{project}__{unknown}_', project='a/b') == 'a_b_{unknown}'
    assert render_template('', project='x') == 'export'
    used = set()
    assert [unique_stem('a', used), unique_stem('A', used), unique_stem('a', used)] == ['a', 'A_2', 'a_3']


# --- the job ---------------------------------------------------------------------------

def _session(n_extra=0):
    grid, _ = plot_grid(17)
    deg = [Feature('polygon', [(10.0 + i * 1e-4, 59.6), (10.0 + i * 1e-4 + 5e-5, 59.6), (10.0 + i * 1e-4, 59.6001)],
                   {'Rute': f'R{i}'}, '' if i % 2 else f'L{i}') for i in range(3 + n_extra)]
    s = ProjectSession(name='Season 2026', path='C:/p/season.mgis2x', map_epsg=4326, layers=[
        Layer(0, 'Lindmark_ruter', 'Lindmark_ruter.shp', 'polygon', len(deg), [Column('Rute')], len(deg), group='lindmark'),
        Layer(1, 'Lindmark_AB', 'Lindmark_AB.shp', 'polyline', 1, group='lindmark'),
        Layer(2, 'GCP', 'GCP', 'point', 1),
        Layer(3, 'Granholt_plots', 'Granholt_plots', 'polygon', len(grid), group='granholt'),
    ])
    s.set_features(0, deg)
    s.set_features(1, [Feature('polyline', [(10, 59.6), (10.1, 59.7)])])
    s.set_features(2, [Feature('point', [(10, 59.6)])])
    s.set_features(3, [Feature('polygon', [(x / 1e6, y / 1e6) for x, y in f.coords]) for f in grid])
    return s


def _run(s, opts, layers=None):
    r = JobRunner(spawn=lambda fn: fn())
    r.start('My Maps', lambda ctx: run_mymaps(s, layers or s.layers, opts, ctx, now=NOW))
    return r.last_result


def _placemarks(path):
    root = ET.parse(path).getroot()
    return root.findall('.//k:Placemark', NS)


def test_plots_mode(tmp_path):
    s = _session()
    res = _run(s, MyMapsOptions(mode='plots', out_dir=str(tmp_path), src_epsg=4326))
    assert res.status == 'ok', res.error
    assert sorted(f for f in os.listdir(tmp_path)) == ['Season_2026_Granholt_plots_20261211_1430.kml',
                                                       'Season_2026_Lindmark_ruter_20261211_1430.kml']
    skipped = dict(res.skipped)
    assert 'AB lines' in skipped['Lindmark_AB'] and 'polygon' in skipped['GCP']
    pms = _placemarks(tmp_path / 'Season_2026_Lindmark_ruter_20261211_1430.kml')
    assert [p.find('k:name', NS).text for p in pms] == ['L0', 'Lindmark_ruter 2', 'L2']
    data = {d.get('name') for d in pms[0].iter('{%s}Data' % NS['k'])}
    assert data == {'Rute', 'layer', 'field'}


def test_plots_mode_name_from_attribute_no_attrs_kmz_subfolder(tmp_path):
    s = _session()
    res = _run(s, MyMapsOptions(mode='plots', out_dir=str(tmp_path), src_epsg=4326, name_from='attr:Rute',
                                include_attrs=False, kmz=True, subfolder=True), layers=[s.layer(0)])
    assert res.status == 'ok'
    sub = tmp_path / 'export_20261211_1430'
    (f,) = os.listdir(sub)
    with zipfile.ZipFile(sub / f) as z:
        root = ET.fromstring(z.read('doc.kml'))
    pms = root.findall('.//k:Placemark', NS)
    assert [p.find('k:name', NS).text for p in pms] == ['R0', 'R1', 'R2']
    assert pms[0].find('k:ExtendedData', NS) is None


def test_plots_mode_splits_over_2000(tmp_path):
    s = _session(n_extra=4497)  # 4500 plots
    res = _run(s, MyMapsOptions(mode='plots', out_dir=str(tmp_path), src_epsg=4326), layers=[s.layer(0)])
    files = sorted(os.listdir(tmp_path))
    assert len(files) == 3 and files[0].endswith('_part1.kml')
    assert [len(_placemarks(tmp_path / f)) for f in files] == [2000, 2000, 500]
    assert res.warnings and 'split into 3 files' in res.warnings[0][1]


def test_outlines_mode(tmp_path):
    s = _session()
    res = _run(s, MyMapsOptions(mode='outlines', out_dir=str(tmp_path), src_epsg=4326))
    assert res.status == 'ok', res.error
    (f,) = os.listdir(tmp_path)
    assert f == 'Season_2026_field_outlines_20261211_1430.kml'
    pms = _placemarks(tmp_path / f)
    assert [p.find('k:name', NS).text for p in pms] == ['Lindmark_ruter', 'Granholt_plots']
    coords = pms[1].find('.//k:coordinates', NS).text.split()
    assert len(coords) == 5  # 4 corners + closing point
    _, expected = plot_grid(17)
    got = [tuple(map(float, c.split(','))) for c in coords[:4]]
    assert same_ring(got, [(x / 1e6, y / 1e6) for x, y in expected], tol=1e-7)
    data = {d.get('name'): d.find('k:value', NS).text for d in pms[1].iter('{%s}Data' % NS['k'])}
    assert data['plots'] == '24' and data['method'] == 'corners' and data['field'] == 'granholt'


def test_outlines_reprojected_from_utm(tmp_path):
    pytest.importorskip('pyproj')
    grid, expected = plot_grid(17)
    s = ProjectSession(name='P', map_epsg=25832, layers=[Layer(0, 'F', 'F', 'polygon', len(grid))])
    s.set_features(0, grid)
    res = _run(s, MyMapsOptions(mode='outlines', out_dir=str(tmp_path), src_epsg=25832))
    assert res.status == 'ok', res.error
    (f,) = os.listdir(tmp_path)
    lon, lat = map(float, _placemarks(tmp_path / f)[0].find('.//k:coordinates', NS).text.split()[0].split(','))
    assert 8.9 < lon < 9.1 and 59.4 < lat < 59.6
    area = [d.find('k:value', NS).text for d in _placemarks(tmp_path / f)[0].iter('{%s}Data' % NS['k'])
            if d.get('name') == 'area_ha'][0]
    assert float(area) == pytest.approx(65 * 23 / 10000, abs=1e-4)


def test_validation_and_summary():
    s = _session()
    assert MyMapsOptions(out_dir='x').validate() == [
        'The source EPSG is needed to place the shapes in Google My Maps.']
    res = _run(s, MyMapsOptions(mode='plots', out_dir=''))
    assert res.status == 'failed' and 'output folder' in res.error
    txt = plan_summary(s.layers, MyMapsOptions(mode='plots', out_dir='C:/out', src_epsg=4326), 'Season 2026', NOW)
    assert txt.startswith('Write 2 KML files, one per field')
    assert 'Season_2026_Lindmark_ruter_20261211_1430.kml in C:/out' in txt
    assert '1 line layer (AB lines) ignored' in txt and '1 point or other layer ignored' in txt
    txt = plan_summary(s.layers, MyMapsOptions(mode='outlines', method='hull', src_epsg=4326), 'P', NOW)
    assert 'Write 1 KML file with 2 field outlines (convex hull)' in txt
