import json

import pytest

from mgis2x_manager import settings as st


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    p = tmp_path / 'cfg' / 'settings.json'
    monkeypatch.setenv('MGIS2X_SETTINGS', str(p))
    return p


def test_defaults_when_missing(cfg):
    assert st.load_settings() == st.DEFAULTS


def test_corrupt_file_yields_defaults(cfg):
    cfg.parent.mkdir(parents=True)
    cfg.write_text('{not json')
    assert st.load_settings() == st.DEFAULTS


def test_roundtrip(cfg):
    s = st.load_settings()
    s['mgis_dll'] = r'C:\dll'
    st.save_settings(s)
    assert st.load_settings()['mgis_dll'] == r'C:\dll'


def test_import_flighthub_is_read_only(tmp_path):
    fh = tmp_path / 'uav_app_settings.json'
    raw = json.dumps({'mgis_dll': r'C:\x\_dll', 'mgis_proj': 'p.mgis2x',
                      'mgis_shp': '', 'mgis_geo': r'D:\out', 'other': 1}, indent=4)
    fh.write_text(raw)
    before = fh.stat().st_mtime_ns
    got = st.import_flighthub_settings(str(fh))
    assert got == {'mgis_dll': r'C:\x\_dll', 'mgis_proj': 'p.mgis2x', 'mgis_geo': r'D:\out'}
    assert fh.read_text() == raw and fh.stat().st_mtime_ns == before


def test_import_rejects_non_object(tmp_path):
    fh = tmp_path / 'x.json'
    fh.write_text('[1, 2]')
    with pytest.raises(ValueError):
        st.import_flighthub_settings(str(fh))
