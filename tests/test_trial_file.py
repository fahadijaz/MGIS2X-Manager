"""A trial from the field planner written into a copy of a MiniGIS project."""
import io
import json
import os

import pytest

from mgis2x_manager import cli
from mgis2x_manager.formats import mgis2x_write as mw
from mgis2x_manager.formats import pbwire as w
from mgis2x_manager.formats.mgis2x_native import read_native
from mgis2x_manager.ops import trial_file as tf
from mgis_builder import build

SPECIAL = [
    {'name': 'Prj_Measurement', 'kind': 'measure', 'objects': []},
    {'name': 'Prj_Label', 'kind': 'label', 'objects': []},
    {'name': 'Prj_Helplines', 'kind': 'helpline', 'objects': []},
]
FIELD = {'name': 'Old field.shp', 'kind': 'polygon', 'folder': '2025',
         'objects': [{'coords': [(597000.0, 6615000.0), (597010.0, 6615000.0), (597010.0, 6615001.5), (597000.0, 6615001.5)], 'label': '101'}],
         'columns': [('||', 'System.Int32, mscorlib, Version=4.0.0.0'), ('NAME', 'System.String'), ('AREA', 'System.Double, mscorlib, Version=4.0.0.0')],
         'rows': [['1', 'A', '15,5']]}


def trial(name='Oats 2027', epsg=32632, area=20.25, category='research'):
    plots = []
    for i in range(2):
        x = 600000.0 + 3 * i
        plots.append({'id': f'r1c{i + 1}', 'label': f'P{i + 1}', 'category': category if i else 'research',
                      'attrs': {'||': i + 1, 'ROW': 1, 'COL': i + 1, 'DATE': '14.12.2026', 'TIME': '15:28', 'ID': 2100,
                                'NAME': f'P{i + 1}', 'AREA': area, 'NUMBER': i + 1, 'BLOCK': 1, 'Variety': 'Ødin'},
                      'coords': [[x, 6614010.0], [x + 2, 6614010.0], [x + 2, 6614000.0], [x, 6614000.0]]})
    lines = [{'type': 'base', 'attrs': {'||': 1, 'DATE': '14.12.2026', 'TIME': '15:28', 'ID': 1101, 'NAME': 'Alley', 'LENGTH': 12},
              'coords': [[600002.5, 6613999.0], [600002.5, 6614011.0]]},
             {'type': 'maintenance_way', 'attrs': {'||': 2, 'DATE': '14.12.2026', 'TIME': '15:28', 'ID': 1104, 'NAME': 'M', 'LENGTH': 5},
              'coords': [[600000.0, 6614005.0], [600005.0, 6614005.0]]}]
    return {'schema': 'pheno-trial-file', 'version': 1, 'name': name, 'epsg': epsg, 'method': 'trial/1',
            'design': {'pattern': {'rows': 1, 'cols': 2}}, 'record': {'zone': epsg},
            'plot_columns': ['||', 'ROW', 'COL', 'DATE', 'TIME', 'ID', 'NAME', 'AREA', 'NUMBER', 'BLOCK', 'Variety'],
            'line_columns': ['||', 'DATE', 'TIME', 'ID', 'NAME', 'LENGTH'], 'plots': plots, 'lines': lines, 'points': []}


def write(tmp_path, layers, t=None):
    proj = tmp_path / 'Season.mgis2x'
    proj.write_bytes(build(layers))
    tr = tmp_path / 'oats.trial.json'
    tr.write_text(json.dumps(t or trial()), encoding='utf-8')
    return str(proj), str(tr)


def test_trial_goes_on_top_and_the_rest_is_unchanged(tmp_path):
    proj, tr = write(tmp_path, SPECIAL + [FIELD])
    before = open(proj, 'rb').read()
    done = tf.add_trial_to_project(proj, tr)
    assert open(proj, 'rb').read() == before, 'the source is only read'
    assert os.path.basename(done['path']) == 'Season with Oats 2027.mgis2x'
    assert done['layers'] == ['Oats 2027.shp', 'Oats 2027_AB.shp'] and done['plots'] == 2 and done['lines'] == 2
    s = read_native(open(done['path'], 'rb').read())
    assert [l.source_name for l in s.layers] == ['Oats 2027.shp', 'Oats 2027_AB.shp', 'Prj_Measurement', 'Prj_Label',
                                                  'Prj_Helplines', 'Old field.shp'], 'no special folder: on top'
    plots, lines, old = s.layers[0], s.layers[1], s.layers[5]
    assert plots.geom_type == 'polygon' and plots.count == 2 and plots.folder == 'Oats 2027' and lines.folder == 'Oats 2027'
    assert old.folder == '2025' and s.features(old.index)[0].attrs == {'||': 1, 'NAME': 'A', 'AREA': 15.5}
    f = s.features(plots.index)
    assert f[0].coords == [(600000.0, 6614010.0), (600002.0, 6614010.0), (600002.0, 6614000.0), (600000.0, 6614000.0),
                           (600000.0, 6614010.0)], 'closed ring, as the wizard stores it'
    assert f[1].attrs == {'||': 2, 'ROW': 1, 'COL': 2, 'DATE': '14.12.2026', 'TIME': '15:28', 'ID': 2100, 'NAME': 'P2',
                          'AREA': 20.25, 'NUMBER': 2, 'BLOCK': 1, 'Variety': 'Ødin'}
    assert [c.dotnet_type for c in plots.columns][:4] == ['System.Int32', 'System.Int32', 'System.Int32', 'System.String']
    g = s.features(lines.index)
    assert g[0].coords == [(600002.5, 6613999.0), (600002.5, 6614011.0)] and g[1].attrs['ID'] == 1104
    assert len(done['notes']) == 1 and 'coordinate system details' in done['notes'][0]


def test_what_is_written_on_the_wire(tmp_path):
    data = build(SPECIAL + [FIELD])
    exp = tf.to_experiment(tf.read_trial_file(json.dumps(trial())))
    out, facts = mw.add_experiment(data, exp, new_guid=bytes(range(16)))
    assert facts == {'name': 'Oats 2027', 'layers': ['Oats 2027.shp', 'Oats 2027_AB.shp'], 'experiment_id': 0, 'epsg': 32632,
                     'decimal': ',', 'position': 0, 'coordinate_system_copied': False}
    top = list(w.fields(memoryview(out)))
    folders = [(p, q) for n, wt, p, q in top if n == 20]
    names = []
    for p, q in folders:
        names.append([w.text(out, a, b) for n, wt, a, b in w.fields(out, p, q) if n == 2][0])
    assert names == ['Oats 2027', '2025'], 'no special folder in this file, so the new one is first'
    mp, mq = [(p, q) for n, wt, p, q in top if n == 1][0]
    layers = [(p, q) for n, wt, p, q in w.fields(out, mp, mq) if n == 3]
    assert [w.text(out, p, q) for n, wt, p, q in w.fields(out, mp, mq) if n == 6] == ['Oats 2027']
    plot = {n: (wt, p, q) for n, wt, p, q in w.fields(out, *layers[0])}
    assert plot[15][1] == mw.PARCEL_EXPERIMENT and plot[19][1] == 0 and plot[13][1] == 1 and plot[12][1] == 255
    line = {n: (wt, p, q) for n, wt, p, q in w.fields(out, *layers[1])}
    assert line[15][1] == mw.PARCEL_LINES and line[19][1] == 0
    # the decimal sign and the type names follow what the project already uses
    tbl = [(p, q) for n, wt, p, q in w.fields(out, plot[11][1], plot[11][2]) if n == 1][0]
    rows = [(p, q) for n, wt, p, q in w.fields(out, *tbl) if n == 3]
    cells = [w.text(out, p, q) for n, wt, p, q in w.fields(out, *rows[0])]
    assert cells[7] == '20,25' and cells[0] == '1'
    types = [w.text(out, p, q) for n, wt, p, q in w.fields(out, *tbl) if n == 4]
    assert types[0] == 'System.Int32, mscorlib, Version=4.0.0.0' and types[3] == 'System.String', 'copied from the project'
    # a polygon: five points, extent, fill colour, pattern 1, black outline
    info = plot[7]
    poly = [(p, q) for n, wt, p, q in w.fields(out, info[1], info[2]) if n == 6][0]
    pf = [(n, wt, p) for n, wt, p, q in w.fields(out, *poly)]
    assert [n for n, _, _ in pf] == [2, 2, 2, 2, 2, 6, 7, 8, 10, 11, 12]
    assert w.signed32(pf[6][2]) == mw.PLOT_GREEN == -4989508 and pf[7][2] == 1 and w.signed32(pf[8][2]) == -16777216
    assert mw.guid_pair(mw.SPECIAL_GUID) == (0x494c465345c6c24c, 0x247d7c49760a87a9)


def test_special_folder_keeps_first_place_and_a_second_trial_gets_the_next_id(tmp_path):
    data = build([dict(s, folder='Special') for s in SPECIAL] + [FIELD])
    # make the first folder the special one, as MiniGIS writes it
    lo, hi = mw.guid_pair(mw.SPECIAL_GUID)
    data = data.replace(w.enc_fixed64(1, 1) + w.enc_fixed64(2, 8), w.enc_fixed64(1, lo) + w.enc_fixed64(2, hi))
    exp = tf.to_experiment(tf.read_trial_file(json.dumps(trial())))
    one, f1 = mw.add_experiment(data, exp)
    two, f2 = mw.add_experiment(one, exp)
    assert f1['position'] == 3 and f2['experiment_id'] == 1 and f2['name'] == 'Oats 2027 (2)'
    s = read_native(two)
    assert [l.source_name for l in s.layers][3:7] == ['Oats 2027 (2).shp', 'Oats 2027 (2)_AB.shp', 'Oats 2027.shp', 'Oats 2027_AB.shp']
    assert [l.folder for l in s.layers] == ['Special'] * 3 + ['Oats 2027 (2)'] * 2 + ['Oats 2027'] * 2 + ['2025']
    names = []
    for n, wt, p, q in w.fields(memoryview(two)):
        if n == 20:
            names.append([w.text(two, a, b) for m, _, a, b in w.fields(two, p, q) if m == 2][0])
    assert names == ['Special', 'Oats 2027 (2)', 'Oats 2027', '2025']


def test_notes_other_kinds_and_another_coordinate_system(tmp_path):
    pytest.importorskip('pyproj')
    proj, tr = write(tmp_path, [dict(FIELD, rows=[['1', 'A', '15']])], trial(epsg=25832, category='border'))
    done = tf.add_trial_to_project(proj, tr, str(tmp_path / 'new'))
    assert done['path'].endswith('new.mgis2x')
    assert any('25832' in n and '32632' in n for n in done['notes'])
    assert any('decimal sign' in n for n in done['notes'])
    s = read_native(open(done['path'], 'rb').read())
    f = s.features(0)
    assert f[1].attrs['KIND'] == 'border' and f[1].attrs['AREA'] is None, 'no decimal sign to follow: left empty'
    assert abs(f[0].coords[0][0] - 600000.0) < 2 and abs(f[0].coords[0][1] - 6614010.0) < 2


def test_refusals(tmp_path):
    proj, tr = write(tmp_path, [FIELD])
    with pytest.raises(tf.TrialFileError, match='must be a new file'):
        tf.add_trial_to_project(proj, tr, proj)
    other = tmp_path / 'there.mgis2x'
    other.write_bytes(b'x')
    with pytest.raises(tf.TrialFileError, match='already a file'):
        tf.add_trial_to_project(proj, tr, str(other))
    assert other.read_bytes() == b'x'
    for bad, msg in (('{', 'not JSON'), ('{"schema": "x"}', 'not a trial file'),
                     (json.dumps(dict(trial(), version=2)), 'version 2'),
                     (json.dumps(dict(trial(), plots=[])), 'no plots'),
                     (json.dumps(dict(trial(), epsg=None)), 'coordinate system')):
        with pytest.raises(tf.TrialFileError, match=msg):
            tf.read_trial_file(bad)
    notproj = tmp_path / 'bad.mgis2x'
    notproj.write_bytes(b'\x12\x03abc')
    with pytest.raises(tf.TrialFileError):
        tf.add_trial_to_project(str(notproj), tr)
    assert sorted(os.listdir(tmp_path)) == ['Season.mgis2x', 'bad.mgis2x', 'oats.trial.json', 'there.mgis2x'], 'nothing left behind'


def test_command_line(tmp_path):
    proj, tr = write(tmp_path, [FIELD])
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(['add-trial', '--project', proj, '--trial', tr], out=out, err=err)
    assert code == 0, err.getvalue()
    assert 'Season with Oats 2027.mgis2x' in out.getvalue() and '2 plots, 2 lines' in out.getvalue()
    code = cli.main(['add-trial', '--project', proj, '--trial', tr, '--out', proj], out=out, err=err)
    assert code == 1 and 'must be a new file' in err.getvalue()
