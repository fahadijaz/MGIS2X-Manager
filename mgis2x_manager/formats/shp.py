"""ESRI Shapefile writer (pyshp)."""
from __future__ import annotations

import os
from typing import Callable

from ..errors import INSTALL_HINT, MGISUnavailableError
from .common import iter_writable

try:
    import shapefile as _shapefile  # noqa: F401  (pyshp)
    SHP_AVAILABLE = True
except ImportError:
    SHP_AVAILABLE = False


def dbf_field_names(colnames, reserved=('_label',)) -> list:
    """Unique DBF field names (max 10 characters), one per input column.

    A name that clashes after truncation gets a numeric suffix:
    ``Behandling1``, ``Behandling2`` -> ``Behandling``, ``Behandlin1``.
    ``reserved`` names are never produced.
    """
    used = {r.lower() for r in reserved}
    out = []
    for name in colnames:
        base = str(name)[:10] or 'field'
        cand = base
        n = 1
        while cand.lower() in used:
            suffix = str(n)
            cand = base[:10 - len(suffix)] + suffix
            n += 1
        used.add(cand.lower())
        out.append(cand)
    return out


def dbf_field_spec(dotnet_type_name: str) -> tuple:
    """(type, size, decimal) for a .NET column type.

    Integer types -> numeric, floating/decimal -> float, else 254-char
    text. Sizes match pyshp's defaults (and FlightHub output).
    """
    t = dotnet_type_name or ''
    ints = ('Int16', 'Int32', 'Int64', 'UInt16', 'UInt32', 'UInt64', 'Byte', 'SByte')
    if any(k in t for k in ints):
        return ('N', 50, 0)
    if 'Double' in t or 'Single' in t or 'Decimal' in t:
        return ('F', 50, 6)
    return ('C', 254, 0)


def write_shp(layer, features, out_dir: str, transformer, prj_wkt: str,
              log: Callable[[str, bool], None]) -> tuple:
    """Write one layer as ``<out_dir>/<layer.name>.shp`` (+ .shx/.dbf/.prj).

    Parameters
    ----------
    layer : mgis2x_manager.model.Layer
    features : list[Feature]
    transformer : pyproj Transformer or None
    prj_wkt : str
        WKT for the .prj sidecar; '' skips it.

    Returns
    -------
    tuple[str, str]
        ('ok', message).
    """
    if not SHP_AVAILABLE:
        raise MGISUnavailableError('pyshp not installed. Install via: ' + INSTALL_HINT)
    import shapefile

    geom_type = layer.geom_type
    out_base = os.path.join(out_dir, layer.name)
    shape_type = {'polygon': shapefile.POLYGON,
                  'polyline': shapefile.POLYLINE}.get(geom_type, shapefile.POINT)
    w = shapefile.Writer(out_base, shapeType=shape_type)

    fields = []
    if layer.columns:
        names = dbf_field_names([c.name for c in layer.columns])
        for col, shpname in zip(layer.columns, names):
            ftype, size, dec = dbf_field_spec(col.dotnet_type)
            w.field(shpname, ftype, size=size, decimal=dec)
            if shpname != col.name[:10]:
                log(f'  [INFO] column {col.name!r} -> DBF field '
                    f'{shpname!r} (name clash after 10-char limit)')
            fields.append(col.name)
    w.field('_label', 'C', size=254)

    written = 0
    try:
        for coords, attrs, label in iter_writable(features, geom_type, transformer):
            if geom_type == 'polygon':
                w.poly([coords])
            elif geom_type == 'polyline':
                w.line([coords])
            else:
                w.point(coords[0][0], coords[0][1])
            record = []
            for colname in fields:
                v = attrs.get(colname)
                record.append('' if v is None else v)
            record.append(label)
            w.record(*record)
            written += 1
    finally:
        w.close()

    if prj_wkt:
        with open(out_base + '.prj', 'w', encoding='utf-8') as f:
            f.write(prj_wkt.strip())

    log(f'  -> SHP wrote {written} features')
    return ('ok', f'wrote {written} features')
