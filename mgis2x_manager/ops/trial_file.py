"""Put a trial from the field planner into a copy of a MiniGIS project.

The planner saves a trial as one JSON file ("Trial file for MiniGIS",
schema ``pheno-trial-file``): the plots with the columns MiniGIS gives a
plot, the guidance lines with their codes, and the design and placement
record. :func:`add_trial_to_project` reads a project, adds the trial with
:mod:`mgis2x_manager.formats.mgis2x_write` and saves the result as a NEW
file. The source project is only read.

Safe-write rules: the target must be a different file that does not exist
yet; the new project is written beside it under a temporary name, read
back and compared (every layer that was there is unchanged, the new
layers hold the trial's shapes), and only then given its name.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from ..formats import mgis2x_write as mw
from ..formats.crs import make_transformer
from ..formats.mgis2x_native import NativeFormatError, read_native

SCHEMA, VERSION = 'pheno-trial-file', 1
INT_COLUMNS = ('||', 'ROW', 'COL', 'ID', 'NUMBER', 'BLOCK')
FLOAT_COLUMNS = ('AREA', 'LENGTH')
TOLERANCE_M = 0.0005


class TrialFileError(ValueError):
    """The trial file cannot be used, or the project cannot take it."""


@dataclass
class TrialFile:
    name: str
    epsg: int
    plots: list            # [{'coords': [(x, y) x4], 'attrs': {...}, 'label': str, 'category': str}]
    lines: list            # [{'coords': [(x, y), (x, y)], 'attrs': {...}, 'type': str}]
    points: list           # [(x, y)]
    plot_columns: list
    line_columns: list
    spray: bool = False
    design: dict = field(default_factory=dict)
    record: dict = field(default_factory=dict)


def _xy(c, what):
    try:
        x, y = float(c[0]), float(c[1])
    except (TypeError, ValueError, IndexError):
        raise TrialFileError(f'The trial file has {what} with a coordinate that is not two numbers.') from None
    if x != x or y != y or abs(x) > 1e8 or abs(y) > 1e8:
        raise TrialFileError(f'The trial file has {what} with a coordinate out of range.')
    return (x, y)


def read_trial_file(text: str) -> TrialFile:
    """Parse and check the planner's trial file."""
    try:
        j = json.loads(text)
    except ValueError:
        raise TrialFileError('This is not a trial file from the field planner (it is not JSON).') from None
    if not isinstance(j, dict) or j.get('schema') != SCHEMA:
        raise TrialFileError('This is not a trial file from the field planner. In the planner, export the trial '
                             'as "Trial file for MiniGIS".')
    if j.get('version') != VERSION:
        raise TrialFileError(f'This trial file is version {j.get("version")}; this program reads version {VERSION}. '
                             'Update MGIS2X Manager.')
    try:
        epsg = int(j.get('epsg'))
    except (TypeError, ValueError):
        raise TrialFileError('The trial file does not say which coordinate system it is in.') from None
    plots = []
    for k, p in enumerate(j.get('plots') or []):
        coords = [_xy(c, f'plot {k + 1}') for c in (p.get('coords') or [])]
        if len(coords) < 3:
            raise TrialFileError(f'Plot {k + 1} of the trial file has fewer than three corners.')
        plots.append({'coords': coords, 'attrs': dict(p.get('attrs') or {}), 'label': str(p.get('label') or ''),
                      'category': str(p.get('category') or 'research')})
    if not plots:
        raise TrialFileError('The trial file has no plots.')
    lines = []
    for k, ln in enumerate(j.get('lines') or []):
        coords = [_xy(c, f'line {k + 1}') for c in (ln.get('coords') or [])]
        if len(coords) != 2:
            raise TrialFileError(f'Line {k + 1} of the trial file does not have two ends.')
        lines.append({'coords': coords, 'attrs': dict(ln.get('attrs') or {}), 'type': str(ln.get('type') or '')})
    points = [_xy((pt.get('coords') or [[None, None]])[0], f'point {k + 1}') for k, pt in enumerate(j.get('points') or [])]
    design = j.get('design') or {}
    pattern = design.get('pattern') or {}
    spray = bool(pattern.get('irrigation_experiment') or pattern.get('spray') or pattern.get('irrigation'))
    return TrialFile(name=str(j.get('name') or 'Trial').strip() or 'Trial', epsg=epsg, plots=plots, lines=lines,
                     points=points, plot_columns=[str(c) for c in (j.get('plot_columns') or [])],
                     line_columns=[str(c) for c in (j.get('line_columns') or [])], spray=spray,
                     design=design, record=j.get('record') or {})


def _kind(col: str) -> str:
    return 'int' if col in INT_COLUMNS else 'float' if col in FLOAT_COLUMNS else 'str'


def _table(columns, items, extra=None) -> mw.NewTable:
    cols = list(columns)
    for it in items:                       # columns that only some plots have still get a place
        for c in it['attrs']:
            if c not in cols:
                cols.append(c)
    rows = [[it['attrs'].get(c) for c in cols] for it in items]
    spec = [(c, _kind(c)) for c in cols]
    if extra:
        name, values = extra
        spec.append((name, 'str'))
        rows = [r + [v] for r, v in zip(rows, values)]
    return mw.NewTable(spec, rows)


def to_experiment(trial: TrialFile, transform=None) -> mw.NewExperiment:
    """The trial as the writer wants it; ``transform(x, y)`` moves it into the project's coordinate system."""
    tr = (lambda c: tuple(transform(c[0], c[1]))) if transform else (lambda c: c)
    kinds = [p['category'] for p in trial.plots]
    extra = ('KIND', kinds) if any(k != 'research' for k in kinds) and 'KIND' not in trial.plot_columns else None
    colours = [mw.MAINTENANCE_BLUE if 'maint' in ln['type'].lower() else mw.LINE_BLUE for ln in trial.lines]
    return mw.NewExperiment(
        name=trial.name, plots=[[tr(c) for c in p['coords']] for p in trial.plots],
        plot_table=_table(trial.plot_columns, trial.plots, extra),
        lines=[tuple(tr(c) for c in ln['coords']) for ln in trial.lines], line_colours=colours,
        line_table=_table(trial.line_columns, trial.lines) if trial.lines else None,
        points=[tr(p) for p in trial.points], spray=trial.spray)


def default_target(project_path: str, trial_name: str) -> str:
    """'<project> with <trial>.mgis2x' beside the source, numbered until the name is free."""
    folder, base = os.path.split(os.path.abspath(project_path))
    stem = os.path.splitext(base)[0]
    safe = ''.join(ch if ch.isalnum() or ch in ' -_()' else '_' for ch in trial_name).strip() or 'trial'
    path, k = os.path.join(folder, f'{stem} with {safe}.mgis2x'), 1
    while os.path.exists(path):
        k += 1
        path = os.path.join(folder, f'{stem} with {safe} ({k}).mgis2x')
    return path


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _close(a, b) -> bool:
    return len(a) == len(b) and all(abs(p[0] - q[0]) <= TOLERANCE_M and abs(p[1] - q[1]) <= TOLERANCE_M
                                    for p, q in zip(a, b))


def verify(source: bytes, result: bytes, exp: mw.NewExperiment, facts: dict) -> None:
    """Read the new project back; raise unless the old layers are unchanged and the new ones hold the trial."""
    try:
        old, new = read_native(source), read_native(result)
    except NativeFormatError as ex:
        raise TrialFileError(f'The new project could not be read back ({ex}). Nothing was saved.') from ex
    added = len(facts['layers'])
    if len(new.layers) != len(old.layers) + added:
        raise TrialFileError('The new project does not have the expected number of layers. Nothing was saved.')
    at = facts['position']
    rest = new.layers[:at] + new.layers[at + added:]
    for a, b in zip(old.layers, rest):
        if (a.source_name, a.geom_type, a.count, [c.name for c in a.columns], a.folder) != \
           (b.source_name, b.geom_type, b.count, [c.name for c in b.columns], b.folder):
            raise TrialFileError(f'Layer "{a.name}" came out different in the new project. Nothing was saved.')
        fa, fb = old.features(a.index), new.features(b.index)
        if len(fa) != len(fb) or any(x.coords != y.coords or x.attrs != y.attrs or x.label != y.label
                                     for x, y in zip(fa, fb)):
            raise TrialFileError(f'The contents of layer "{a.name}" came out different in the new project. '
                                 'Nothing was saved.')
    plots = new.layers[at]
    feats = new.features(plots.index)
    if plots.source_name != facts['layers'][0] or len(feats) != len(exp.plots):
        raise TrialFileError('The plot layer of the trial did not come out right. Nothing was saved.')
    for f, ring, row in zip(feats, exp.plots, exp.plot_table.rows):
        want = list(ring) + ([ring[0]] if ring[0] != ring[-1] else [])
        if not _close(f.coords, want):
            raise TrialFileError('A plot of the trial did not come out where it should be. Nothing was saved.')
        if len(f.attrs) != len(exp.plot_table.columns):
            raise TrialFileError('A plot of the trial lost columns. Nothing was saved.')
    if added == 2:
        ln = new.layers[at + 1]
        feats = new.features(ln.index)
        if ln.source_name != facts['layers'][1] or len(feats) != len(exp.lines) + len(exp.points):
            raise TrialFileError('The line layer of the trial did not come out right. Nothing was saved.')
        for f, want in zip(feats, exp.lines):
            if not _close(f.coords, list(want)):
                raise TrialFileError('A line of the trial did not come out where it should be. Nothing was saved.')


def add_trial_to_project(project_path: str, trial_path: str, out_path: str = '', ctx=None) -> dict:
    """Save a copy of the project with the trial added. Returns what was done.

    {'path', 'name', 'layers', 'plots', 'lines', 'notes': [str]}
    """
    def step(frac, label):
        if ctx is not None:
            ctx.progress(frac, label)
            ctx.check_cancel()

    step(0.05, 'Reading the trial file')
    try:
        with open(trial_path, 'r', encoding='utf-8-sig') as f:
            trial = read_trial_file(f.read())
    except OSError as ex:
        raise TrialFileError(f'The trial file could not be read: {ex}') from ex
    out_path = out_path or default_target(project_path, trial.name)
    if not out_path.lower().endswith('.mgis2x'):
        out_path += '.mgis2x'
    if _same_file(project_path, out_path):
        raise TrialFileError('The new project must be a new file. The project that is read is never changed.')
    if os.path.exists(out_path):
        raise TrialFileError(f'There is already a file named {os.path.basename(out_path)}. Choose another name.')
    step(0.15, 'Reading the project')
    try:
        with open(project_path, 'rb') as f:
            source = f.read()
        session = read_native(source)
    except OSError as ex:
        raise TrialFileError(f'The project could not be read: {ex}') from ex
    except NativeFormatError as ex:
        raise TrialFileError(str(ex)) from ex

    notes, transform = [], None
    if not session.map_epsg:
        notes.append(f'The project does not name its coordinate system; the trial was put in as it is (EPSG {trial.epsg}).')
    elif session.map_epsg != trial.epsg:
        t = make_transformer(trial.epsg, session.map_epsg)
        transform = t.transform
        notes.append(f'The trial was moved from EPSG {trial.epsg} to the project\'s EPSG {session.map_epsg}.')
    exp = to_experiment(trial, transform)
    step(0.4, 'Adding the trial')
    try:
        result, facts = mw.add_experiment(source, exp)
    except mw.WriteError as ex:
        raise TrialFileError(str(ex)) from ex
    if facts['name'] != trial.name:
        notes.append(f'The project already has "{trial.name}"; the trial was added as "{facts["name"]}".')
    floats = any(k == 'float' and v not in (None, '') and float(v) != int(float(v))
                 for row in exp.plot_table.rows for v, (_, k) in zip(row, exp.plot_table.columns))
    if floats and not facts['decimal']:
        notes.append('The project has no number with decimals to copy the decimal sign from, so areas that are '
                     'not whole numbers were left empty rather than risk a wrong value.')
    if not facts['coordinate_system_copied']:
        notes.append('The project has no layer to copy the coordinate system details from; MiniGIS may ask for them.')
    step(0.6, 'Checking the new project')
    verify(source, result, exp, facts)
    step(0.85, 'Saving')
    tmp = out_path + '.part'
    try:
        with open(tmp, 'wb') as f:
            f.write(result)
        with open(tmp, 'rb') as f:
            if f.read() != result:
                raise TrialFileError('The saved file did not match what was written. Nothing was kept.')
        os.replace(tmp, out_path)
    except OSError as ex:
        raise TrialFileError(f'The new project could not be saved: {ex}') from ex
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    with open(project_path, 'rb') as f:
        if f.read() != source:
            notes.append('The source project changed on disk while this ran (another program wrote it).')
    if ctx is not None:
        for n in notes:
            ctx.warn(facts['name'], n)
        ctx.log(f'[OK] Saved {out_path}')
    return {'path': out_path, 'name': facts['name'], 'layers': facts['layers'], 'plots': len(exp.plots),
            'lines': len(exp.lines), 'notes': notes}
