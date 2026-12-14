"""Placing a built experiment on the map.

A built experiment is a template: an axis-aligned grid with its bottom-left
plot corner at its origin. Placing it means choosing where one of its four
corners goes and how far the grid is turned around that corner.

Angles are degrees counter-clockwise; at 0 the rows run west to east and
the row numbers grow northwards. Corners are named as seen before turning:
``bl`` (row 1, column 1), ``br``, ``tr``, ``tl``. Coordinates are in the
map's projected system (metres), so shapes keep their size.

- :func:`place`: a corner to a point, turned by an angle.
- :func:`pivot`: turn a placed experiment around one of its corners.
- :func:`align_to_line`: lay one edge along a drawn line.
- :func:`align_to_two_lines`: put a corner where two drawn lines meet, with
  the edges along them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .experiment import Experiment, ExperimentError, grid_size, rotate, translate

CORNERS = ('bl', 'br', 'tr', 'tl')
#: Edge -> (corner it starts at, corner it ends at), counter-clockwise.
EDGES = {'bottom': ('bl', 'br'), 'right': ('br', 'tr'),
         'top': ('tr', 'tl'), 'left': ('tl', 'bl')}


@dataclass
class Alignment:
    """Result of an alignment: the placed experiment and how it was fitted."""
    experiment: Experiment
    corner: str
    position: tuple
    angle: float
    skew: float = 0.0     # two lines: how far they are from a right angle, degrees


def corners(exp: Experiment) -> dict:
    """Map positions of the four corners of the plot grid."""
    w, h = grid_size(exp)
    a = math.radians(exp.angle)
    ca, sa = math.cos(a), math.sin(a)
    ox, oy = exp.origin
    local = {'bl': (0.0, 0.0), 'br': (w, 0.0), 'tr': (w, h), 'tl': (0.0, h)}
    return {k: (ox + x * ca - y * sa, oy + x * sa + y * ca)
            for k, (x, y) in local.items()}


def _check_corner(corner: str) -> None:
    if corner not in CORNERS:
        raise ExperimentError(f'Unknown corner "{corner}".')


def place(exp: Experiment, position, angle: float = 0.0,
          corner: str = 'bl') -> Experiment:
    """``exp`` with ``corner`` at ``position``, turned to ``angle``.

    Works on a fresh or an already placed experiment: the result's angle is
    ``angle``, not added to an earlier one.
    """
    _check_corner(corner)
    turned = rotate(exp, angle - exp.angle)
    cx, cy = corners(turned)[corner]
    return translate(turned, position[0] - cx, position[1] - cy)


def pivot(exp: Experiment, corner: str, by: float) -> Experiment:
    """Turn a placed experiment by ``by`` degrees around one of its corners."""
    _check_corner(corner)
    return rotate(exp, by, pivot=corners(exp)[corner])


def bearing(a, b) -> float:
    """Direction from ``a`` to ``b`` in degrees counter-clockwise from east."""
    if a[0] == b[0] and a[1] == b[1]:
        raise ExperimentError('The line has no length.')
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def project(point, a, b) -> tuple:
    """The point on the endless line through ``a`` and ``b`` nearest to ``point``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    if d2 == 0:
        raise ExperimentError('The line has no length.')
    t = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / d2
    return (a[0] + t * dx, a[1] + t * dy)


def _norm(angle: float) -> float:
    """Angle in (-180, 180]."""
    angle = math.fmod(angle, 360.0)
    if angle > 180.0:
        angle -= 360.0
    elif angle <= -180.0:
        angle += 360.0
    return angle


def _edge_angle(edge: str) -> float:
    """Direction of an edge (start corner to end corner) before turning."""
    return {'bottom': 0.0, 'right': 90.0, 'top': 180.0, 'left': 270.0}[edge]


def align_to_line(exp: Experiment, line, edge: str = 'bottom', start=None,
                  offset: float = 0.0, flip: bool = False) -> Alignment:
    """Lay ``edge`` of the grid along a drawn line.

    ``line`` is two points; its direction is first to second point and the
    edge runs the same way (``flip`` reverses it, which puts the grid on the
    other side of the line). The edge's start corner goes to the point on
    the line nearest to ``start`` (default: the line's first point), moved
    ``offset`` metres sideways into the grid's side, e.g. to leave a border.
    """
    if edge not in EDGES:
        raise ExperimentError(f'Unknown edge "{edge}".')
    a, b = (line[1], line[0]) if flip else (line[0], line[1])
    direction = bearing(a, b)
    angle = _norm(direction - _edge_angle(edge))
    corner = EDGES[edge][0]
    px, py = project(start if start is not None else a, a, b)
    if offset:
        # the grid lies to the left of a counter-clockwise edge
        n = math.radians(direction + 90.0)
        px, py = px + offset * math.cos(n), py + offset * math.sin(n)
    placed = place(exp, (px, py), angle, corner)
    return Alignment(placed, corner, (px, py), angle)


def intersection(line1, line2) -> tuple:
    """Where two endless lines cross."""
    (x1, y1), (x2, y2) = line1
    (x3, y3), (x4, y4) = line2
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-12:
        raise ExperimentError('The two lines are parallel; they never meet.')
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def align_to_two_lines(exp: Experiment, line1, line2, toward=None) -> Alignment:
    """Put a corner where two lines meet, with the grid's edges along them.

    The grid's rows run along ``line1``; ``line2`` fixes the corner and the
    side. The grid is laid into the quarter that holds ``toward`` (default:
    the far ends of both lines, taken from the crossing). When the lines
    are not at a right angle the grid follows ``line1`` exactly and
    ``skew`` says how many degrees ``line2`` is off.
    """
    cross = intersection(line1, line2)

    def away(line):
        far = max(line, key=lambda p: math.hypot(p[0] - cross[0], p[1] - cross[1]))
        return bearing(cross, far)

    d1, d2 = away(line1), away(line2)
    if toward is not None:
        want = bearing(cross, toward)
        for cand1 in (d1, d1 + 180.0):
            for cand2 in (d2, d2 + 180.0):
                lo, span = cand1, _norm(cand2 - cand1)
                rel = _norm(want - lo)
                if (span > 0 and 0 <= rel <= span) or (span < 0 and span <= rel <= 0):
                    d1, d2 = cand1, cand2
    turn = _norm(d2 - d1)          # line2 is to the left (+) or right (-) of line1
    if turn >= 0:                  # rows run along d1, columns grow to the left
        angle, corner = _norm(d1), 'bl'
    else:                          # line2 to the right: the top-left corner meets it
        angle, corner = _norm(d1), 'tl'
    placed = place(exp, cross, angle, corner)
    return Alignment(placed, corner, cross, angle, skew=abs(abs(turn) - 90.0))
