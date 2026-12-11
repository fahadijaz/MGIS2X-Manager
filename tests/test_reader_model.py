"""vendor.reader -> model, without .NET (fakes)."""
from mgis2x_manager.model import Feature, Layer, ProjectSession
from mgis2x_manager.vendor import reader
from fakes import Poly, Line, Point, Weird, Table, Layer as FLayer, Project


def _proj():
    tbl = Table([('Rute', 'System.String'), ('Nr', 'System.Int32')],
                [{'Rute': 'A1', 'Nr': 1}, {'Rute': 'A2', 'Nr': 2}])
    return Project([
        FLayer('plots.shp', [Poly([(0, 0), (10, 0), (10, 10)], 'P1'), Poly([(1, 1)])], tbl),
        FLayer('a/b:road', [Line([(0, 0), (5, 5)])]),
        FLayer('gcp', [Point(1, 2, 'G1')]),
        FLayer('empty', []),
        FLayer('odd', [Weird()]),
    ], name='Season', epsg=25832)


def test_read_session_metadata():
    s = reader.read_session(_proj(), path='x.mgis2x')
    assert (s.name, s.map_epsg, s.path) == ('Season', 25832, 'x.mgis2x')
    l0 = s.layer(0)
    assert (l0.name, l0.source_name, l0.geom_type, l0.count, l0.db_rows) == ('plots', 'plots.shp', 'polygon', 2, 2)
    assert [(c.name, c.dotnet_type) for c in l0.columns] == [('Rute', 'System.String'), ('Nr', 'System.Int32')]
    assert l0.has_db and l0.exportable and l0.epsg == 25832
    assert s.layer(1).name == 'a_b_road'
    assert s.layer(3).geom_type == 'empty' and not s.layer(3).exportable
    assert s.layer(4).geom_type == 'unknown' and 'cGeoSomethingNew' in s.layer(4).first_type


def test_features_are_lossless_and_cached():
    s = reader.read_session(_proj())
    f = s.features(0)
    assert f[0] == Feature('polygon', [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)], {'Rute': 'A1', 'Nr': 1}, 'P1')
    assert f[1].coords == [(1.0, 1.0)]  # degenerate kept; writers drop it
    assert s.features(0) is f


def test_scan_entries_match_v01_shape():
    s = reader.read_session(_proj())
    assert s.scan_entries()[0] == {'index': 0, 'name': 'plots', 'geom': 'polygon', 'count': 2, 'has_db': True}


def test_should_stop():
    calls = []
    s = reader.read_session(_proj(), should_stop=lambda: len(calls.append(1) or calls) > 2)
    assert len(s.layers) == 2


def test_missing_name_and_epsg_tolerated():
    class Bare:
        def __init__(self):
            self.Map = type('M', (), {'Layer': Project([]).Map.Layer})()
    s = reader.read_session(Bare())
    assert s.name == '' and s.map_epsg is None and s.layers == []


def test_session_set_features_and_errors():
    s = ProjectSession(layers=[Layer(0, 'a', 'a', 'point', 1)])
    try:
        s.features(0)
        raise AssertionError('expected RuntimeError')
    except RuntimeError:
        pass
    s.set_features(0, [Feature('point', [(1, 2)])])
    assert s.features(0)[0].coords == [(1, 2)]
