"""Settings persistence for MGIS2X Manager.

Settings live in a JSON file in the per-user config folder:

- Windows: ``%APPDATA%\\MGIS2X-Manager\\settings.json``
- elsewhere: ``$XDG_CONFIG_HOME/mgis2x-manager/settings.json``
  (default ``~/.config/mgis2x-manager/settings.json``)

``MGIS2X_SETTINGS`` overrides the path (useful for tests and portable
installs).

Keys keep FlightHub's names (``mgis_dll``, ``mgis_proj``, ``mgis_shp``,
``mgis_geo``) so :func:`import_flighthub_settings` can copy them across.
That import only ever *reads* FlightHub's file.
"""
from __future__ import annotations

import json
import os

DEFAULTS = {
    'mgis_dll': '',
    'mgis_proj': '',
    'mgis_shp': '',
    'mgis_geo': '',
    'theme': 'system',  # 'light' | 'dark' | 'system'
}

FLIGHTHUB_KEYS = ('mgis_dll', 'mgis_proj', 'mgis_shp', 'mgis_geo')


def settings_path() -> str:
    """Absolute path of the settings file (may not exist yet)."""
    override = os.environ.get('MGIS2X_SETTINGS')
    if override:
        return override
    if os.name == 'nt':
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'MGIS2X-Manager', 'settings.json')
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(
        os.path.expanduser('~'), '.config')
    return os.path.join(base, 'mgis2x-manager', 'settings.json')


def load_settings() -> dict:
    """Load settings, filling missing keys from :data:`DEFAULTS`.

    A missing or corrupt file yields the defaults; it is never an error.
    """
    data = {}
    try:
        with open(settings_path(), 'r', encoding='utf-8') as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            data = loaded
    except (OSError, ValueError):
        pass
    out = dict(DEFAULTS)
    out.update(data)
    return out


def save_settings(settings: dict) -> None:
    """Write settings atomically (temp file + replace)."""
    path = settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(settings, f, indent=4)
    os.replace(tmp, path)


def import_flighthub_settings(path: str) -> dict:
    """Read the MGIS paths from a FlightHub ``uav_app_settings.json``.

    Read-only: the FlightHub file is opened for reading and never
    written. Returns only the non-empty ``mgis_*`` keys found.

    Raises
    ------
    OSError, ValueError
        When the file cannot be read or is not a JSON object.
    """
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError('not a FlightHub settings file (expected a JSON object)')
    return {k: data[k] for k in FLIGHTHUB_KEYS
            if isinstance(data.get(k), str) and data[k].strip()}
