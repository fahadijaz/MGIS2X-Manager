"""KML export for Google My Maps, as a job.

Two modes, polygon layers only (AB lines and other line layers are never
exported to KML):

- ``plots``: one KML per layer with every plot polygon of that layer
  (one My Maps layer per field).
- ``outlines``: one KML for all selected layers with one polygon per layer,
  built from the layer's corners and named after the layer (all fields in
  a single My Maps layer).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from ..formats import kml
from ..formats.common import iter_writable
from ..formats.crs import make_transformer
from .naming import is_under_onedrive, render_template, unique_stem
from .outline import field_outline

MODES = ('plots', 'outlines')
DEFAULT_TEMPLATES = {'plots': '{project}_{layer}_{date}_{time}',
                     'outlines': '{project}_field_outlines_{date}_{time}'}
NAME_LABEL, NAME_LAYER_N = 'label', 'layer_n'   # or 'attr:<column>'
MY_MAPS_LAYER_LIMIT = 10


@dataclass
class MyMapsOptions:
    mode: str = 'plots'
    out_dir: str = ''
    template: str = ''                  # '' = DEFAULT_TEMPLATES[mode]
    subfolder: bool = False             # put files in export_<date>_<time>/
    name_from: str = NAME_LABEL         # plots mode: 'label', 'layer_n' or 'attr:<column>'
    method: str = 'corners'             # outlines mode: 'corners' or 'hull'
    src_epsg: Optional[int] = None
    decimals: int = 7
    include_attrs: bool = True
    kmz: bool = False
    plot_color: str = '#1565C0'
    outline_color: str = '#E65100'
    fit_ratio: float = 1.5

    @property
    def effective_template(self) -> str:
        return self.template.strip() or DEFAULT_TEMPLATES[self.mode]

    def validate(self) -> list:
        errs = []
        if self.mode not in MODES:
            errs.append(f'Unknown mode {self.mode!r}.')
        if not self.out_dir:
            errs.append('Choose an output folder.')
        if self.src_epsg is None:
            errs.append('The source EPSG is needed to place the shapes in Google My Maps.')
        if not 0 <= self.decimals <= 12:
            errs.append('Coordinate decimals must be between 0 and 12.')
        return errs


def polygon_layers(layers) -> tuple:
    """(polygon layers, other layers). Only polygons go to KML."""
    keep = [l for l in layers if l.geom_type == 'polygon']
    return keep, [l for l in layers if l.geom_type != 'polygon']


def output_dir(opts: MyMapsOptions, now: datetime) -> str:
    if opts.subfolder:
        return os.path.join(opts.out_dir, 'export_' + now.strftime('%Y%m%d_%H%M'))
    return opts.out_dir


def file_stems(layers, opts: MyMapsOptions, project: str, now: datetime) -> list:
    """Filename stems in export order (one per layer, or one for outlines)."""
    used = set()
    if opts.mode == 'outlines':
        return [unique_stem(render_template(opts.effective_template, now=now, project=project,
                                            layer='field_outlines', field='fields', n=1), used)]
    return [unique_stem(render_template(opts.effective_template, now=now, project=project, layer=l.name,
                                        field=l.group or l.name, n=i), used)
            for i, l in enumerate(layers, 1)]


def plan_summary(layers, opts: MyMapsOptions, project: str = 'project', now: datetime = None) -> str:
    now = now or datetime.now()
    polys, others = polygon_layers(layers)
    lines = sum(1 for l in others if l.geom_type == 'polyline')
    n = len(polys)
    if opts.mode == 'plots':
        s = (f'Write {n} KML file{"s" if n != 1 else ""}, one per field, with every plot polygon '
             f'(each file becomes one My Maps layer).')
    else:
        s = (f'Write 1 KML file with {n} field outline{"s" if n != 1 else ""} '
             f'({"4 corners each" if opts.method == "corners" else "convex hull"}), '
             f'named after their layers (one My Maps layer).')
    stems = file_stems(polys, opts, project, now)
    if stems:
        ext = '.kmz' if opts.kmz else '.kml'
        s += f' First file: {stems[0]}{ext}'
        if opts.out_dir:
            s += f' in {output_dir(opts, now)}'
        s += '.'
    if lines:
        s += f' {lines} line layer{"s" if lines != 1 else ""} (AB lines) ignored: KML never includes them.'
    other = len(others) - lines
    if other:
        s += f' {other} point or other layer{"s" if other != 1 else ""} ignored.'
    if opts.mode == 'plots' and n > MY_MAPS_LAYER_LIMIT:
        s += f' Note: My Maps allows about {MY_MAPS_LAYER_LIMIT} layers per map.'
    return s


def run_mymaps(session, layers, opts: MyMapsOptions, ctx, now: datetime = None) -> None:
    """Write the KML file(s); report through ``ctx``."""
    now = now or datetime.now()
    errs = opts.validate()
    if errs:
        raise ValueError(' '.join(errs))
    polys, others = polygon_layers(layers)
    for l in others:
        ctx.skip(l.name, 'line layer: KML never includes AB lines' if l.geom_type == 'polyline'
                 else f'{l.geom_type} layer: only polygon layers go to My Maps')
    out_dir = output_dir(opts, now)
    os.makedirs(out_dir, exist_ok=True)
    if is_under_onedrive(out_dir):
        ctx.log(f'[WARN] {out_dir} is under OneDrive; files written there can be truncated', True)
    transformer = make_transformer(opts.src_epsg, 4326) if opts.src_epsg != 4326 else None
    project = session.name or os.path.splitext(os.path.basename(session.path or ''))[0] or 'project'
    stems = file_stems(polys, opts, project, now)
    files = []

    if opts.mode == 'plots':
        st = [kml.style('plot', opts.plot_color, 1.5, 0x40)]
        for k, (lyr, stem) in enumerate(zip(polys, stems)):
            ctx.check_cancel()
            ctx.progress(k / max(len(polys), 1), f'{k + 1}/{len(polys)}: {lyr.name}')
            try:
                feats = session.features(lyr.index)
                pms = []
                for i, (ring, attrs, label) in enumerate(iter_writable(feats, 'polygon', transformer), 1):
                    data = None
                    if opts.include_attrs:
                        data = dict(attrs)
                        data['layer'] = lyr.name
                        if lyr.group:
                            data['field'] = lyr.group
                    pms.append(kml.placemark(_name_for(label, attrs, i, lyr, opts.name_from),
                                             ring, 'plot', opts.decimals, label, data))
                if not pms:
                    ctx.skip(lyr.name, 'no drawable polygons')
                    continue
                written = kml.write_documents(kml.chunk(pms, lyr.name, st), out_dir, stem, opts.kmz)
                files += written
                msg = f'{len(pms)} plots in {len(written)} file{"s" if len(written) != 1 else ""}'
                ctx.done(lyr.name, msg)
                ctx.log(f'  -> {lyr.name}: {msg}')
                if len(written) > 1:
                    ctx.warn(lyr.name, f'split into {len(written)} files to stay under My Maps limits '
                                       f'({kml.MAX_FEATURES} features / 5 MB per file)')
            except Exception as ex:
                ctx.fail(lyr.name, str(ex))
                ctx.log(f'[ERROR] {lyr.name}: {ex}', True)
        if len(files) > MY_MAPS_LAYER_LIMIT:
            ctx.log(f'[WARN] {len(files)} files: My Maps allows about {MY_MAPS_LAYER_LIMIT} layers per map', True)
    else:
        st = [kml.style('outline', opts.outline_color, 3, 0x30, label_scale=0.9)]
        pms = []
        for k, lyr in enumerate(polys):
            ctx.check_cancel()
            ctx.progress(k / max(len(polys), 1), f'{k + 1}/{len(polys)}: {lyr.name}')
            try:
                o = field_outline(session.features(lyr.index), opts.method, opts.fit_ratio)
                if o is None:
                    ctx.skip(lyr.name, 'no drawable polygons')
                    continue
                ring = o.corners
                if transformer is not None:
                    ring = [tuple(transformer.transform(x, y)) for x, y in ring]
                data = {'plots': o.plot_count, 'area_ha': round(o.area_ha, 3), 'method': o.method,
                        'project': project}
                if lyr.group:
                    data['field'] = lyr.group
                if o.ratio is not None:
                    data['outline_to_plot_area'] = round(o.ratio, 2)
                pms.append(kml.placemark(lyr.name, ring, 'outline', opts.decimals, '', data))
                ctx.done(lyr.name, f'{o.plot_count} plots, {o.area_ha:.2f} ha')
                for flag in o.flags:
                    ctx.warn(lyr.name, flag)
            except Exception as ex:
                ctx.fail(lyr.name, str(ex))
                ctx.log(f'[ERROR] {lyr.name}: {ex}', True)
        if pms:
            files = kml.write_documents(kml.chunk(pms, f'{project} field outlines', st), out_dir, stems[0], opts.kmz)
    for path, size, count in files:
        ctx.log(f'  wrote {os.path.basename(path)}: {count} features, {size / 1000:.0f} kB')
    ctx.progress(1.0, 'done')


def _name_for(label, attrs, i, layer, name_from) -> str:
    """Placemark title: the MiniGIS label, an attribute, or '<layer> <n>' as fallback."""
    if name_from == NAME_LABEL and label:
        return label
    if name_from.startswith('attr:'):
        v = attrs.get(name_from[5:])
        if v not in (None, ''):
            return str(v)
    return f'{layer.name} {i}'
