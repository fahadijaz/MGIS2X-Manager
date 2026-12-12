"""Launcher, program paths and the doctor command."""
import io
import os

from mgis2x_manager import cli, paths

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_paths_from_source(tmp_path, monkeypatch):
    assert not paths.is_frozen()
    assert paths.app_dir() == ROOT
    assert paths.bundled_dotnet_root(str(tmp_path)) is None
    (tmp_path / 'dotnet' / 'host' / 'fxr').mkdir(parents=True)
    assert paths.bundled_dotnet_root(str(tmp_path)) == str(tmp_path / 'dotnet')


def test_paths_when_packaged(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(tmp_path / 'MGIS2X-Manager.exe'))
    assert paths.is_frozen() and paths.app_dir() == str(tmp_path)
    assert paths.default_dll_dir() == ''
    (tmp_path / '_dll').mkdir()
    assert paths.default_dll_dir() == str(tmp_path / '_dll')


def test_doctor_reports_state(tmp_path, monkeypatch):
    monkeypatch.setenv('MGIS2X_SETTINGS', str(tmp_path / 's.json'))
    out = io.StringIO()
    code = cli.main(['doctor'], out=out, err=io.StringIO())
    text = out.getvalue()
    assert text.startswith('MGIS2X Manager ') and 'Program folder:' in text and 'MiniGIS DLL folder:' in text
    assert ('MiniGIS support: ready' in text) == (code == 0)


def test_launcher_and_packaging_files():
    bat = open(os.path.join(ROOT, 'run.bat'), newline='').read()
    assert '-m venv .venv' in bat and 'pip install -e .' in bat and '-m mgis2x_manager %*' in bat
    assert 'MGIS2X_NO_PROMPT' in bat
    for name in ('mgis2x.spec', 'gui_main.py', 'cli_main.py', 'README-portable.txt'):
        assert os.path.isfile(os.path.join(ROOT, 'packaging', name))
    attrs = open(os.path.join(ROOT, '.gitattributes')).read()
    assert '*.bat text eol=crlf' in attrs


def test_bundled_runtime_version_and_config(tmp_path):
    import json
    assert paths.bundled_runtime_version(str(tmp_path)) is None
    assert paths.write_runtime_config(str(tmp_path)) is None
    for v in ('8.0.9', '8.0.34', '6.0.36', 'notaversion'):
        (tmp_path / 'shared' / 'Microsoft.NETCore.App' / v).mkdir(parents=True)
    assert paths.bundled_runtime_version(str(tmp_path)) == '8.0.34'
    cfg = paths.write_runtime_config(str(tmp_path), str(tmp_path))
    data = json.load(open(cfg))
    assert data['runtimeOptions'] == {'tfm': 'net8.0', 'framework': {'name': 'Microsoft.NETCore.App', 'version': '8.0.34'}}
