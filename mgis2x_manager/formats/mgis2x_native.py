"""Read ``.mgis2x`` projects directly, without the MiniGIS DLLs or .NET.

The format is one protobuf message; the field numbers below come from the
schema the vendor's own serialiser reports (see ``docs/VENDOR_API.md``).
Geometry and attribute tables are inside the file, so nothing else is
needed to read a project.

Only layer metadata is decoded when a project is opened; each layer's
features are decoded when first asked for.

The result matches :func:`mgis2x_manager.vendor.reader.read_session`:
same layer order, names, types, counts, columns, coordinates, attribute
values and labels. ``mgis2x-manager check-reader`` compares the two on a
real project.
"""
from __future__ import annotations

import os

from ..model import Column, Feature, Layer, ProjectSession
from ..ops.naming import layer_base_name
from .pbwire import BYTES, FIXED64, VARINT, WireError, double_at, fields, fixed64_at, text


class NativeFormatError(ValueError):
    """The file is not a readable MiniGIS V2 project."""


# kind -> (geometry type, object type name as the DLL reader reports it)
KINDS = {
    'polygon': ('polygon', 'MiniGIS_V2.cGeopolygon'),
    'polyline': ('polyline', 'MiniGIS_V2.cGeoline'),
    'point': ('point', 'MiniGIS_V2.cGeopoint'),
    'label': ('point', 'MiniGIS_V2.cGeolabel'),
    'measure': ('unknown', 'MiniGIS_V2.cGeomeasure'),
}

_INT = ('Int16', 'Int32', 'Int64', 'UInt16', 'UInt32', 'UInt64', 'Byte', 'SByte')
_FLOAT = ('Double', 'Single', 'Decimal')


def _point(buf, a, b) -> tuple:
    """point_dbl { _x = 1; _y = 2; _z = 3 }"""
    x = y = 0.0
    for num, wt, p, _ in fields(buf, a, b):
        if wt == FIXED64:
            if num == 1:
                x = double_at(buf, p)
            elif num == 2:
                y = double_at(buf, p)
    return (x, y)


def _label_text(buf, a, b) -> str:
    """cGeolabel.Text = 7"""
    for num, wt, p, q in fields(buf, a, b):
        if num == 7 and wt == BYTES:
            return text(buf, p, q)
    return ''


def _ring(buf, a, b, coord_field: int, label_field: int) -> tuple:
    coords, label = [], ''
    for num, wt, p, q in fields(buf, a, b):
        if wt != BYTES:
            continue
        if num == coord_field:
            coords.append(_point(buf, p, q))
        elif num == label_field:
            label = _label_text(buf, p, q)
    return coords, label


def _geopoint(buf, a, b) -> list:
    """cGeopoint.coordinates = 3 (one point_dbl)"""
    for num, wt, p, q in fields(buf, a, b):
        if num == 3 and wt == BYTES:
            return [_point(buf, p, q)]
    return []


def decode_object(buf, kind: str, a: int, b: int) -> tuple:
    """(coords, label) of one stored object."""
    if kind == 'polygon':   # cGeopolygon: coordinates = 2, label = 9
        return _ring(buf, a, b, 2, 9)
    if kind == 'polyline':  # cGeoline: coordinates = 3, label = 8
        return _ring(buf, a, b, 3, 8)
    if kind == 'point':
        return _geopoint(buf, a, b), ''
    if kind == 'label':     # cGeolabel: Position = 5 (a cGeopoint)
        for num, wt, p, q in fields(buf, a, b):
            if num == 5 and wt == BYTES:
                return _geopoint(buf, p, q), ''
        return [], ''
    if kind == 'measure':   # cGeomeasure: label = 1 (its text is the measured length); no single geometry
        for num, wt, p, q in fields(buf, a, b):
            if num == 1 and wt == BYTES:
                return [], _label_text(buf, p, q)
    return [], ''


def convert_value(s: str, dotnet_type: str):
    """An attribute cell (stored as text) as a typed value.

    An empty cell is None in every column (MiniGIS stores "no value" as
    empty text). Numbers become int / float. Decimals are stored with a
    point; a decimal comma is accepted too. Text stays text.
    """
    t = dotnet_type or ''
    if s == '':
        return None
    if any(k in t for k in _INT):
        v = s.strip()
        if not v:
            return None
        try:
            return int(v)
        except ValueError:
            try:
                return int(float(v.replace(',', '.')))
            except ValueError:
                return s
    if any(k in t for k in _FLOAT):
        v = s.strip()
        if not v:
            return None
        try:
            return float(v.replace(',', '.'))
        except ValueError:
            return s
    if 'Boolean' in t:
        v = s.strip().lower()
        if v in ('true', 'false'):
            return v == 'true'
        return None if not v else s
    return s


def clean_type(t: str) -> str:
    """'System.Int32, mscorlib, Version=4.0.0.0, ...' -> 'System.Int32' (as the DLL reader names it)."""
    t = (t or '').split(',')[0].strip() or 'System.String'
    return t if '.' in t else 'System.' + t


class _Table:
    """DataTableProtobuf { ColumnNames = 2; Rows = 3 { Columns = 1 }; ColumnTypes = 4 }"""

    def __init__(self, buf, a, b):
        self.buf = buf
        names, types, self.rows = [], [], []
        for num, wt, p, q in fields(buf, a, b):
            if wt != BYTES:
                continue
            if num == 2:
                names.append(text(buf, p, q))
            elif num == 4:
                types.append(text(buf, p, q))
            elif num == 3:
                self.rows.append((p, q))
        types += ['System.String'] * (len(names) - len(types))
        self.columns = [Column(n, clean_type(t)) for n, t in zip(names, types)]

    def row(self, i: int) -> dict:
        p, q = self.rows[i]
        cells = [text(self.buf, x, y) for num, wt, x, y in fields(self.buf, p, q) if num == 1 and wt == BYTES]
        out = {}
        for col, cell in zip(self.columns, cells):
            out[col.name] = convert_value(cell, col.dotnet_type)
        for col in self.columns[len(cells):]:
            out[col.name] = None
        return out


def _guid(buf, a, b) -> tuple:
    """bcl.Guid { fixed64 lo = 1; fixed64 hi = 2 }"""
    lo = hi = 0
    for num, wt, p, _ in fields(buf, a, b):
        if wt == FIXED64:
            if num == 1:
                lo = fixed64_at(buf, p)
            elif num == 2:
                hi = fixed64_at(buf, p)
    return (lo, hi)


def _read_layer(buf, a, b, index, map_epsg, folders):
    """cLayer -> (Layer, [(kind, start, end)], table or None)"""
    filename = ''
    objects = {'polygon': [], 'polyline': [], 'point': [], 'label': [], 'measure': [], 'helpline': []}
    table = None
    folder = ''
    for num, wt, p, q in fields(buf, a, b):
        if wt != BYTES:
            continue
        if num == 5:
            filename = text(buf, p, q)
        elif num == 7:    # cFileInformation: geolines = 4, geopoints = 5, geopolygons = 6
            for n2, w2, p2, q2 in fields(buf, p, q):
                if w2 != BYTES:
                    continue
                if n2 == 6:
                    objects['polygon'].append((p2, q2))
                elif n2 == 4:
                    objects['polyline'].append((p2, q2))
                elif n2 == 5:
                    objects['point'].append((p2, q2))
        elif num == 8:
            objects['label'].append((p, q))
        elif num == 9:
            objects['measure'].append((p, q))
        elif num == 10:
            objects['helpline'].append((p, q))
        elif num == 11:   # cDatabase._dbProtobuf = 1
            for n2, w2, p2, q2 in fields(buf, p, q):
                if n2 == 1 and w2 == BYTES:
                    table = _Table(buf, p2, q2)
        elif num == 26:
            folder = folders.get(_guid(buf, p, q), '')
    ordered = []
    for kind in ('polygon', 'polyline', 'point', 'label', 'measure'):
        ordered += [(kind, p, q) for p, q in objects[kind]]
    ordered += [('polyline', p, q) for p, q in objects['helpline']]
    if ordered:
        geom, first_type = KINDS[ordered[0][0]]
    else:
        geom, first_type = 'empty', ''
    layer = Layer(index=index, name=layer_base_name(filename), source_name=filename, geom_type=geom,
                  count=len(ordered), columns=list(table.columns) if table else [],
                  db_rows=len(table.rows) if table else 0, epsg=map_epsg, first_type=first_type, folder=folder)
    return layer, ordered, table


def read_native(data, path: str = '', on_progress=None, should_stop=None) -> ProjectSession:
    """Parse the bytes of a ``.mgis2x`` file into a :class:`ProjectSession`."""
    buf = memoryview(data)
    try:
        name, map_range, folders = '', None, {}
        for num, wt, p, q in fields(buf):
            if wt != BYTES:
                continue
            if num == 1:
                map_range = (p, q)
            elif num == 2:
                name = text(buf, p, q)
            elif num == 20:  # Folders: KeyValuePair { Guid Key = 1; string Value = 2 }
                key, val = None, ''
                for n2, w2, p2, q2 in fields(buf, p, q):
                    if n2 == 1 and w2 == BYTES:
                        key = _guid(buf, p2, q2)
                    elif n2 == 2 and w2 == BYTES:
                        val = text(buf, p2, q2)
                if key is not None:
                    folders[key] = val
        if map_range is None:
            raise NativeFormatError('not a MiniGIS V2 project (no map found in the file)')
        map_epsg, layer_ranges = None, []
        for num, wt, p, q in fields(buf, *map_range):
            if num == 2 and wt == VARINT:
                map_epsg = p or None
            elif num == 3 and wt == BYTES:
                layer_ranges.append((p, q))
        session = ProjectSession(path=path, name=name, map_epsg=map_epsg, handle=None)
        stored = {}
        total = len(layer_ranges)
        for i, (p, q) in enumerate(layer_ranges):
            if should_stop is not None and should_stop():
                break
            layer, objs, table = _read_layer(buf, p, q, i, map_epsg, folders)
            session.layers.append(layer)
            stored[i] = (objs, table)
            if on_progress is not None:
                on_progress(i + 1, total)
    except WireError as ex:
        raise NativeFormatError(f'not a readable MiniGIS V2 project: {ex}') from ex

    def _load(index):
        objs, table = stored[index]
        geom = session.layer(index).geom_type
        nrows = len(table.rows) if table else 0
        feats = []
        for k, (kind, p, q) in enumerate(objs):
            coords, label = decode_object(buf, kind, p, q)
            attrs = table.row(k) if k < nrows else {}
            feats.append(Feature(geom_type=geom, coords=coords, attrs=attrs, label=label))
        return feats

    session.loader = _load
    return session


def load_session(dll_dir, path: str, ctx) -> ProjectSession:
    """Open a project as a job step (same shape as the DLL loader; ``dll_dir`` is not used)."""
    ctx.progress(0.02, 'Reading project file')
    with open(path, 'rb') as f:
        data = f.read()
    session = read_native(data, path=path, should_stop=lambda: ctx.cancelled,
                          on_progress=lambda d, t: ctx.progress(0.05 + 0.95 * d / max(t, 1),
                                                                f'Reading layer {d} of {t}'))
    if not session.name:
        session.name = os.path.splitext(os.path.basename(path))[0]
    ctx.check_cancel()
    return session
