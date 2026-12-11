"""Pure logic behind the home screen and settings."""
from datetime import datetime

from mgis2x_manager import settings as st
from mgis2x_manager.formats.crs import check_epsg
from mgis2x_manager.ops.groups import parse_role_tokens, validate_regex
from mgis2x_manager.vendor.clr import check_dll_dir


def test_recent_projects(tmp_path):
    s = {}
    a, b = tmp_path / 'a.mgis2x', tmp_path / 'b.mgis2x'
    a.write_bytes(b'')
    st.add_recent(s, str(a), 'A', 3, datetime(2026, 12, 1, 9, 5))
    st.add_recent(s, str(b), '', 0, datetime(2026, 12, 2, 9, 5))
    st.add_recent(s, str(a), 'A', 4, datetime(2026, 12, 3, 9, 5))  # moves to the top, no duplicate
    rec = st.recent_projects(s)
    assert [(r['name'], r['layers'], r['exists']) for r in rec] == [('A', 4, True), ('b.mgis2x', 0, False)]
    assert rec[0]['opened'] == '2026-12-03 09:05'
    for i in range(20):
        st.add_recent(s, str(tmp_path / f'{i}.mgis2x'))
    assert len(s['recent']) == st.MAX_RECENT
    st.remove_recent(s, str(tmp_path / '19.mgis2x'))
    assert len(s['recent']) == st.MAX_RECENT - 1
    assert st.recent_projects({'recent': ['junk', {}]}) == []


def test_check_dll_dir(tmp_path):
    assert check_dll_dir('')[0] is False
    assert check_dll_dir(str(tmp_path / 'nope')) == (False, 'Folder not found.')
    (tmp_path / 'x.dll').write_bytes(b'')
    ok, msg = check_dll_dir(str(tmp_path))
    assert not ok and '1 DLLs found' in msg
    (tmp_path / 'MODELL.DLL').write_bytes(b'')
    assert check_dll_dir(str(tmp_path))[0] is True


def test_role_tokens_and_regex():
    assert parse_role_tokens(' AB, ruter;\nplots ab ') == ('ab', 'ruter', 'plots')
    assert parse_role_tokens('') == ()
    assert validate_regex('') == '' and validate_regex(r'^(?P<field>\w+)_') == ''
    assert 'valid pattern' in validate_regex('(')
    assert 'named field' in validate_regex('^(a)')


def test_check_epsg_known_codes():
    assert check_epsg(25832) == (True, 'ETRS89 / UTM zone 32N')
    assert check_epsg(4326)[0] is True
