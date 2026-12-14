"""Field groups: which layers belong to the same field.

A field's plot polygons and its AB lines usually share a name apart from a
role word (``Vollebekk_2026_ruter`` / ``Vollebekk_2026_AB``). The *field
key* is the normalised name with role words removed; layers with the same
key form a group. Each layer also gets a *role* within its group.

Rules are configurable (role words, or a regex with a named group
``field``) and any layer can be overridden by hand; overrides are keyed by
the layer's raw name so they survive reloads.
"""
from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

AB_TOKENS = ('ab', 'abline', 'ablines', 'ablinje', 'ablinjer')

DEFAULT_ROLE_TOKENS = AB_TOKENS + (
    'line', 'lines', 'linje', 'linjer', 'plot', 'plots', 'rute', 'ruter',
    'polygon', 'polygons', 'poly', 'grense', 'grenser', 'boundary', 'kant',
    'points', 'punkt', 'punkter')

ROLE_LABELS = {'plots': 'Plots', 'ab_lines': 'AB lines', 'lines': 'Lines',
               'points': 'Points', 'other': 'Other'}


@dataclass
class GroupRules:
    role_tokens: tuple = DEFAULT_ROLE_TOKENS
    regex: str = ''

    @classmethod
    def from_settings(cls, settings: dict) -> 'GroupRules':
        toks = settings.get('group_role_tokens')
        return cls(role_tokens=tuple(t.lower() for t in toks) if toks else DEFAULT_ROLE_TOKENS,
                   regex=settings.get('group_regex') or '')


def normalise(name: str) -> str:
    """Lower case, no ``.shp``, runs of space, ``-``, ``.`` and brackets as one ``_``."""
    s = str(name).strip().lower()
    if s.endswith('.shp'):
        s = s[:-4]
    s = re.sub(r'[\s\-.()]+', '_', s)
    return re.sub(r'_+', '_', s).strip('_')


def tokens(name: str) -> list:
    return [t for t in normalise(name).split('_') if t]


def field_key(name: str, rules: Optional[GroupRules] = None) -> str:
    """The field a layer name belongs to.

    With ``rules.regex`` set and matching, its ``field`` group is used.
    Otherwise role words are removed from the normalised name; a name made
    only of role words keeps its full normalised form.
    """
    rules = rules or GroupRules()
    if rules.regex:
        try:
            m = re.search(rules.regex, str(name), re.IGNORECASE)
        except re.error:
            m = None
        if m and m.groupdict().get('field'):
            return normalise(m.group('field'))
    toks = tokens(name)
    kept = [t for t in toks if t not in rules.role_tokens]
    return '_'.join(kept) if kept else normalise(name)


def layer_role(layer) -> str:
    """'plots', 'ab_lines', 'lines', 'points' or 'other'."""
    g = layer.geom_type
    if g == 'polygon':
        return 'plots'
    if g == 'polyline':
        return 'ab_lines' if any(t in AB_TOKENS for t in tokens(layer.source_name)) else 'lines'
    if g == 'point':
        return 'points'
    return 'other'


def assign_groups(layers, rules: Optional[GroupRules] = None,
                  overrides: Optional[dict] = None) -> 'OrderedDict[str, list]':
    """Set ``layer.group`` on every layer; return {key: [layers]} in layer order.

    ``overrides`` maps a raw layer name to a group key and wins over the rules.
    """
    overrides = overrides or {}
    groups: 'OrderedDict[str, list]' = OrderedDict()
    compact = {}  # key without separators -> first key seen ('24x_y' and '24_x_y' are one field)
    for lyr in layers:
        key = overrides.get(lyr.source_name) or field_key(lyr.source_name, rules)
        key = compact.setdefault(key.replace('_', ''), key)
        lyr.group = key
        groups.setdefault(key, []).append(lyr)
    return groups


def describe_group(members) -> str:
    """e.g. '3 layers: 1 Plots, 2 AB lines'."""
    counts = OrderedDict()
    for lyr in members:
        r = ROLE_LABELS[layer_role(lyr)]
        counts[r] = counts.get(r, 0) + 1
    n = len(members)
    return f'{n} layer{"s" if n != 1 else ""}: ' + ', '.join(f'{v} {k}' for k, v in counts.items())


def plots_and_ab(members) -> list:
    """Indices of a group's plot polygons and AB-line layers."""
    return [lyr.index for lyr in members if layer_role(lyr) in ('plots', 'ab_lines')]


def parse_role_tokens(text: str) -> tuple:
    """Role words from free text (commas, spaces or new lines), lower case, no repeats."""
    out = []
    for t in re.split(r'[\s,;]+', (text or '').lower()):
        if t and t not in out:
            out.append(t)
    return tuple(out)


def validate_regex(text: str) -> str:
    """'' when ``text`` is empty or a usable field regex, else what is wrong."""
    if not (text or '').strip():
        return ''
    try:
        rx = re.compile(text)
    except re.error as ex:
        return f'Not a valid pattern: {ex}'
    if 'field' not in rx.groupindex:
        return 'The pattern needs a group named field, e.g. (?P<field>...)'
    return ''
