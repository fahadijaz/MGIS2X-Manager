"""Command line, end to end with a fake project (no .NET, no Flet)."""
import io
import json
import os

import pytest

from mgis2x_manager import cli
from mgis2x_manager import settings as st
from mgis2x_manager.vendor.reader import read_session
from fakes import Line, Point, Poly, Project, Table, Layer as FLayer


def _project():
    tbl = Table([('Rute', 'System.String')], [{'Rute': 'A1'}, {'Rute': 'A2'}])
    return Project([
        FLayer('Vollebekk_2026_ruter.shp', [Poly([(10.0, 59.6), (10.001, 59.6), (10.001, 59.601)], 'P1'),
                                            Poly([(10.002, 59.6), (10.003, 59.6), (10.003, 59.601)], 'P2')], tbl),
        FLayer('Vollebekk_2026_AB.shp', [Line([(10.0, 59.6), (10.003, 59.601)])]),
        FLayer('Staur_2026_plots', [Poly([(10.1, 59.7), (10.101, 59.7), (10.101, 59.701)])]),
        FLayer('GCP', [Point(10.0, 59.6, 'G1')]),
        FLayer('empty', []),
    ], name='Season 2026', epsg=4326)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv('MGIS2X_SETTINGS', str(tmp_path / 'settings.json'))
    proj = tmp_path / 'season.mgis2x'
    proj.write_bytes(b'x')
    return tmp_path, str(proj)


def run(argv, loader=None):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(argv, loader=loader or (lambda d, p, ctx: read_session(_project(), path=p)), out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def test_layers_table_and_filters(env):
    _, proj = env
    code, out, _ = run(['layers', '--project', proj])
    assert code == 0 and '5 of 5 layers' in out and 'vollebekk_2026' in out
    code, out, _ = run(['layers', '--project', proj, '--name', 'vollebekk -ab', '--type', 'polygon'])
    assert code == 0 and '1 of 5 layers' in out and 'Vollebekk_2026_ruter' in out
    code, out, _ = run(['layers', '--project', proj, '--group', 'staur_2026', '--json'])
    rows = json.loads(out)
    assert [r['name'] for r in rows] == ['Staur_2026_plots'] and rows[0]['type'] == 'polygon'
    code, out, _ = run(['layers', '--project', proj, '--with-attrs', '--json'])
    assert [r['columns'] for r in json.loads(out)] == [['Rute']]


def test_export_geojson_and_dry_run(env):
    tmp, proj = env
    code, out, _ = run(['export', '--project', proj, '--group', 'vollebekk_2026', '--geojson', str(tmp / 'g'),
                        '--dry-run'])
    assert code == 0 and out.startswith('Export 2 layers') and not (tmp / 'g').exists()
    code, out, err = run(['export', '--project', proj, '--group', 'vollebekk_2026', '--geojson', str(tmp / 'g')])
    assert code == 0, err
    assert sorted(os.listdir(tmp / 'g')) == ['Vollebekk_2026_AB.geojson', 'Vollebekk_2026_ruter.geojson']
    assert 'Export: 2 done' in out


def test_mymaps_outlines_and_lines_ignored(env):
    tmp, proj = env
    code, out, err = run(['mymaps', '--project', proj, '--mode', 'outlines', '--out', str(tmp / 'k'),
                          '--template', '{project}_fields'])
    assert code == 0, err
    assert os.listdir(tmp / 'k') == ['Season_2026_fields.kml']
    assert 'Skipped: Vollebekk_2026_AB' in out and 'AB lines' in out
    code, out, _ = run(['mymaps', '--project', proj, '--out', str(tmp / 'k2'), '--dry-run'])
    assert code == 0 and 'Write 2 KML files' in out and '(ignored: not a polygon layer)' in out
    assert not (tmp / 'k2').exists()


def test_presets_and_selection_sets(env):
    tmp, proj = env
    s = st.load_settings()
    s['presets'] = {'mymaps': {'outl': {'mode': 'outlines', 'out_dir': str(tmp / 'p'), 'template': 'x_{project}'}},
                    'export': {'geo': {'geojson': True, 'geojson_dir': str(tmp / 'pg'), 'split': True}}}
    state = st.get_project_state(s, proj)
    state['selection_sets']['spray'] = ['Staur_2026_plots', 'GCP']
    st.set_project_state(s, proj, state)
    st.save_settings(s)
    code, out, err = run(['mymaps', '--project', proj, '--preset', 'outl', '--set', 'spray'])
    assert code == 0, err
    assert os.listdir(tmp / 'p') == ['x_Season_2026.kml']
    code, _, err = run(['export', '--project', proj, '--preset', 'geo', '--set', 'spray'])
    assert code == 0, err
    assert sorted(os.listdir(tmp / 'pg')) == ['point', 'polygon']
    code, _, err = run(['export', '--project', proj, '--set', 'nope', '--geojson', str(tmp)])
    assert code == 2 and 'No selection set "nope"' in err and 'spray' in err
    code, _, err = run(['mymaps', '--project', proj, '--preset', 'missing', '--out', str(tmp)])
    assert code == 2 and 'No mymaps preset "missing"' in err


def test_report(env):
    tmp, proj = env
    code, out, err = run(['report', '--project', proj, '--out', str(tmp / 'r'), '--format', 'md'])
    assert code == 0, err
    (f,) = os.listdir(tmp / 'r')
    assert f.startswith('Season_2026_report_') and f.endswith('.md')
    assert 'Check: empty' in out


def test_errors(env):
    tmp, proj = env
    code, _, err = run(['export', '--project', proj])
    assert code == 2 and '--geojson DIR' in err
    code, _, err = run(['export', '--project', proj, '--name', 'nothing-matches', '--geojson', str(tmp)])
    assert code == 1 and 'No layers match' in err
    code, _, err = run(['layers', '--project', str(tmp / 'missing.mgis2x')])
    assert code == 2 and 'Project not found' in err
    code, _, err = run(['layers', '--project', proj], loader=lambda d, p, ctx: 1 / 0)
    assert code == 2 and 'Could not open the project' in err
    out, errio = io.StringIO(), io.StringIO()
    code = cli.main(['layers', '--project', proj, '--dll-dir', str(tmp), '--reader', 'dll'], out=out, err=errio)
    assert code == 2 and 'No Modell.dll' in errio.getvalue()
    errio = io.StringIO()  # auto: no DLLs -> built-in reader, which rejects this file
    code = cli.main(['layers', '--project', proj, '--dll-dir', str(tmp)], out=out, err=errio)
    assert code == 2 and 'built-in reader' in errio.getvalue() and 'not a readable MiniGIS' in errio.getvalue()
    with pytest.raises(SystemExit):
        cli.main(['nonsense'])


def test_mymaps_needs_epsg(env, monkeypatch):
    tmp, proj = env
    def loader(d, p, ctx):
        s = read_session(_project(), path=p)
        s.map_epsg = None
        return s
    code, _, err = run(['mymaps', '--project', proj, '--out', str(tmp)], loader=loader)
    assert code == 2 and '--src-epsg' in err
    code, _, err = run(['mymaps', '--project', proj, '--out', str(tmp / 'e'), '--src-epsg', '4326'], loader=loader)
    assert code == 0, err


def test_cli_does_not_import_flet():
    import subprocess
    import sys
    code = ('import sys, mgis2x_manager.cli; '
            'sys.exit(1 if any(m == "flet" or m.startswith("flet.") for m in sys.modules) else 0)')
    assert subprocess.run([sys.executable, '-c', code]).returncode == 0
