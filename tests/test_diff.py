import copy

from mgis2x_manager.model import Column, Feature, Layer, ProjectSession
from mgis2x_manager.ops.diff import diff_sessions, format_report


def _session():
    s = ProjectSession(map_epsg=25832, layers=[
        Layer(0, 'plots', 'plots.shp', 'polygon', 2, [Column('Nr', 'System.Int32')], 2),
        Layer(1, 'ab', 'ab.shp', 'polyline', 1),
    ])
    s.set_features(0, [Feature('polygon', [(0, 0), (1, 0), (1, 1)], {'Nr': 1}, 'P1'),
                       Feature('polygon', [(2, 0), (3, 0), (3, 1)], {'Nr': 2}, 'P2')])
    s.set_features(1, [Feature('polyline', [(0, 0), (5, 5)])])
    return s


def _copy(s):
    c = ProjectSession(map_epsg=s.map_epsg, layers=copy.deepcopy(s.layers))
    for lyr in s.layers:
        c.set_features(lyr.index, copy.deepcopy(s.features(lyr.index)))
    return c


def test_identical_and_within_tolerance():
    a, b = _session(), _session()
    assert diff_sessions(a, b) == []
    b.features(0)[0].coords[0] = (0.0004, 0.0)
    assert diff_sessions(a, b) == []
    assert 'No differences' in format_report([])


def test_detects_each_kind():
    a = _session()
    b = _copy(a)
    b.layers[0].source_name = 'renamed.shp'
    b.features(0)[0].coords[0] = (0.01, 0.0)
    b.features(0)[1].attrs['Nr'] = 3
    b.features(1)[0].label = 'x'
    kinds = {d.kind for d in diff_sessions(a, b)}
    assert {'name', 'coords', 'attrs', 'label'} <= kinds


def test_structure_differences():
    a = _session()
    b = _copy(a)
    b.layers.pop()
    b.map_epsg = 4326
    b.layers[0].columns = []
    kinds = [d.kind for d in diff_sessions(a, b)]
    assert 'layer_count' in kinds and 'map_epsg' in kinds and 'columns' in kinds


def test_limits_per_layer():
    a = _session()
    b = _copy(a)
    for f in b.features(0):
        f.label = 'changed'
    diffs = diff_sessions(a, b, max_per_layer=1)
    assert [d.kind for d in diffs] == ['label', 'more']
