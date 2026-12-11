"""Field outlines: one polygon around all plots of a layer.

Computed in the layer's projected CRS (metres), before any reprojection,
so a rectangle stays a true rectangle on the ground.

- ``corners``: minimum-area rotated rectangle around every vertex (convex
  hull + rotating calipers). Gives the 4 field corners of a rectangular
  plot layout, whatever its rotation.
- ``hull``: the convex hull, for fields that are not rectangular.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

METHODS = ('corners', 'hull')


def polygon_area(pts) -> float:
    """Absolute area of a ring (closed or not), shoelace formula."""
    n = len(pts)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def convex_hull(points) -> list:
    """Convex hull, counter-clockwise, no repeated first point (monotone chain)."""
    pts = sorted(set((float(x), float(y)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def min_area_rectangle(points) -> list:
    """The 4 corners (counter-clockwise) of the minimum-area enclosing rectangle.

    One side of the optimal rectangle is collinear with a hull edge, so
    each edge direction is tried. Returns the hull itself when it has fewer
    than 3 points (degenerate input).
    """
    hull = convex_hull(points)
    if len(hull) < 3:
        return hull
    best = None
    n = len(hull)
    for i in range(n):
        x1, y1 = hull[i]
        x2, y2 = hull[(i + 1) % n]
        ang = math.atan2(y2 - y1, x2 - x1)
        c, s = math.cos(ang), math.sin(ang)
        # coordinates in the frame of this edge
        us = [x * c + y * s for x, y in hull]
        vs = [-x * s + y * c for x, y in hull]
        umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
        area = (umax - umin) * (vmax - vmin)
        if best is None or area < best[0] - 1e-12:
            best = (area, c, s, umin, umax, vmin, vmax)
    _, c, s, umin, umax, vmin, vmax = best
    back = lambda u, v: (u * c - v * s, u * s + v * c)  # noqa: E731
    return [back(umin, vmin), back(umax, vmin), back(umax, vmax), back(umin, vmax)]


@dataclass
class Outline:
    corners: list                      # ring without the closing point, source CRS
    method: str
    plot_count: int
    outline_area: float                # source CRS units squared (m² for projected CRSs)
    plot_area: float
    flags: list = field(default_factory=list)

    @property
    def ratio(self):
        return self.outline_area / self.plot_area if self.plot_area > 0 else None

    @property
    def area_ha(self) -> float:
        return self.outline_area / 10000.0


def field_outline(features, method: str = 'corners', fit_ratio: float = 1.5):
    """Outline of a polygon layer's plots, or None when there is nothing to outline.

    ``fit_ratio``: flag the outline when its area exceeds this multiple of
    the summed plot area (stray plots, or a non-rectangular field that
    should use 'hull').
    """
    if method not in METHODS:
        raise ValueError(f'unknown outline method {method!r}')
    pts, plot_area, n = [], 0.0, 0
    for f in features:
        if len(f.coords) >= 3:
            pts.extend(f.coords)
            plot_area += polygon_area(f.coords)
            n += 1
    if n == 0:
        return None
    ring = min_area_rectangle(pts) if method == 'corners' else convex_hull(pts)
    if len(ring) < 3:
        return None
    o = Outline(corners=ring, method=method, plot_count=n, outline_area=polygon_area(ring),
                plot_area=plot_area)
    if o.ratio is not None and o.ratio > fit_ratio:
        o.flags.append(f'outline is {o.ratio:.1f}x the plot area: check for stray plots'
                       + (' or use the hull method' if method == 'corners' else ''))
    return o
