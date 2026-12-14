"""Plot data for the experiment builder, from the clipboard or a text file.

Two ways of matching data to plots, as in MiniGIS:

- ``clipboard``: a block of cells copied from a spreadsheet. The block is
  the field seen from above: its top line is the top row of the experiment.
  Each cell is the plot's name; an empty cell means "no plot here".
- ``row_col``: a delimited file with one line per plot and a row and a
  column number. Every other column becomes a text attribute of the plot.
  Plots that the file does not mention are removed. The file can also carry
  the plot widths, plot lengths, way widths and base widths.

``read_clipboard`` / ``read_table`` turn text into :class:`ImportData`;
``apply`` puts it onto a built experiment. No UI and no file access here.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional

from ..model import Column
from .experiment import Experiment, ExperimentError, Overrides

CLIPBOARD = 'clipboard'
ROW_COL = 'row_col'

#: Factor from the file's length unit to metres.
UNITS = {'km': 1000.0, 'm': 1.0, 'dm': 0.1, 'cm': 0.01, 'mm': 0.001}


@dataclass
class ImportPattern:
    """How to read one kind of file. Column positions count from 0.

    A column can be given by header text (``*_name``, needs ``has_header``)
    or by position (``*_index``); a name wins. ``columns`` renames source
    columns: header text (or position, as text) -> attribute name.
    """
    name: str = ''
    read_only: bool = False
    file_extension: str = '.csv'
    separator: str = ';'
    decimal_separator: str = '.'
    has_header: bool = False
    assignment: str = ROW_COL
    row_name: str = ''
    col_name: str = ''
    row_index: int = -1
    col_index: int = -1
    has_experiment_values: bool = False
    length_unit: str = 'm'
    parcel_width_name: str = ''
    parcel_length_name: str = ''
    way_width_name: str = ''
    base_width_name: str = ''
    parcel_width_index: int = -1
    parcel_length_index: int = -1
    way_width_index: int = -1
    base_width_index: int = -1
    columns: dict = field(default_factory=dict)


def builtin_patterns() -> list:
    """The import patterns MiniGIS ships with."""
    return [
        ImportPattern('Clipboard', read_only=True, file_extension='',
                      assignment=CLIPBOARD),
        ImportPattern('Schlingmann', read_only=True, file_extension='.txt',
                      has_header=True, row_index=1, col_index=0),
        ImportPattern('Haldrup', read_only=True, has_header=True,
                      row_index=1, col_index=0),
        ImportPattern('piaf', read_only=True, has_header=True, row_index=4,
                      col_index=5, has_experiment_values=True,
                      parcel_width_index=6, parcel_length_index=7, way_width_index=8),
        ImportPattern('WINTERSTEIGER', read_only=True, separator=',', has_header=True,
                      row_name='PlotsDeepY', col_name='PlotsWideX',
                      has_experiment_values=True, length_unit='cm',
                      parcel_width_name='PlotWidth', parcel_length_name='PlotLength',
                      way_width_name='Alley'),
    ]


@dataclass
class ImportData:
    """Parsed plot data. ``values`` maps (row, col), both from 1, to attributes."""
    pattern: ImportPattern
    rows: int
    cols: int
    values: dict = field(default_factory=dict)
    columns: list = field(default_factory=list)     # attribute names, in order
    overrides: Overrides = field(default_factory=Overrides)

    @property
    def carries_dimensions(self) -> bool:
        o = self.overrides
        return bool(o.parcel_widths or o.parcel_lengths or o.way_widths
                    or o.base_widths)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def read_clipboard(text: str, pattern: Optional[ImportPattern] = None) -> ImportData:
    """A tab-separated block of cells; every cell is one plot's name."""
    pattern = pattern or builtin_patterns()[0]
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    while lines and lines[-1].strip('\t ') == '':
        lines.pop()
    if not lines:
        raise ExperimentError('The clipboard holds no cells.')
    grid = [ln.split('\t') for ln in reversed(lines)]    # bottom row first
    data = ImportData(pattern, rows=len(grid), cols=max(len(g) for g in grid),
                      columns=['NAME'])
    for r, cells in enumerate(grid, start=1):
        for c, cell in enumerate(cells, start=1):
            cell = cell.strip().strip('"')
            if cell:
                data.values[(r, c)] = {'NAME': cell}
    if not data.values:
        raise ExperimentError('Every cell on the clipboard is empty.')
    return data


def _column(header, name: str, index: int, what: str, required=False) -> int:
    if name:
        if header is None:
            raise ExperimentError(
                f'The {what} column is given by name ("{name}") but the file '
                'has no header line.')
        if name in header:
            return header.index(name)
        if required:
            raise ExperimentError(f'The file has no column "{name}" ({what}).')
        return -1
    if index < 0 and required:
        raise ExperimentError(f'The import pattern names no {what} column.')
    return index


def _number(text: str, pattern: ImportPattern, what: str, line_no: int) -> float:
    try:
        return float(text.replace(pattern.decimal_separator, '.')) * \
            UNITS[pattern.length_unit]
    except (ValueError, KeyError):
        raise ExperimentError(
            f'Line {line_no}: "{text}" is not a number ({what}).') from None


def read_table(text: str, pattern: ImportPattern) -> ImportData:
    """A delimited file with a row and a column number on every line."""
    if pattern.assignment != ROW_COL:
        raise ExperimentError(f'"{pattern.name}" is not a row-and-column import.')
    raw = [ln for ln in text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
           if ln.strip()]
    if raw and raw[0].startswith('﻿'):
        raw[0] = raw[0][1:]
    table = [[c.strip().strip('"') for c in ln.split(pattern.separator)] for ln in raw]
    header, first_line = None, 1
    if pattern.has_header and table:
        width = max(len(t) for t in table)
        head = table.pop(0)
        header = [head[i] if i < len(head) and head[i].strip() else f'Column {i + 1}'
                  for i in range(width)]
        first_line = 2
    if not table:
        raise ExperimentError('The file holds no data lines.')

    ri = _column(header, pattern.row_name, pattern.row_index, 'row', True)
    ci = _column(header, pattern.col_name, pattern.col_index, 'column', True)
    dims = {}
    if pattern.has_experiment_values:
        for key, nm, ix in (
                ('parcel_widths', pattern.parcel_width_name, pattern.parcel_width_index),
                ('parcel_lengths', pattern.parcel_length_name,
                 pattern.parcel_length_index),
                ('way_widths', pattern.way_width_name, pattern.way_width_index),
                ('base_widths', pattern.base_width_name, pattern.base_width_index)):
            dims[key] = _column(header, nm, ix, key.replace('_', ' '))
    skip = {ri, ci}

    def attr_name(i: int) -> str:
        source = header[i] if header is not None else str(i)
        fallback = header[i] if header is not None else f'Column_{i + 1}'
        return pattern.columns.get(source, fallback)

    data = ImportData(pattern, rows=0, cols=0)
    per_col, per_row = {}, {}
    for n, cells in enumerate(table):
        line_no = n + first_line
        if len(cells) <= max(ri, ci):
            raise ExperimentError(f'Line {line_no} has too few columns.')
        try:
            row, col = int(cells[ri]), int(cells[ci])
        except ValueError:
            raise ExperimentError(
                f'Line {line_no}: row "{cells[ri]}" and column "{cells[ci]}" must '
                'be whole numbers.') from None
        if row < 1 or col < 1:
            raise ExperimentError(f'Line {line_no}: row and column count from 1.')
        data.rows, data.cols = max(data.rows, row), max(data.cols, col)
        attrs = {}
        for i, cell in enumerate(cells):
            if i in skip:
                continue
            name = attr_name(i)
            if name not in data.columns:
                data.columns.append(name)
            attrs[name] = cell if cell != '' else None
        data.values[(row, col)] = attrs
        for key, ix in dims.items():
            if ix < 0:
                continue
            if ix >= len(cells):
                raise ExperimentError(f'Line {line_no} has too few columns.')
            what = key.replace('_', ' ')
            value = _number(cells[ix], pattern, what, line_no)
            by_col = key in ('parcel_widths', 'base_widths')
            store = per_col if by_col else per_row
            number = col if by_col else row
            seen = store.setdefault(key, {})
            if number in seen and abs(seen[number] - value) > 1e-9:
                kind = 'Column' if by_col else 'Row'
                raise ExperimentError(
                    f'{kind} {number} has more than one value for {what} '
                    f'(line {line_no}).')
            seen[number] = value

    def as_list(store, key, count):
        seen = store.get(key)
        if not seen:
            return None
        missing = [i for i in range(1, count + 1) if i not in seen]
        if missing:
            kind = 'column' if store is per_col else 'row'
            raise ExperimentError(
                f'No {key.replace("_", " ")} for {kind} {missing[0]}.')
        return [seen[i] for i in range(1, count + 1)]

    widths = as_list(per_col, 'parcel_widths', data.cols)
    bases = as_list(per_col, 'base_widths', data.cols)
    if widths and not bases:
        bases = [0.0] * data.cols
    data.overrides = Overrides(
        parcel_widths=widths, base_widths=bases,
        parcel_lengths=as_list(per_row, 'parcel_lengths', data.rows),
        way_widths=as_list(per_row, 'way_widths', data.rows))
    return data


# ---------------------------------------------------------------------------
# Applying
# ---------------------------------------------------------------------------

def sized_pattern(pattern, data: ImportData):
    """The experiment pattern with the import's row and column count."""
    return replace(pattern, rows=data.rows, cols=data.cols)


def apply(exp: Experiment, data: ImportData) -> Experiment:
    """A copy of ``exp`` carrying the imported data.

    The experiment must have been built with the import's size (see
    :func:`sized_pattern`) and overrides. Imported values are stored as
    text. A column whose name is taken by a non-text column of the plot
    table (``ID``, ``AREA`` ...) is stored under ``<name>_1``. Plots without
    data are removed and the remaining ones renumbered.
    """
    if (exp.pattern.rows, exp.pattern.cols) != (data.rows, data.cols):
        raise ExperimentError(
            f'The import has {data.rows} rows and {data.cols} columns, the '
            f'experiment {exp.pattern.rows} and {exp.pattern.cols}.')
    columns = list(exp.parcel_columns)
    types = {c.name: c.dotnet_type for c in columns}
    target = {}
    for name in data.columns:
        dest = name
        while types.get(dest, 'System.String') != 'System.String':
            dest += '_1'
        target[name] = dest
        if dest not in types:
            types[dest] = 'System.String'
            columns.append(Column(dest, 'System.String'))
    parcels = []
    for feat in exp.parcels:
        key = (feat.attrs['ROW'], feat.attrs['COL'])
        if key not in data.values:
            continue
        attrs = dict(feat.attrs)
        attrs['||'] = len(parcels) + 1
        for name, value in data.values[key].items():
            attrs[target[name]] = value
        parcels.append(replace(feat, attrs=attrs))
    for feat in parcels:
        for col in columns:
            feat.attrs.setdefault(col.name, None)
    return replace(exp, parcels=parcels, parcel_columns=tuple(columns))
