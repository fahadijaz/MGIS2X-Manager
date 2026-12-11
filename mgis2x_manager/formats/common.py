"""Shared feature preparation for all writers."""
from __future__ import annotations


def iter_writable(features, geom_type: str, transformer=None):
    """Yield ``(coords, attrs, label)`` for every writable feature.

    Skips features without coordinates, polygons with fewer than 3 points
    and lines with fewer than 2. Reprojects when ``transformer`` is given
    and closes polygon rings. Never mutates the input features.
    """
    for f in features:
        coords = list(f.coords)
        if not coords:
            continue
        if transformer is not None:
            coords = [tuple(transformer.transform(x, y)) for (x, y) in coords]
        if geom_type == 'polygon':
            if len(coords) < 3:
                continue
            if coords[0] != coords[-1]:
                coords.append(coords[0])
        elif geom_type == 'polyline':
            if len(coords) < 2:
                continue
        yield coords, dict(f.attrs), f.label
