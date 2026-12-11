"""Layer selection filters."""
from __future__ import annotations

from typing import Optional


def _get(entry, key):
    """Read a field from a v0.1 scan dict or a :class:`~mgis2x_manager.model.Layer`."""
    if isinstance(entry, dict):
        return entry[key]
    return {'geom': entry.geom_type, 'name': entry.name, 'count': entry.count,
            'has_db': entry.has_db}[key]


def select_layers(scan: list, allowed: set, name_filter: str = '',
                  min_objects: Optional[int] = None,
                  max_objects: Optional[int] = None,
                  only_db_rows: bool = False) -> list:
    """Apply the v0.1 filters to scan dicts or Layer objects.

    Geometry type in ``allowed``; case-insensitive substring on the name;
    object count strictly greater than ``min_objects`` and strictly less
    than ``max_objects``; optionally only layers with DB rows. Returns the
    matching entries in input order.
    """
    nm = (name_filter or '').strip().lower()
    sel = []
    for e in scan:
        if _get(e, 'geom') not in allowed:
            continue
        if nm and nm not in _get(e, 'name').lower():
            continue
        cnt = _get(e, 'count')
        if min_objects is not None and cnt <= min_objects:
            continue
        if max_objects is not None and cnt >= max_objects:
            continue
        if only_db_rows and not _get(e, 'has_db'):
            continue
        sel.append(e)
    return sel
