"""Inspect the MiniGIS vendor API and real projects (Phase 0 of the v0.2 spec).

Run by the operator on Windows with the vendor DLLs. Read-only: projects are
only read; nothing is written next to them. The output folder gets:

- ``report.json``: everything collected (types, members, protobuf tags,
  project object graph, per-layer facts, round-trip results).
- ``report.md``: a readable summary of the same, with hints per Phase 0
  question (Q1-Q9).
- ``<project>.proto``: the protobuf schema, when protobuf-net can produce it.

Usage::

    python tools/inspect_vendor.py --dll-dir C:\\MGIS\\_dll ^
        --project D:\\projects\\a.mgis2x --project D:\\projects\\b.mgis2x ^
        --out C:\\MGIS\\inspect

Options:

- ``--no-values``: omit attribute values and string values (types, counts
  and structure only). Use when the report will be shared.
- ``--write-roundtrip DIR``: also write each re-serialised project to
  ``DIR/<name>.roundtrip.mgis2x`` so it can be opened in MiniGIS (Q4).
  DIR must not be the project's own folder; existing files are never
  overwritten.
- ``--depth N``: object-graph depth (default 3).

Every section is collected independently: an error in one is recorded in
the report and the rest still runs.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import traceback

TOOL_VERSION = '2'

# Keyword hints per Phase 0 question. MiniGIS uses German member names in
# places (Pfad = path), so German terms are included.
QUESTION_KEYWORDS = {
    'Q1 external files': ['file', 'pfad', 'path', 'shp', 'dbf', 'source', 'quelle', 'datei', 'dir'],
    'Q2 layer name': ['name', 'filename', 'title', 'caption', 'bezeichnung', 'titel'],
    'Q5 construction': ['create', 'new', 'add', 'clone', 'copy', 'insert', 'neu', 'kopie'],
    'Q6 attribute link': ['database', 'datab', 'db', 'row', 'id', 'key', 'index', 'record', 'datensatz'],
    'Q7 style': ['color', 'colour', 'farbe', 'style', 'pen', 'brush', 'font', 'width', 'symbol',
                 'fill', 'stift', 'pinsel', 'schrift', 'breite', 'transparen'],
    'Q8 crs': ['epsg', 'crs', 'projection', 'projektion', 'srid', 'koordinat'],
    'Q9 structure': ['group', 'gruppe', 'order', 'visible', 'sichtbar', 'folder', 'parent',
                     'child', 'sort', 'reihenfolge', 'ebene', 'layer'],
}

PATH_EXTS = ('.shp', '.dbf', '.shx', '.prj', '.mgis2x', '.tif', '.tiff', '.jpg', '.png',
             '.csv', '.xlsx', '.geojson', '.kml', '.gpkg', '.sqlite', '.db')


# ---------------------------------------------------------------------------
# Pure helpers (unit-tested without .NET)
# ---------------------------------------------------------------------------

def truncate(value, n: int = 120) -> str:
    s = str(value)
    return s if len(s) <= n else s[:n] + f'... ({len(s)} chars)'


def looks_like_path(s) -> bool:
    """True for strings that look like a file or folder path."""
    if not isinstance(s, str) or len(s) < 3:
        return False
    low = s.lower().strip()
    if '\\' in low:
        return True
    if len(low) > 2 and low[1] == ':' and low[0].isalpha():
        return True
    if low.endswith(PATH_EXTS):
        return True
    return '/' in low and '.' in low.rsplit('/', 1)[-1]


def detect_container(data: bytes) -> dict:
    """Facts about a file's first bytes: compression and protobuf plausibility."""
    head = bytes(data[:16])
    out = {
        'size': len(data),
        'first_bytes_hex': head.hex(' '),
        'gzip': head[:2] == b'\x1f\x8b',
        'zip': head[:2] == b'PK',
    }
    if head:
        b0 = head[0]
        out['first_field_number'] = b0 >> 3
        out['first_wire_type'] = b0 & 7
        out['protobuf_plausible'] = (b0 >> 3) > 0 and (b0 & 7) in (0, 1, 2, 5)
    else:
        out['protobuf_plausible'] = False
    return out


def keyword_hits(types: list, keywords: dict = QUESTION_KEYWORDS, limit: int = 60) -> dict:
    """Members whose names contain a question's keywords.

    ``types`` is the list of type dicts produced by :func:`describe_type`.
    Returns {question: ['Type.Member (kind[, settable])', ...]}.
    """
    out = {}
    for q, words in keywords.items():
        hits = []
        for t in types:
            short = t.get('name', '?')
            members = [('prop', p) for p in t.get('properties', [])]
            members += [('field', f) for f in t.get('fields', [])]
            members += [('method', m) for m in t.get('methods', [])]
            for kind, m in members:
                nm = str(m.get('name', ''))
                if any(w in nm.lower() for w in words):
                    extra = ', settable' if m.get('setter') else ''
                    if kind == 'field' and m.get('proto_tag') is not None:
                        extra += f", proto {m['proto_tag']}"
                    hits.append(f'{short}.{nm} ({kind}{extra})')
            if q == 'Q5 construction':
                for c in t.get('constructors', []):
                    hits.append(f"{short}({c.get('params', '')}) (ctor, {c.get('access', '?')})")
        out[q] = hits[:limit] + ([f'... {len(hits) - limit} more'] if len(hits) > limit else [])
    return out


def _md_escape(s) -> str:
    return str(s).replace('|', '\\|').replace('\n', ' ')


def render_markdown(report: dict) -> str:
    """Readable summary of a report dict."""
    L = ['# MiniGIS vendor inspection report', '']
    env = report.get('environment', {})
    L += [f"Generated {env.get('timestamp', '?')} by inspect_vendor v{TOOL_VERSION}. "
          f"Python {env.get('python', '?')}, .NET {env.get('dotnet', '?')}, "
          f"values {'omitted' if report.get('no_values') else 'included'}.", '']
    for err in report.get('errors', []):
        L.append(f'- Error: {_md_escape(err)}')
    if report.get('errors'):
        L.append('')

    for p in report.get('projects', []):
        L += [f"## Project `{_md_escape(p.get('file_name', '?'))}`", '']
        for perr in p.get('errors', []):
            L.append(f'- Error: {_md_escape(truncate(perr, 300))}')
        if p.get('errors'):
            L.append('')
        if 'file' not in p:
            continue
        f = p.get('file', {})
        L.append(f"Size {f.get('size', '?')} bytes; first bytes `{f.get('first_bytes_hex', '')}`; "
                 f"gzip {f.get('gzip')}, zip {f.get('zip')}, protobuf plausible {f.get('protobuf_plausible')}.")
        L.append(f"Name {_md_escape(p.get('name', '?'))}; map EPSG {p.get('map_epsg', '?')}; "
                 f"{len(p.get('layers', []))} layers.")
        L.append('')
        rt = p.get('roundtrip', {})
        if rt:
            L += ['**Round trip (Q3):** '
                  f"serialiser `{rt.get('method', 'none')}`; bytes identical {rt.get('bytes_identical')}; "
                  f"new size {rt.get('new_size')}; first differing offset {rt.get('first_diff_offset')}; "
                  f"semantic differences {rt.get('semantic_diff_count')}; "
                  f"written to {_md_escape(rt.get('written_to') or '(not written)')}.", '']
            for d in rt.get('semantic_diffs', [])[:20]:
                L.append(f'- {_md_escape(d)}')
            for a in rt.get('attempts', []):
                if not a.get('ok'):
                    L.append(f"- serialiser `{a.get('method')}` failed: {_md_escape(truncate(a.get('error', ''), 200))}")
            L.append('')
        sc = p.get('schema', {})
        if sc:
            L += [f"**Schema:** {'written to ' + sc['file'] if sc.get('file') else 'not available'}"
                  + (f" ({_md_escape(truncate(sc.get('error', ''), 200))})" if sc.get('error') else ''), '']
        files = p.get('files_beside_project', [])
        if files:
            L += [f'**Files beside the project (Q1):** {len(files)}: '
                  + ', '.join(_md_escape(x['name']) for x in files[:40])
                  + (' ...' if len(files) > 40 else ''), '']
        layers = p.get('layers', [])
        if layers:
            L += ['| # | Layer | Type | Geom | Objects | DB rows | Columns | Paths found (exists) |',
                  '| --- | --- | --- | --- | --- | --- | --- | --- |']
            for ly in layers[:300]:
                paths = '; '.join(f"{_md_escape(c['value'])} ({c['exists']})"
                                  for c in ly.get('path_checks', [])[:4])
                L.append(f"| {ly.get('index')} | {_md_escape(ly.get('source_name', ''))} | "
                         f"{_md_escape(ly.get('layer_type', ''))} | {ly.get('geom')} | {ly.get('count')} | "
                         f"{ly.get('db_rows')} | {len(ly.get('columns', []))} | {paths} |")
            L.append('')

    types = report.get('types', [])
    if types:
        L += ['## Types in the MiniGIS namespace', '',
              '| Type | Base | Proto contract | Properties (settable/total) | Public ctors |',
              '| --- | --- | --- | --- | --- |']
        for t in types:
            props = t.get('properties', [])
            settable = sum(1 for p in props if p.get('setter'))
            ctors = [c for c in t.get('constructors', []) if c.get('access') == 'public']
            L.append(f"| `{_md_escape(t.get('name'))}` | {_md_escape(t.get('base') or '')} | "
                     f"{'yes' if t.get('proto_contract') else ''} | {settable}/{len(props)} | "
                     + _md_escape('; '.join('(' + c.get('params', '') + ')' for c in ctors)) + ' |')
        L.append('')
        L += ['## Hints per Phase 0 question', '',
              'Members whose names match each question\'s keywords. Starting points, not answers.', '']
        for q, hits in keyword_hits(types).items():
            L.append(f'**{q}:** ' + (', '.join(f'`{_md_escape(h)}`' for h in hits) if hits else 'none'))
            L.append('')
    return '\n'.join(L)


# ---------------------------------------------------------------------------
# .NET reflection (needs pythonnet + vendor DLLs)
# ---------------------------------------------------------------------------

class _Clr:
    """Lazy holder for System types, filled after the CLR starts."""

    def __init__(self):
        import System
        from System.Reflection import BindingFlags
        self.System = System
        self.BF = BindingFlags
        self.ALL = (BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance
                    | BindingFlags.Static | BindingFlags.DeclaredOnly)
        self.PUB_INST = BindingFlags.Public | BindingFlags.Instance
        self.INST_ALL = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance
        self.IEnumerable = System.Type.GetType('System.Collections.IEnumerable')
        from System.Runtime.CompilerServices import RuntimeHelpers
        self.RuntimeHelpers = RuntimeHelpers

    def find_type(self, full_name: str):
        for asm in self.System.AppDomain.CurrentDomain.GetAssemblies():
            try:
                t = asm.GetType(full_name)
            except Exception:
                t = None
            if t is not None:
                return t
        return None


def _tname(t) -> str:
    if t is None:
        return ''
    try:
        return str(t.FullName or t.ToString())
    except Exception:
        return str(t)


def _attrs(member, values: bool = True) -> list:
    """Custom attributes on a member: name + simple property values."""
    out = []
    try:
        attrs = list(member.GetCustomAttributes(True))
    except Exception:
        return out
    for a in attrs:
        at = a.GetType()
        name = str(at.Name)
        info = {'name': name}
        if name.startswith('Proto') or 'Serializ' in name or 'DataMember' in name or 'DataContract' in name:
            for pp in at.GetProperties():
                if pp.Name == 'TypeId' or len(pp.GetIndexParameters()):
                    continue
                try:
                    v = pp.GetValue(a, None)
                except Exception:
                    continue
                if isinstance(v, (bool, int, float, str)):
                    info[str(pp.Name)] = v
                elif v is not None and hasattr(v, 'FullName'):
                    info[str(pp.Name)] = str(v.FullName)
        out.append(info)
    return out


def _proto_tag(attrs: list):
    for a in attrs:
        if a['name'].startswith('ProtoMember') and 'Tag' in a:
            return a['Tag']
    return None


def _access(m) -> str:
    try:
        if m.IsPublic:
            return 'public'
        if m.IsFamily:
            return 'protected'
        if m.IsAssembly:
            return 'internal'
        return 'private'
    except Exception:
        return '?'


def _params(m) -> str:
    try:
        return ', '.join(f'{_tname(p.ParameterType)} {p.Name}' for p in m.GetParameters())
    except Exception:
        return '?'


def describe_type(c: _Clr, t) -> dict:
    """Members, constructors, protobuf attributes of one .NET type."""
    d = {'name': _tname(t), 'base': _tname(t.BaseType), 'is_enum': bool(t.IsEnum),
         'is_abstract': bool(t.IsAbstract), 'is_interface': bool(t.IsInterface)}
    tattrs = _attrs(t)
    d['attributes'] = tattrs
    d['proto_contract'] = any(a['name'].startswith('ProtoContract') for a in tattrs)
    d['proto_includes'] = [a for a in tattrs if a['name'].startswith('ProtoInclude')]
    if t.IsEnum:
        try:
            d['enum_values'] = [str(n) for n in c.System.Enum.GetNames(t)]
        except Exception as ex:
            d['enum_values_error'] = str(ex)
    props = []
    for p in t.GetProperties(c.ALL):
        try:
            g = p.GetGetMethod(True)
            s = p.GetSetMethod(True)
            pa = _attrs(p)
            props.append({'name': str(p.Name), 'type': _tname(p.PropertyType),
                          'getter': _access(g) if g is not None else None,
                          'setter': _access(s) if s is not None else None,
                          'indexed': len(p.GetIndexParameters()) > 0,
                          'proto_tag': _proto_tag(pa), 'attributes': pa})
        except Exception as ex:
            props.append({'name': str(getattr(p, 'Name', '?')), 'error': str(ex)})
    d['properties'] = props
    fields = []
    for f in t.GetFields(c.ALL):
        try:
            fa = _attrs(f)
            fields.append({'name': str(f.Name), 'type': _tname(f.FieldType), 'access': _access(f),
                           'static': bool(f.IsStatic), 'readonly': bool(f.IsInitOnly),
                           'proto_tag': _proto_tag(fa), 'attributes': fa})
        except Exception as ex:
            fields.append({'name': str(getattr(f, 'Name', '?')), 'error': str(ex)})
    d['fields'] = fields
    methods = []
    for m in t.GetMethods(c.ALL):
        try:
            if m.IsSpecialName:
                continue
            methods.append({'name': str(m.Name), 'returns': _tname(m.ReturnType),
                            'params': _params(m), 'access': _access(m), 'static': bool(m.IsStatic)})
        except Exception as ex:
            methods.append({'name': str(getattr(m, 'Name', '?')), 'error': str(ex)})
    d['methods'] = methods
    ctors = []
    for k in t.GetConstructors(c.INST_ALL):
        ctors.append({'params': _params(k), 'access': _access(k)})
    d['constructors'] = ctors
    return d


def describe_assembly(c: _Clr, asm, namespace_prefix: str = 'MiniGIS') -> tuple:
    """(type dicts for the namespace, {namespace: type count} for the whole assembly)."""
    try:
        types = list(asm.GetTypes())
    except Exception as ex:  # ReflectionTypeLoadException: keep what loaded
        types = [t for t in (getattr(ex, 'Types', None) or []) if t is not None]
    counts = {}
    out = []
    for t in types:
        try:
            ns = str(t.Namespace or '')
        except Exception:  # a type whose dependencies are missing (e.g. Windows Forms)
            counts['(unloadable)'] = counts.get('(unloadable)', 0) + 1
            continue
        counts[ns] = counts.get(ns, 0) + 1
        if ns.startswith(namespace_prefix) and not str(t.Name).startswith('<'):
            try:
                out.append(describe_type(c, t))
            except Exception as ex:
                out.append({'name': _tname(t), 'error': str(ex)})
    out.sort(key=lambda d: d.get('name', ''))
    return out, counts


def object_graph(c: _Clr, obj, depth: int, values: bool, seen=None):
    """JSON-able view of a .NET object graph, bounded in depth and width."""
    if seen is None:
        seen = set()
    if obj is None:
        return None
    if isinstance(obj, bool) or isinstance(obj, (int, float)):
        return obj if values else type(obj).__name__
    if isinstance(obj, str):
        if values:
            return truncate(obj)
        return '<path-like string>' if looks_like_path(obj) else f'<str len {len(obj)}>'
    try:
        t = obj.GetType()
    except Exception:
        return truncate(repr(obj))
    tn = _tname(t)
    if t.IsEnum or t.IsPrimitive or tn in ('System.String', 'System.DateTime', 'System.Decimal',
                                           'System.Guid', 'System.TimeSpan', 'System.DBNull'):
        return f'{tn}: {truncate(obj)}' if values else tn
    try:
        key = int(c.RuntimeHelpers.GetHashCode(obj))
    except Exception:
        key = None
    if key is not None:
        if key in seen:
            return {'type': tn, 'ref': 'already shown'}
        seen.add(key)
    node = {'type': tn}
    if c.IEnumerable.IsAssignableFrom(t):
        try:
            node['count'] = int(obj.Count)
        except Exception:
            pass
        items = []
        try:
            for i, x in enumerate(obj):
                if i >= 3:
                    break
                items.append(object_graph(c, x, depth - 1, values, seen) if depth > 0 else _tname(x.GetType()) if hasattr(x, 'GetType') else type(x).__name__)
        except Exception as ex:
            node['iter_error'] = str(ex)
        node['first_items'] = items
        return node
    if depth <= 0:
        return node
    props = {}
    for p in t.GetProperties(c.PUB_INST):
        try:
            if len(p.GetIndexParameters()):
                continue
            v = p.GetValue(obj, None)
            props[str(p.Name)] = object_graph(c, v, depth - 1, values, seen)
        except Exception as ex:
            props[str(p.Name)] = f'<error: {truncate(ex, 80)}>'
    node['properties'] = props
    fields = {}
    for f in list(t.GetFields(c.BF.NonPublic | c.BF.Instance))[:40]:
        try:
            fields[str(f.Name)] = object_graph(c, f.GetValue(obj), depth - 1, values, seen)
        except Exception as ex:
            fields[str(f.Name)] = f'<error: {truncate(ex, 80)}>'
    if fields:
        node['private_fields'] = fields
    return node


def _string_members(c: _Clr, obj) -> dict:
    """All string-valued public properties and private fields of an object."""
    out = {}
    t = obj.GetType()
    for p in t.GetProperties(c.PUB_INST):
        try:
            if len(p.GetIndexParameters()):
                continue
            v = p.GetValue(obj, None)
            if isinstance(v, str):
                out['prop ' + str(p.Name)] = v
        except Exception:
            pass
    for f in t.GetFields(c.BF.NonPublic | c.BF.Instance):
        try:
            v = f.GetValue(obj)
            if isinstance(v, str):
                out['field ' + str(f.Name)] = v
        except Exception:
            pass
    return out


def _path_checks(strings: dict, bases: list) -> list:
    out = []
    for member, s in strings.items():
        if not looks_like_path(s):
            continue
        cands = [s] if os.path.isabs(s) else [os.path.join(b, s) for b in bases if b]
        exists = any(os.path.exists(x) for x in cands)
        out.append({'member': member, 'value': s, 'exists': exists})
    return out


def layer_facts(c: _Clr, proj, project_path: str, values: bool) -> list:
    from mgis2x_manager.vendor.reader import read_layer
    proj_dir = os.path.dirname(os.path.abspath(project_path))
    try:
        pfad = str(proj.get_Pfad() or '')
    except Exception:
        pfad = ''
    out = []
    for i in range(proj.Map.Layer.Count):
        vl = proj.Map.Layer[i]
        entry = {'index': i}
        try:
            lyr, objs = read_layer(vl, i)
            entry.update({'source_name': lyr.source_name, 'geom': lyr.geom_type, 'count': lyr.count,
                          'db_rows': lyr.db_rows, 'first_object_type': lyr.first_type,
                          'columns': [[col.name, col.dotnet_type] for col in lyr.columns]})
        except Exception as ex:
            entry['read_error'] = str(ex)
        try:
            entry['layer_type'] = _tname(vl.GetType())
            strings = _string_members(c, vl)
            checks = _path_checks(strings, [proj_dir, pfad])
            for name in (entry.get('source_name'),):
                if name:
                    for cand in (name, name + '.shp', os.path.splitext(name)[0] + '.dbf'):
                        p = os.path.join(proj_dir, cand)
                        if os.path.exists(p):
                            checks.append({'member': 'beside project', 'value': cand, 'exists': True})
            entry['path_checks'] = checks if values else [
                {'member': k['member'], 'value': os.path.basename(k['value']), 'exists': k['exists']}
                for k in checks]
            entry['string_members'] = strings if values else sorted(strings)
        except Exception as ex:
            entry['members_error'] = str(ex)
        out.append(entry)
    return out


def _serialize(c: _Clr, proj, project_type):
    """Serialise ``proj`` to bytes, trying protobuf-net entry points in turn.

    Returns (bytes or None, method name, attempts list).
    """
    S = c.System
    Stream, Obj = S.IO.Stream, S.Object
    attempts = []

    def _try(method_name, fn):
        ms = S.IO.MemoryStream()
        try:
            fn(ms)
            data = bytes(bytearray(ms.ToArray()))
            attempts.append({'method': method_name, 'ok': True})
            return data
        except Exception as ex:
            attempts.append({'method': method_name, 'ok': False, 'error': str(ex)})
            return None
        finally:
            ms.Close()

    sig = S.Array[S.Type]([Stream, Obj])
    rtm = c.find_type('ProtoBuf.Meta.RuntimeTypeModel')
    if rtm is not None:
        def f1(ms):
            model = rtm.GetProperty('Default').GetValue(None, None)
            m = rtm.GetMethod('Serialize', sig)
            if m is None:
                raise RuntimeError('RuntimeTypeModel.Serialize(Stream, Object) not found')
            m.Invoke(model, [ms, proj])
        data = _try('RuntimeTypeModel.Default.Serialize(Stream, object)', f1)
        if data is not None:
            return data, attempts[-1]['method'], attempts
    ng = c.find_type('ProtoBuf.Serializer+NonGeneric')
    if ng is not None:
        def f2(ms):
            m = ng.GetMethod('Serialize', sig)
            if m is None:
                raise RuntimeError('Serializer.NonGeneric.Serialize(Stream, Object) not found')
            m.Invoke(None, [ms, proj])
        data = _try('Serializer.NonGeneric.Serialize(Stream, object)', f2)
        if data is not None:
            return data, attempts[-1]['method'], attempts
    ser = c.find_type('ProtoBuf.Serializer')
    if ser is not None:
        def f3(ms):
            for m in ser.GetMethods():
                ps = list(m.GetParameters())
                if (m.Name == 'Serialize' and m.IsGenericMethodDefinition and len(ps) == 2
                        and _tname(ps[0].ParameterType) == 'System.IO.Stream'):
                    gm = m.MakeGenericMethod(S.Array[S.Type]([project_type]))
                    gm.Invoke(None, [ms, proj])
                    return
            raise RuntimeError('Serializer.Serialize<T>(Stream, T) not found')
        data = _try('Serializer.Serialize<cProject>(Stream, T)', f3)
        if data is not None:
            return data, attempts[-1]['method'], attempts
    return None, None, attempts


def _deserialize(c: _Clr, data: bytes, project_type):
    S = c.System
    ser = c.find_type('ProtoBuf.Serializer')
    m = ser.GetMethod('Deserialize', S.Array[S.Type]([S.Type, S.IO.Stream]))
    ms = S.IO.MemoryStream(S.Array[S.Byte](bytearray(data)))
    try:
        return m.Invoke(None, [project_type, ms])
    finally:
        ms.Close()


def roundtrip(c: _Clr, proj, project_type, original: bytes, project_path: str,
              write_dir) -> dict:
    """Q3: re-serialise in memory, compare bytes and semantics; optionally write a copy."""
    from mgis2x_manager.ops.diff import diff_sessions
    from mgis2x_manager.vendor.reader import read_session
    data, method, attempts = _serialize(c, proj, project_type)
    res = {'method': method, 'attempts': attempts}
    if data is None:
        return res
    res['new_size'] = len(data)
    res['bytes_identical'] = data == original
    first = None
    for i, (x, y) in enumerate(zip(data, original)):
        if x != y:
            first = i
            break
    if first is None and len(data) != len(original):
        first = min(len(data), len(original))
    res['first_diff_offset'] = first
    try:
        proj2 = _deserialize(c, data, project_type)
        diffs = diff_sessions(read_session(proj), read_session(proj2))
        res['semantic_diff_count'] = len(diffs)
        res['semantic_diffs'] = [str(d) for d in diffs[:50]]
    except Exception as ex:
        res['reload_error'] = str(ex)
    if write_dir:
        src = os.path.abspath(project_path)
        wd = os.path.abspath(write_dir)
        target = os.path.join(wd, os.path.splitext(os.path.basename(src))[0] + '.roundtrip.mgis2x')
        if os.path.normcase(wd) == os.path.normcase(os.path.dirname(src)):
            res['write_refused'] = 'write dir is the project folder; choose another folder'
        elif os.path.normcase(target) == os.path.normcase(src):
            res['write_refused'] = 'target equals source'
        else:
            try:
                os.makedirs(wd, exist_ok=True)
                with open(target, 'xb') as f:  # never overwrite
                    f.write(data)
                res['written_to'] = target
            except FileExistsError:
                res['write_refused'] = f'{target} already exists'
            except Exception as ex:
                res['write_refused'] = str(ex)
    return res


def schema(c: _Clr, project_type, out_path: str) -> dict:
    """Try RuntimeTypeModel.Default.GetSchema(...) in its known overload shapes."""
    S = c.System
    rtm = c.find_type('ProtoBuf.Meta.RuntimeTypeModel')
    if rtm is None:
        return {'error': 'RuntimeTypeModel not found'}
    model = rtm.GetProperty('Default').GetValue(None, None)
    errors = []
    for m in rtm.GetMethods():
        if m.Name != 'GetSchema':
            continue
        ps = list(m.GetParameters())
        try:
            if len(ps) == 1 and _tname(ps[0].ParameterType) == 'System.Type':
                args = [project_type]
            elif len(ps) == 2 and _tname(ps[0].ParameterType) == 'System.Type' and ps[1].ParameterType.IsEnum:
                args = [project_type, S.Enum.GetValues(ps[1].ParameterType).GetValue(0)]
            elif len(ps) == 1:
                opts = S.Activator.CreateInstance(ps[0].ParameterType)
                opts.GetType().GetProperty('Types').GetValue(opts, None).Add(project_type)
                args = [opts]
            else:
                continue
            text = m.Invoke(model, args)
            if text:
                with open(out_path, 'w', encoding='utf-8') as f:
                    f.write(str(text))
                return {'file': os.path.basename(out_path), 'overload': _params(m)}
        except Exception as ex:
            errors.append(f'GetSchema({_params(m)}): {ex}')
    return {'error': '; '.join(errors) or 'no usable GetSchema overload'}


def inspect_project(c: _Clr, path: str, args, out_dir: str, log) -> dict:
    from mgis2x_manager.vendor.reader import load_project
    rep = {'file_name': os.path.basename(path), 'errors': []}
    try:
        with open(path, 'rb') as f:
            original = f.read()
        rep['file'] = detect_container(original)
    except Exception as ex:
        rep['errors'].append(f'read bytes: {ex}')
        return rep
    try:
        proj_dir = os.path.dirname(os.path.abspath(path))
        rep['files_beside_project'] = sorted(
            [{'name': n, 'size': os.path.getsize(os.path.join(proj_dir, n))}
             for n in os.listdir(proj_dir) if os.path.isfile(os.path.join(proj_dir, n))],
            key=lambda x: x['name'])[:500]
    except Exception as ex:
        rep['errors'].append(f'list folder: {ex}')
    try:
        proj = load_project(path, lambda *_a, **_k: None)
    except Exception as ex:
        rep['errors'].append(f'load_project: {ex}')
        return rep
    project_type = proj.GetType()
    for key, fn in (
        ('name', lambda: str(proj.get_Name())),
        ('map_epsg', lambda: int(proj.get_Map().get_Epsg())),
        ('pfad', lambda: str(proj.get_Pfad()) if not args.no_values else '<omitted>'),
        ('layers', lambda: layer_facts(c, proj, path, not args.no_values)),
        ('graph', lambda: object_graph(c, proj, args.depth, not args.no_values)),
        ('roundtrip', lambda: roundtrip(c, proj, project_type, original, path, args.write_roundtrip)),
        ('schema', lambda: schema(c, project_type, os.path.join(
            out_dir, os.path.splitext(os.path.basename(path))[0] + '.proto'))),
    ):
        log(f'  {key}...')
        try:
            rep[key] = fn()
        except Exception as ex:
            rep['errors'].append(f'{key}: {ex}')
            rep['errors'].append(traceback.format_exc().strip().splitlines()[-1])
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='Inspect MiniGIS vendor DLLs and projects (read-only).')
    ap.add_argument('--dll-dir', required=True)
    ap.add_argument('--project', action='append', default=[], help='a .mgis2x file (repeatable)')
    ap.add_argument('--out', default=None, help='output folder (default ./mgis2x_inspect_<timestamp>)')
    ap.add_argument('--no-values', action='store_true')
    ap.add_argument('--write-roundtrip', metavar='DIR', default=None)
    ap.add_argument('--depth', type=int, default=3)
    args = ap.parse_args(argv)

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    from mgis2x_manager.vendor.clr import get_assembly, load_all_dlls

    out_dir = args.out or os.path.abspath('mgis2x_inspect_' + time.strftime('%Y%m%d_%H%M%S'))
    os.makedirs(out_dir, exist_ok=True)
    log = lambda m, *_a: print(m, flush=True)  # noqa: E731

    report = {'tool_version': TOOL_VERSION, 'no_values': args.no_values, 'errors': [], 'projects': []}
    report['environment'] = {'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
                             'python': platform.python_version(), 'platform': platform.platform()}
    log('Loading DLLs...')
    try:
        loaded, failed = load_all_dlls(args.dll_dir, lambda *_a, **_k: None)
        report['dlls'] = {'loaded': loaded,
                          'failed': [{'file': f, 'error': truncate(e, 200)} for f, e in failed],
                          'files': sorted(n for n in os.listdir(args.dll_dir) if n.lower().endswith('.dll'))}
        c = _Clr()
        report['environment']['dotnet'] = str(c.System.Environment.Version)
    except Exception as ex:
        report['errors'].append(f'CLR/DLL load: {ex}')
        _write(out_dir, report)
        print(f'Failed: {ex}', file=sys.stderr)
        return 2

    log('Describing types...')
    try:
        asm = get_assembly('Modell', lambda *_a, **_k: None)
        if asm is None:
            raise RuntimeError('Modell.dll not loaded')
        report['types'], report['namespaces'] = describe_assembly(c, asm)
        report['assemblies'] = sorted(str(a.FullName) for a in c.System.AppDomain.CurrentDomain.GetAssemblies())
    except Exception as ex:
        report['errors'].append(f'types: {ex}')

    for p in args.project:
        log(f'Project {p}')
        report['projects'].append(inspect_project(c, p, args, out_dir, log))

    _write(out_dir, report)
    log(f'Done. Report in {out_dir}')
    return 0


def _write(out_dir: str, report: dict) -> None:
    with open(os.path.join(out_dir, 'report.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(out_dir, 'report.md'), 'w', encoding='utf-8') as f:
        f.write(render_markdown(report))


if __name__ == '__main__':
    sys.exit(main())
