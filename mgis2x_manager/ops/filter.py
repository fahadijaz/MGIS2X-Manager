"""Layer selection filters."""
from __future__ import annotations

from dataclasses import dataclass, field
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


# ---------------------------------------------------------------------------
# Layer browser filter (v0.2)
# ---------------------------------------------------------------------------

TYPE_CHOICES = ('point', 'polyline', 'polygon', 'label')


def parse_query(text: str) -> tuple:
    """Split a name query into (required words, excluded words), lower case.

    Words separated by spaces must all match; a leading ``-`` excludes:
    ``vollebekk -old`` = contains 'vollebekk' and not 'old'.
    """
    inc, exc = [], []
    for w in (text or '').lower().split():
        if w.startswith('-') and len(w) > 1:
            exc.append(w[1:])
        elif w != '-':
            inc.append(w)
    return inc, exc


def layer_type_key(layer) -> str:
    """Type used by the browser filter: labels are their own type."""
    if layer.geom_type == 'point' and layer.is_label:
        return 'label'
    return layer.geom_type


@dataclass
class LayerFilter:
    """Filters of the layer browser. Empty / None fields do not filter.

    ``types``: allowed :data:`TYPE_CHOICES` (empty = all; 'empty' and
    'unknown' layers only show when no type filter is set).
    ``groups``: allowed field-group keys (empty = all).
    ``min_count`` / ``max_count``: inclusive object-count range.
    ``has_attrs``: True = only layers with attribute rows, False = only without.
    """
    text: str = ''
    types: frozenset = field(default_factory=frozenset)
    groups: frozenset = field(default_factory=frozenset)
    min_count: Optional[int] = None
    max_count: Optional[int] = None
    has_attrs: Optional[bool] = None
    only_selected: bool = False

    def is_active(self) -> bool:
        return bool(self.text.strip() or self.types or self.groups or self.only_selected
                    or self.min_count is not None or self.max_count is not None
                    or self.has_attrs is not None)

    def to_dict(self) -> dict:
        return {'text': self.text, 'types': sorted(self.types), 'groups': sorted(self.groups),
                'min_count': self.min_count, 'max_count': self.max_count,
                'has_attrs': self.has_attrs, 'only_selected': self.only_selected}

    @classmethod
    def from_dict(cls, d: dict) -> 'LayerFilter':
        d = d or {}
        return cls(text=d.get('text') or '', types=frozenset(d.get('types') or ()),
                   groups=frozenset(d.get('groups') or ()), min_count=d.get('min_count'),
                   max_count=d.get('max_count'), has_attrs=d.get('has_attrs'),
                   only_selected=bool(d.get('only_selected')))


def layer_matches(layer, f: LayerFilter, selected=frozenset()) -> bool:
    inc, exc = parse_query(f.text)
    name = layer.name.lower()
    if any(w not in name for w in inc) or any(w in name for w in exc):
        return False
    if f.types and layer_type_key(layer) not in f.types:
        return False
    if f.groups and layer.group not in f.groups:
        return False
    if f.min_count is not None and layer.count < f.min_count:
        return False
    if f.max_count is not None and layer.count > f.max_count:
        return False
    if f.has_attrs is not None and layer.has_db != f.has_attrs:
        return False
    if f.only_selected and layer.index not in selected:
        return False
    return True


SORT_KEYS = {
    'index': lambda l: l.index,
    'name': lambda l: l.name.lower(),
    'type': lambda l: layer_type_key(l),
    'count': lambda l: l.count,
    'cols': lambda l: len(l.columns),
    'group': lambda l: l.group or '',
}


def apply_filter(layers, f: LayerFilter, selected=frozenset(),
                 sort: str = 'index', ascending: bool = True) -> list:
    """Layers matching ``f``, sorted by ``sort`` (a key of :data:`SORT_KEYS`).

    Ties keep layer order in both directions.
    """
    out = sorted((l for l in layers if layer_matches(l, f, selected)), key=lambda l: l.index)
    if sort != 'index' or not ascending:
        out.sort(key=SORT_KEYS.get(sort, SORT_KEYS['index']), reverse=not ascending)
    return out
