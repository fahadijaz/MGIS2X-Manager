"""Built-in .mgis2x reader, checked against the DLL-reader path on the same content."""
import io

import pytest

from mgis2x_manager import cli
from mgis2x_manager.formats import pbwire as w
from mgis2x_manager.formats.mgis2x_native import NativeFormatError, convert_value, read_native
from mgis2x_manager.ops.diff import diff_sessions
from mgis2x_manager.ops.groups import assign_groups
from mgis2x_manager.model import Layer
from mgis2x_manager.vendor.reader import read_session
from mgis_builder import as_fakes, build

PLOT_COLS = [('||', 'System.Int32'), ('ROW', 'System.Int32'), ('NAME', 'System.String'), ('AREA', 'System.Double')]
SPEC = [
    {'name': 'Prj_Measurement', 'kind': 'measure', 'objects': [{'coords': [(1.0, 2.0), (3.0, 4.0)], 'label': '12,50 m'}],
     'columns': [('||', 'System.Int32'), ('VALUE', 'System.String')], 'rows': [['0', '12,5 m']]},
    {'name': 'Prj_Label', 'kind': 'label', 'objects': [{'coords': [(597000.5, 6615000.25)], 'label': 'Felt A'}],
     'columns': [('||', 'System.Int32'), ('TEXT', 'System.String')], 'rows': [['0', 'Felt A']]},
    {'name': 'Prj_Helplines', 'kind': 'helpline', 'objects': [{'coords': [(0.0, 0.0), (5.0, 5.0)]}]},
    {'name': 'Åker øst.shp', 'kind': 'polygon', 'folder': '2025',
     'objects': [{'coords': [(597000.0, 6615000.0), (597010.0, 6615000.0), (597010.0, 6615001.5), (597000.0, 6615001.5)],
                  'label': '101'},
                 {'coords': [(597020.0, 6615000.0), (597030.0, 6615000.0), (597030.0, 6615001.5)]}],
     'columns': PLOT_COLS, 'rows': [['0', '1', 'Plot æ', '15.25'], ['1', '', '', '15,5']]},
    {'name': 'Åker øst_AB.shp', 'kind': 'polyline', 'folder': '2025',
     'objects': [{'coords': [(597000.0, 6615000.0), (597030.0, 6615001.0)], 'label': 'AB1'}],
     'columns': [('||', 'System.Int32'), ('LENGTH', 'System.Double')], 'rows': [['0', '30.02']]},
    {'name': 'Fastmerker.shp', 'kind': 'point', 'objects': [{'coords': [(597001.0, 6615002.0)]}, {'coords': [(597003.0, 6615004.0)]}]},
    {'name': 'Tom.shp', 'kind': 'polygon', 'objects': [], 'columns': [('||', 'System.Int32')], 'rows': []},
]


# --- wire format -------------------------------------------------------------------

def test_real_file_prefix_decodes_as_the_schema_says():
    # first bytes of a real project (from the operator's inspection report)
    head = bytes.fromhex('0a84a7f20210f8fe011ad92e100018f8')
    key, pos = w.read_varint(head, 0, len(head))
    assert (key >> 3, key & 7) == (1, w.BYTES)          # cProject.map
    length, pos = w.read_varint(head, pos, len(head))
    assert length == 6067076                              # of a 6,070,455-byte file
    key, pos = w.read_varint(head, pos, len(head))
    epsg, pos = w.read_varint(head, pos, len(head))
    assert (key >> 3, epsg) == (2, 32632)                 # cMap.epsg
    key, pos = w.read_varint(head, pos, len(head))
    assert (key >> 3, key & 7) == (3, w.BYTES)           # cMap.layer


def test_varint_and_signed_roundtrip():
    for v in (0, 1, 127, 128, 300, 2 ** 32, 2 ** 63 - 1):
        assert w.read_varint(w.enc_varint(v), 0, 99)[0] == v
    assert w.signed32(w.read_varint(w.enc_varint(-16777216), 0, 99)[0]) == -16777216


def test_wire_errors():
    with pytest.raises(w.WireError):
        list(w.fields(b'\x0a\x05ab'))        # length past the end
    with pytest.raises(w.WireError):
        list(w.fields(b'\x0b'))              # group wire type
    with pytest.raises(w.WireError):
        list(w.fields(b'\x80'))              # truncated varint
    with pytest.raises(NativeFormatError):
        read_native(b'x')
    with pytest.raises(NativeFormatError):
        read_native(w.enc_str(2, 'only a name'))


# --- reader ------------------------------------------------------------------------

def test_layers_and_metadata():
    s = read_native(build(SPEC, name='Sesong 2025'), path='p.mgis2x')
    assert (s.name, s.map_epsg, s.path, s.handle) == ('Sesong 2025', 32632, 'p.mgis2x', None)
    got = [(l.name, l.geom_type, l.count, l.db_rows, l.first_type.split('.')[-1]) for l in s.layers]
    assert got == [('Prj_Measurement', 'unknown', 1, 1, 'cGeomeasure'), ('Prj_Label', 'point', 1, 1, 'cGeolabel'),
                   ('Prj_Helplines', 'polyline', 1, 0, 'cGeoline'), ('Åker øst', 'polygon', 2, 2, 'cGeopolygon'),
                   ('Åker øst_AB', 'polyline', 1, 1, 'cGeoline'), ('Fastmerker', 'point', 2, 0, 'cGeopoint'),
                   ('Tom', 'empty', 0, 0, '')]
    assert s.layer(1).is_label and s.layer(3).folder == '2025' and s.layer(5).folder == ''
    assert [(c.name, c.dotnet_type) for c in s.layer(3).columns] == PLOT_COLS
    assert s.layer(3).source_name == 'Åker øst.shp'


def test_features():
    s = read_native(build(SPEC))
    f = s.features(3)
    assert f[0].coords[2] == (597010.0, 6615001.5) and f[0].label == '101' and len(f[0].coords) == 4
    assert f[0].attrs == {'||': 0, 'ROW': 1, 'NAME': 'Plot æ', 'AREA': 15.25}
    assert f[1].attrs == {'||': 1, 'ROW': None, 'NAME': None, 'AREA': 15.5} and f[1].label == ''
    assert s.features(4)[0].label == 'AB1' and s.features(4)[0].attrs['LENGTH'] == 30.02
    assert s.features(5)[1].coords == [(597003.0, 6615004.0)] and s.features(5)[1].attrs == {}
    assert s.features(1)[0].coords == [(597000.5, 6615000.25)]
    assert s.features(3) is f  # cached


def test_same_result_as_the_dll_reader_path():
    native = read_native(build(SPEC))
    dll = read_session(as_fakes(SPEC))
    assert diff_sessions(dll, native, tol=1e-9) == []


def test_convert_value():
    assert convert_value('12', 'System.Int32') == 12 and convert_value(' ', 'System.Int64') is None
    assert convert_value('3,0', 'System.Int32') == 3 and convert_value('x', 'System.Int32') == 'x'
    assert convert_value('1,25', 'System.Double') == 1.25 and convert_value('', 'System.Double') is None
    assert convert_value('True', 'System.Boolean') is True and convert_value('', 'System.Boolean') is None
    assert convert_value('', 'System.String') is None and convert_value(' ', 'System.String') == ' '


def test_stop_and_progress():
    seen = []
    s = read_native(build(SPEC), on_progress=lambda d, t: seen.append((d, t)), should_stop=lambda: len(seen) >= 2)
    assert len(s.layers) == 2 and seen[-1] == (2, 7)


# --- command line --------------------------------------------------------------------

@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('MGIS2X_SETTINGS', str(tmp_path / 's.json'))
    p = tmp_path / 'Sesong.mgis2x'
    p.write_bytes(build(SPEC, name=''))
    return tmp_path, str(p)


def test_cli_reads_without_dlls(project):
    tmp, proj = project
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(['layers', '--project', proj, '--reader', 'native', '--type', 'polygon'], out=out, err=err)
    assert code == 0 and 'Åker øst' in out.getvalue() and '1 of 7 layers' in out.getvalue()
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(['export', '--project', proj, '--name', 'øst', '--geojson', str(tmp / 'g')], out=out, err=err)
    assert code == 0, err.getvalue()
    assert 'built-in reader' in err.getvalue()   # auto fell back: no DLL folder set
    assert sorted(p.name for p in (tmp / 'g').iterdir()) == ['Åker øst.geojson', 'Åker øst_AB.geojson']


def test_check_reader_reports_match_and_differences(project):
    from mgis2x_manager.formats.mgis2x_native import load_session as native
    tmp, proj = project
    args = cli.build_parser().parse_args(['check-reader', '--project', proj])
    fake_dll = lambda d, p, ctx: read_session(as_fakes(SPEC, name=''), path=p)  # noqa: E731
    out = io.StringIO()
    assert cli.check_reader(args, {}, out, io.StringIO(), loaders=(fake_dll, native)) == 0
    assert 'No differences.' in out.getvalue() and '7 layers, 8 objects' in out.getvalue()
    assert 'Coordinates: all 8 objects match.' in out.getvalue()
    changed = [dict(s) for s in SPEC]
    changed[4] = dict(changed[4], name='Renamed_AB.shp')
    other = lambda d, p, ctx: read_session(as_fakes(changed, name=''), path=p)  # noqa: E731
    out = io.StringIO()
    assert cli.check_reader(args, {}, out, io.StringIO(), loaders=(other, native)) == 1
    assert 'Layers: 1 difference(s)' in out.getvalue() and 'Renamed_AB.shp' in out.getvalue()
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(['check-reader', '--project', str(tmp / 'missing.mgis2x')], out=out, err=err) == 2


# --- field groups from real naming patterns --------------------------------------------

def test_groups_with_brackets_and_missing_spaces():
    def L(i, raw, geom):
        return Layer(i, raw, raw, geom, 1)
    layers = [L(0, '25 Trial(1).shp', 'polygon'), L(1, '25 Trial_AB(1).shp', 'polyline'),
              L(2, '24 DiversityX.shp', 'polygon'), L(3, '24DiversityX_AB.shp', 'polyline'),
              L(4, '25 Trial.shp', 'polygon'), L(5, '25 Trial_AB.shp', 'polyline')]
    g = assign_groups(layers)
    assert [[l.index for l in v] for v in g.values()] == [[0, 1], [2, 3], [4, 5]]
    assert list(g) == ['25_trial_1', '24_diversityx', '25_trial']


def test_column_types_with_assembly_names_and_measure_label():
    from mgis2x_manager.formats.mgis2x_native import clean_type
    assert clean_type('System.Int32, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089') == 'System.Int32'
    assert clean_type('Double') == 'System.Double' and clean_type('') == 'System.String'
    spec = [{'name': 'T.shp', 'kind': 'polygon', 'objects': [{'coords': [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]}],
             'columns': [('AREA', 'System.Double, mscorlib, Version=4.0.0.0'), ('N', 'System.Int32, mscorlib')],
             'rows': [['8.25', '3']]}]
    s = read_native(build(spec))
    assert [(c.name, c.dotnet_type) for c in s.layer(0).columns] == [('AREA', 'System.Double'), ('N', 'System.Int32')]
    assert s.features(0)[0].attrs == {'AREA': 8.25, 'N': 3}


def test_compare_readers_groups_the_patterns_seen_on_real_projects():
    """DLLs on a PC with a decimal comma read '8.25' as 825; empty text vs no value; a label only one side has."""
    from mgis2x_manager.model import Column, Feature, ProjectSession
    from mgis2x_manager.ops.diff import compare_readers, format_comparison

    def session(area, name, label, x):
        s = ProjectSession(map_epsg=32632, layers=[Layer(0, 'F', 'F.shp', 'polygon', 2, [Column('AREA', 'System.Double')], 2)])
        s.set_features(0, [Feature('polygon', [(x, 0.0), (1.0, 0.0), (1.0, 1.0)], {'AREA': area, 'NAME': name}, label),
                           Feature('polygon', [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)], {'AREA': 625.0, 'NAME': 'a'}, '')])
        return s
    same = compare_readers(session(8.25, None, 'L', 0.0), session(8.25, None, 'L', 0.0))
    assert format_comparison(same, 'DLLs', 'built-in')[1] == 0
    c = compare_readers(session(825.0, None, 'L', 0.0), session(8.25, '', '', 0.5))
    assert c['columns']['AREA'] == {'count': 1, 'empty': 0, 'scaled': 1, 'example': ('F', 0, 825.0, 8.25), 'other': None}
    assert c['columns']['NAME']['empty'] == 1 and c['coords']['count'] == 1 and c['labels']['count'] == 1
    lines, bad = format_comparison(c, 'DLLs', 'built-in')
    text = '\n'.join(lines)
    assert bad == 4 and 'decimal point lost by one reader' in text and '1 empty cell vs no value' in text
    assert 'Coordinates: 1 of 2 objects differ' in text and "DLLs 'L' | built-in ''" in text
