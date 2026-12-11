"""Writers on the neutral model."""
import json

import pytest

from mgis2x_manager.formats.common import iter_writable
from mgis2x_manager.formats.geojson import write_geojson
from mgis2x_manager.model import Column, Feature, Layer
from fakes import Log


def test_iter_writable_does_not_mutate_and_closes_rings():
    f = Feature('polygon', [(0, 0), (1, 0), (1, 1)], {'a': 1})
    out = list(iter_writable([f], 'polygon'))
    assert out[0][0] == [(0, 0), (1, 0), (1, 1), (0, 0)]
    assert f.coords == [(0, 0), (1, 0), (1, 1)]
    out[0][1]['a'] = 2
    assert f.attrs == {'a': 1}


def test_iter_writable_drops_degenerate():
    feats = [Feature('polyline', [(0, 0)]), Feature('polyline', [(0, 0), (1, 1)]), Feature('polyline', [])]
    assert len(list(iter_writable(feats, 'polyline'))) == 1


def test_iter_writable_transforms():
    class T:
        def transform(self, x, y):
            return x + 100, y + 200
    out = list(iter_writable([Feature('point', [(1, 2)])], 'point', T()))
    assert out[0][0] == [(101, 202)]


def test_write_geojson_from_model(tmp_path):
    lyr = Layer(0, 'gcp', 'gcp.shp', 'point', 1)
    write_geojson(lyr, [Feature('point', [(1, 2)], {'n': 1}, 'G')], str(tmp_path), None, 25832, Log())
    fc = json.loads((tmp_path / 'gcp.geojson').read_text(encoding='utf-8'))
    assert fc['features'][0]['properties'] == {'n': 1, '_label': 'G'}
    assert fc['crs']['properties']['name'].endswith('25832')


def test_write_shp_from_model(tmp_path):
    shapefile = pytest.importorskip('shapefile')
    from mgis2x_manager.formats.shp import write_shp
    lyr = Layer(0, 'road', 'road', 'polyline', 1, columns=[Column('Nr', 'System.Int64')], db_rows=1)
    write_shp(lyr, [Feature('polyline', [(0, 0), (3, 4)], {'Nr': 7}, 'R')], str(tmp_path), None, '', Log())
    r = shapefile.Reader(str(tmp_path / 'road'))
    assert r.record(0)[0] == 7 and r.record(0)[1] == 'R'
    assert not (tmp_path / 'road.prj').exists()
    r.close()
