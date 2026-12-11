"""GeoJSON FeatureCollection writer."""
from __future__ import annotations

import json
import os
from typing import Callable, Optional

from .common import iter_writable


def write_geojson(layer, features, out_dir: str, transformer,
                  crs_epsg: Optional[int],
                  log: Callable[[str, bool], None]) -> tuple:
    """Write one layer as ``<out_dir>/<layer.name>.geojson``.

    ``crs_epsg`` adds a (pre-RFC 7946) ``crs`` member, which QGIS and
    ArcGIS still honour for non-WGS84 data. Each feature's properties are
    its attributes plus ``_label``.

    Returns
    -------
    tuple[str, str]
        ('ok', message).
    """
    geom_type = layer.geom_type
    out_path = os.path.join(out_dir, layer.name + '.geojson')
    out = []
    for coords, props, label in iter_writable(features, geom_type, transformer):
        coords = [list(c) for c in coords]
        if geom_type == 'polygon':
            geometry = {'type': 'Polygon', 'coordinates': [coords]}
        elif geom_type == 'polyline':
            geometry = {'type': 'LineString', 'coordinates': coords}
        else:
            geometry = {'type': 'Point', 'coordinates': coords[0]}
        props['_label'] = label
        out.append({'type': 'Feature', 'geometry': geometry, 'properties': props})

    fc = {'type': 'FeatureCollection', 'name': layer.name, 'features': out}
    if crs_epsg is not None:
        fc['crs'] = {'type': 'name',
                     'properties': {'name': f'urn:ogc:def:crs:EPSG::{crs_epsg}'}}
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(fc, f, ensure_ascii=False, indent=2)

    log(f'  -> GeoJSON wrote {len(out)} features')
    return ('ok', f'wrote {len(out)} features')
