"""Write a built experiment to GeoJSON and/or Shapefile, as a job.

The plots go to ``<name>``, the guidance lines to ``<name>_AB`` and, for a
spray experiment, the lane points to ``<name>_AB_points``: the same pairing
MiniGIS uses for an experiment's layers.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from ..formats.crs import make_transformer, output_epsg, prj_for_epsg
from ..formats.geojson import write_geojson
from ..formats.shp import write_shp
from ..model import Layer
from .experiment import LINE_COLUMNS, Experiment
from .naming import is_under_onedrive, safe_name


@dataclass
class ExperimentExportOptions:
    name: str = ''
    out_dir: str = ''
    geojson: bool = True
    shp: bool = False
    src_epsg: Optional[int] = None    # the system the experiment was placed in
    dst_epsg: Optional[int] = None    # None = keep

    def validate(self) -> list:
        errs = []
        if not self.name.strip():
            errs.append('Give the experiment a name.')
        elif not safe_name(self.name.strip()):
            errs.append('The name has no characters that can be used in a file name.')
        if not self.out_dir.strip():
            errs.append('Choose an output folder.')
        if not (self.geojson or self.shp):
            errs.append('Choose at least one format.')
        if self.dst_epsg is not None and self.src_epsg is None:
            errs.append('Converting to another coordinate system needs the system '
                        'the experiment is placed in.')
        return errs


def experiment_layers(exp: Experiment, name: str, epsg: Optional[int] = None) -> list:
    """[(Layer, features)] for the plots, the lines and the lane points."""
    base = name.strip()
    out = []
    for suffix, geom, feats, cols in (
            ('', 'polygon', exp.parcels, exp.parcel_columns),
            ('_AB', 'polyline', exp.lines, exp.line_columns),
            ('_AB_points', 'point', exp.points, ())):
        if not feats:
            continue
        out.append((Layer(index=len(out), name=safe_name(base + suffix),
                          source_name=base + suffix + '.shp', geom_type=geom,
                          count=len(feats), columns=list(cols),
                          db_rows=len(feats) if cols else 0, epsg=epsg), feats))
    return out


def planned_files(exp: Experiment, opts: ExperimentExportOptions) -> list:
    """File names the export will write, for showing before it runs."""
    exts = (['.geojson'] if opts.geojson else []) + (['.shp'] if opts.shp else [])
    return [lyr.name + ext for lyr, _ in experiment_layers(exp, opts.name)
            for ext in exts]


def run_experiment_export(exp: Experiment, opts: ExperimentExportOptions, ctx) -> None:
    errs = opts.validate()
    if errs:
        raise ValueError(' '.join(errs))
    out_dir = opts.out_dir.strip()
    os.makedirs(out_dir, exist_ok=True)
    if is_under_onedrive(out_dir):
        ctx.log(f'[WARN] {out_dir} is under OneDrive; files written there can be '
                'truncated', True)
    out_epsg = output_epsg(opts.src_epsg, opts.dst_epsg)
    transformer = make_transformer(opts.src_epsg, opts.dst_epsg)
    wkt = prj_for_epsg(out_epsg) if opts.shp else ''
    if opts.shp and not wkt:
        ctx.warn(opts.name, 'No coordinate system given: the Shapefiles have no .prj '
                            'file.' if out_epsg is None else
                 f'No .prj text for EPSG {out_epsg}: the Shapefiles have no .prj file.')
    layers = experiment_layers(exp, opts.name, out_epsg)
    for k, (lyr, feats) in enumerate(layers):
        ctx.check_cancel()
        ctx.progress(k / len(layers), lyr.name)
        try:
            if opts.geojson:
                write_geojson(lyr, feats, out_dir, transformer, out_epsg, ctx.log)
            if opts.shp:
                write_shp(lyr, feats, out_dir, transformer, wkt, ctx.log)
            ctx.done(lyr.name, f'{len(feats)} objects')
        except Exception as ex:
            ctx.fail(lyr.name, str(ex))
            ctx.log(f'[ERROR] {lyr.name}: {ex}', True)
    ctx.progress(1.0, 'done')
