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
