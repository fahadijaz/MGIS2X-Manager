"""Command line: the browser's filters and the exports, without the window.

``mgis2x-manager`` with no arguments starts the app; with a command it runs
here and never imports Flet::

    mgis2x-manager layers  --project P [filters] [--json]
    mgis2x-manager export  --project P --geojson DIR [--shp DIR] [filters] [--dry-run]
    mgis2x-manager mymaps  --project P --out DIR [--mode plots|outlines] [filters] [--dry-run]
    mgis2x-manager report  --project P --out DIR [--format html|md]
    mgis2x-manager add-trial --project P --trial T.trial.json [--out NEW.mgis2x]
                           (a trial from the field planner into a NEW copy of the project)
    mgis2x-manager compare-exports --ours PATH... --minigis PATH... [--out REPORT.md] [--ignore-position]
                           (our files against MiniGIS's: projects, GeoJSON, KML, shapefiles,
                           WINTERSTEIGER zip, Trimble AgGPS folder; says what to change)
    mgis2x-manager doctor  (checks that this PC can read MiniGIS projects)
    mgis2x-manager check-reader --project P  (compares the built-in reader with the MiniGIS DLLs)

Projects are read with the MiniGIS DLLs when their folder is set and .NET
works AND Settings say to use them, otherwise with the built-in reader;
--reader dll|native forces one.

Filters: --name "lindmark -old" --type polygon --group lindmark_2026
--min-objects N --max-objects N --with-attrs/--without-attrs --set NAME
(a selection set saved in the app). --preset NAME loads a dialog preset;
flags given on the command line win over it.

Exit codes: 0 ok, 1 something failed or nothing matched, 2 bad arguments or
the project could not be opened, 130 interrupted.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .jobs import JobRunner
from .ops.export_job import ExportOptions, plan_summary as export_summary, run_export
from .ops.filter import TYPE_CHOICES, LayerFilter, apply_filter, layer_type_key
from .ops.groups import GroupRules, assign_groups
from .ops.mymaps_job import MyMapsOptions, plan_summary as mymaps_summary, run_mymaps
from .ops.presets import get_preset
from .ops.report import FORMATS as REPORT_FORMATS, ReportOptions, run_report
from .paths import app_dir, default_dll_dir, is_frozen
from .settings import get_project_state, load_settings, uses_dlls

USAGE_ERROR, FAILED, OK, INTERRUPTED = 2, 1, 0, 130


class CliError(Exception):
    """Bad arguments or unusable input: printed, exit code 2."""


def _add_common(p):
    p.add_argument('--project', required=True, help='the .mgis2x file (opened read-only)')
    p.add_argument('--dll-dir', help='MiniGIS DLL folder (default: the one saved in the app)')
    p.add_argument('--reader', choices=('auto', 'dll', 'native'), default='auto',
                   help='auto: the built-in reader, unless Settings say to use the MiniGIS DLLs')
    f = p.add_argument_group('filters (as in the layer browser)')
    f.add_argument('--name', default='', help='words that must all appear; -word excludes')
    f.add_argument('--type', action='append', choices=TYPE_CHOICES, default=[], help='repeatable')
    f.add_argument('--group', action='append', default=[], help='field group key; repeatable')
    f.add_argument('--min-objects', type=int)
    f.add_argument('--max-objects', type=int)
    a = f.add_mutually_exclusive_group()
    a.add_argument('--with-attrs', dest='has_attrs', action='store_const', const=True)
    a.add_argument('--without-attrs', dest='has_attrs', action='store_const', const=False)
    f.add_argument('--set', dest='selection_set', help='a selection set saved in the app for this project')
    p.add_argument('-v', '--verbose', action='store_true', help='print the full log')


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog='mgis2x-manager', description='MiniGIS V2 project tools. '
                                 'Run without a command to start the app.')
    sub = ap.add_subparsers(dest='command', required=True)

    p = sub.add_parser('layers', help='list layers')
    _add_common(p)
    p.add_argument('--json', action='store_true', help='machine-readable output')

    p = sub.add_parser('export', help='Shapefile / GeoJSON, one file per layer')
    _add_common(p)
    p.add_argument('--preset', help='an Export preset saved in the app')
    p.add_argument('--geojson', metavar='DIR')
    p.add_argument('--shp', metavar='DIR')
    p.add_argument('--src-epsg', type=int)
    p.add_argument('--dst-epsg', type=int)
    p.add_argument('--split', action='store_true', default=None, help='subfolder per geometry type')
    p.add_argument('--dry-run', action='store_true', help='show what would be written, write nothing')

    p = sub.add_parser('mymaps', help='KML for Google My Maps (polygon layers only)')
    _add_common(p)
    p.add_argument('--preset', help='a My Maps preset saved in the app')
    p.add_argument('--out', metavar='DIR')
    p.add_argument('--mode', choices=('plots', 'outlines'))
    p.add_argument('--method', choices=('corners', 'hull'), help='outline shape')
    p.add_argument('--template', help='file name template, e.g. {project}_{layer}_{date}_{time}')
    p.add_argument('--name-from', help="plot names: label, layer_n or attr:<column>")
    p.add_argument('--subfolder', action='store_true', default=None)
    p.add_argument('--src-epsg', type=int)
    p.add_argument('--decimals', type=int)
    p.add_argument('--no-attrs', dest='include_attrs', action='store_false', default=None)
    p.add_argument('--kmz', action='store_true', default=None)
    p.add_argument('--dry-run', action='store_true')

    p = sub.add_parser('report', help='project report (HTML or Markdown)')
    _add_common(p)
    p.add_argument('--out', metavar='DIR', required=True)
    p.add_argument('--format', choices=tuple(REPORT_FORMATS), default='html')
    p.add_argument('--no-extents', action='store_true')

    p = sub.add_parser('add-trial', help='save a copy of a project with a trial from the field planner added')
    p.add_argument('--project', required=True, help='the .mgis2x file (only read)')
    p.add_argument('--trial', required=True, help='the trial file saved by the planner ("Trial file for MiniGIS")')
    p.add_argument('--out', default='', help='the new .mgis2x file (default: "<project> with <trial>.mgis2x" beside the project)')

    p = sub.add_parser('compare-exports', help="compare our files with MiniGIS's and list what to change in ours")
    p.add_argument('--ours', nargs='+', required=True, metavar='PATH',
                   help='files, folders or zips made by the planner or by this program')
    p.add_argument('--minigis', nargs='+', required=True, metavar='PATH',
                   help='the same trial or layers as files, folders or zips made by MiniGIS')
    p.add_argument('--out', metavar='FILE', help='also save the report (Markdown; .json for the raw list)')
    p.add_argument('--tol', type=float, default=0.01, help='positions closer than this are the same, in metres (default 0.01)')
    p.add_argument('--match', type=float, default=0.75,
                   help='how far apart two shapes may be and still be taken as the same shape, in metres (default 0.75)')
    p.add_argument('--layer', default='', help='only layers and files whose name holds all these words')
    p.add_argument('--pair', action='append', default=[], metavar='OURS=MINIGIS',
                   help='compare these two layers with each other (part of a name each); repeatable')
    p.add_argument('--ignore-position', action='store_true',
                   help='the two were placed in different spots: lay MiniGIS\'s layers on ours before comparing')
    p.add_argument('--json', action='store_true', help='print the raw list instead of the report')

    sub.add_parser('doctor', help='check that this PC can read MiniGIS projects')

    p = sub.add_parser('check-reader', help='compare the built-in reader with the MiniGIS DLLs on one project')
    p.add_argument('--project', required=True)
    p.add_argument('--dll-dir', help='MiniGIS DLL folder (default: the one saved in the app)')
    p.add_argument('--tol', type=float, default=1e-6, help='coordinate tolerance (default 0.000001)')
    return ap


def _filter(args) -> LayerFilter:
    return LayerFilter(text=args.name, types=frozenset(args.type), groups=frozenset(args.group),
                       min_count=args.min_objects, max_count=args.max_objects, has_attrs=args.has_attrs)


def select(session, args, settings) -> tuple:
    """(groups, matching layers in layer order) for the command-line filters."""
    state = get_project_state(settings, session.path)
    groups = assign_groups(session.layers, GroupRules.from_settings(settings), state.get('group_overrides'))
    layers = apply_filter(session.layers, _filter(args))
    if args.selection_set:
        names = state['selection_sets'].get(args.selection_set)
        if names is None:
            known = ', '.join(sorted(state['selection_sets'])) or 'none saved'
            raise CliError(f'No selection set "{args.selection_set}" for this project ({known}).')
        wanted = set(names)
        layers = [l for l in layers if l.source_name in wanted]
    return groups, layers


def _preset(settings, kind, name):
    if not name:
        return {}
    p = get_preset(settings, kind, name)
    if p is None:
        raise CliError(f'No {kind} preset "{name}".')
    return p


def _pick(cli_value, preset, key, default=None):
    return cli_value if cli_value is not None else preset.get(key, default)


def export_options(args, settings, map_epsg) -> ExportOptions:
    p = _preset(settings, 'export', args.preset)
    geo = args.geojson if args.geojson is not None else (p.get('geojson_dir') if p.get('geojson') else None)
    shp = args.shp if args.shp is not None else (p.get('shp_dir') if p.get('shp') else None)
    opts = ExportOptions(geojson_dir=geo or '', shp_dir=shp or '',
                         src_epsg=_pick(args.src_epsg, p, 'src_epsg') or map_epsg,
                         dst_epsg=_pick(args.dst_epsg, p, 'dst_epsg'),
                         split_by_geom=bool(_pick(args.split, p, 'split', False)))
    if isinstance(opts.dst_epsg, str):
        opts.dst_epsg = int(opts.dst_epsg) if opts.dst_epsg else None
    errs = opts.validate()
    if errs:
        raise CliError(errs[0] + ' Use --geojson DIR and/or --shp DIR.')
    return opts


def mymaps_options(args, settings, map_epsg) -> MyMapsOptions:
    p = _preset(settings, 'mymaps', args.preset)
    opts = MyMapsOptions(mode=_pick(args.mode, p, 'mode', 'plots'), out_dir=_pick(args.out, p, 'out_dir', '') or '',
                         template=_pick(args.template, p, 'template', '') or '',
                         subfolder=bool(_pick(args.subfolder, p, 'subfolder', False)),
                         name_from=_pick(args.name_from, p, 'name_from', 'label') or 'label',
                         method=_pick(args.method, p, 'method', 'corners'),
                         src_epsg=_pick(args.src_epsg, p, 'src_epsg') or map_epsg,
                         decimals=_pick(args.decimals, p, 'decimals', 7),
                         include_attrs=bool(_pick(args.include_attrs, p, 'include_attrs', True)),
                         kmz=bool(_pick(args.kmz, p, 'kmz', False)))
    errs = opts.validate()
    if errs:
        raise CliError(errs[0] + (' Use --out DIR.' if not opts.out_dir else '')
                       + (' Use --src-epsg.' if opts.src_epsg is None else ''))
    return opts


def _layer_row(l) -> dict:
    return {'index': l.index, 'name': l.name, 'source_name': l.source_name, 'type': layer_type_key(l),
            'objects': l.count, 'attribute_rows': l.db_rows, 'columns': [c.name for c in l.columns],
            'group': l.group}


def _print_table(layers, out):
    rows = [(str(l.index), l.name, layer_type_key(l), str(l.count), str(len(l.columns)) if l.columns else '',
             l.group or '') for l in layers]
    head = ('#', 'Layer', 'Type', 'Objects', 'Attrs', 'Field group')
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(head)]
    line = lambda r: '  '.join(c.ljust(w) for c, w in zip(r, widths)).rstrip()  # noqa: E731
    print(line(head), file=out)
    for r in rows:
        print(line(r), file=out)


def _print_result(res, out, err):
    print(res.summary(), file=out)
    for label, items in (('Failed', res.failed), ('Check', res.warnings), ('Skipped', res.skipped)):
        for name, why in items:
            print(f'  {label}: {name}: {why}', file=err if label == 'Failed' else out)


def doctor(settings, out) -> int:
    """Print what the program found on this PC; 0 when MiniGIS projects can be read."""
    import platform
    from . import __version__
    from .vendor import clr
    print(f'MGIS2X Manager {__version__}', file=out)
    print(f'Python {platform.python_version()} ({"packaged build" if is_frozen() else "from source"})', file=out)
    print(f'Program folder: {app_dir()}', file=out)
    print('Projects are read with: ' + ('the MiniGIS DLLs (set in Settings)' if uses_dlls(settings)
                                         else 'the built-in reader (needs no DLLs and no .NET)'), file=out)
    ok, why = clr.is_available()
    if ok:
        where = clr.runtime_directory()
        kind = 'bundled with the program' if clr._BUNDLED_DOTNET else 'installed on this PC'
        print(f'.NET runtime: {kind}' + (f' ({where})' if where else ''), file=out)
        print('MiniGIS support: ready', file=out)
    else:
        print(f'MiniGIS support: NOT ready. {why}', file=out)
    dll = settings.get('mgis_dll') or default_dll_dir()
    dll_ok, msg = clr.check_dll_dir(dll)
    print(f'MiniGIS DLL folder: {dll or "(not set)"}: {msg}', file=out)
    return OK if ok else FAILED


def pick_loader(reader: str, dll: str, err, prefer_dll: bool = False) -> tuple:
    """(loader, reader used) for --reader auto|dll|native.

    ``auto`` is the built-in reader unless ``prefer_dll`` (Settings: reader = dll) and the DLLs work.
    """
    from .formats.mgis2x_native import load_session as native_loader
    if reader == 'native' or (reader == 'auto' and not prefer_dll):
        return native_loader, 'native'
    from .vendor import clr
    ok, msg = clr.check_dll_dir(dll)
    if reader == 'dll':
        if not ok:
            raise CliError(f'MiniGIS DLL folder: {msg} Use --dll-dir or set it in the app.')
        from .vendor.reader import load_session as dll_loader
        return dll_loader, 'dll'
    if ok and clr.is_available()[0]:
        from .vendor.reader import load_session as dll_loader
        return dll_loader, 'dll'
    print('Reading with the built-in reader (MiniGIS DLLs not used).', file=err)
    return native_loader, 'native'


def _open(runner, loader, dll, path):
    holder = {}
    runner.start('Open project', lambda ctx: holder.setdefault('s', loader(dll, path, ctx)))
    if runner.last_result.status != 'ok':
        raise CliError(f'Could not open the project: {runner.last_result.error}')
    return holder['s'], runner.last_result.duration


def check_reader(args, settings, out, err, loaders=None) -> int:
    """Read one project with both readers and list every difference. 0 = identical."""
    from .ops.diff import compare_readers, format_comparison
    if not os.path.isfile(args.project):
        raise CliError(f'Project not found: {args.project}')
    dll = args.dll_dir or settings.get('mgis_dll') or default_dll_dir()
    if loaders is None:
        loaders = (pick_loader('dll', dll, err)[0], pick_loader('native', dll, err)[0])
    runner = JobRunner(spawn=lambda fn: fn())
    a, ta = _open(runner, loaders[0], dll, args.project)
    b, tb = _open(runner, loaders[1], dll, args.project)
    for label, s, t in (('MiniGIS DLLs:   ', a, ta), ('Built-in reader:', b, tb)):
        print(f'{label} {len(s.layers)} layers, {sum(l.count for l in s.layers)} objects, opened in {t:.1f} s', file=out)
    lines, bad = format_comparison(compare_readers(a, b, tol=args.tol), 'DLLs', 'built-in')
    for line in lines:
        print(line, file=out)
    if not bad:
        print('No differences.', file=out)
        return OK
    print(f'{bad} difference(s) in total. Copy everything above when reporting.', file=out)
    return FAILED


def compare_exports(args, out, err) -> int:
    """Our files against MiniGIS's. 0 = nothing to fix or check, 1 = differences, 2 = could not compare."""
    from .ops.export_compare import CompareError, compare, format_report, to_json
    forced = []
    for item in args.pair:
        if '=' not in item:
            print(f'Error: --pair takes OURS=MINIGIS, got {item!r}', file=err)
            return USAGE_ERROR
        forced.append(tuple(part.strip() for part in item.split('=', 1)))
    try:
        c = compare(args.ours, args.minigis, tol=args.tol, radius=args.match, words=args.layer, forced=forced,
                    ignore_position=args.ignore_position)
    except CompareError as ex:
        print(f'Error: {ex}', file=err)
        return USAGE_ERROR
    report = format_report(c, ', '.join(args.ours), ', '.join(args.minigis))
    if args.json:
        json.dump(to_json(c), out, ensure_ascii=False, indent=1)
        print(file=out)
    else:
        print(report, file=out)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            if args.out.lower().endswith('.json'):
                json.dump(to_json(c), f, ensure_ascii=False, indent=1)
            else:
                f.write(report)
        print(f'Saved {args.out}', file=err)
    return FAILED if c.differences else OK


def main(argv=None, loader=None, out=None, err=None) -> int:
    """Run one command. ``loader(dll_dir, path, ctx) -> ProjectSession`` (tests pass a fake)."""
    out = out or sys.stdout
    err = err or sys.stderr
    args = build_parser().parse_args(argv)
    settings = load_settings()
    if args.command == 'doctor':
        return doctor(settings, out)
    if args.command == 'add-trial':
        from .ops.trial_file import TrialFileError, add_trial_to_project
        for what, path in (('Project', args.project), ('Trial file', args.trial)):
            if not os.path.isfile(path):
                print(f'Error: {what} not found: {path}', file=err)
                return USAGE_ERROR
        try:
            done = add_trial_to_project(args.project, args.trial, args.out)
        except TrialFileError as ex:
            print(f'Error: {ex}', file=err)
            return FAILED
        print(f'Saved {done["path"]}', file=out)
        print(f'Added "{done["name"]}": {done["plots"]} plots, {done["lines"]} lines, as {" and ".join(done["layers"])}.', file=out)
        for n in done['notes']:
            print(f'Check: {n}', file=out)
        return OK
    if args.command == 'compare-exports':
        return compare_exports(args, out, err)
    if args.command == 'check-reader':
        try:
            return check_reader(args, settings, out, err)
        except CliError as ex:
            print(f'Error: {ex}', file=err)
            return USAGE_ERROR
    log = (lambda m, e=False: print(m, file=err if e else out)) if args.verbose else None
    runner = JobRunner(spawn=lambda fn: fn(), on_log=log)
    try:
        dll = args.dll_dir or settings.get('mgis_dll') or default_dll_dir()
        if loader is None:
            loader, _ = pick_loader(args.reader, dll, err, prefer_dll=uses_dlls(settings))
        if not os.path.isfile(args.project):
            raise CliError(f'Project not found: {args.project}')
        session, _ = _open(runner, loader, dll, args.project)
        groups, layers = select(session, args, settings)

        if args.command == 'layers':
            if args.json:
                json.dump([_layer_row(l) for l in layers], out, ensure_ascii=False, indent=1)
                print(file=out)
            else:
                _print_table(layers, out)
                print(f'{len(layers)} of {len(session.layers)} layers', file=out)
            return OK

        if args.command == 'report':
            opts = ReportOptions(out_dir=args.out, fmt=args.format, with_extents=not args.no_extents)
            runner.start('Project report', lambda ctx: run_report(session, groups, opts, ctx))
            _print_result(runner.last_result, out, err)
            return OK if runner.last_result.status == 'ok' else FAILED

        if not layers:
            print('No layers match the filters.', file=err)
            return FAILED
        if args.command == 'export':
            opts = export_options(args, settings, session.map_epsg)
            print(export_summary(layers, opts), file=out)
            if args.dry_run:
                for l in layers:
                    print(f'  {l.name}', file=out)
                return OK
            runner.start('Export', lambda ctx: run_export(session, layers, opts, ctx))
        else:
            opts = mymaps_options(args, settings, session.map_epsg)
            project = session.name or os.path.splitext(os.path.basename(session.path))[0]
            print(mymaps_summary(layers, opts, project), file=out)
            if args.dry_run:
                for l in layers:
                    print(f'  {l.name}' + ('' if l.geom_type == 'polygon' else '  (ignored: not a polygon layer)'),
                          file=out)
                return OK
            runner.start('My Maps export', lambda ctx: run_mymaps(session, layers, opts, ctx))
        res = runner.last_result
        _print_result(res, out, err)
        return OK if res.status == 'ok' and not res.failed else FAILED
    except CliError as ex:
        print(f'Error: {ex}', file=err)
        return USAGE_ERROR
    except KeyboardInterrupt:
        print('Interrupted.', file=err)
        return INTERRUPTED


def entry() -> None:
    """Console script: the app without arguments, a command otherwise."""
    if len(sys.argv) > 1:
        sys.exit(main(sys.argv[1:]))
    from .app import run
    run()


if __name__ == '__main__':
    entry()
