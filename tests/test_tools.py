"""Pure parts of tools/inspect_vendor.py (the .NET parts need the operator's machine)."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, 'tools', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


iv = _load('inspect_vendor')


def test_looks_like_path():
    assert iv.looks_like_path(r'C:\data\x.shp')
    assert iv.looks_like_path('plots.shp')
    assert iv.looks_like_path(r'..\sub\file')
    assert not iv.looks_like_path('Vollebekk 2026')
    assert not iv.looks_like_path(None)


def test_detect_container():
    assert iv.detect_container(b'\x1f\x8b\x08\x00')['gzip']
    assert iv.detect_container(b'PK\x03\x04')['zip']
    pb = iv.detect_container(b'\x0a\x05hello')
    assert pb['protobuf_plausible'] and pb['first_field_number'] == 1 and pb['first_wire_type'] == 2
    assert not iv.detect_container(b'')['protobuf_plausible']


def _types():
    return [{'name': 'MiniGIS_V2.cLayer', 'base': 'System.Object', 'proto_contract': True,
             'properties': [{'name': 'Filename', 'setter': 'public'}, {'name': 'Farbe', 'setter': None}],
             'fields': [{'name': '_pfad', 'proto_tag': 3}], 'methods': [{'name': 'Clone'}],
             'constructors': [{'params': '', 'access': 'public'}]}]


def test_keyword_hits():
    h = iv.keyword_hits(_types())
    assert 'MiniGIS_V2.cLayer.Filename (prop, settable)' in h['Q2 layer name']
    assert 'MiniGIS_V2.cLayer._pfad (field, proto 3)' in h['Q1 external files']
    assert any('Farbe' in x for x in h['Q7 style'])
    assert any('ctor' in x for x in h['Q5 construction'])


def test_render_markdown_handles_full_and_partial_reports():
    rep = {'environment': {'timestamp': 't', 'python': '3.12', 'dotnet': '8.0'}, 'no_values': True,
           'errors': ['x failed'], 'types': _types(),
           'projects': [{'file_name': 'a.mgis2x', 'file': iv.detect_container(b'\x0a\x01a'),
                         'name': 'A', 'map_epsg': 25832,
                         'layers': [{'index': 0, 'source_name': 'p|1.shp', 'geom': 'polygon', 'count': 3,
                                     'db_rows': 3, 'columns': [['Nr', 'System.Int32']], 'layer_type': 'cLayer',
                                     'path_checks': [{'value': 'p1.shp', 'exists': True}]}],
                         'roundtrip': {'method': 'm', 'bytes_identical': False, 'semantic_diff_count': 0,
                                       'attempts': [{'method': 'x', 'ok': False, 'error': 'nope'}]},
                         'schema': {'error': 'none'},
                         'files_beside_project': [{'name': 'p1.shp', 'size': 1}]}]}
    md = iv.render_markdown(rep)
    assert '# MiniGIS vendor inspection report' in md
    assert 'p\\|1.shp' in md and 'Round trip (Q3)' in md and 'Q2 layer name' in md
    assert iv.render_markdown({})  # empty report still renders
