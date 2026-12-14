"""Experiment builder: a plot grid and its guidance lines from a pattern.

Reproduces what MiniGIS's "Editor parcel experiment" produces, as plain
data: one rectangle per plot with its attribute row, and a line layer with
AB lines for ways and alleys, optional maintenance lines and, for a spray
(irrigation) experiment, the lane with its points.

Terms follow MiniGIS: a *parcel* is a plot, a *way* is the gap between rows
and a *base* is the gap between columns. All lengths are metres. The grid
is built axis-aligned from its bottom-left corner ``origin``; row 1 is the
bottom row and column 1 the left column. Rotating and placing the result
is a separate step.

Nothing here imports the UI or a file format, so it runs anywhere.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Optional

from ..model import Column, Feature

# Layer roles as MiniGIS stores them (cLayer.user_property).
ROLE_PARCEL_LINES = 1
ROLE_PARCEL_EXPERIMENT = 2
ROLE_IRRIGATION_EXPERIMENT = 4

# Colours as (red, green, blue).
COLOR_PARCEL = (179, 221, 188)
COLOR_IRRIGATION = (173, 216, 230)
COLOR_LINE = (0, 0, 255)
COLOR_MAINTENANCE = (30, 144, 255)

# Limits of the MiniGIS dialog; validate() enforces them.
MAX_ROWS = 1000
MAX_COLS = 1000
MIN_PARCEL_SIZE = 0.1
MAX_PARCEL_SIZE = 2000.0
MAX_GAP = 100.0
MAX_MACHINE_WIDTH = 1000.0
MAX_SECTIONS = 100

LINE_WAY = 'way'
LINE_BASE = 'base'
LINE_MAINTENANCE_WAY = 'maintenance_way'
LINE_MAINTENANCE_BASE = 'maintenance_base'

PARCEL_COLUMNS = (
    Column('||', 'System.Int32'), Column('ROW', 'System.Int32'),
    Column('COL', 'System.Int32'), Column('DATE', 'System.String'),
    Column('TIME', 'System.String'), Column('ID', 'System.Int32'),
    Column('NAME', 'System.String'), Column('AREA', 'System.Double'),
)
IRRIGATION_COLUMNS = PARCEL_COLUMNS + (
    Column('CROP', 'System.String'), Column('ACTUAL', 'System.String'),
    Column('TARGET', 'System.String'), Column('ACTIVE', 'System.Boolean'),
)
LINE_COLUMNS = (
    Column('||', 'System.Int32'), Column('DATE', 'System.String'),
    Column('TIME', 'System.String'), Column('ID', 'System.Int32'),
    Column('NAME', 'System.String'), Column('LENGTH', 'System.Double'),
)


class ExperimentError(ValueError):
    """A pattern that cannot be built; the message is for the user."""


@dataclass
class CountAndValue:
    """``count`` times ``value`` in a value pattern."""
    count: int
    value: float
    active: bool = True


@dataclass
class ValuesPattern:
    """A named, repeating sequence of widths or lengths.

    ``special_value`` is only used for way widths ("custom first way
    width"): it moves the start of the AB lines and changes no plot.
    """
    name: str = ''
    counts_and_values: list = field(default_factory=list)
    special_value_active: bool = False
    special_value: float = 0.0

    def expand(self, n: int) -> list:
        """The first ``n`` values of the sequence, repeated as needed."""
        seq = []
        for cv in self.counts_and_values:
            seq.extend([float(cv.value)] * max(0, int(cv.count)))
        if not seq:
            raise ExperimentError(f'Pattern "{self.name}" has no values.')
        return [seq[i % len(seq)] for i in range(n)]


@dataclass
class MachinePattern:
    name: str = ''
    working_width: float = 1.0
    section_count: int = 1


@dataclass
class ExperimentPattern:
    """Every setting of one experiment (MiniGIS ExperimentPattern, fields 1-25)."""
    name: str = 'Default'
    advanced_mode: bool = False
    rows: int = 10
    cols: int = 5
    use_parcel_width_pattern: bool = False
    parcel_width: float = 5.0
    parcel_width_pattern: Optional[ValuesPattern] = None
    use_parcel_length_pattern: bool = False
    parcel_length: float = 5.0
    parcel_length_pattern: Optional[ValuesPattern] = None
    use_way_width_pattern: bool = False
    way_width: float = 2.5
    way_width_pattern: Optional[ValuesPattern] = None
    use_base_width_pattern: bool = False
    base_width: float = 0.0
    base_width_pattern: Optional[ValuesPattern] = None
    irrigation_experiment: bool = False
    irrigation_pre_bed_start: float = 0.0
    irrigation_pre_bed_end: float = 0.0
    irrigation_distance_to_swath: float = 0.0
    use_machine_pattern: bool = False
    machine_pattern: Optional[MachinePattern] = None
    maintenance_ways: bool = False
    maintenance_ways_distance_to_parcels: float = 0.0
    maintenance_ways_allow_in_parcels: bool = False

    @property
    def machine(self) -> Optional[MachinePattern]:
        """The machine in effect, or None."""
        return self.machine_pattern if self.use_machine_pattern else None


@dataclass
class Overrides:
    """Dimension lists taken from an import; a given list wins over the pattern.

    ``parcel_lengths`` and ``way_widths`` hold one value per row (a spare
    last value is added when missing); ``parcel_widths`` and ``base_widths``
    one per column.
    """
    parcel_widths: Optional[list] = None
    parcel_lengths: Optional[list] = None
    way_widths: Optional[list] = None
    base_widths: Optional[list] = None


@dataclass
class BuildOptions:
    """Things that are settings of the app, not of the pattern."""
    lines: bool = True            # False = the "Light" behaviour: plots only
    parcel_feature_id: int = 2100
    base_feature_id: int = 1101
    way_feature_id: int = 1102
    maintenance_base_feature_id: int = 1103
    maintenance_way_feature_id: int = 1104
    alley_name: str = 'Alley'
    way_name: str = 'Way'
    maintenance_name: str = 'Maintenance'
    date_format: str = '%d.%m.%Y'
    time_format: str = '%H:%M'
    now: Optional[datetime] = None


@dataclass
class Dimensions:
    """The four value lists a grid is built from."""
    parcel_widths: list   # one per column
    base_widths: list     # one per column (gap after that column)
    parcel_lengths: list  # one per row + 1
    way_widths: list      # one per row + 1 (gap after that row)


@dataclass
class Experiment:
    """A built experiment, ready to draw, export or store."""
    pattern: ExperimentPattern
    origin: tuple
    dimensions: Dimensions
    parcels: list = field(default_factory=list)     # polygon Features
    lines: list = field(default_factory=list)       # polyline Features
    points: list = field(default_factory=list)      # point Features (spray)
    parcel_columns: tuple = PARCEL_COLUMNS
    line_columns: tuple = LINE_COLUMNS
    parcel_role: int = ROLE_PARCEL_EXPERIMENT
    line_types: list = field(default_factory=list)  # one LINE_* per line
    point_widths: list = field(default_factory=list)
    parcel_color: tuple = COLOR_PARCEL
    angle: float = 0.0    # degrees counter-clockwise the grid has been turned

    @property
    def extent(self) -> tuple:
        """(min x, min y, max x, max y) of everything built."""
        xs, ys = [], []
        for f in self.parcels + self.lines:
            xs.extend(p[0] for p in f.coords)
            ys.extend(p[1] for p in f.coords)
        for f in self.points:
            xs.append(f.coords[0][0])
            ys.append(f.coords[0][1])
        return (min(xs), min(ys), max(xs), max(ys))


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def required_parcel_width(machine: MachinePattern) -> float:
    """Plot width a machine dictates in basic mode: width / sections, 2 decimals."""
    if machine.section_count < 1:
        raise ExperimentError('The section count must be at least 1.')
    return round(machine.working_width / machine.section_count, 2)


def machine_width_mismatch(pattern: ExperimentPattern) -> Optional[float]:
    """The width the plots must have, when the pattern's width does not fit.

    Only checked in basic mode with an active machine, as in MiniGIS. None
    means the width fits or the check does not apply.
    """
    machine = pattern.machine
    if machine is None or pattern.advanced_mode:
        return None
    need = required_parcel_width(machine)
    return None if abs(pattern.parcel_width - need) < 1e-9 else need


def validate(pattern: ExperimentPattern) -> list:
    """Problems that stop a build, as messages for the user. Empty = fine."""
    out = []

    def rng(label, value, lo, hi):
        if not (lo <= value <= hi) or math.isnan(value):
            out.append(f'{label} must be between {lo:g} and {hi:g}.')

    rng('Rows', pattern.rows, 1, MAX_ROWS)
    rng('Cols', pattern.cols, 1, MAX_COLS)
    if not (pattern.advanced_mode and pattern.use_parcel_width_pattern):
        rng('Parcel width', pattern.parcel_width, MIN_PARCEL_SIZE, MAX_PARCEL_SIZE)
    if not (pattern.advanced_mode and pattern.use_parcel_length_pattern):
        rng('Parcel length', pattern.parcel_length, MIN_PARCEL_SIZE, MAX_PARCEL_SIZE)
    if not pattern.use_way_width_pattern:
        rng('Way width', pattern.way_width, 0, MAX_GAP)
    if pattern.advanced_mode and not pattern.use_base_width_pattern:
        rng('Base width', pattern.base_width, 0, MAX_GAP)
    for used, pat, label in (
            (pattern.advanced_mode and pattern.use_parcel_width_pattern,
             pattern.parcel_width_pattern, 'parcel width'),
            (pattern.advanced_mode and pattern.use_parcel_length_pattern,
             pattern.parcel_length_pattern, 'parcel length'),
            (pattern.use_way_width_pattern, pattern.way_width_pattern, 'way width'),
            (pattern.advanced_mode and pattern.use_base_width_pattern,
             pattern.base_width_pattern, 'base width')):
        if not used:
            continue
        if pat is None:
            out.append(f'Choose a {label} pattern.')
        elif not any(cv.count > 0 for cv in pat.counts_and_values):
            out.append(f'The {label} pattern "{pat.name}" has no values.')
    if pattern.irrigation_experiment:
        rng('Pre-bed start', pattern.irrigation_pre_bed_start, 0, MAX_GAP)
        rng('Pre-bed end', pattern.irrigation_pre_bed_end, 0, MAX_GAP)
        rng('Distance to lane', pattern.irrigation_distance_to_swath, 0, MAX_GAP)
    if pattern.use_machine_pattern:
        if pattern.machine_pattern is None:
            out.append('Choose a machine.')
        else:
            rng('Machine width', pattern.machine_pattern.working_width,
                0.01, MAX_MACHINE_WIDTH)
            rng('Section count', pattern.machine_pattern.section_count, 1, MAX_SECTIONS)
    if pattern.maintenance_ways:
        rng('Distance to parcels', pattern.maintenance_ways_distance_to_parcels,
            0, MAX_GAP)
    return out


# ---------------------------------------------------------------------------
# Value lists
# ---------------------------------------------------------------------------

def _fit(values, n: int, label: str, spare: bool = False) -> list:
    vals = [float(v) for v in values]
    if spare and len(vals) == n - 1 and vals:   # per-row list without the spare
        vals.append(vals[0])
    if len(vals) < n:
        raise ExperimentError(f'{label}: {len(vals)} values given, {n} needed.')
    return vals[:n]


def dimensions(pattern: ExperimentPattern,
               overrides: Optional[Overrides] = None) -> Dimensions:
    """The four value lists for a pattern.

    Width, length and base patterns only count in advanced mode; a way
    width pattern counts in both modes; base widths are 0 in basic mode.
    """
    ov = overrides or Overrides()
    rows, cols, adv = pattern.rows, pattern.cols, pattern.advanced_mode

    def resolve(given, n, use_pattern, pat, fixed, label):
        if given:
            return _fit(given, n, label, spare=n == rows + 1 and label in (
                'Parcel length', 'Way width'))
        if use_pattern:
            if pat is None:
                raise ExperimentError(f'Choose a {label.lower()} pattern.')
            return pat.expand(n)
        return [float(fixed)] * n

    return Dimensions(
        parcel_widths=resolve(ov.parcel_widths, cols,
                              adv and pattern.use_parcel_width_pattern,
                              pattern.parcel_width_pattern, pattern.parcel_width,
                              'Parcel width'),
        base_widths=resolve(ov.base_widths, cols,
                            adv and pattern.use_base_width_pattern,
                            pattern.base_width_pattern,
                            pattern.base_width if adv else 0.0, 'Base width'),
        parcel_lengths=resolve(ov.parcel_lengths, rows + 1,
                               adv and pattern.use_parcel_length_pattern,
                               pattern.parcel_length_pattern, pattern.parcel_length,
                               'Parcel length'),
        way_widths=resolve(ov.way_widths, rows + 1, pattern.use_way_width_pattern,
                           pattern.way_width_pattern, pattern.way_width, 'Way width'),
    )


def row_edges(dims: Dimensions, rows: int, y0: float) -> list:
    """(bottom, top) of every row, bottom row first."""
    out, y = [], y0
    for r in range(rows):
        out.append((y, y + dims.parcel_lengths[r]))
        y += dims.parcel_lengths[r] + dims.way_widths[r]
    return out


def col_edges(dims: Dimensions, cols: int, x0: float) -> list:
    """(left, right) of every column, left column first."""
    out, x = [], x0
    for c in range(cols):
        out.append((x, x + dims.parcel_widths[c]))
        x += dims.parcel_widths[c] + dims.base_widths[c]
    return out


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def _ring_area(ring) -> float:
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def build(pattern: ExperimentPattern, origin=(0.0, 0.0),
          overrides: Optional[Overrides] = None,
          options: Optional[BuildOptions] = None) -> Experiment:
    """Build the plots and lines of ``pattern`` with its bottom-left at ``origin``."""
    opt = options or BuildOptions()
    problems = validate(pattern)
    if problems:
        raise ExperimentError(' '.join(problems))
    dims = dimensions(pattern, overrides)
    x0, y0 = float(origin[0]), float(origin[1])
    now = opt.now or datetime.now()
    date_text, time_text = now.strftime(opt.date_format), now.strftime(opt.time_format)
    irrigation = pattern.irrigation_experiment

    exp = Experiment(
        pattern=replace(pattern), origin=(x0, y0), dimensions=dims,
        parcel_columns=IRRIGATION_COLUMNS if irrigation else PARCEL_COLUMNS,
        parcel_role=(ROLE_IRRIGATION_EXPERIMENT if irrigation
                     else ROLE_PARCEL_EXPERIMENT),
        parcel_color=COLOR_IRRIGATION if irrigation else COLOR_PARCEL)

    rows_y = row_edges(dims, pattern.rows, y0)
    cols_x = col_edges(dims, pattern.cols, x0)
    number = 0
    for r, (bottom, top) in enumerate(rows_y):
        for c, (left, right) in enumerate(cols_x):
            number += 1
            ring = [(left, top), (right, top), (right, bottom), (left, bottom),
                    (left, top)]
            attrs = {'||': number, 'ROW': r + 1, 'COL': c + 1, 'DATE': date_text,
                     'TIME': time_text, 'ID': opt.parcel_feature_id, 'NAME': None,
                     'AREA': round(_ring_area(ring), 2)}
            if irrigation:
                attrs.update({'CROP': None, 'ACTUAL': None, 'TARGET': None,
                              'ACTIVE': True})
            exp.parcels.append(Feature('polygon', ring, attrs))
        if irrigation and opt.lines:
            lane_x = x0 - pattern.irrigation_distance_to_swath
            _add_point(exp, lane_x, bottom, 2)
            _add_point(exp, lane_x, top, 2)

    if opt.lines:
        adder = _LineAdder(exp, opt, date_text, time_text)
        if irrigation:
            _irrigation_lines(exp, adder, opt, rows_y, cols_x)
        else:
            _parcel_lines(exp, adder, opt, rows_y, cols_x)
        if pattern.maintenance_ways:
            _maintenance_lines(exp, adder, opt, rows_y, cols_x)
    return exp


def _add_point(exp: Experiment, x: float, y: float, width: int, first=False):
    feat = Feature('point', [(x, y)])
    if first:
        exp.points.insert(0, feat)
        exp.point_widths.insert(0, width)
    else:
        exp.points.append(feat)
        exp.point_widths.append(width)


class _LineAdder:
    def __init__(self, exp, opt, date_text, time_text):
        self.exp, self.opt = exp, opt
        self.date_text, self.time_text = date_text, time_text
        self.ids = {LINE_WAY: opt.way_feature_id, LINE_BASE: opt.base_feature_id,
                    LINE_MAINTENANCE_WAY: opt.maintenance_way_feature_id,
                    LINE_MAINTENANCE_BASE: opt.maintenance_base_feature_id}

    def __call__(self, a, b, name, line_type):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length <= 0.0:
            return
        attrs = {'||': len(self.exp.lines) + 1, 'DATE': self.date_text,
                 'TIME': self.time_text, 'ID': self.ids[line_type], 'NAME': name,
                 'LENGTH': float(round(length))}
        self.exp.lines.append(Feature('polyline', [tuple(a), tuple(b)], attrs))
        self.exp.line_types.append(line_type)


def _parcel_lines(exp, add, opt, rows_y, cols_x):
    """Master lines, one way line per gap and the alley lines."""
    pat, dims = exp.pattern, exp.dimensions
    x0, y0 = exp.origin
    rows, cols = pat.rows, pat.cols
    machine = pat.machine
    width = machine.working_width if machine else 1.0
    sections = machine.section_count if machine else 1
    way = pat.way_width_pattern if pat.use_way_width_pattern else None
    first_way = (way.special_value if way is not None and way.special_value_active
                 else dims.way_widths[0])

    ax = x0 + 0.5 * (width if machine else dims.parcel_widths[0])
    ay = y0 - 0.5 * first_way
    total_w = sum(dims.parcel_widths[:cols]) + sum(dims.base_widths[:cols])
    rest = cols % sections
    if rest:
        tail = sum(dims.parcel_widths[cols - rest:cols]) + \
            sum(dims.base_widths[cols - rest:cols])
        right = x0 + 0.5 * width + total_w - tail
    else:
        right = x0 + total_w
    top = y0 + sum(dims.parcel_lengths[:rows]) + sum(dims.way_widths[:rows])

    add((ax, ay), (ax, top), opt.alley_name, LINE_BASE)
    add((ax, ay), (right, ay), opt.way_name, LINE_WAY)

    digits = len(str(rows))
    for n in range(rows + 1):
        if n == 0:
            y = ay
        else:                       # centre of the gap above row n
            y = rows_y[n - 1][1] + dims.way_widths[n - 1] / 2.0
        add((ax, y), (right, y), f'{opt.way_name} {n:0{digits}d}', LINE_WAY)

    digits = len(str(cols))
    for c, (left, _right) in enumerate(cols_x):
        if machine is None:
            x = left + 0.5 * dims.parcel_widths[c]
            add((x, ay), (x, top), f'{opt.alley_name} {c:0{digits}d}', LINE_BASE)
        elif sections > 1:
            if c % sections == 0:
                x = left + 0.5 * width
                add((x, ay), (x, top), f'{opt.alley_name} {c:0{digits}d}', LINE_BASE)
        else:
            for k in range(int(dims.parcel_widths[c] / width)):
                x = left + k * width + 0.5 * width
                add((x, ay), (x, top), f'{opt.alley_name} {c:0{digits}d}-{k}',
                    LINE_BASE)


def _irrigation_lines(exp, add, opt, rows_y, cols_x):
    """The lane of a spray experiment: two master lines and the lane's end points."""
    pat, dims = exp.pattern, exp.dimensions
    x0, y0 = exp.origin
    rows, cols = pat.rows, pat.cols
    ax = x0 - pat.irrigation_distance_to_swath
    ay = y0 - pat.irrigation_pre_bed_start
    right = x0 + sum(dims.parcel_widths[:cols]) + sum(dims.base_widths[:cols])
    ways = sum(dims.way_widths[:rows - 1]) + \
        max(dims.way_widths[rows - 1], pat.irrigation_pre_bed_end)
    top = y0 + sum(dims.parcel_lengths[:rows]) + ways
    _add_point(exp, ax, ay, 0, first=True)
    _add_point(exp, ax, top, 0)
    add((ax, ay), (ax, top), opt.alley_name, LINE_BASE)
    add((ax, ay), (right, ay), opt.way_name, LINE_WAY)


def _maintenance_lines(exp, add, opt, rows_y, cols_x):
    """A line at distance D outside every row and column edge.

    A line between two rows or columns is kept only when the gap there is
    at least D, or lines inside plots are allowed. The four outer lines are
    always kept.
    """
    pat, dims = exp.pattern, exp.dimensions
    rows, cols = pat.rows, pat.cols
    d = pat.maintenance_ways_distance_to_parcels
    allow = pat.maintenance_ways_allow_in_parcels
    x_lo, x_hi = cols_x[0][0] - d, cols_x[-1][1] + d
    y_lo, y_hi = rows_y[0][0] - d, rows_y[-1][1] + d
    way = f'{opt.maintenance_name}_{opt.way_name}'
    alley = f'{opt.maintenance_name}_{opt.alley_name}'
    for r, (bottom, top) in enumerate(rows_y):
        if allow or r == 0 or dims.way_widths[r - 1] >= d:
            add((x_lo, bottom - d), (x_hi, bottom - d), f'{way} {r * 2}',
                LINE_MAINTENANCE_WAY)
        if allow or r == rows - 1 or dims.way_widths[r] >= d:
            add((x_lo, top + d), (x_hi, top + d), f'{way} {r * 2 + 1}',
                LINE_MAINTENANCE_WAY)
    for c, (left, right) in enumerate(cols_x):
        if allow or c == 0 or dims.base_widths[c - 1] >= d:
            add((left - d, y_lo), (left - d, y_hi), f'{alley} {c * 2}',
                LINE_MAINTENANCE_BASE)
        if allow or c == cols - 1 or dims.base_widths[c] >= d:
            add((right + d, y_lo), (right + d, y_hi), f'{alley} {c * 2 + 1}',
                LINE_MAINTENANCE_BASE)


# ---------------------------------------------------------------------------
# Placing
# ---------------------------------------------------------------------------

def rotate(exp: Experiment, angle_deg: float, pivot=None) -> Experiment:
    """A copy turned counter-clockwise by ``angle_deg`` around ``pivot``.

    The pivot defaults to the grid's origin (bottom-left plot corner).
    Attributes are kept; plot areas and line lengths do not change.
    """
    px, py = pivot if pivot is not None else exp.origin
    ca, sa = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))

    def turn(p):
        dx, dy = p[0] - px, p[1] - py
        return (px + dx * ca - dy * sa, py + dx * sa + dy * ca)

    def moved(feats):
        return [replace(f, coords=[turn(p) for p in f.coords], attrs=dict(f.attrs))
                for f in feats]

    return replace(exp, parcels=moved(exp.parcels), lines=moved(exp.lines),
                   points=moved(exp.points), line_types=list(exp.line_types),
                   point_widths=list(exp.point_widths), origin=turn(exp.origin),
                   angle=exp.angle + angle_deg)


def translate(exp: Experiment, dx: float, dy: float) -> Experiment:
    """A copy moved by (dx, dy)."""
    def moved(feats):
        return [replace(f, coords=[(p[0] + dx, p[1] + dy) for p in f.coords],
                        attrs=dict(f.attrs)) for f in feats]

    return replace(exp, parcels=moved(exp.parcels), lines=moved(exp.lines),
                   points=moved(exp.points), line_types=list(exp.line_types),
                   point_widths=list(exp.point_widths),
                   origin=(exp.origin[0] + dx, exp.origin[1] + dy))


def grid_size(exp: Experiment) -> tuple:
    """(width, height) of the plot grid itself, without lines, before turning."""
    d, p = exp.dimensions, exp.pattern
    width = sum(d.parcel_widths[:p.cols]) + sum(d.base_widths[:p.cols - 1])
    height = sum(d.parcel_lengths[:p.rows]) + sum(d.way_widths[:p.rows - 1])
    return (width, height)


# ---------------------------------------------------------------------------
# Sizes as text
# ---------------------------------------------------------------------------

def _to_number(text: str) -> float:
    try:
        return float(text.replace(',', '.'))
    except ValueError:
        raise ExperimentError(f'"{text}" is not a number.') from None


def values_from_text(text: str, name: str = ''):
    """A size typed by the user: one number, or a repeating sequence.

    ``"1.5"`` or ``"1,5"`` is a fixed size (returned as a float). Several
    values separated by spaces or semicolons are a pattern that repeats:
    ``"8 4"`` alternates 8 and 4, ``"3x1.5 6"`` is three times 1.5 then 6
    (returned as a :class:`ValuesPattern`). A comma is always a decimal
    comma, never a separator.
    """
    parts = [p for p in (text or '').replace(';', ' ').split() if p]
    if not parts:
        raise ExperimentError('Type a size in metres.')
    pairs = []
    for part in parts:
        count, value = '1', part
        low = part.lower()
        if 'x' in low:
            count, value = low.split('x', 1)
        try:
            n = int(count)
        except ValueError:
            raise ExperimentError(f'"{part}": write a repeat as 3x1.5.') from None
        if n < 1:
            raise ExperimentError(f'"{part}": the count must be at least 1.')
        v = _to_number(value)
        if v < 0:
            raise ExperimentError(f'"{part}": sizes cannot be negative.')
        pairs.append(CountAndValue(n, v))
    if len(pairs) == 1 and pairs[0].count == 1:
        return pairs[0].value
    return ValuesPattern(name or values_to_text(ValuesPattern('', pairs)), pairs)


def values_to_text(value) -> str:
    """The text form of a fixed size or a :class:`ValuesPattern`."""
    def num(v):
        return f'{v:g}'
    if isinstance(value, ValuesPattern):
        return ' '.join(num(cv.value) if cv.count == 1 else f'{cv.count}x{num(cv.value)}'
                        for cv in value.counts_and_values)
    return num(float(value))
