"""v0.1 export API, now a thin facade over the split modules.

The pipeline lives in:

- :mod:`mgis2x_manager.vendor` (CLR start-up, DLL loading, project reader),
- :mod:`mgis2x_manager.model` (neutral layer model),
- :mod:`mgis2x_manager.formats` (SHP / GeoJSON writers, CRS helpers),
- :mod:`mgis2x_manager.ops` (naming, filters, diff).

This module keeps every name the page and the v0.1 tests import, with
unchanged behaviour and log messages. New code should import from the
modules above. It will be removed once nothing imports it.
"""
from __future__ import annotations

from typing import Callable, Optional

from .errors import INSTALL_HINT, MGISUnavailableError  # noqa: F401
from .formats.crs import (PRJ_25832, make_transformer, output_epsg,  # noqa: F401
                          prj_for_epsg)
from .formats.geojson import write_geojson
from .formats.shp import SHP_AVAILABLE, dbf_field_names, dbf_field_spec, write_shp  # noqa: F401
from .ops.filter import select_layers  # noqa: F401
from .ops.naming import (is_under_onedrive, safe_name,  # noqa: F401
                         strip_shp_extension)
from .vendor.clr import (_ensure_dotnet, get_assembly, is_available,  # noqa: F401
                         load_all_dlls)
from .vendor.reader import (clean_value, collect_objects, datarow_to_dict,  # noqa: F401
                            features_from_objects, get_coords, infer_geometry_type,
                            is_dbnull, layer_dbtable, layer_name, load_project,
                            pointdbl_to_xy, read_layer, read_session)


def scan_layers(proj, should_stop: Optional[Callable[[], bool]] = None) -> list:
    """Classify every layer of a loaded vendor project.

    Returns
    -------
    list[dict]
        One entry per layer: ``index``, ``name``, ``geom`` ('point',
        'polyline', 'polygon', 'unknown' or 'empty'), ``count`` and
        ``has_db``.
    """
    return read_session(proj, should_stop=should_stop).scan_entries()


def check_row_count(layer, n_objects: int, log) -> None:
    """Warn when object and DB-row counts differ (call only for layers
    that have a table).

    Attributes are paired with objects by position, so a mismatch means
    the pairing is probably wrong for this layer.
    """
    if layer.db_rows != n_objects:
        log(f'  [WARN] {layer.name}: {n_objects} objects but {layer.db_rows} DB '
            f'rows; attributes are paired by position and may be '
            f'misaligned', True)


def _prepare_layer(proj, layer_index: int, log):
    """Read a layer for export. Returns (layer, features) or (status, msg)."""
    vl = proj.Map.Layer[layer_index]
    layer, objects = read_layer(vl, layer_index)
    if not objects:
        log(f'[{layer_index}] {layer.name}: no objects, skipped', True)
        return ('skipped', 'no objects')
    log(f'[{layer_index}] {layer.name}: {len(objects)} objects, '
        f'geom={layer.geom_type}')
    if layer.geom_type == 'unknown':
        msg = f'Unsupported geometry type: {layer.first_type}'
        log(f'[WARN] {msg}', True)
        return ('failed', msg)
    feats = features_from_objects(objects, layer.geom_type, layer_dbtable(vl))
    return (layer, feats)


def _has_table(vl) -> bool:
    return layer_dbtable(vl) is not None


def export_layer_to_shp(proj, layer_index: int, out_dir: str,
                        src_epsg: Optional[int], dst_epsg: Optional[int],
                        epsg_prj: str, log: Callable[[str, bool], None]) -> tuple:
    """Export one vendor layer to an ESRI Shapefile.

    Reprojection happens only when both EPSG codes are set and differ.
    ``epsg_prj`` is the .prj WKT ('' skips it). Returns (status, message)
    with status 'ok', 'skipped' or 'failed'.
    """
    if not SHP_AVAILABLE:
        raise MGISUnavailableError('pyshp not installed. Install via: ' + INSTALL_HINT)
    prep = _prepare_layer(proj, layer_index, log)
    if isinstance(prep[0], str):
        return prep
    layer, feats = prep
    transformer = make_transformer(src_epsg, dst_epsg)
    if _has_table(proj.Map.Layer[layer_index]):
        check_row_count(layer, len(feats), log)
    return write_shp(layer, feats, out_dir, transformer, epsg_prj, log)


def export_layer_to_geojson(proj, layer_index: int, out_dir: str,
                            src_epsg: Optional[int], dst_epsg: Optional[int],
                            geojson_crs_epsg: Optional[int],
                            log: Callable[[str, bool], None]) -> tuple:
    """Export one vendor layer to a GeoJSON FeatureCollection.

    ``geojson_crs_epsg`` adds a ``crs`` member when set. Returns (status,
    message) with status 'ok', 'skipped' or 'failed'.
    """
    prep = _prepare_layer(proj, layer_index, log)
    if isinstance(prep[0], str):
        return prep
    layer, feats = prep
    transformer = make_transformer(src_epsg, dst_epsg)
    if _has_table(proj.Map.Layer[layer_index]):
        check_row_count(layer, len(feats), log)
    return write_geojson(layer, feats, out_dir, transformer, geojson_crs_epsg, log)
