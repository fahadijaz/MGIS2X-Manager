"""Build `.mgis2x` bytes for tests, field by field as the vendor writes them.

A project is described once as plain data; :func:`build` turns it into file
bytes and :func:`as_fakes` into the stand-in vendor objects, so the built-in
reader and the DLL reader can be compared on the same content.

Layer spec: {'name', 'kind' ('polygon' | 'polyline' | 'point' | 'label' |
'measure' | 'helpline'), 'objects': [{'coords': [(x, y), ...], 'label': str}],
'columns': [(name, dotnet type)], 'rows': [[cell text, ...]], 'folder': str}
"""
from mgis2x_manager.formats import pbwire as w

import fakes


def point_dbl(x, y):
    return w.enc_double(1, x) + w.enc_double(2, y) + w.enc_double(3, 0.0)


def geolabel(text, pos=None):
    out = w.enc_int(1, 0) + w.enc_int(2, -16777216)
    if pos is not None:
        out += w.enc_bytes(5, geopoint(*pos))
    return out + w.enc_str(7, text)


def geopoint(x, y):
    return w.enc_int(2, -65536) + w.enc_bytes(3, point_dbl(x, y)) + w.enc_int(5, 4)


def geopolygon(coords, label=None):
    out = b''.join(w.enc_bytes(2, point_dbl(x, y)) for x, y in coords)
    out += w.enc_int(7, -1) + w.enc_int(8, 0)
    if label is not None:
        out += w.enc_bytes(9, geolabel(label))
    return out + w.enc_int(10, -16777216) + w.enc_int(11, 1) + w.enc_int(12, 0)


def geoline(coords, label=None):
    out = w.enc_int(2, -16776961) + b''.join(w.enc_bytes(3, point_dbl(x, y)) for x, y in coords)
    if label is not None:
        out += w.enc_bytes(8, geolabel(label))
    return out + w.enc_int(9, 0) + w.enc_int(10, 2)


def guid(n):
    return w.enc_fixed64(1, n) + w.enc_fixed64(2, n * 7 + 1)


def table(columns, rows):
    out = w.enc_str(1, 'db')
    out += b''.join(w.enc_str(2, n) for n, _ in columns)
    out += b''.join(w.enc_bytes(3, b''.join(w.enc_str(1, c) for c in r)) for r in rows)
    return out + b''.join(w.enc_str(4, t) for _, t in columns)


def layer(spec, folder_ids):
    kind = spec['kind']
    objs = spec.get('objects', [])
    out = w.enc_int(2, 0) + w.enc_int(3, 32632) + w.enc_str(5, spec['name']) + w.enc_str(6, '')
    info = b''
    for o in objs:
        if kind == 'polygon':
            info += w.enc_bytes(6, geopolygon(o['coords'], o.get('label')))
        elif kind == 'polyline':
            info += w.enc_bytes(4, geoline(o['coords'], o.get('label')))
        elif kind == 'point':
            info += w.enc_bytes(5, geopoint(*o['coords'][0]))
    out += w.enc_bytes(7, info)
    for o in objs:
        if kind == 'label':
            out += w.enc_bytes(8, geolabel(o.get('label', ''), o['coords'][0]))
        elif kind == 'measure':
            out += w.enc_bytes(9, w.enc_bytes(1, geolabel(o.get('label', ''))) + w.enc_double(2, 12.5)
                               + w.enc_bytes(3, geoline(o['coords'])))
        elif kind == 'helpline':
            out += w.enc_bytes(10, geoline(o['coords'], o.get('label')))
    if 'columns' in spec:
        out += w.enc_bytes(11, w.enc_bytes(1, table(spec['columns'], spec.get('rows', []))))
    out += w.enc_int(12, 0) + w.enc_int(13, 1)
    if spec.get('folder'):
        out += w.enc_bytes(26, guid(folder_ids[spec['folder']]))
    return out


def build(layers, name='Season', epsg=32632):
    folder_ids = {}
    for s in layers:
        if s.get('folder'):
            folder_ids.setdefault(s['folder'], len(folder_ids) + 1)
    cmap = w.enc_int(2, epsg) + b''.join(w.enc_bytes(3, layer(s, folder_ids)) for s in layers)
    out = w.enc_bytes(1, cmap) + w.enc_str(2, name) + w.enc_str(3, 'C:\\projects') + w.enc_int(7, 300)
    for fname, n in folder_ids.items():
        out += w.enc_bytes(20, w.enc_bytes(1, guid(n)) + w.enc_str(2, fname))
    return out + w.enc_str(27, '2')


def _typed(cell, typ):
    from mgis2x_manager.formats.mgis2x_native import convert_value
    return convert_value(cell, typ)


def as_fakes(layers, name='Season', epsg=32632):
    """The same project as stand-in vendor objects (what the DLL reader sees)."""
    out = []
    for s in layers:
        objs = []
        for o in s.get('objects', []):
            k = s['kind']
            if k == 'polygon':
                objs.append(fakes.Poly(o['coords'], o.get('label')))
            elif k in ('polyline', 'helpline'):
                objs.append(fakes.Line(o['coords'], o.get('label')))
            elif k == 'point':
                objs.append(fakes.Point(*o['coords'][0]))
            elif k == 'label':
                objs.append(fakes.Geom('cGeolabel', []))
                objs[-1].get_Position = (lambda c=o['coords'][0]: fakes.Pt(*c))
            else:
                objs.append(fakes.Geom('cGeomeasure', [], o.get('label') or None))
        tbl = None
        if 'columns' in s:
            cols = s['columns']
            tbl = fakes.Table(cols, [{n: _typed(c, t) for (n, t), c in zip(cols, r)} for r in s.get('rows', [])])
        out.append(fakes.Layer(s['name'], objs, tbl))
    return fakes.Project(out, name=name, epsg=epsg)
