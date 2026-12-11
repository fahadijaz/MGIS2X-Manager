"""Fit layer geometry into a small preview box (screen coordinates)."""
from __future__ import annotations


def bounds(features):
    """(minx, miny, maxx, maxy) over all coordinates, or None."""
    xs, ys = [], []
    for f in features:
        for x, y in f.coords:
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def sketch(features, width: float, height: float, pad: float = 8, max_features: int = 2000):
    """Shapes to draw, scaled into ``width`` x ``height`` with y pointing down.

    Returns a list of (kind, [(x, y), ...]) with kind 'polygon', 'polyline'
    or 'point', keeping the aspect ratio. At most ``max_features`` shapes.
    """
    b = bounds(features[:max_features])
    if b is None:
        return []
    minx, miny, maxx, maxy = b
    w = max(maxx - minx, 1e-9)
    h = max(maxy - miny, 1e-9)
    scale = min((width - 2 * pad) / w, (height - 2 * pad) / h)
    ox = pad + ((width - 2 * pad) - w * scale) / 2
    oy = pad + ((height - 2 * pad) - h * scale) / 2
    out = []
    for f in features[:max_features]:
        if not f.coords:
            continue
        pts = [(ox + (x - minx) * scale, oy + (maxy - y) * scale) for x, y in f.coords]
        out.append((f.geom_type if f.geom_type in ('polygon', 'polyline') else 'point', pts))
    return out
