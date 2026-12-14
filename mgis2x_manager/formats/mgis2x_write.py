"""Add an experiment to a ``.mgis2x`` project, as bytes of a new file.

The source bytes are never changed. Everything that is already in the
project is copied byte for byte; only three things are added, the same
three MiniGIS adds when its own wizard creates an experiment:

* a plot layer and (when there are lines) a line layer, put where MiniGIS
  puts them: at the top of the layer list, or after the three special
  layers when the project has those;
* the experiment's name in the map's list of experiments;
* a folder with the experiment's name that holds the two layers.

Field numbers are those of the vendor's schema (``docs/VENDOR_API.md``).
A new layer carries the values MiniGIS's wizard gives it: plots filled
light green (light blue for a spray experiment) with a black outline,
way and alley lines blue, maintenance lines lighter blue.

Not written: the wizard's own pattern (``ExperimentPattern``), so MiniGIS
shows the experiment as layers but cannot reopen it in its wizard.
"""
from __future__ import annotations

import os
import struct
from dataclasses import dataclass, field
from typing import Optional

from . import pbwire as w
from .pbwire import BYTES, FIXED64, VARINT, WireError, fields, fixed64_at, text


class WriteError(ValueError):
    """The experiment cannot be added to this project."""


# cLayer.Userproperty
PARCEL_LINES, PARCEL_EXPERIMENT, IRRIGATION_EXPERIMENT = 1, 2, 4
# the first folder of a project that has MiniGIS's three special layers (cLayer.SpecialGuid)
SPECIAL_GUID = '45c6c24c-4653-494c-a987-0a76497c7d24'

T_INT = 'System.Int32, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089'
T_STR = 'System.String, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089'
T_DBL = 'System.Double, mscorlib, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089'


def argb(r: int, g: int, b: int, a: int = 255) -> int:
    """A colour as the signed 32-bit number .NET's Color.ToArgb() gives."""
    v = (a << 24) | (r << 16) | (g << 8) | b
    return v - (1 << 32) if v >= (1 << 31) else v


PLOT_GREEN, SPRAY_BLUE, BLACK = argb(179, 221, 188), argb(173, 216, 230), argb(0, 0, 0)
LINE_BLUE, MAINTENANCE_BLUE = argb(0, 0, 255), argb(30, 144, 255)


@dataclass
class NewTable:
    """columns: [(name, 'int' | 'float' | 'str')]; rows: one list of values per object."""
    columns: list
    rows: list


@dataclass
class NewExperiment:
    name: str
    plots: list                                   # rings [(x, y), ...] of 4 corners (or closed, 5)
    plot_table: NewTable
    lines: list = field(default_factory=list)     # [((x, y), (x, y)), ...]
    line_colours: list = field(default_factory=list)   # one ARGB number per line
    line_table: Optional[NewTable] = None
    points: list = field(default_factory=list)    # [(x, y), ...] kept in the line layer, as the wizard does
    spray: bool = False


# --- reading what the writer needs from the source ---------------------------------

def guid_pair(s: str) -> tuple:
    """A GUID string as the (low, high) 64-bit pair it is stored as."""
    h = s.replace('-', '')
    raw = bytes.fromhex(h)
    blob = raw[3::-1] + raw[5:3:-1] + raw[7:5:-1] + raw[8:]   # Guid.ToByteArray() order
    return struct.unpack('<QQ', blob)


def _guid(buf, a, b) -> tuple:
    lo = hi = 0
    for num, wt, p, _ in fields(buf, a, b):
        if wt == FIXED64:
            if num == 1:
                lo = fixed64_at(buf, p)
            elif num == 2:
                hi = fixed64_at(buf, p)
    return (lo, hi)


def _spans(buf, a, b):
    """(field number, wire type, start of the whole field incl. tag, value start/value, end) for each field."""
    pos = a
    for num, wt, p, q in fields(buf, a, b):
        if wt == VARINT:
            # the value is in p; find where this field ends by re-reading the tag and the varint
            _, after_tag = w.read_varint(buf, pos, b)
            _, end = w.read_varint(buf, after_tag, b)
        elif wt == FIXED64:
            end = p + 8
        elif wt == BYTES:
            end = q
        else:   # fixed32
            end = p + 4
        yield num, wt, pos, p, end
        pos = end


@dataclass
class _Source:
    map_span: tuple = None          # (field start, payload start, end)
    layers: list = field(default_factory=list)       # payload ranges inside the map
    layer_spans: list = field(default_factory=list)  # whole-field ranges inside the map
    experiments: list = field(default_factory=list)
    epsg: Optional[int] = None
    folders: list = field(default_factory=list)      # (whole-field start, end, guid pair, name)
    names: list = field(default_factory=list)
    max_ident: int = -1
    has_ident: bool = False
    coordsystem: Optional[int] = None
    cs_fields: bytes = b''          # fields 32 and 33 of an existing layer, copied as they are
    types: dict = field(default_factory=dict)        # 'int' | 'float' | 'str' -> type text as stored
    table_name: str = 'Table'
    decimal: str = ''               # ',' or '.' as found in a float column, '' when none was found


def _scan(buf) -> _Source:
    src = _Source()
    try:
        for num, wt, start, p, end in _spans(buf, 0, len(buf)):
            if num == 1 and wt == BYTES and src.map_span is None:
                src.map_span = (start, p, end)
            elif num == 20 and wt == BYTES:
                key, val = None, ''
                for n2, w2, p2, q2 in fields(buf, p, end):
                    if n2 == 1 and w2 == BYTES:
                        key = _guid(buf, p2, q2)
                    elif n2 == 2 and w2 == BYTES:
                        val = text(buf, p2, q2)
                src.folders.append((start, end, key, val))
        if src.map_span is None:
            raise WriteError('This is not a MiniGIS V2 project (no map found in the file).')
        _, mp, mq = src.map_span
        for num, wt, start, p, end in _spans(buf, mp, mq):
            if num == 2 and wt == VARINT:
                src.epsg = p or None
            elif num == 3 and wt == BYTES:
                src.layers.append((p, end))
                src.layer_spans.append((start, end))
            elif num == 6 and wt == BYTES:
                src.experiments.append(text(buf, p, end))
        for a, b in src.layers:
            _scan_layer(buf, a, b, src)
    except WireError as ex:
        raise WriteError(f'This is not a readable MiniGIS V2 project: {ex}') from ex
    return src


def _scan_layer(buf, a, b, src: _Source) -> None:
    cs = b''
    for num, wt, start, p, end in _spans(buf, a, b):
        if num == 5 and wt == BYTES:
            src.names.append(text(buf, p, end))
        elif num == 2 and wt == VARINT and src.coordsystem is None:
            src.coordsystem = w.signed32(p)
        elif num == 17 and wt == VARINT:
            src.has_ident = True
            src.max_ident = max(src.max_ident, w.signed32(p))
        elif num in (32, 33) and wt == BYTES:
            cs += bytes(buf[start:end])
        elif num == 11 and wt == BYTES:
            for n2, w2, p2, q2 in fields(buf, p, end):
                if n2 == 1 and w2 == BYTES:
                    _scan_table(buf, p2, q2, src)
    if cs and not src.cs_fields:
        src.cs_fields = cs


def _scan_table(buf, a, b, src: _Source) -> None:
    types, rows = [], []
    for num, wt, p, q in fields(buf, a, b):
        if wt != BYTES:
            continue
        if num == 1 and src.table_name == 'Table':
            src.table_name = text(buf, p, q) or 'Table'
        elif num == 4:
            types.append(text(buf, p, q))
        elif num == 3:
            rows.append((p, q))
    floats = []
    for i, t in enumerate(types):
        head = t.split(',')[0].strip()
        kind = {'System.Int32': 'int', 'System.Double': 'float', 'System.String': 'str'}.get(head)
        if kind:
            src.types.setdefault(kind, t)
        if kind == 'float':
            floats.append(i)
    if floats and not src.decimal:
        for p, q in rows[:200]:
            cells = [text(buf, x, y) for n, wt, x, y in fields(buf, p, q) if n == 1 and wt == BYTES]
            for i in floats:
                if i < len(cells):
                    c = cells[i]
                    if ',' in c and '.' not in c:
                        src.decimal = ','
                    elif '.' in c and ',' not in c:
                        src.decimal = '.'
            if src.decimal:
                break


# --- building the new parts --------------------------------------------------------

def _point(x: float, y: float) -> bytes:
    return w.enc_double(1, float(x)) + w.enc_double(2, float(y)) + w.enc_double(3, 0.0)


def _extent(coords) -> bytes:
    """extent { upper left x, y; lower right x, y }"""
    xs, ys = [c[0] for c in coords], [c[1] for c in coords]
    return (w.enc_double(1, float(min(xs))) + w.enc_double(2, float(max(ys)))
            + w.enc_double(3, float(max(xs))) + w.enc_double(4, float(min(ys))))


def _polygon(ring, fill: int) -> bytes:
    ring = [tuple(c[:2]) for c in ring]
    if len(ring) < 3:
        raise WriteError('A plot needs at least three corners.')
    if ring[0] != ring[-1]:
        ring.append(ring[0])    # the wizard stores the first corner again at the end
    out = b''.join(w.enc_bytes(2, _point(x, y)) for x, y in ring)
    return (out + w.enc_bytes(6, _extent(ring)) + w.enc_int(7, fill) + w.enc_int(8, 1)
            + w.enc_int(10, BLACK) + w.enc_int(11, 1) + w.enc_int(12, 0))


def _line(a, b, colour: int) -> bytes:
    pts = [tuple(a[:2]), tuple(b[:2])]
    return (w.enc_int(2, colour) + b''.join(w.enc_bytes(3, _point(x, y)) for x, y in pts)
            + w.enc_bytes(7, _extent(pts)) + w.enc_int(10, 3))


def _geopoint(x, y) -> bytes:
    return w.enc_int(2, BLACK) + w.enc_bytes(3, _point(x, y)) + w.enc_int(5, 2)


def cell_text(v, kind: str, decimal: str) -> str:
    """A value as MiniGIS stores it: text, with whole numbers written without a fraction.

    MiniGIS writes and reads decimals with the PC's own decimal sign, so the sign must be the one
    the project already uses (``decimal``). When that is unknown a number with decimals is left empty.
    """
    if v is None or v == '':
        return ''
    if kind == 'int':
        return str(int(round(float(v))))
    if kind == 'float':
        f = float(v)
        if f == int(f):
            return str(int(f))
        if not decimal:
            return ''   # the project shows no decimal sign to follow; a wrong one would be read as 100 times the value
        return repr(round(f, 6)).replace('.', decimal)
    return str(v)


def _table(t: NewTable, src: _Source) -> bytes:
    default = {'int': T_INT, 'float': T_DBL, 'str': T_STR}
    out = w.enc_str(1, src.table_name)
    out += b''.join(w.enc_str(2, n) for n, _ in t.columns)
    for row in t.rows:
        cells = [cell_text(v, k, src.decimal) for v, (_, k) in zip(row, t.columns)]
        out += w.enc_bytes(3, b''.join(w.enc_str(1, c) for c in cells))
    return out + b''.join(w.enc_str(4, src.types.get(k, default[k])) for _, k in t.columns)


def _layer(src: _Source, filename: str, info: bytes, table: Optional[NewTable], kind: int,
           ident: int, experiment_id: int, folder: tuple) -> bytes:
    out = w.enc_int(2, src.coordsystem or 0) + w.enc_int(3, src.epsg or 0)
    out += w.enc_str(5, filename) + w.enc_str(6, '') + w.enc_bytes(7, info)
    if table is not None:
        out += w.enc_bytes(11, w.enc_bytes(1, _table(table, src)))
    out += (w.enc_int(12, 255) + w.enc_int(13, 1) + w.enc_int(14, 0) + w.enc_int(15, kind)
            + w.enc_int(17, ident) + w.enc_int(19, experiment_id) + w.enc_int(24, 0)
            + w.enc_bytes(26, w.enc_fixed64(1, folder[0]) + w.enc_fixed64(2, folder[1]))
            + w.enc_double(31, 0.0) + src.cs_fields + w.enc_int(39, 0) + w.enc_int(40, 1) + w.enc_int(41, 0))
    return out


def unique_name(name: str, src_names, experiments) -> str:
    """The experiment's name, with (2), (3)... added until neither its layers nor its name are taken."""
    taken = {n.lower() for n in src_names} | {e.lower() + '.shp' for e in experiments}
    base, k = name, 1
    while f'{name}.shp'.lower() in taken or f'{name}_AB.shp'.lower() in taken:
        k += 1
        name = f'{base} ({k})'
    return name


def add_experiment(data, exp: NewExperiment, new_guid: Optional[bytes] = None) -> tuple:
    """(bytes of the new project, facts) with the experiment added.

    facts: {'name', 'layers': [file names], 'experiment_id', 'epsg', 'decimal', 'position'}
    """
    buf = memoryview(bytes(data))
    src = _scan(buf)
    if not exp.plots:
        raise WriteError('The trial has no plots.')
    if len(exp.plot_table.rows) != len(exp.plots):
        raise WriteError('The plot table does not have one row for each plot.')
    if exp.lines and (exp.line_table is None or len(exp.line_table.rows) != len(exp.lines)):
        raise WriteError('The line table does not have one row for each line.')
    name = unique_name(exp.name.strip() or 'Trial', src.names, src.experiments)
    raw = new_guid or os.urandom(16)
    folder = struct.unpack('<QQ', raw)
    experiment_id = len(src.experiments)
    ident = src.max_ident + 1 if src.has_ident else 0

    fill = SPRAY_BLUE if exp.spray else PLOT_GREEN
    polys = [_polygon(r, fill) for r in exp.plots]
    all_pts = [c for r in exp.plots for c in r]
    plot_info = w.enc_bytes(1, _extent(all_pts)) + b''.join(w.enc_bytes(6, p) for p in polys)
    new_layers = [_layer(src, f'{name}.shp', plot_info, exp.plot_table,
                         IRRIGATION_EXPERIMENT if exp.spray else PARCEL_EXPERIMENT, ident, experiment_id, folder)]
    if exp.lines:
        colours = list(exp.line_colours) + [LINE_BLUE] * (len(exp.lines) - len(exp.line_colours))
        line_pts = [c for ln in exp.lines for c in ln] + [tuple(p) for p in exp.points]
        line_info = (w.enc_bytes(1, _extent(line_pts))
                     + b''.join(w.enc_bytes(4, _line(a, b, c)) for (a, b), c in zip(exp.lines, colours))
                     + b''.join(w.enc_bytes(5, _geopoint(*p[:2])) for p in exp.points))
        new_layers.append(_layer(src, f'{name}_AB.shp', line_info, exp.line_table, PARCEL_LINES,
                                 ident, experiment_id, folder))
    layer_bytes = b''.join(w.enc_bytes(3, b) for b in new_layers)

    # where MiniGIS puts a new experiment: after the three special layers when the project has them
    special = bool(src.folders) and src.folders[0][2] == guid_pair(SPECIAL_GUID)
    at = min(3, len(src.layer_spans)) if special else 0
    _, mp, mq = src.map_span
    cut = src.layer_spans[at][0] if at < len(src.layer_spans) else (src.layer_spans[-1][1] if src.layer_spans else mq)
    new_map = bytes(buf[mp:cut]) + layer_bytes + bytes(buf[cut:mq]) + w.enc_str(6, name)

    folder_bytes = w.enc_bytes(20, w.enc_bytes(1, w.enc_fixed64(1, folder[0]) + w.enc_fixed64(2, folder[1]))
                               + w.enc_str(2, name))
    ms = src.map_span[0]
    head, tail = bytes(buf[:ms]), bytes(buf[mq:])
    if src.folders:
        k = 1 if special and len(src.folders) > 1 else (0 if not special else None)
        fpos = src.folders[k][0] if k is not None else src.folders[0][1]
        if fpos >= mq:
            tail = bytes(buf[mq:fpos]) + folder_bytes + bytes(buf[fpos:])
        else:
            head = bytes(buf[:fpos]) + folder_bytes + bytes(buf[fpos:ms])
    else:
        tail += folder_bytes
    out = head + w.enc_bytes(1, new_map) + tail
    facts = {'name': name, 'layers': [f'{name}.shp'] + ([f'{name}_AB.shp'] if exp.lines else []),
             'experiment_id': experiment_id, 'epsg': src.epsg, 'decimal': src.decimal, 'position': at,
             'coordinate_system_copied': bool(src.cs_fields)}
    return out, facts
