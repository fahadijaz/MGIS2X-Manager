"""Experiment designs as presets: starter designs, saved designs, MiniGIS files.

A design is an :class:`~.experiment.ExperimentPattern` plus a category and a
one-line description. Three sources:

- **Starter designs** come with the app (:func:`starter_presets`). They are
  common layouts to start from, not rules; MiniGIS itself ships only the
  one called "Default".
- **Saved designs** live in the settings under ``experiment_presets``
  (name -> dict) and are shared by all projects. A saved design with the
  name of a starter design replaces it in the list.
- **MiniGIS pattern files** (``experiment_patterns.xml``, the width, length
  and machine pattern files) can be read and written, so designs move
  between the two programs. The layout follows .NET's XML serialiser.

Value and machine patterns are saved the same way under
``experiment_value_patterns[kind]`` and ``experiment_machines``.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, fields
from typing import Optional

from .experiment import (CountAndValue, ExperimentError, ExperimentPattern,
                         MachinePattern, ValuesPattern)

SETTINGS_KEY = 'experiment_presets'
VALUE_PATTERNS_KEY = 'experiment_value_patterns'
MACHINES_KEY = 'experiment_machines'
VALUE_KINDS = ('parcel_width', 'parcel_length', 'way_width', 'base_width')

CATEGORY_CUSTOM = 'My designs'


@dataclass
class Preset:
    pattern: ExperimentPattern
    category: str = CATEGORY_CUSTOM
    description: str = ''
    builtin: bool = False

    @property
    def name(self) -> str:
        return self.pattern.name


# ---------------------------------------------------------------------------
# Plain dicts (settings file)
# ---------------------------------------------------------------------------

def values_pattern_to_dict(p: Optional[ValuesPattern]):
    return None if p is None else asdict(p)


def values_pattern_from_dict(d) -> Optional[ValuesPattern]:
    if not isinstance(d, dict):
        return None
    cvs = []
    for cv in d.get('counts_and_values') or []:
        try:
            cvs.append(CountAndValue(int(cv['count']), float(cv['value']),
                                     bool(cv.get('active', True))))
        except (KeyError, TypeError, ValueError):
            continue
    return ValuesPattern(str(d.get('name', '')), cvs,
                         bool(d.get('special_value_active', False)),
                         _num(d.get('special_value'), 0.0))


def machine_from_dict(d) -> Optional[MachinePattern]:
    if not isinstance(d, dict):
        return None
    return MachinePattern(str(d.get('name', '')), _num(d.get('working_width'), 1.0),
                          int(_num(d.get('section_count'), 1)))


def _num(v, default: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def pattern_to_dict(p: ExperimentPattern) -> dict:
    return asdict(p)


def pattern_from_dict(d: dict) -> ExperimentPattern:
    """Tolerant: unknown keys are dropped, bad values fall back to defaults."""
    base = ExperimentPattern()
    out = {}
    for f in fields(ExperimentPattern):
        if f.name not in d:
            continue
        v, default = d[f.name], getattr(base, f.name)
        if f.name.endswith('_pattern') and not f.name.startswith('use_') \
                and f.name != 'machine_pattern':
            out[f.name] = values_pattern_from_dict(v)
        elif f.name == 'machine_pattern':
            out[f.name] = machine_from_dict(v)
        elif isinstance(default, bool):
            out[f.name] = bool(v)
        elif isinstance(default, int):
            out[f.name] = int(_num(v, default))
        elif isinstance(default, float):
            out[f.name] = _num(v, default)
        else:
            out[f.name] = str(v)
    return ExperimentPattern(**out)


# ---------------------------------------------------------------------------
# Starter designs
# ---------------------------------------------------------------------------

def _vp(name, *pairs, special=None) -> ValuesPattern:
    return ValuesPattern(name, [CountAndValue(c, v) for c, v in pairs],
                         special is not None, special or 0.0)


def starter_presets() -> list:
    """Designs that come with the app, grouped by category."""
    P, M = ExperimentPattern, MachinePattern
    return [
        Preset(P(name='Default'), 'Basic',
               '10 x 5 plots of 5 x 5 m with 2.5 m ways. The MiniGIS default.',
               True),
        Preset(P(name='Small plots 1.5 x 8 m', rows=6, cols=12, parcel_width=1.5,
                 parcel_length=8.0, way_width=2.0), 'Small-plot yield trials',
               'Plot-drill width plots side by side, 2 m ways between the rows.',
               True),
        Preset(P(name='Small plots 1.5 x 10 m, 4 replicates', rows=4, cols=20,
                 parcel_width=1.5, parcel_length=10.0, way_width=2.5),
               'Small-plot yield trials',
               'Four rows used as replicates, 20 treatments across.', True),
        Preset(P(name='Plots with paths between columns', rows=6, cols=10,
                 advanced_mode=True, parcel_width=1.5, parcel_length=8.0,
                 way_width=2.0, base_width=0.5), 'Small-plot yield trials',
               'As above with a 0.5 m path between neighbouring plots.', True),
        Preset(P(name='Long and short rows', rows=8, cols=12, advanced_mode=True,
                 parcel_width=1.5, way_width=2.0, use_parcel_length_pattern=True,
                 parcel_length_pattern=_vp('8 and 4 m', (1, 8.0), (1, 4.0))),
               'Mixed plot sizes',
               'Rows alternate between 8 m and 4 m plots.', True),
        Preset(P(name='Wide way every third row', rows=9, cols=12, parcel_width=1.5,
                 parcel_length=8.0, use_way_width_pattern=True,
                 way_width_pattern=_vp('2, 2, 6 m', (2, 2.0), (1, 6.0))),
               'Mixed plot sizes',
               'Two normal ways, then a 6 m way for turning or transport.', True),
        Preset(P(name='Machine 3 m, two plots per pass', rows=6, cols=12,
                 parcel_width=1.5, parcel_length=10.0, way_width=3.0,
                 use_machine_pattern=True,
                 machine_pattern=M('Drill 3 m, 2 sections', 3.0, 2)),
               'Machine-width trials',
               'Plot width follows the machine: 3 m working width in 2 sections. '
               'One guidance line per pass.', True),
        Preset(P(name='Strip trial 12 m', rows=1, cols=8, parcel_width=12.0,
                 parcel_length=100.0, way_width=0.0, use_machine_pattern=True,
                 machine_pattern=M('Machine 12 m', 12.0, 1)),
               'Machine-width trials',
               'Eight 12 x 100 m strips, one machine pass each.', True),
        Preset(P(name='Demonstration plots 6 x 12 m', rows=2, cols=10,
                 parcel_width=6.0, parcel_length=12.0, way_width=4.0,
                 advanced_mode=True, base_width=1.0), 'Demonstration',
               'Large plots with paths for visitors.', True),
        Preset(P(name='Plots with maintenance lines', rows=6, cols=12,
                 parcel_width=1.5, parcel_length=8.0, way_width=2.5,
                 maintenance_ways=True, maintenance_ways_distance_to_parcels=0.5),
               'Maintenance',
               'Adds lines 0.5 m outside each row for mowing or spraying the ways.',
               True),
        Preset(P(name='Spray trial 3 x 10 m', rows=4, cols=8, parcel_width=3.0,
                 parcel_length=10.0, way_width=5.0, irrigation_experiment=True,
                 irrigation_pre_bed_start=5.0, irrigation_pre_bed_end=5.0,
                 irrigation_distance_to_swath=1.5), 'Spray trials',
               'Spray experiment with a lane 1.5 m beside the plots and 5 m run-in '
               'and run-out.', True),
    ]


# ---------------------------------------------------------------------------
# Saved designs (settings)
# ---------------------------------------------------------------------------

def _bucket(settings: dict, key: str) -> dict:
    b = settings.get(key)
    if not isinstance(b, dict):
        b = {}
        settings[key] = b
    return b


def all_presets(settings: dict) -> list:
    """Saved designs first (by name), then the starter designs not replaced."""
    saved = []
    for name, entry in _bucket(settings, SETTINGS_KEY).items():
        if not isinstance(entry, dict):
            continue
        pat = pattern_from_dict(entry.get('pattern') or {})
        pat.name = name
        saved.append(Preset(pat, str(entry.get('category') or CATEGORY_CUSTOM),
                            str(entry.get('description') or '')))
    saved.sort(key=lambda p: p.name.lower())
    taken = {p.name.lower() for p in saved}
    return saved + [p for p in starter_presets() if p.name.lower() not in taken]


def categories(presets: list) -> list:
    """Category names in first-seen order."""
    seen = []
    for p in presets:
        if p.category not in seen:
            seen.append(p.category)
    return seen


def get_preset(settings: dict, name: str) -> Optional[Preset]:
    for p in all_presets(settings):
        if p.name.lower() == (name or '').lower():
            return p
    return None


def save_preset(settings: dict, pattern: ExperimentPattern, category: str = '',
                description: str = '') -> str:
    """Store or overwrite a design under its pattern's name. Call save_settings after."""
    name = (pattern.name or '').strip()
    if not name:
        raise ValueError('A design needs a name.')
    bucket = _bucket(settings, SETTINGS_KEY)
    for existing in list(bucket):
        if existing.lower() == name.lower():
            del bucket[existing]
    data = pattern_to_dict(pattern)
    data['name'] = name
    bucket[name] = {'category': (category or CATEGORY_CUSTOM).strip(),
                    'description': description.strip(), 'pattern': data}
    return name


def delete_preset(settings: dict, name: str) -> bool:
    """Remove a saved design; a starter design of that name shows again."""
    bucket = _bucket(settings, SETTINGS_KEY)
    for existing in list(bucket):
        if existing.lower() == (name or '').lower():
            del bucket[existing]
            return True
    return False


def value_patterns(settings: dict, kind: str) -> list:
    """Saved value patterns of one kind, by name."""
    if kind not in VALUE_KINDS:
        raise ValueError(f'unknown value pattern kind {kind!r}')
    b = _bucket(_bucket(settings, VALUE_PATTERNS_KEY), kind)
    out = [values_pattern_from_dict(dict(v, name=k)) for k, v in b.items()
           if isinstance(v, dict)]
    return sorted(out, key=lambda p: p.name.lower())


def save_value_pattern(settings: dict, kind: str, pattern: ValuesPattern) -> None:
    if kind not in VALUE_KINDS:
        raise ValueError(f'unknown value pattern kind {kind!r}')
    if not pattern.name.strip():
        raise ValueError('A pattern needs a name.')
    _bucket(_bucket(settings, VALUE_PATTERNS_KEY), kind)[pattern.name.strip()] = \
        values_pattern_to_dict(pattern)


def delete_value_pattern(settings: dict, kind: str, name: str) -> None:
    _bucket(_bucket(settings, VALUE_PATTERNS_KEY), kind).pop(name, None)


def machines(settings: dict) -> list:
    b = _bucket(settings, MACHINES_KEY)
    out = [machine_from_dict(dict(v, name=k)) for k, v in b.items()
           if isinstance(v, dict)]
    return sorted(out, key=lambda m: m.name.lower())


def save_machine(settings: dict, machine: MachinePattern) -> None:
    if not machine.name.strip():
        raise ValueError('A machine needs a name.')
    _bucket(settings, MACHINES_KEY)[machine.name.strip()] = asdict(machine)


def delete_machine(settings: dict, name: str) -> None:
    _bucket(settings, MACHINES_KEY).pop(name, None)


# ---------------------------------------------------------------------------
# MiniGIS pattern files (XML)
# ---------------------------------------------------------------------------

_XSI = 'http://www.w3.org/2001/XMLSchema-instance'
_XSD = 'http://www.w3.org/2001/XMLSchema'

# (XML element, attribute, kind) in MiniGIS's field order
_FIELDS = (
    ('Name', 'name', str), ('AdvancedMode', 'advanced_mode', bool),
    ('Rows', 'rows', int), ('Cols', 'cols', int),
    ('UseParcelWidthPattern', 'use_parcel_width_pattern', bool),
    ('ParcelWidth', 'parcel_width', float),
    ('ParcelWidthPattern', 'parcel_width_pattern', ValuesPattern),
    ('UseParcelLengthPattern', 'use_parcel_length_pattern', bool),
    ('ParcelLength', 'parcel_length', float),
    ('ParcelLengthPattern', 'parcel_length_pattern', ValuesPattern),
    ('UseWayWidthPattern', 'use_way_width_pattern', bool),
    ('WayWidth', 'way_width', float),
    ('WayWidthPattern', 'way_width_pattern', ValuesPattern),
    ('UseBaseWidthPattern', 'use_base_width_pattern', bool),
    ('BaseWidth', 'base_width', float),
    ('BaseWidthPattern', 'base_width_pattern', ValuesPattern),
    ('IrrigationExperiment', 'irrigation_experiment', bool),
    ('IrrigationPreBedStart', 'irrigation_pre_bed_start', float),
    ('IrrigationPreBedEnd', 'irrigation_pre_bed_end', float),
    ('IrrigationDistanceToSwath', 'irrigation_distance_to_swath', float),
    ('UseMachinePattern', 'use_machine_pattern', bool),
    ('MachinePattern', 'machine_pattern', MachinePattern),
    ('MaintenanceWays', 'maintenance_ways', bool),
    ('MaintenanceWaysDistanceToParcels', 'maintenance_ways_distance_to_parcels', float),
    ('MaintenanceWaysAllowInParcels', 'maintenance_ways_allow_in_parcels', bool),
)


def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def _child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _text(el, name, default=''):
    c = _child(el, name) if el is not None else None
    return (c.text or '').strip() if c is not None else default


def _scalar(text: str, kind, default):
    if kind is bool:
        return text.lower() == 'true' if text else default
    if kind is str:
        return text
    try:
        return kind(float(text)) if kind is int else float(text)
    except ValueError:
        return default


def _xml_values(el) -> Optional[ValuesPattern]:
    if el is None or el.get(f'{{{_XSI}}}nil') == 'true':
        return None
    cvs = []
    holder = _child(el, 'CountsAndValues')
    for cv in (holder if holder is not None else []):
        cvs.append(CountAndValue(_scalar(_text(cv, 'Count'), int, 0),
                                 _scalar(_text(cv, 'Value'), float, 0.0),
                                 _scalar(_text(cv, 'Active'), bool, True)))
    name = _text(el, 'Name')
    if not name and not cvs:
        return None
    return ValuesPattern(name, cvs, _scalar(_text(el, 'SpecialValueActive'), bool, False),
                         _scalar(_text(el, 'SpecialValue'), float, 0.0))


def _xml_machine(el) -> Optional[MachinePattern]:
    if el is None or el.get(f'{{{_XSI}}}nil') == 'true':
        return None
    name = _text(el, 'Name')
    if not name and _child(el, 'WorkingWidth') is None:
        return None
    return MachinePattern(name, _scalar(_text(el, 'WorkingWidth'), float, 1.0),
                          _scalar(_text(el, 'SectionCount'), int, 1))


def _parse(text: str, root_name: str):
    try:
        root = ET.fromstring(text.lstrip('﻿'))
    except ET.ParseError as e:
        raise ExperimentError(f'Not a readable pattern file: {e}') from None
    if _local(root.tag) != root_name:
        raise ExperimentError(
            f'This file holds "{_local(root.tag)}", expected "{root_name}". '
            'Choose the file that matches the kind of pattern.')
    return root


def read_experiment_patterns(text: str) -> list:
    """Experiment patterns from a MiniGIS ``experiment_patterns.xml``."""
    out = []
    for el in _parse(text, 'ArrayOfExperimentPattern'):
        base, values = ExperimentPattern(), {}
        for tag, attr, kind in _FIELDS:
            c = _child(el, tag)
            if kind is ValuesPattern:
                values[attr] = _xml_values(c)
            elif kind is MachinePattern:
                values[attr] = _xml_machine(c)
            elif c is not None:
                values[attr] = _scalar((c.text or '').strip(), kind,
                                       getattr(base, attr))
        pat = ExperimentPattern(**values)
        if pat.name.strip():
            out.append(pat)
    return out


def read_value_patterns(text: str) -> list:
    """Width, length, way or base patterns from a MiniGIS pattern file."""
    out = [_xml_values(el) for el in _parse(text, 'ArrayOfValuesPattern')]
    return [p for p in out if p is not None and p.name.strip()]


def read_machine_patterns(text: str) -> list:
    out = [_xml_machine(el) for el in _parse(text, 'ArrayOfMachinePattern')]
    return [m for m in out if m is not None and m.name.strip()]


def _put(parent, tag, value):
    el = ET.SubElement(parent, tag)
    if isinstance(value, bool):
        el.text = 'true' if value else 'false'
    elif isinstance(value, float):
        el.text = repr(value) if value != int(value) else str(int(value))
    else:
        el.text = str(value)
    return el


def _values_xml(parent, tag, p: Optional[ValuesPattern]):
    if p is None:
        return
    el = ET.SubElement(parent, tag)
    _put(el, 'Name', p.name)
    holder = ET.SubElement(el, 'CountsAndValues')
    for cv in p.counts_and_values:
        c = ET.SubElement(holder, 'CountAndValue')
        _put(c, 'Count', int(cv.count))
        _put(c, 'Value', float(cv.value))
        _put(c, 'Active', bool(cv.active))
    _put(el, 'SpecialValueActive', bool(p.special_value_active))
    _put(el, 'SpecialValue', float(p.special_value))


def _machine_xml(parent, tag, m: Optional[MachinePattern]):
    if m is None:
        return
    el = ET.SubElement(parent, tag)
    _put(el, 'Name', m.name)
    _put(el, 'WorkingWidth', float(m.working_width))
    _put(el, 'SectionCount', int(m.section_count))


def _document(root) -> str:
    ET.register_namespace('xsi', _XSI)
    ET.register_namespace('xsd', _XSD)
    root.set('xmlns:xsi', _XSI)
    root.set('xmlns:xsd', _XSD)
    ET.indent(root, space='  ')
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding='unicode') + '\n'


def write_experiment_patterns(patterns: list) -> str:
    root = ET.Element('ArrayOfExperimentPattern')
    for p in patterns:
        el = ET.SubElement(root, 'ExperimentPattern')
        for tag, attr, kind in _FIELDS:
            v = getattr(p, attr)
            if kind is ValuesPattern:
                _values_xml(el, tag, v)
            elif kind is MachinePattern:
                _machine_xml(el, tag, v)
            else:
                _put(el, tag, kind(v))
    return _document(root)


def write_value_patterns(patterns: list) -> str:
    root = ET.Element('ArrayOfValuesPattern')
    for p in patterns:
        _values_xml(root, 'ValuesPattern', p)
    return _document(root)


def write_machine_patterns(machines_: list) -> str:
    root = ET.Element('ArrayOfMachinePattern')
    for m in machines_:
        _machine_xml(root, 'MachinePattern', m)
    return _document(root)
