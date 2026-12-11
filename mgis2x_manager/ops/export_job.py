"""SHP / GeoJSON export of selected layers as a job (see :mod:`mgis2x_manager.jobs`)."""
from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from ..formats.crs import make_transformer, output_epsg, prj_for_epsg
from ..formats.geojson import write_geojson
from ..formats.shp import write_shp
from .naming import is_under_onedrive

_TYPE_WORDS = {'polygon': ('polygon', 'polygons'), 'polyline': ('line', 'lines'),
               'point': ('point layer', 'point layers')}


@dataclass
class ExportOptions:
    """What to write and where.

    ``prj_wkt`` None = generate from the output EPSG; ``geojson_crs`` None =
    the output EPSG. Reprojection happens when both EPSG codes are set and
    differ.
    """
    shp_dir: str = ''
    geojson_dir: str = ''
    src_epsg: Optional[int] = None
    dst_epsg: Optional[int] = None
    geojson_crs: Optional[int] = None
    prj_wkt: Optional[str] = None
    split_by_geom: bool = False

    @property
    def out_epsg(self) -> Optional[int]:
        return output_epsg(self.src_epsg, self.dst_epsg)

    def validate(self) -> list:
        errs = []
        if not self.shp_dir and not self.geojson_dir:
            errs.append('Choose at least one format and its folder.')
        return errs


def exportable(layers) -> list:
    return [l for l in layers if l.exportable]


def plan_summary(layers, opts: ExportOptions) -> str:
    """One plain sentence describing the export, shown before running it."""
    ok = exportable(layers)
    n_skip = len(layers) - len(ok)
    c = Counter(l.geom_type for l in ok)
    kinds = ', '.join(f'{n} {_TYPE_WORDS[g][n != 1]}' for g, n in c.items())
    fmts = []
    if opts.geojson_dir:
        fmts.append(f'GeoJSON in {opts.geojson_dir}')
    if opts.shp_dir:
        fmts.append(f'Shapefile in {opts.shp_dir}')
    s = f'Export {len(ok)} layer{"s" if len(ok) != 1 else ""}'
    if kinds:
        s += f' ({kinds})'
    if fmts:
        s += ' to ' + ' and '.join(fmts)
    s += ', one file per layer'
    if opts.split_by_geom:
        s += ' in a subfolder per geometry type'
    if opts.out_epsg is not None:
        s += f', EPSG {opts.out_epsg}'
    s += '.'
    if n_skip:
        s += f' {n_skip} empty or unsupported layer{"s" if n_skip != 1 else ""} will be skipped.'
    return s


def run_export(session, layers, opts: ExportOptions, ctx) -> None:
    """Write each layer; report through ``ctx`` (done / skip / fail, progress)."""
    targets = [(d, kind) for d, kind in ((opts.geojson_dir, 'geojson'), (opts.shp_dir, 'shp')) if d]
    for d, kind in targets:
        os.makedirs(d, exist_ok=True)
        if is_under_onedrive(d):
            ctx.log(f'[WARN] {d} is under OneDrive; files written there can be truncated', True)
    out_epsg = opts.out_epsg
    transformer = make_transformer(opts.src_epsg, opts.dst_epsg)
    wkt = prj_for_epsg(out_epsg) if opts.prj_wkt is None else opts.prj_wkt
    if opts.shp_dir and out_epsg is not None and not wkt:
        ctx.log(f'[WARN] No .prj text available for EPSG {out_epsg}; .prj files skipped', True)
    gcrs = opts.geojson_crs if opts.geojson_crs is not None else out_epsg

    total = len(layers)
    for k, lyr in enumerate(layers):
        ctx.check_cancel()
        ctx.progress(k / total if total else 1.0, f'{k + 1}/{total}: {lyr.name}')
        if not lyr.exportable:
            ctx.skip(lyr.name, 'no objects' if lyr.geom_type == 'empty'
                     else f'unsupported geometry ({lyr.first_type or lyr.geom_type})')
            continue
        try:
            feats = session.features(lyr.index)
            ctx.log(f'[{lyr.index}] {lyr.name}: {len(feats)} objects, geom={lyr.geom_type}')
            if lyr.columns and lyr.db_rows != len(feats):
                ctx.log(f'  [WARN] {lyr.name}: {len(feats)} objects but {lyr.db_rows} DB rows; '
                        f'attributes are paired by position and may be misaligned', True)
            for d, kind in targets:
                out = os.path.join(d, lyr.geom_type) if opts.split_by_geom else d
                os.makedirs(out, exist_ok=True)
                if kind == 'geojson':
                    write_geojson(lyr, feats, out, transformer, gcrs, ctx.log)
                else:
                    write_shp(lyr, feats, out, transformer, wkt, ctx.log)
            ctx.done(lyr.name, f'{len(feats)} objects')
        except Exception as ex:
            ctx.fail(lyr.name, str(ex))
            ctx.log(f'[ERROR] {lyr.name}: {ex}', True)
    ctx.progress(1.0, 'done')
