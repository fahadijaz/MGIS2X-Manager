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
    'reader': 'builtin',  # 'builtin' (needs nothing) | 'dll' (MiniGIS program files and .NET)
    'mgis_proj': '',
    'mgis_shp': '',
    'mgis_geo': '',
    'theme': 'system',  # 'light' | 'dark' | 'system'
    'group_role_tokens': None,  # None = built-in list (ops.groups.DEFAULT_ROLE_TOKENS)
    'group_regex': '',
    'projects': {},  # per-project state, keyed by project_key(path)
    'default_out_dir': '',  # offered in export dialogs until a project has its own
    'report': {},  # last project-report choices (format, folder, extents)
    'presets': {},  # {'export': {name: setup}, 'mymaps': {name: setup}}, shared by all projects
    'recent': [],  # [{'path', 'name', 'layers', 'opened'}], newest first
}

MAX_RECENT = 12

PROJECT_DEFAULTS = {
    'filter': {},
    'selection_sets': {},   # name -> [raw layer names]
    'group_overrides': {},  # raw layer name -> group key
    'export': {},           # last export choices (folders, EPSG, ...)
    'mymaps': {},           # last Google My Maps export choices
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


def project_key(path: str) -> str:
    """Stable key for a project path (case- and separator-insensitive on Windows)."""
    return os.path.normcase(os.path.abspath(path)) if path else ''


def get_project_state(settings: dict, path: str) -> dict:
    """Copy of the saved state for one project, with defaults filled in."""
    saved = (settings.get('projects') or {}).get(project_key(path)) or {}
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in PROJECT_DEFAULTS.items()}
    out.update({k: v for k, v in saved.items() if k in PROJECT_DEFAULTS})
    return out


def set_project_state(settings: dict, path: str, state: dict) -> None:
    """Store one project's state in ``settings`` (call save_settings after)."""
    projects = dict(settings.get('projects') or {})
    projects[project_key(path)] = {k: state.get(k, PROJECT_DEFAULTS[k]) for k in PROJECT_DEFAULTS}
    settings['projects'] = projects


def add_recent(settings: dict, path: str, name: str = '', layers: int = 0, now=None) -> None:
    """Put a project at the top of the recent list (call save_settings after)."""
    from datetime import datetime
    now = now or datetime.now()
    key = project_key(path)
    rest = [r for r in (settings.get('recent') or []) if project_key(r.get('path', '')) != key]
    entry = {'path': path, 'name': name or os.path.basename(path), 'layers': int(layers),
             'opened': now.strftime('%Y-%m-%d %H:%M')}
    settings['recent'] = ([entry] + rest)[:MAX_RECENT]


def remove_recent(settings: dict, path: str) -> None:
    key = project_key(path)
    settings['recent'] = [r for r in (settings.get('recent') or []) if project_key(r.get('path', '')) != key]


def recent_projects(settings: dict) -> list:
    """Recent entries, newest first, each with ``exists`` (file still there)."""
    out = []
    for r in settings.get('recent') or []:
        if isinstance(r, dict) and r.get('path'):
            e = dict(r)
            e['exists'] = os.path.isfile(r['path'])
            out.append(e)
    return out


def uses_dlls(settings: dict) -> bool:
    """True when projects are read through the MiniGIS DLLs instead of the built-in reader."""
    return (settings.get('reader') or 'builtin') == 'dll'
