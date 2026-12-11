"""File and layer naming helpers."""
from __future__ import annotations

import os


def safe_name(name: str) -> str:
    """Replace Windows-illegal filename characters ``<>:"/\\|?*`` with ``_``.

    Returns the stripped result; empty when the input was empty.
    """
    for c in '<>:"/\\|?*':
        name = name.replace(c, '_')
    return name.strip()


def strip_shp_extension(name: str) -> str:
    """Remove a trailing ``.shp`` (any case).

    pyshp's Writer appends .shp itself, so a layer named ``x.shp`` would
    otherwise become ``x.shp.shp``.
    """
    if name.lower().endswith('.shp'):
        return name[:-4]
    return name


def layer_base_name(raw_name) -> str:
    """Output base name for a raw layer filename: safe, without ``.shp``."""
    return strip_shp_extension(safe_name(str(raw_name)))


def is_under_onedrive(path: str) -> bool:
    """True when ``path`` resolves inside a OneDrive sync root.

    Writes under OneDrive can fail or be truncated. Checks the OneDrive*
    environment variables Windows sets, plus a path segment starting with
    'OneDrive' as a fallback.
    """
    if not path:
        return False
    try:
        full = os.path.normcase(os.path.abspath(path))
    except Exception:
        return False
    for var in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        root = os.environ.get(var)
        if root:
            r = os.path.normcase(os.path.abspath(root))
            if full == r or full.startswith(r + os.sep):
                return True
    parts = full.replace('\\', '/').split('/')
    return any(p.lower().startswith('onedrive') for p in parts)
