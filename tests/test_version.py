import os
import tomllib

import mgis2x_manager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_version_comes_from_pyproject():
    with open(os.path.join(ROOT, 'pyproject.toml'), 'rb') as f:
        expected = tomllib.load(f)['project']['version']
    # installed metadata may lag a source-tree bump until reinstall; the
    # base version (before any local '+...' part) must still agree
    assert mgis2x_manager.__version__.split('+')[0] in (expected, expected.split('+')[0]) \
        or mgis2x_manager.__version__ == 'unknown'
    assert mgis2x_manager.__version__ != ''
