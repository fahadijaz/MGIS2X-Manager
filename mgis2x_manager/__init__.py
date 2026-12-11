"""MGIS2X Manager: export MiniGIS V2 (.mgis2x) layers to Shapefile / GeoJSON."""


def _version() -> str:
    """Installed version (from pyproject.toml via package metadata).

    The version is maintained in pyproject.toml only; falls back to
    reading that file when running from a source tree without install.
    """
    try:
        from importlib.metadata import version
        return version('mgis2x-manager')
    except Exception:
        pass
    try:
        import os
        import tomllib
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pyproject.toml')
        with open(path, 'rb') as f:
            return tomllib.load(f)['project']['version']
    except Exception:
        return 'unknown'


__version__ = _version()
