"""Project summary report (Markdown or HTML), as a job."""
from __future__ import annotations

import html
import os
from collections import Counter, OrderedDict
from dataclasses import dataclass
from datetime import datetime

from .filter import layer_type_key
from .groups import ROLE_LABELS, layer_role
from .naming import render_template
from .sketch import bounds

FORMATS = {'html': '.html', 'md': '.md'}
TYPE_WORDS = {'polygon': 'Polygon', 'polyline': 'Line', 'point': 'Point', 'label': 'Label',
              'empty': 'Empty', 'unknown': 'Unknown'}


@dataclass
class ReportOptions:
    out_dir: str = ''
    fmt: str = 'html'
    with_extents: bool = True

    def validate(self) -> list:
        errs = []
        if self.fmt not in FORMATS:
            errs.append(f'Unknown format {self.fmt!r}.')
        if not self.out_dir:
            errs.append('Choose an output folder.')
        return errs


def collect(session, groups, with_extents: bool = True, ctx=None, now: datetime = None) -> dict:
    """Everything the report shows, as plain data (tables are lists of rows)."""
    now = now or datetime.now()
    layers = session.layers
    types = Counter(layer_type_key(l) for l in layers)
    layer_rows, attention = [], []
    names = Counter(l.name.lower() for l in layers)
    for k, l in enumerate(layers):
        if ctx is not None:
            ctx.check_cancel()
            ctx.progress(k / max(len(layers), 1), f'{k + 1}/{len(layers)}: {l.name}')
        extent = ''
        if with_extents and l.exportable:
            try:
                b = bounds(session.features(l.index))
                if b:
                    extent = f'{b[0]:.1f}, {b[1]:.1f} – {b[2]:.1f}, {b[3]:.1f}'
            except Exception as ex:
                attention.append((l.name, f'could not read geometry: {ex}'))
        tkey = layer_type_key(l)
        layer_rows.append([l.index, l.name, TYPE_WORDS.get(tkey, tkey), ROLE_LABELS[layer_role(l)], l.count,
                           l.db_rows if l.columns else '', ', '.join(c.name for c in l.columns),
                           l.group or '', extent])
        if l.geom_type == 'empty':
            attention.append((l.name, 'empty layer (no objects)'))
        elif l.geom_type == 'unknown':
            attention.append((l.name, f'unsupported object type {l.first_type or "?"}'))
        if l.columns and l.db_rows != l.count:
            attention.append((l.name, f'{l.count} objects but {l.db_rows} attribute rows'))
        if names[l.name.lower()] > 1:
            attention.append((l.name, 'name used by more than one layer'))
    group_rows = []
    for key, members in (groups or OrderedDict()).items():
        roles = Counter(layer_role(m) for m in members)
        group_rows.append([key, len(members), roles.get('plots', 0), roles.get('ab_lines', 0),
                           len(members) - roles.get('plots', 0) - roles.get('ab_lines', 0),
                           sum(m.count for m in members)])
    facts = [('Project', session.name or os.path.basename(session.path or '') or 'project'),
             ('File', session.path or ''),
             ('Map EPSG', session.map_epsg if session.map_epsg else 'unknown'),
             ('Layers', len(layers)),
             ('By type', ', '.join(f'{n} {TYPE_WORDS.get(t, t).lower()}' for t, n in types.most_common())),
             ('Objects', sum(l.count for l in layers)),
             ('Field groups', len(groups or {})),
             ('Generated', now.strftime('%Y-%m-%d %H:%M'))]
    return {'title': f'Project report: {facts[0][1]}', 'facts': facts,
            'groups': (['Field group', 'Layers', 'Plot layers', 'AB-line layers', 'Other', 'Objects'], group_rows),
            'layers': (['#', 'Layer', 'Type', 'Role', 'Objects', 'Attribute rows', 'Columns', 'Field group',
                        'Extent (min x, min y – max x, max y)' if with_extents else 'Extent'], layer_rows),
            'attention': attention}


def _md_cell(v) -> str:
    return str(v).replace('|', '\\|').replace('\n', ' ')


def _md_table(header, rows) -> list:
    out = ['| ' + ' | '.join(header) + ' |', '|' + ' --- |' * len(header)]
    out += ['| ' + ' | '.join(_md_cell(c) for c in r) + ' |' for r in rows]
    return out


def render_markdown(data: dict) -> str:
    L = ['# ' + data['title'], '']
    L += [f'- **{k}:** {_md_cell(v)}' for k, v in data['facts']] + ['']
    L += ['## Needs attention', '']
    L += [f'- **{_md_cell(n)}:** {_md_cell(m)}' for n, m in data['attention']] or ['Nothing found.']
    L += ['', '## Field groups', ''] + _md_table(*data['groups'])
    L += ['', '## Layers', ''] + _md_table(*data['layers']) + ['']
    return '\n'.join(L)


def _html_table(header, rows) -> str:
    e = html.escape
    head = ''.join(f'<th>{e(str(h))}</th>' for h in header)
    body = ''.join('<tr>' + ''.join(f'<td>{e(str(c))}</td>' for c in r) + '</tr>' for r in rows)
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def render_html(data: dict) -> str:
    e = html.escape
    facts = ''.join(f'<li><b>{e(str(k))}:</b> {e(str(v))}</li>' for k, v in data['facts'])
    att = ''.join(f'<li><b>{e(str(n))}:</b> {e(str(m))}</li>' for n, m in data['attention']) \
        or '<li>Nothing found.</li>'
    css = ('body{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#222}'
           'table{border-collapse:collapse;font-size:13px;margin-bottom:20px}'
           'th,td{border:1px solid #ccc;padding:4px 8px;text-align:left}th{background:#eee}'
           'h1{font-size:22px}h2{font-size:17px;margin-top:24px}')
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<title>{e(data["title"])}</title><style>{css}</style></head><body>'
            f'<h1>{e(data["title"])}</h1><ul>{facts}</ul>'
            f'<h2>Needs attention</h2><ul>{att}</ul>'
            f'<h2>Field groups</h2>{_html_table(*data["groups"])}'
            f'<h2>Layers</h2>{_html_table(*data["layers"])}</body></html>\n')


def report_path(session, opts: ReportOptions, now: datetime) -> str:
    project = session.name or os.path.splitext(os.path.basename(session.path or ''))[0] or 'project'
    stem = render_template('{project}_report_{date}_{time}', now=now, project=project)
    return os.path.join(opts.out_dir, stem + FORMATS[opts.fmt])


def run_report(session, groups, opts: ReportOptions, ctx, now: datetime = None) -> str:
    """Write the report; returns its path."""
    now = now or datetime.now()
    errs = opts.validate()
    if errs:
        raise ValueError(' '.join(errs))
    os.makedirs(opts.out_dir, exist_ok=True)
    data = collect(session, groups, opts.with_extents, ctx, now)
    text = render_html(data) if opts.fmt == 'html' else render_markdown(data)
    path = report_path(session, opts, now)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    ctx.done(os.path.basename(path), f'{len(session.layers)} layers')
    for name, msg in data['attention']:
        ctx.warn(name, msg)
    ctx.log(f'  wrote {path}')
    ctx.progress(1.0, 'done')
    return path
