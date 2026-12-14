"""Semantic diff of two project sessions.

Used by the safe-write path (reload what was written and compare with what
was expected) and by ``tools/mgis_diff.py``. Compares layer order and
names, geometry types, object counts, attribute columns, and per feature:
coordinates (within a tolerance), attributes and labels.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Difference:
    kind: str      # e.g. 'layer_count', 'name', 'geom', 'count', 'columns', 'coords', 'attrs', 'label', 'map_epsg'
    layer: str     # layer name (or '' for project-level differences)
    detail: str

    def __str__(self) -> str:
        where = f'[{self.layer}] ' if self.layer else ''
        return f'{where}{self.kind}: {self.detail}'


def _close(a, b, tol: float) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol
    return a == b


def _coords_equal(ca, cb, tol: float) -> bool:
    if len(ca) != len(cb):
        return False
    for (xa, ya), (xb, yb) in zip(ca, cb):
        if abs(xa - xb) > tol or abs(ya - yb) > tol:
            return False
    return True


def _attrs_equal(a: dict, b: dict, tol: float) -> bool:
    if list(a.keys()) != list(b.keys()):
        return False
    return all(_close(a[k], b[k], tol) for k in a)


def diff_sessions(a, b, tol: float = 1e-3, compare_features: bool = True,
                  max_per_layer: int = 5) -> list:
    """Differences between sessions ``a`` and ``b`` (empty list = equal).

    Layers are paired by position, so renames show as 'name' differences
    and reorders as several. ``tol`` is in coordinate units (metres for
    projected CRSs; 1e-3 = 1 mm). At most ``max_per_layer`` feature-level
    differences are listed per layer, followed by a count of the rest.
    """
    out = []
    if a.map_epsg != b.map_epsg:
        out.append(Difference('map_epsg', '', f'{a.map_epsg} != {b.map_epsg}'))
    if len(a.layers) != len(b.layers):
        out.append(Difference('layer_count', '', f'{len(a.layers)} != {len(b.layers)}'))
    for la, lb in zip(a.layers, b.layers):
        tag = la.name if la.name == lb.name else f'{la.name} -> {lb.name}'
        if la.source_name != lb.source_name:
            out.append(Difference('name', tag, f'{la.source_name!r} != {lb.source_name!r}'))
        if la.geom_type != lb.geom_type:
            out.append(Difference('geom', tag, f'{la.geom_type} != {lb.geom_type}'))
        if la.count != lb.count:
            out.append(Difference('count', tag, f'{la.count} != {lb.count}'))
        ca = [(c.name, c.dotnet_type) for c in la.columns]
        cb = [(c.name, c.dotnet_type) for c in lb.columns]
        if ca != cb:
            out.append(Difference('columns', tag, f'{ca} != {cb}'))
        if not compare_features or la.count != lb.count:
            continue
        fa, fb = a.features(la.index), b.features(lb.index)
        n = 0
        for i, (x, y) in enumerate(zip(fa, fb)):
            local = []
            if not _coords_equal(x.coords, y.coords, tol):
                local.append(Difference('coords', tag, f'feature {i}'))
            if not _attrs_equal(x.attrs, y.attrs, tol):
                local.append(Difference('attrs', tag, f'feature {i}: {x.attrs} != {y.attrs}'))
            if x.label != y.label:
                local.append(Difference('label', tag, f'feature {i}: {x.label!r} != {y.label!r}'))
            for d in local:
                if n < max_per_layer:
                    out.append(d)
                n += 1
        if n > max_per_layer:
            out.append(Difference('more', tag, f'{n - max_per_layer} more feature differences'))
    return out


def format_report(diffs: list, a_label: str = 'A', b_label: str = 'B') -> str:
    """Readable report of :func:`diff_sessions` output."""
    if not diffs:
        return f'No differences between {a_label} and {b_label}.'
    lines = [f'{len(diffs)} difference(s) between {a_label} and {b_label}:']
    lines += ['  ' + str(d) for d in diffs]
    return '\n'.join(lines)


def compare_readers(a, b, tol: float = 1e-6) -> dict:
    """Compare two sessions of the same project value by value, grouped for a short report.

    Returns ``{'layers': [text], 'objects': n, 'coords': {...}, 'labels': {...},
    'columns': {name: {...}}}`` where each group has ``count`` and one
    ``example``. Column groups also count the two patterns seen in practice:
    ``empty`` (None on one side, empty text on the other) and ``scaled``
    (one number is the other without its decimal point, i.e. a decimal read
    with the wrong regional settings).
    """
    out = {'layers': [], 'objects': 0, 'coords': {'count': 0, 'layers': set(), 'example': None},
           'labels': {'count': 0, 'layers': set(), 'example': None}, 'columns': {}}
    if len(a.layers) != len(b.layers):
        out['layers'].append(f'layer count {len(a.layers)} != {len(b.layers)}')
    if a.map_epsg != b.map_epsg:
        out['layers'].append(f'map EPSG {a.map_epsg} != {b.map_epsg}')
    for la, lb in zip(a.layers, b.layers):
        for what, x, y in (('name', la.source_name, lb.source_name), ('type', la.geom_type, lb.geom_type),
                           ('object count', la.count, lb.count), ('attribute rows', la.db_rows, lb.db_rows),
                           ('columns', [(c.name, c.dotnet_type) for c in la.columns],
                            [(c.name, c.dotnet_type) for c in lb.columns])):
            if x != y:
                out['layers'].append(f'[{la.name}] {what}: {x!r} != {y!r}')
        if la.count != lb.count:
            continue
        fa, fb = a.features(la.index), b.features(lb.index)
        out['objects'] += len(fa)
        for i, (x, y) in enumerate(zip(fa, fb)):
            if not _coords_equal(x.coords, y.coords, tol):
                g = out['coords']
                g['count'] += 1
                g['layers'].add(la.name)
                g['example'] = g['example'] or (la.name, i, x.coords[:2], y.coords[:2], len(x.coords), len(y.coords))
            if x.label != y.label:
                g = out['labels']
                g['count'] += 1
                g['layers'].add(la.name)
                g['example'] = g['example'] or (la.name, i, x.label, y.label)
            for k in list(x.attrs) + [k for k in y.attrs if k not in x.attrs]:
                va, vb = x.attrs.get(k), y.attrs.get(k)
                if _close(va, vb, tol) if (va is not None and vb is not None) else va == vb:
                    continue
                c = out['columns'].setdefault(k, {'count': 0, 'empty': 0, 'scaled': 0, 'example': None, 'other': None})
                c['count'] += 1
                if {va, vb} == {None, ''}:
                    c['empty'] += 1
                elif _decimal_point_lost(va, vb) or _decimal_point_lost(vb, va):
                    c['scaled'] += 1
                    c['example'] = c['example'] or (la.name, i, va, vb)
                else:
                    c['other'] = c['other'] or (la.name, i, va, vb)
    return out


def _decimal_point_lost(big, small) -> bool:
    """True when ``big`` is ``small`` with its decimal point dropped (8.25 -> 825)."""
    if isinstance(big, bool) or isinstance(small, bool):
        return False
    if not isinstance(big, (int, float)) or not isinstance(small, (int, float)):
        return False
    digits = repr(float(small)).replace('.', '').replace('-', '').lstrip('0')
    return digits.rstrip('0') == repr(float(big)).replace('.', '').replace('-', '').lstrip('0').rstrip('0') \
        and abs(big) > abs(small)


def format_comparison(c: dict, a_label: str, b_label: str) -> tuple:
    """(lines, number of real differences) for :func:`compare_readers` output."""
    L, bad = [], 0
    if c['layers']:
        bad += len(c['layers'])
        L.append(f'Layers: {len(c["layers"])} difference(s):')
        L += ['  ' + t for t in c['layers'][:15]]
        if len(c['layers']) > 15:
            L.append(f'  ... and {len(c["layers"]) - 15} more')
    else:
        L.append('Layers: names, order, types, object counts, attribute rows and columns all match.')
    g = c['coords']
    if g['count']:
        bad += g['count']
        n, i, x, y, nx, ny = g['example']
        L.append(f'Coordinates: {g["count"]} of {c["objects"]} objects differ, in {len(g["layers"])} layer(s) '
                 f'({", ".join(sorted(g["layers"])[:5])}).')
        L.append(f'  e.g. [{n}] object {i}: {a_label} {nx} points {x} | {b_label} {ny} points {y}')
    else:
        L.append(f'Coordinates: all {c["objects"]} objects match.')
    g = c['labels']
    if g['count']:
        bad += g['count']
        n, i, x, y = g['example']
        L.append(f'Labels: {g["count"]} differ, in {len(g["layers"])} layer(s). e.g. [{n}] object {i}: '
                 f'{a_label} {x!r} | {b_label} {y!r}')
    else:
        L.append('Labels: all match.')
    if not c['columns']:
        L.append('Attribute values: all match.')
    for col, g in sorted(c['columns'].items()):
        rest = g['count'] - g['empty'] - g['scaled']
        parts = []
        if g['empty']:
            parts.append(f'{g["empty"]} empty cell vs no value')
        if g['scaled']:
            n, i, x, y = g['example']
            parts.append(f'{g["scaled"]} decimal point lost by one reader (e.g. [{n}] object {i}: '
                         f'{a_label} {x!r} | {b_label} {y!r})')
        if rest:
            n, i, x, y = g['other']
            parts.append(f'{rest} other (e.g. [{n}] object {i}: {a_label} {x!r} | {b_label} {y!r})')
        bad += g['count']
        L.append(f'Attribute column {col!r}: {g["count"]} values differ: ' + '; '.join(parts))
    return L, bad
