"""Named export presets, shared by all projects.

A preset is the full setup of an export dialog (formats, folders, EPSG,
mode, file-name template...) saved under a name, e.g. "My Maps per field".
Stored in settings under ``presets[kind][name]``; only the keys a dialog
knows are kept, so old or foreign entries cannot break a dialog.
"""
from __future__ import annotations

KINDS = {
    'export': ('geojson', 'geojson_dir', 'shp', 'shp_dir', 'src_epsg', 'dst_epsg', 'split'),
    'mymaps': ('mode', 'out_dir', 'template', 'subfolder', 'name_from', 'method', 'src_epsg',
               'decimals', 'include_attrs', 'kmz'),
}


def _bucket(settings: dict, kind: str) -> dict:
    if kind not in KINDS:
        raise ValueError(f'unknown preset kind {kind!r}')
    presets = settings.get('presets')
    if not isinstance(presets, dict):
        presets = {}
        settings['presets'] = presets
    b = presets.get(kind)
    if not isinstance(b, dict):
        b = {}
        presets[kind] = b
    return b


def preset_names(settings: dict, kind: str) -> list:
    return sorted(_bucket(settings, kind), key=str.lower)


def get_preset(settings: dict, kind: str, name: str):
    """A copy of the preset, limited to known keys, or None."""
    v = _bucket(settings, kind).get(name)
    if not isinstance(v, dict):
        return None
    return {k: v[k] for k in KINDS[kind] if k in v}


def save_preset(settings: dict, kind: str, name: str, values: dict) -> str:
    """Store (or overwrite) a preset; returns the stored name. Call save_settings after."""
    name = (name or '').strip()
    if not name:
        raise ValueError('A preset needs a name.')
    _bucket(settings, kind)[name] = {k: values[k] for k in KINDS[kind] if k in (values or {})}
    return name


def delete_preset(settings: dict, kind: str, name: str) -> None:
    _bucket(settings, kind).pop(name, None)
