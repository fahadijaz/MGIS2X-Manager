"""Compare what our tools write with what MiniGIS writes, and say what to change.

Two sets of files are given: ours (from the field planner or from this
program) and MiniGIS's, made from the same trial or the same layers. Each
set may be files, folders or zips in any mix. Everything in them that can
be read is read:

* ``.mgis2x`` projects (every layer, plus the settings stored with a layer
  and with its shapes),
* GeoJSON, KML and KMZ,
* shapefiles, wherever they sit: on their own, in the WINTERSTEIGER zip or
  in a Trimble ``AgGPS`` folder,
* on our side also the field planner's trial file (``.trial.json``), which is
  written here as "Add a trial..." would write it, into a copy of MiniGIS's
  project when one is given.

When the two trials were placed in different spots, ``ignore_position``
lays MiniGIS's layers on ours (one turn and move for all of them) before
comparing, so sizes, spacing, columns and settings are still compared.

Layers are paired by name, then by place. Shapes are paired by where they
are, not by their order, so a different order is reported as one
difference and not as a thousand. Each difference carries advice for our
export where there is something to change.

Only the standard library is needed. pyproj is used when one side is in
metres and the other in longitude and latitude; without it such a pair is
compared on everything except positions.

Nothing is written here and no file is changed. A report names layers and
columns of the files it read, so reports of real files are not committed.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import struct
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional
from xml.etree import ElementTree

from ..formats.pbwire import BYTES, FIXED32, FIXED64, VARINT, WireError, double_at, fields, signed32, text

MUST, CHECK, INFO = 'fix', 'check', 'note'
_ORDER = {MUST: 0, CHECK: 1, INFO: 2}
KIND_NAMES = {'mgis2x': 'MiniGIS project', 'geojson': 'GeoJSON', 'kml': 'KML', 'shapefile': 'Shapefile',
              'aggps': 'Trimble AgGPS folder', 'wintersteiger': 'WINTERSTEIGER zip'}


class CompareError(ValueError):
    """The comparison cannot be made (a path is missing, nothing readable was found)."""


@dataclass
class Feat:
    coords: list                  # [(x, y)]; a polygon's ring without its closing point
    attrs: dict = field(default_factory=dict)   # column -> text as stored ('' for no value)
    name: str = ''


@dataclass
class Table:
    """One layer of one file."""
    kind: str                     # mgis2x | geojson | kml | shapefile
    family: str                   # kind, or aggps | wintersteiger for shapefiles of a machine export
    name: str
    path: str
    geom: str = 'empty'           # polygon | polyline | point | mixed | empty
    epsg: Optional[int] = None    # None with lonlat False: unknown
    lonlat: bool = False
    columns: list = field(default_factory=list)   # [(name, type text)]
    features: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)     # format details, compared key by key


@dataclass
class Finding:
    level: str
    kind: str
    where: str
    text: str
    advice: str = ''


@dataclass
class Comparison:
    ours: list
    theirs: list
    findings: list = field(default_factory=list)
    pairs: list = field(default_factory=list)       # (kind, our name, their name, number of findings)
    notes: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)      # kind -> [ours, theirs]

    @property
    def differences(self) -> int:
        return sum(1 for f in self.findings if f.level != INFO)


# --- finding the files ---------------------------------------------------------------

@dataclass
class _Entry:
    path: str                     # '/'-separated, zips shown as folders; a folder ends in '/'
    data: bytes = b''
    zip_info: Optional[dict] = None


def _zip_entries(data: bytes, prefix: str, out: list, depth: int = 0) -> None:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return
    infos = z.infolist()
    out.append(_Entry(prefix.rstrip('/'), zip_info={
        'names': [i.filename for i in infos],
        'methods': sorted({'stored' if i.compress_type == 0 else 'deflated' if i.compress_type == 8
                           else str(i.compress_type) for i in infos if not i.is_dir()})}))
    for i in infos:
        name = prefix + i.filename.replace('\\', '/')
        if i.is_dir():
            out.append(_Entry(name if name.endswith('/') else name + '/'))
            continue
        blob = z.read(i)
        if blob[:4] == b'PK\x03\x04' and depth < 3:
            _zip_entries(blob, name + '/', out, depth + 1)
        else:
            out.append(_Entry(name, blob))


def collect(paths) -> list:
    """Every file under the given files, folders and zips, zips opened in place."""
    out = []
    for p in paths:
        if not os.path.exists(p):
            raise CompareError(f'Not found: {p}')
        if os.path.isdir(p):
            root = os.path.abspath(p)
            base = os.path.basename(root.rstrip('/\\'))
            for folder, dirs, files in os.walk(root):
                dirs.sort()
                rel = os.path.relpath(folder, root).replace(os.sep, '/')
                rel = base if rel == '.' else f'{base}/{rel}'
                if not dirs and not files:
                    out.append(_Entry(rel + '/'))
                for f in sorted(files):
                    _add_file(os.path.join(folder, f), f'{rel}/{f}', out)
        else:
            _add_file(p, os.path.basename(p), out)
    return out


def _add_file(disk_path: str, rel: str, out: list) -> None:
    with open(disk_path, 'rb') as f:
        data = f.read()
    if data[:4] == b'PK\x03\x04':
        _zip_entries(data, rel + '/', out)
    else:
        out.append(_Entry(rel, data))


# --- small helpers -------------------------------------------------------------------

def _decimals(v: float) -> int:
    s = repr(float(v))
    if 'e' in s or 'E' in s:
        return 15
    return len(s.split('.')[1]) if '.' in s and not s.endswith('.0') else 0


def _signed_area(ring) -> float:
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring))) / 2


def _how_many(n: int, total: int) -> str:
    return 'all' if n == total else 'none' if n == 0 else f'{n} of {total}'


def _ring_facts(rings_raw: list) -> dict:
    """Closure and direction of polygon rings as they are stored."""
    if not rings_raw:
        return {}
    closed = sum(1 for r in rings_raw if len(r) > 1 and r[0] == r[-1])
    areas = [_signed_area(r[:-1] if len(r) > 1 and r[0] == r[-1] else r) for r in rings_raw]
    ccw = sum(1 for a in areas if a > 0)
    cw = sum(1 for a in areas if a < 0)
    way = 'counter-clockwise' if ccw and not cw else 'clockwise' if cw and not ccw else 'mixed' if cw else 'unknown'
    return {'rings closed (first corner repeated at the end)': _how_many(closed, len(rings_raw)),
            'ring direction': way}


def _open_ring(ring: list) -> list:
    return ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring


def _coord_decimals(feats: list) -> int:
    seen = 0
    for f in feats[:200]:
        for x, y in f.coords[:8]:
            seen = max(seen, _decimals(x), _decimals(y))
    return seen


def _guess_lonlat(feats: list) -> bool:
    pts = [c for f in feats[:50] for c in f.coords[:4]]
    return bool(pts) and all(abs(x) <= 180 and abs(y) <= 90 for x, y in pts)


def _stem(path: str) -> str:
    return os.path.splitext(path.rstrip('/').split('/')[-1])[0]


_STAMPS = (r'\d{8}[_-]\d{6}', r'\d{4}-\d{2}-\d{2}([T_ ]\d{2}[-:]?\d{2}([-:]?\d{2})?)?', r'\d{2}[_.]\d{2}[_.]\d{4}',
           r'\d{8}')


def name_key(name: str) -> str:
    """A name without dates, times, part numbers and coordinate-system tails, for pairing files."""
    s = name.lower()
    for pat in _STAMPS:
        s = re.sub(pat, '', s)
    s = re.sub(r'_(utm\d*|lonlat|wgs84|part\d+)(?=_|$)', '', s)
    return re.sub(r'[\s_\-.]+', '_', s).strip('_')


# --- shapefile -----------------------------------------------------------------------

_SHP_TYPES = {0: 'null', 1: 'point', 3: 'polyline', 5: 'polygon', 8: 'multipoint', 11: 'point Z', 13: 'polyline Z',
              15: 'polygon Z', 18: 'multipoint Z', 21: 'point M', 23: 'polyline M', 25: 'polygon M', 28: 'multipoint M'}


def read_dbf(data: bytes, encoding: str = '') -> tuple:
    """(fields [(name, type, width, decimals)], rows [[raw text]], facts)"""
    if len(data) < 33:
        raise CompareError('the .dbf file is too short')
    n, head, rec = struct.unpack_from('<IHH', data, 4)
    flds, o = [], 32
    while o + 32 <= head and data[o] != 0x0D:
        raw = data[o:o + 11].split(b'\0')[0]
        flds.append((raw.decode('latin-1').strip(), chr(data[o + 11]), data[o + 16], data[o + 17]))
        o += 32
    enc = (encoding or '').strip() or 'utf-8'
    rows, deleted = [], 0
    for i in range(n):
        p = head + i * rec
        if p + rec > len(data):
            break
        if data[p:p + 1] == b'*':
            deleted += 1
        cells, q = [], p + 1
        for _, _, width, _ in flds:
            chunk = data[q:q + width]
            try:
                cells.append(chunk.decode(enc))
            except (UnicodeDecodeError, LookupError):
                cells.append(chunk.decode('latin-1'))
            q += width
        rows.append(cells)
    facts = {'attribute table: version byte': f'0x{data[0]:02X}', 'attribute table: code page byte': f'0x{data[29]:02X}',
             'attribute table: ends with the end-of-file byte': 'yes' if data[-1:] == b'\x1a' else 'no'}
    if deleted:
        facts['attribute table: rows marked deleted'] = str(deleted)
    nums = [(c, f) for c, f in enumerate(flds) if f[1] in 'NF']
    if nums and rows:
        right = sum(1 for r in rows[:100] for c, _ in nums if r[c].strip() and not r[c].endswith(' '))
        filled = sum(1 for r in rows[:100] for c, _ in nums if r[c].strip())
        if filled:
            facts['attribute table: numbers sit to the right'] = _how_many(right, filled)
    return flds, rows, facts


def read_shapefile(name: str, path: str, shp: bytes, dbf: Optional[bytes], prj: Optional[bytes],
                   cpg: Optional[bytes], sidecars: list) -> Table:
    if len(shp) < 100 or struct.unpack_from('>i', shp, 0)[0] != 9994:
        raise CompareError('not a shapefile (wrong file code)')
    stype = struct.unpack_from('<i', shp, 32)[0]
    t = Table('shapefile', 'shapefile', name, path)
    shapes, raw_rings, multi, nulls, o = [], [], 0, 0, 100
    while o + 12 <= len(shp):
        words = struct.unpack_from('>i', shp, o + 4)[0]
        rt = struct.unpack_from('<i', shp, o + 8)[0]
        body = o + 12
        base = rt % 10
        if rt == 0:
            nulls += 1
            shapes.append([])
        elif base == 1:
            shapes.append([struct.unpack_from('<2d', shp, body)])
        elif base in (3, 5):
            parts, npts = struct.unpack_from('<2i', shp, body + 32)
            starts = list(struct.unpack_from(f'<{parts}i', shp, body + 40)) + [npts]
            pts = [struct.unpack_from('<2d', shp, body + 40 + 4 * parts + 16 * k) for k in range(npts)]
            first = pts[starts[0]:starts[1]] if parts else []
            multi += parts > 1
            if base == 5:
                raw_rings.append(first)
                first = _open_ring(first)
            shapes.append(first)
        elif base == 8:
            npts = struct.unpack_from('<i', shp, body + 32)[0]
            shapes.append([struct.unpack_from('<2d', shp, body + 36 + 16 * k) for k in range(npts)][:1])
        else:
            shapes.append([])
        o += 8 + 2 * words
    t.geom = {1: 'point', 3: 'polyline', 5: 'polygon', 8: 'point'}.get(stype % 10 if stype else 0, 'empty')
    t.facts['shape type'] = _SHP_TYPES.get(stype, str(stype))
    t.facts['files beside the .shp'] = ', '.join(sorted(sidecars)) or 'none'
    t.facts.update(_ring_facts(raw_rings))
    if multi:
        t.facts['shapes in several parts'] = str(multi)
    if nulls:
        t.facts['empty shapes'] = str(nulls)
    enc = (cpg or b'').decode('ascii', 'replace').strip()
    if cpg is not None:
        t.facts['text encoding named by the .cpg'] = enc or '(empty)'
    rows = []
    if dbf is not None:
        flds, rows, facts = read_dbf(dbf, enc)
        t.facts.update(facts)
        t.columns = [(n, f'{ty}({w},{d})' if ty in 'NF' else f'{ty}({w})') for n, ty, w, d in flds]
        if len(rows) != len(shapes):
            t.facts['attribute rows against shapes'] = f'{len(rows)} rows, {len(shapes)} shapes'
    else:
        flds = []
    for i, c in enumerate(shapes):
        attrs = {n: rows[i][k].strip() for k, (n, _, _, _) in enumerate(flds)} if i < len(rows) else {}
        t.features.append(Feat([tuple(p) for p in c], attrs, attrs.get('NAME', '') or attrs.get('name', '')))
    if prj is not None:
        wkt = prj.decode('utf-8', 'replace').strip()
        t.facts['coordinate system text (.prj)'] = re.sub(r'\s+', '', wkt)
        t.lonlat = wkt.upper().startswith('GEOGCS') or wkt.upper().startswith('GEOGCRS')
        t.epsg = None if t.lonlat else epsg_of_wkt(wkt)
    else:
        t.lonlat = _guess_lonlat(t.features)
        t.facts['coordinate system text (.prj)'] = 'no .prj file'
    return t


def epsg_of_wkt(wkt: str) -> Optional[int]:
    """The EPSG number of a UTM zone on ETRS89 or WGS 84, from the text of a .prj."""
    m = re.search(r'AUTHORITY\["EPSG","(\d+)"\]\]\s*$', wkt.strip())
    if m:
        return int(m.group(1))
    m = re.search(r'UTM[ _]zone[ _](\d+)\s*([NS])?', wkt, re.I)
    if not m:
        return None
    zone, south = int(m.group(1)), (m.group(2) or 'N').upper() == 'S'
    head = wkt[:80].upper()
    if 'ETRS' in head:
        return 25800 + zone
    if 'WGS' in head:
        return (32700 if south else 32600) + zone
    return None


# --- GeoJSON -------------------------------------------------------------------------

def read_geojson(name: str, path: str, data: bytes) -> Optional[Table]:
    try:
        j = json.loads(data.decode('utf-8-sig'))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(j, dict) or j.get('type') != 'FeatureCollection':
        return None
    t = Table('geojson', 'geojson', name, path)
    crs = ((j.get('crs') or {}).get('properties') or {}).get('name', '')
    m = re.search(r'EPSG:+(\d+)', str(crs))
    if m and int(m.group(1)) != 4326:
        t.epsg = int(m.group(1))
    elif 'CRS84' in str(crs) or (m and int(m.group(1)) == 4326):
        t.lonlat = True
    kinds, types, raw_rings, col_types, order = Counter(), Counter(), [], {}, []
    for f in j.get('features') or []:
        g = f.get('geometry') or {}
        gt, c = g.get('type') or 'none', g.get('coordinates') or []
        types[gt] += 1
        try:
            if gt == 'Polygon':
                ring, kind = c[0], 'polygon'
            elif gt == 'MultiPolygon':
                ring, kind = c[0][0], 'polygon'
            elif gt == 'LineString':
                ring, kind = c, 'polyline'
            elif gt == 'MultiLineString':
                ring, kind = c[0], 'polyline'
            elif gt == 'Point':
                ring, kind = [c], 'point'
            else:
                ring, kind = [], 'empty'
            pts = [(float(p[0]), float(p[1])) for p in ring]
        except (TypeError, ValueError, IndexError):
            pts, kind = [], 'empty'
        if kind == 'polygon':
            raw_rings.append(pts)
            pts = _open_ring(pts)
        kinds[kind] += 1
        props = f.get('properties') or {}
        attrs = {}
        for k, v in props.items():
            if k not in col_types:
                order.append(k)
            ty = 'empty' if v is None else 'true/false' if isinstance(v, bool) else \
                'number' if isinstance(v, (int, float)) else 'text'
            col_types.setdefault(k, Counter())[ty] += 1
            attrs[k] = '' if v is None else json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else \
                str(v).lower() if isinstance(v, bool) else str(v)
        t.features.append(Feat(pts, attrs, str(props.get('label') or props.get('name') or props.get('NAME') or '')))
    kinds.pop('empty', None)
    t.geom = 'empty' if not kinds else next(iter(kinds)) if len(kinds) == 1 else 'mixed'
    t.columns = [(k, '/'.join(sorted(x for x in col_types[k] if x != 'empty')) or 'empty') for k in order]
    if not t.epsg and not t.lonlat:
        t.lonlat = _guess_lonlat(t.features)
    t.facts = {'coordinate system member (crs)': str(crs) or 'none',
               'name member': 'yes' if 'name' in j else 'no',
               'geometry types': ', '.join(f'{k} x{n}' for k, n in sorted(types.items())),
               'features with an id member': _how_many(sum(1 for f in j.get('features') or [] if 'id' in f),
                                                      len(j.get('features') or [])),
               'decimals in coordinates': str(_coord_decimals(t.features))}
    t.facts.update(_ring_facts(raw_rings))
    return t


# --- KML -----------------------------------------------------------------------------

def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1]


def _find(el, *names):
    """First descendant whose tag path (without namespaces) ends in ``names``."""
    for e in el.iter():
        if _local(e.tag) == names[0]:
            if len(names) == 1:
                return e
            sub = _find(e, *names[1:])
            if sub is not None:
                return sub
    return None


def _kml_coords(el) -> tuple:
    pts, alt = [], False
    for tok in (el.text or '').split():
        p = tok.split(',')
        try:
            pts.append((float(p[0]), float(p[1])))
            alt = alt or len(p) > 2
        except (ValueError, IndexError):
            pass
    return pts, alt


def read_kml(name: str, path: str, data: bytes) -> Optional[Table]:
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return None
    if _local(root.tag) != 'kml':
        return None
    t = Table('kml', 'kml', name, path, lonlat=True)
    ns = root.tag[1:].split('}')[0] if root.tag.startswith('{') else 'none'
    kinds, raw_rings, order, storage, desc, styled, alt_any, text_decimals = Counter(), [], [], Counter(), Counter(), 0, False, 0
    places = [e for e in root.iter() if _local(e.tag) == 'Placemark']
    for pm in places:
        geo = None
        for tag, kind in (('Polygon', 'polygon'), ('LineString', 'polyline'), ('Point', 'point')):
            g = _find(pm, tag)
            if g is not None:
                geo = (g, kind)
                break
        pts, kind = [], 'empty'
        if geo:
            c = _find(geo[0], 'outerBoundaryIs', 'coordinates') if geo[1] == 'polygon' else _find(geo[0], 'coordinates')
            if c is not None:
                pts, alt = _kml_coords(c)
                alt_any = alt_any or alt
                kind = geo[1]
                for tok in (c.text or '').split()[:4]:
                    for part in tok.split(',')[:2]:
                        text_decimals = max(text_decimals, len(part.split('.')[1]) if '.' in part else 0)
        if kind == 'polygon':
            raw_rings.append(pts)
            pts = _open_ring(pts)
        kinds[kind] += 1
        attrs = {}
        for e in pm.iter():
            tag = _local(e.tag)
            if tag == 'Data':
                v = _find(e, 'value')
                attrs[e.get('name', '')] = (v.text or '').strip() if v is not None else ''
                storage['Data'] += 1
            elif tag == 'SimpleData':
                attrs[e.get('name', '')] = (e.text or '').strip()
                storage['SimpleData'] += 1
        for k in attrs:
            if k not in order:
                order.append(k)
        d = next((e for e in pm if _local(e.tag) == 'description'), None)
        desc['none' if d is None or not (d.text or '').strip() else 'HTML' if '<' in d.text else 'text'] += 1
        styled += any(_local(e.tag) == 'styleUrl' for e in pm)
        nm = next((e for e in pm if _local(e.tag) == 'name'), None)
        t.features.append(Feat(pts, attrs, (nm.text or '').strip() if nm is not None else ''))
    kinds.pop('empty', None)
    t.geom = 'empty' if not kinds else next(iter(kinds)) if len(kinds) == 1 else 'mixed'
    t.columns = [(k, 'text') for k in order]

    def texts(parent, child):
        return sorted({(e.text or '').strip() for p in root.iter() if _local(p.tag) == parent
                       for e in p if _local(e.tag) == child})
    count = lambda tag: sum(1 for e in root.iter() if _local(e.tag) == tag)  # noqa: E731
    doc = _find(root, 'Document')
    doc_name = next((e for e in doc if _local(e.tag) == 'name'), None) if doc is not None else None
    t.facts = {'namespace': ns, 'has a Document with a name': 'yes' if doc_name is not None else 'no',
               'folders': str(count('Folder')), 'shared styles': str(count('Style') - sum(
                   1 for pm in places for e in pm if _local(e.tag) == 'Style')),
               'style maps': str(count('StyleMap')),
               'placemarks pointing to a shared style': _how_many(styled, len(places)),
               'fill colours (aabbggrr)': ', '.join(texts('PolyStyle', 'color')) or 'none',
               'line colours (aabbggrr)': ', '.join(texts('LineStyle', 'color')) or 'none',
               'line widths': ', '.join(texts('LineStyle', 'width')) or 'none',
               'attributes stored as': ', '.join(sorted(storage)) or 'not stored',
               'descriptions': ', '.join(f'{k} x{n}' for k, n in sorted(desc.items())) or 'none',
               'height in coordinates': 'yes' if alt_any else 'no',
               'tessellate members': str(count('tessellate')), 'altitudeMode members': str(count('altitudeMode')),
               'several shapes in one placemark': str(count('MultiGeometry')),
               'decimals in coordinates': str(text_decimals)}
    t.facts.update(_ring_facts(raw_rings))
    return t


# --- MiniGIS project -----------------------------------------------------------------

LAYER_FIELDS = {2: 'coordsystem', 3: 'epsg', 5: 'filename', 6: 'filename_full', 7: 'fileinformation', 8: 'geolabels',
                9: 'geomeasures', 10: 'geohelplines', 11: 'database', 13: 'visible', 15: 'Userproperty',
                26: 'FolderGuid'}
OBJECT_FIELDS = {'polygon': {2: 'coordinates', 6: 'extent', 7: 'fill colour', 9: 'label', 10: 'line colour',
                             12: 'partoffset'},
                 'polyline': {2: 'colour', 3: 'coordinates', 7: 'extent', 8: 'label', 9: 'partoffset'},
                 'point': {2: 'colour', 3: 'coordinates'}}
PROJECT_FIELDS = {1: 'map', 2: 'name', 3: 'pfad', 20: 'Folders'}
MAP_FIELDS = {2: 'epsg', 3: 'layer', 6: 'experiments'}
_COLOURS = {('polygon', 7), ('polygon', 10), ('polyline', 2), ('point', 2)}
# values that differ between any two files without meaning anything
_LAYER_SKIP = {5, 7, 8, 9, 10, 11, 26}
_OBJECT_GEOMETRY = {'polygon': {2, 6}, 'polyline': {3, 7}, 'point': {3}}


def _label(names: dict, num: int) -> str:
    return f'field {num} ({names[num]})' if num in names else f'field {num}'


def _colour(v: int) -> str:
    return f'#{v & 0xFFFFFFFF:08X}'


def _is_text(blob: bytes) -> bool:
    try:
        s = blob.decode('utf-8')
    except UnicodeDecodeError:
        return False
    return all(ch >= ' ' or ch == '\t' for ch in s)


def _is_message(buf, a, b) -> bool:
    try:
        for _ in fields(buf, a, b):
            pass
        return b > a
    except WireError:
        return False


def _value(buf, wt, p, q, depth: int = 2):
    """A field's value in a form that can be shown and compared."""
    if wt == VARINT:
        return signed32(p)
    if wt == FIXED64:
        return double_at(buf, p)
    if wt == FIXED32:
        return struct.unpack_from('<f', buf, p)[0]
    blob = bytes(buf[p:q])
    if not blob:
        return ''
    if _is_text(blob):
        return blob.decode('utf-8')
    if depth > 0 and _is_message(buf, p, q):
        return census(buf, p, q, depth - 1)
    return f'{len(blob)} bytes'


def census(buf, a, b, depth: int = 1) -> dict:
    """{field number: [values]} of one message, nested messages opened ``depth`` levels."""
    out = {}
    for num, wt, p, q in fields(buf, a, b):
        out.setdefault(num, []).append(_value(buf, wt, p, q, depth))
    return out


def _show(v) -> str:
    if isinstance(v, dict):
        return '{' + ', '.join(f'{k}: {_show_list(x)}' for k, x in sorted(v.items())) + '}'
    if isinstance(v, float):
        return repr(round(v, 6))
    return repr(v) if isinstance(v, str) else str(v)


def _show_list(vals: list) -> str:
    if len(vals) == 1:
        return _show(vals[0])
    c = Counter(_show(v) for v in vals)
    if len(c) > 4:
        return f'{len(vals)} values'
    return ' / '.join(f'{k} x{n}' if n > 1 else k for k, n in c.most_common())


def _layer_facts(buf, a, b) -> tuple:
    """(facts, raw table) of one cLayer: its own settings, its shapes' settings and its table's make-up."""
    facts, table = {}, None
    counts = Counter()
    objs = {'polygon': [], 'polyline': [], 'point': []}
    for num, wt, p, q in fields(buf, a, b):
        counts[num] += 1
        if num == 7 and wt == BYTES:
            for n2, w2, p2, q2 in fields(buf, p, q):
                kind = {6: 'polygon', 4: 'polyline', 5: 'point'}.get(n2)
                if kind and w2 == BYTES:
                    objs[kind].append((p2, q2))
                elif n2 not in (4, 5, 6):
                    facts[f'shape list: field {n2}' + (' (extent)' if n2 == 1 else '')] = 'written'
        elif num == 11 and wt == BYTES:
            for n2, w2, p2, q2 in fields(buf, p, q):
                if n2 == 1 and w2 == BYTES:
                    table = (p2, q2)
        elif num not in _LAYER_SKIP:
            facts[f'layer: {_label(LAYER_FIELDS, num)}'] = _show(_value(buf, wt, p, q, 2))
    for num in (6, 26):
        if counts[num]:
            facts[f'layer: {_label(LAYER_FIELDS, num)}'] = 'written'
    for kind, spans in objs.items():
        per_field = {}
        geometry = _OBJECT_GEOMETRY[kind]
        for p, q in spans:
            seen = set()
            for num, wt, x, y in fields(buf, p, q):
                if num in geometry:
                    continue
                if wt == BYTES:
                    seen.add(num)
                    continue
                v = signed32(x) if wt == VARINT else round(double_at(buf, x), 6)
                per_field.setdefault(num, Counter())[_colour(v) if (kind, num) in _COLOURS else str(v)] += 1
            for num in seen:
                per_field.setdefault(num, Counter())['written'] += 1
        for num, c in sorted(per_field.items()):
            vals = ' / '.join(f'{k} x{n}' for k, n in c.most_common(4)) + (' ...' if len(c) > 4 else '')
            missing = len(spans) - sum(c.values())
            facts[f'{kind}: {_label(OBJECT_FIELDS[kind], num)}'] = vals + (f' (not written on {missing})' if missing else '')
    raw = None
    if table:
        names, types, rows, tname = [], [], [], None
        for num, wt, p, q in fields(buf, *table):
            if wt != BYTES:
                continue
            if num == 1:
                tname = text(buf, p, q)
            elif num == 2:
                names.append(text(buf, p, q))
            elif num == 4:
                types.append(text(buf, p, q))
            elif num == 3:
                rows.append([text(buf, x, y) for n, w2, x, y in fields(buf, p, q) if n == 1 and w2 == BYTES])
        facts['table: name'] = repr(tname)
        facts['table: column types as written'] = ' | '.join(sorted(set(types)))
        signs = Counter()
        for r in rows[:500]:
            for c, ty in zip(r, types):
                if 'Double' in ty or 'Single' in ty or 'Decimal' in ty:
                    signs[',' if ',' in c else '.' if '.' in c else ''] += 1
        signs.pop('', None)
        if signs:
            facts['table: decimal sign in numbers'] = ' and '.join(repr(k) for k in sorted(signs))
        raw = (names, types, rows)
    return facts, raw


def read_mgis2x(name: str, path: str, data: bytes) -> tuple:
    """([Table per layer], project facts)"""
    from ..formats.mgis2x_native import NativeFormatError, read_native
    buf = memoryview(data)
    try:
        session = read_native(data, path=path)
        project, spans = {}, []
        map_span = None
        for num, wt, p, q in fields(buf):
            if num == 1 and wt == BYTES and map_span is None:
                map_span = (p, q)
            elif num == 20:
                project['project: folders'] = str(int(project.get('project: folders', 0)) + 1)
            else:
                key = f'project: {_label(PROJECT_FIELDS, num)}'
                project[key] = 'written' if num in (2, 3) else _show(_value(buf, wt, p, q, 1))
        per_map = {}
        for num, wt, p, q in fields(buf, *map_span):
            if num == 3 and wt == BYTES:
                spans.append((p, q))
            else:
                per_map.setdefault(num, []).append(_value(buf, wt, p, q, 1))
        for num, vals in sorted(per_map.items()):
            project[f'map: {_label(MAP_FIELDS, num)}'] = f'{len(vals)} written' if num == 6 or len(vals) > 3 \
                else _show_list(vals)
    except (NativeFormatError, WireError) as ex:
        raise CompareError(f'{path}: {ex}') from ex
    tables = []
    for layer, (p, q) in zip(session.layers, spans):
        facts, raw = _layer_facts(buf, p, q)
        t = Table('mgis2x', 'mgis2x', layer.source_name, f'{path} > {layer.source_name}', geom=layer.geom_type,
                  epsg=session.map_epsg, columns=[(c.name, c.dotnet_type) for c in layer.columns], facts=facts)
        if layer.folder:
            t.facts['layer: in a folder'] = 'yes'
        rings = []
        for k, f in enumerate(session.features(layer.index)):
            attrs = dict(zip(raw[0], raw[2][k])) if raw and k < len(raw[2]) else {}
            coords = [tuple(c) for c in f.coords]
            if layer.geom_type == 'polygon':
                rings.append(coords)
                coords = _open_ring(coords)
            t.features.append(Feat(coords, attrs, f.label or ''))
        t.facts.update(_ring_facts(rings))
        if t.geom in ('unknown',):
            t.geom = 'empty'
        tables.append(t)
    return tables, project


# --- reading a whole set -------------------------------------------------------------

@dataclass
class Bundle:
    tables: list = field(default_factory=list)
    projects: dict = field(default_factory=dict)    # path -> project facts
    zips: dict = field(default_factory=dict)        # path -> zip info
    paths: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    trials: list = field(default_factory=list)      # (path, text) of the planner's trial files
    project_bytes: dict = field(default_factory=dict)   # path -> bytes of each .mgis2x


def _family(path: str) -> str:
    low = path.lower()
    if '/aggps/' in '/' + low:
        return 'aggps'
    if 'wintersteiger' in low:
        return 'wintersteiger'
    return 'shapefile'


def _is_trial_file(data: bytes) -> bool:
    return b'"pheno-trial-file"' in data[:400]


def load(paths, side: str = '') -> Bundle:
    entries = collect(paths)
    b = Bundle(paths=[e.path for e in entries])
    by_lower = {e.path.lower(): e for e in entries}
    for e in entries:
        if e.zip_info is not None:
            b.zips[e.path] = e.zip_info
            continue
        if e.path.endswith('/'):
            continue
        low = e.path.lower()
        try:
            if low.endswith('.mgis2x'):
                tables, facts = read_mgis2x(_stem(e.path), e.path, e.data)
                b.tables += tables
                b.projects[e.path] = facts
                b.project_bytes[e.path] = e.data
            elif low.endswith('.trial.json') or _is_trial_file(e.data):
                b.trials.append((e.path, e.data.decode('utf-8-sig', 'replace')))
            elif low.endswith(('.geojson', '.json')):
                t = read_geojson(_stem(e.path), e.path, e.data)
                if t:
                    b.tables.append(t)
                elif low.endswith('.geojson'):
                    b.notes.append(f'{side}{e.path}: could not be read as GeoJSON.')
            elif low.endswith('.kml'):
                t = read_kml(_stem(e.path) if _stem(e.path).lower() != 'doc' else _stem(os.path.dirname(e.path)),
                             e.path, e.data)
                if t:
                    b.tables.append(t)
                else:
                    b.notes.append(f'{side}{e.path}: could not be read as KML.')
            elif low.endswith('.shp'):
                base = e.path[:-4]
                side_files = {ext: by_lower.get((base + '.' + ext).lower()) for ext in
                              ('dbf', 'shx', 'prj', 'cpg', 'qpj', 'sbn', 'sbx')}
                get = lambda ext: side_files[ext].data if side_files[ext] else None  # noqa: E731
                t = read_shapefile(_stem(e.path), e.path, e.data, get('dbf'), get('prj'), get('cpg'),
                                   [ext for ext, v in side_files.items() if v])
                t.family = _family(e.path)
                b.tables.append(t)
        except (CompareError, struct.error, ValueError, IndexError) as ex:
            b.notes.append(f'{side}{e.path}: could not be read ({ex}).')
    return b


# --- the planner's trial file, as "Add a trial..." would write it -------------------

def _empty_project(epsg: int) -> bytes:
    from ..formats import pbwire as w
    return w.enc_bytes(1, w.enc_int(2, epsg or 0))


def trial_tables(path: str, text_: str, host: Optional[bytes] = None) -> tuple:
    """([Table] of the layers our program would add, [notes]).

    The trial is put into ``host`` (MiniGIS's own project, so it gets that project's coordinate system,
    table name and decimal sign, as "Add a trial..." would) or into an empty project, and only the new
    layers are returned.
    """
    from ..formats import mgis2x_write as mw
    from ..formats.mgis2x_native import read_native
    from .trial_file import TrialFileError, read_trial_file, to_experiment
    notes = []
    try:
        trial = read_trial_file(text_)
    except TrialFileError as ex:
        raise CompareError(f'{path}: {ex}') from ex
    source = host if host is not None else _empty_project(trial.epsg)
    epsg = read_native(source).map_epsg
    transform = None
    if epsg and epsg != trial.epsg:
        try:
            from ..formats.crs import make_transformer
            transform = make_transformer(trial.epsg, epsg).transform
            notes.append(f'{path}: the trial was moved from EPSG {trial.epsg} to the project\'s EPSG {epsg}, as "Add a trial..." does.')
        except Exception:   # pyproj missing
            notes.append(f'{path}: the trial is in EPSG {trial.epsg} and the project in EPSG {epsg}; without pyproj it was '
                         'not converted, so compare with --ignore-position.')
    try:
        data, facts = mw.add_experiment(source, to_experiment(trial, transform), new_guid=bytes(16))
    except mw.WriteError as ex:
        raise CompareError(f'{path}: {ex}') from ex
    tables, _ = read_mgis2x(_stem(path), path, data)
    new = set(facts['layers'])
    out = [t for t in tables if t.name in new]
    for t in out:
        t.path = f'{path} > {t.name} (as our program writes it)'
    notes.append(f'{path}: the planner\'s trial "{trial.name}" was written as our program would write it '
                 f'({" and ".join(facts["layers"])})' + (' into a copy of MiniGIS\'s project.' if host is not None else '.'))
    return out, notes


# --- setting position aside ----------------------------------------------------------

def _rowcol(f: Feat) -> Optional[tuple]:
    up = {k.upper(): v for k, v in f.attrs.items()}
    r, c = _num(up.get('ROW', '') or ''), _num(up.get('COL', '') or '')
    return None if r is None or c is None else (int(r), int(c))


def fit_onto(a: Table, b: Table) -> Optional[dict]:
    """The turn and move that lays ``b``'s shapes on ``a``'s, fitted on their centres.

    Shapes are paired by ROW and COL when both have them, otherwise by order. Returns
    {'angle': degrees, 'dx', 'dy', 'n', 'by', 'fn': (x, y) -> (x, y)} or None when fewer than two pairs.
    """
    ra = {_rowcol(f): f for f in a.features if f.coords and _rowcol(f)}
    rb = {_rowcol(f): f for f in b.features if f.coords and _rowcol(f)}
    common = sorted(set(ra) & set(rb))
    if len(common) >= 2:
        pairs, by = [(ra[k], rb[k]) for k in common], 'row and column'
    else:
        pairs = [(x, y) for x, y in zip(a.features, b.features) if x.coords and y.coords]
        by = 'their order in the file'
    if len(pairs) < 2:
        return None
    P = [_centre(y.coords) for _, y in pairs]
    Q = [_centre(x.coords) for x, _ in pairs]
    cp, cq = _centre(P), _centre(Q)
    sxx = sum((p[0] - cp[0]) * (q[0] - cq[0]) + (p[1] - cp[1]) * (q[1] - cq[1]) for p, q in zip(P, Q))
    sxy = sum((p[0] - cp[0]) * (q[1] - cq[1]) - (p[1] - cp[1]) * (q[0] - cq[0]) for p, q in zip(P, Q))
    th = math.atan2(sxy, sxx)
    co, si = math.cos(th), math.sin(th)

    def fn(x, y):
        x, y = x - cp[0], y - cp[1]
        return (co * x - si * y + cq[0], si * x + co * y + cq[1])
    return {'angle': math.degrees(th), 'dx': cq[0] - cp[0], 'dy': cq[1] - cp[1], 'n': len(pairs), 'by': by, 'fn': fn}


def moved(t: Table, fn) -> Table:
    """A copy of ``t`` with every coordinate passed through ``fn``."""
    return Table(t.kind, t.family, t.name, t.path, t.geom, t.epsg, t.lonlat, list(t.columns),
                 [Feat([fn(*p) for p in f.coords], f.attrs, f.name) for f in t.features], dict(t.facts))


# --- positions in metres -------------------------------------------------------------

def _to_lonlat(t: Table):
    """A function (x, y) -> (lon, lat) for the table, or None when its coordinate system is unknown."""
    if t.lonlat:
        return lambda x, y: (x, y)
    if not t.epsg:
        return None
    try:
        from ..formats.crs import make_transformer
        tr = make_transformer(t.epsg, 4326)
    except Exception:   # pyproj missing or an unknown code
        return None
    return tr.transform if tr else (lambda x, y: (x, y))


def metric_pair(a: Table, b: Table) -> tuple:
    """(to metres for a, to metres for b, note) so positions of the two tables can be compared; (None, None, why) when not."""
    if not a.lonlat and not b.lonlat and a.epsg and a.epsg == b.epsg:
        same = lambda x, y: (x, y)  # noqa: E731
        return same, same, ''
    if not a.lonlat and not b.lonlat and not a.epsg and not b.epsg and a.kind == b.kind:
        same = lambda x, y: (x, y)  # noqa: E731
        return same, same, 'Neither file names its coordinate system; the numbers were compared as they are.'
    fa, fb = _to_lonlat(a), _to_lonlat(b)
    if fa is None or fb is None:
        return None, None, 'The two are in different or unknown coordinate systems that could not be converted here ' \
                           '(pyproj is needed, and each file must name its system); positions were not compared.'
    ref = next((f.coords[0] for f in b.features if f.coords), None) or next((f.coords[0] for f in a.features if f.coords), (0, 0))
    lon0, lat0 = fb(*ref) if any(f.coords for f in b.features) else fa(*ref)
    kx, ky = 111320.0 * math.cos(math.radians(lat0)), 110574.0

    def wrap(fn):
        def go(x, y):
            lon, lat = fn(x, y)
            return ((lon - lon0) * kx, (lat - lat0) * ky)
        return go
    return wrap(fa), wrap(fb), ''


def _centre(pts: list) -> tuple:
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def match_features(ca: list, cb: list, radius: float) -> list:
    """Pairs (i, j, distance) of nearest centres within ``radius``, each used once. None centres are skipped."""
    grid = {}
    for j, c in enumerate(cb):
        if c is not None:
            grid.setdefault((math.floor(c[0] / radius), math.floor(c[1] / radius)), []).append(j)
    cands = []
    for i, c in enumerate(ca):
        if c is None:
            continue
        gx, gy = math.floor(c[0] / radius), math.floor(c[1] / radius)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    d = math.hypot(c[0] - cb[j][0], c[1] - cb[j][1])
                    if d <= radius:
                        cands.append((d, i, j))
    cands.sort()
    used_a, used_b, out = set(), set(), []
    for d, i, j in cands:
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
            out.append((i, j, d))
    return sorted(out)


def _align(pa: list, pb: list, closed: bool) -> tuple:
    """(largest corner distance, turn, reversed) for the best way to lay pb's corners on pa's."""
    n, best = len(pa), None
    for rev in (False, True):
        q = pb[::-1] if rev else pb
        if not closed:
            turns = (0,)
        elif n <= 64:
            turns = range(n)
        else:
            turns = (min(range(n), key=lambda k: math.hypot(pa[0][0] - q[k][0], pa[0][1] - q[k][1])),)
        for r in turns:
            d = max(math.hypot(pa[k][0] - q[(k + r) % n][0], pa[k][1] - q[(k + r) % n][1]) for k in range(n))
            if best is None or d < best[0] - 1e-9:
                best = (d, r, rev)
    return best


# --- comparing one pair of layers ----------------------------------------------------

def _fmt_m(v: float) -> str:
    return f'{v * 1000:.0f} mm' if v < 1 else f'{v:.2f} m'


def _num(s: str):
    try:
        return float(s.replace(',', '.')) if s.strip() else None
    except ValueError:
        return None


def _column_pairs(ca: list, cb: list) -> tuple:
    """(pairs [(a name, b name)], only in a, only in b): by exact name, then without case, then cut to 10 characters."""
    left, pairs = list(cb), []
    rest = []
    for a in ca:
        if a in left:
            pairs.append((a, a))
            left.remove(a)
        else:
            rest.append(a)
    for rule in (lambda s: s.lower(), lambda s: re.sub(r'[^a-z0-9]', '', s.lower())[:10]):
        still = []
        for a in rest:
            m = next((b for b in left if rule(a) == rule(b) and rule(a)), None)
            if m is not None:
                pairs.append((a, m))
                left.remove(m)
            else:
                still.append(a)
        rest = still
    return pairs, rest, left


GEOMETRY_ADVICE = {
    'shapefile': 'the shapefile writer',
    'aggps': 'the Trimble AgGPS writer (planner/trial/machines.js aggpsFiles)',
    'wintersteiger': 'the WINTERSTEIGER writer (planner/trial/machines.js wintersteigerFiles)',
    'geojson': 'the GeoJSON writer', 'kml': 'the KML writer',
    'mgis2x': 'the project writer (formats/mgis2x_write.py)',
}


def compare_tables(a: Table, b: Table, tol: float = 0.01, radius: float = 0.75) -> list:
    """Findings for one of our layers (``a``) against MiniGIS's (``b``)."""
    out = []
    kind = a.family
    where = a.name if a.name == b.name else f'{a.name} against {b.name}'
    writer = GEOMETRY_ADVICE.get(kind, 'the export')

    def add(level, msg, advice=''):
        out.append(Finding(level, kind, where, msg, advice))

    if a.geom != b.geom:
        add(MUST, f'Kind of shape: ours is {a.geom}, MiniGIS\'s is {b.geom}.',
            f'Write {b.geom} shapes in {writer}.')
    if (a.lonlat, a.epsg) != (b.lonlat, b.epsg):
        say = lambda t: 'longitude and latitude' if t.lonlat else f'EPSG {t.epsg}' if t.epsg else 'not named'  # noqa: E731
        add(MUST if kind in ('aggps', 'wintersteiger') else CHECK,
            f'Coordinate system: ours is {say(a)}, MiniGIS\'s is {say(b)}.',
            f'Write coordinates in {say(b)} in {writer}, or name the system the same way.' if say(b) != 'not named' else '')
    na, nb = len(a.features), len(b.features)
    if na != nb:
        add(MUST, f'Number of shapes: ours has {na}, MiniGIS\'s has {nb}.',
            'Find which shapes MiniGIS adds or leaves out (listed below when positions could be compared) and do the same.')

    # positions
    pairs, by_order = [], False
    if a.geom == b.geom and na and nb:
        fa, fb, note = metric_pair(a, b)
        if note:
            add(INFO, note)
        if fa is not None:
            ma = [[fa(*p) for p in f.coords] for f in a.features]
            mb = [[fb(*p) for p in f.coords] for f in b.features]
            ca = [_centre(p) if p else None for p in ma]
            cb = [_centre(p) if p else None for p in mb]
            shift = (0.0, 0.0)
            if na == nb and all(ca) and all(cb):
                ga, gb = _centre(ca), _centre(cb)
                d = (ga[0] - gb[0], ga[1] - gb[1])
                if tol < math.hypot(*d) < 200:
                    shift = d
            moved = [(c[0] + shift[0], c[1] + shift[1]) if c else None for c in cb]
            pairs = match_features(ca, moved, radius)
            if len(pairs) < 0.5 * min(na, nb) and na == nb:
                pairs, by_order = [(i, i, 0.0) for i in range(na) if ca[i] and cb[i]], True
                shift = (0.0, 0.0)
                add(CHECK, 'Fewer than half of the shapes lie where a shape of MiniGIS lies, so shapes were paired '
                           'by their order in the file instead.',
                    'The two files may not hold the same trial. Make both from the same design and place before comparing.')
            if math.hypot(*shift) > tol:
                add(MUST, f'Every shape of ours sits {_fmt_m(math.hypot(*shift))} from MiniGIS\'s '
                          f'({shift[0]:+.3f} m east, {shift[1]:+.3f} m north).',
                    'A constant offset points at the coordinate conversion (ETRS89 against WGS 84, or the UTM '
                    'formula) or at a different anchor point of the trial. Check which of the two it is on one corner.')
            _geometry_findings(a, b, ma, mb, ca, cb, pairs, shift, tol, add, writer, by_order)
            if not by_order:
                lone_a, lone_b = na - len(pairs), nb - len(pairs)
                if lone_a or lone_b:
                    got_a, got_b = {i for i, _, _ in pairs}, {j for _, j, _ in pairs}
                    ex_a = next((f'no. {i + 1} "{a.features[i].name}"' for i in range(na) if i not in got_a), '')
                    ex_b = next((f'no. {j + 1} "{b.features[j].name}"' for j in range(nb) if j not in got_b), '')
                    add(MUST, f'Shapes without a partner within {_fmt_m(radius)}: {lone_a} of ours'
                              + (f' (e.g. {ex_a})' if ex_a else '') + f', {lone_b} of MiniGIS\'s'
                              + (f' (e.g. {ex_b})' if ex_b else '') + '.',
                        'Shapes only MiniGIS has are missing from our export; shapes only we have are extra. '
                        'For a machine, look at whether MiniGIS merges plots into passes or adds outlines.')
                if pairs and any(i != j for i, j, _ in pairs) and not (lone_a or lone_b):
                    i, j, _ = next(p for p in pairs if p[0] != p[1])
                    add(CHECK, f'Order of shapes differs: our no. {i + 1} is MiniGIS\'s no. {j + 1}.',
                        f'Write the shapes in MiniGIS\'s order in {writer}; a machine may work through them in file order.')
    if not pairs and na == nb and na:
        pairs = [(i, i, 0.0) for i in range(na)]
        if a.geom == b.geom:
            add(INFO, 'Attribute values were compared shape by shape in file order.')

    # columns
    names_a, names_b = [c[0] for c in a.columns], [c[0] for c in b.columns]
    cols, only_a, only_b = _column_pairs(names_a, names_b)
    types_a, types_b = dict(a.columns), dict(b.columns)
    if only_b:
        add(MUST, 'Columns only MiniGIS writes: ' + ', '.join(f'{c} [{types_b[c]}]' for c in only_b) + '.',
            f'Add these columns in {writer}, with the same type and width.')
    if only_a:
        add(CHECK if kind in ('aggps', 'wintersteiger', 'mgis2x') else INFO,
            'Columns only we write: ' + ', '.join(f'{c} [{types_a[c]}]' for c in only_a) + '.',
            f'Leave these out in {writer} if the receiving machine or program is strict about its columns.'
            if kind in ('aggps', 'wintersteiger') else '')
    renamed = [(x, y) for x, y in cols if x != y]
    if renamed:
        add(CHECK, 'Same column, spelled differently: ' + ', '.join(f'{x} (ours) / {y} (MiniGIS)' for x, y in renamed) + '.',
            'Use MiniGIS\'s spelling, capital letters included.')
    typed = [(x, types_a[x], types_b[y]) for x, y in cols if types_a[x] != types_b[y]]
    if typed:
        add(MUST if kind in ('aggps', 'wintersteiger', 'mgis2x') else CHECK,
            'Column types differ: ' + ', '.join(f'{c}: ours {ta}, MiniGIS {tb}' for c, ta, tb in typed) + '.',
            f'Give these columns MiniGIS\'s type, width and decimals in {writer}.')
    common_b = [y for _, y in cols]
    if [x for x, _ in cols] and [n for n in names_b if n in common_b] != common_b:
        add(CHECK, 'Column order differs. MiniGIS: ' + ', '.join(names_b) + '. Ours: ' + ', '.join(names_a) + '.',
            'Write the columns in MiniGIS\'s order.')

    # values
    for x, y in cols + [(None, None)]:
        groups = {'number': [], 'case': [], 'space': [], 'empty': [], 'other': []}
        for i, j, _ in pairs:
            fa_, fb_ = a.features[i], b.features[j]
            va, vb = (fa_.name, fb_.name) if x is None else (fa_.attrs.get(x, ''), fb_.attrs.get(y, ''))
            if va == vb:
                continue
            na_, nb_ = _num(va), _num(vb)
            if na_ is not None and nb_ is not None and abs(na_ - nb_) <= 1e-9 * max(1.0, abs(nb_)):
                g = 'number'
            elif va.strip() == vb.strip():
                g = 'space'
            elif va.strip().lower() == vb.strip().lower():
                g = 'case'
            elif not va.strip() or not vb.strip():
                g = 'empty'
            else:
                g = 'other'
            groups[g].append((i, va, vb))
        total = sum(len(v) for v in groups.values())
        if not total:
            continue
        col = 'Names of the shapes' if x is None else f'Column {y}'
        parts = []
        for g, label in (('other', 'different values'), ('empty', 'empty on one side'),
                         ('number', 'same number written differently'), ('case', 'capital letters differ'),
                         ('space', 'spaces differ')):
            if groups[g]:
                i, va, vb = groups[g][0]
                parts.append(f'{len(groups[g])} {label} (e.g. no. {i + 1}: ours {va!r}, MiniGIS {vb!r})')
        hard = groups['other'] or groups['empty']
        advice = ''
        if x is not None and y in ('DATE', 'TIME') and not groups['empty']:
            level = INFO      # when the file was made, not what is in it
        elif hard:
            level = MUST if kind in ('aggps', 'wintersteiger') else CHECK
            advice = f'Fill {col.lower()} the way MiniGIS does in {writer}; the examples show the pattern to follow.'
        else:
            level = CHECK if groups['number'] and kind == 'mgis2x' else INFO
            if groups['number']:
                advice = f'Write numbers in {col.lower()} with MiniGIS\'s decimals and decimal sign.'
        add(level, f'{col}: {total} of {len(pairs)} differ: ' + '; '.join(parts) + '.', advice)

    # format details
    for key in sorted(set(a.facts) | set(b.facts)):
        va, vb = a.facts.get(key, 'not written'), b.facts.get(key, 'not written')
        if va == vb:
            continue
        if key == 'decimals in coordinates':
            # only a loss of precision counts: fewer decimals than MiniGIS and coarser than a millimetre
            need = 7 if a.lonlat else 3
            if va.isdigit() and vb.isdigit() and int(va) < min(int(vb), need):
                add(CHECK, f'Decimals in coordinates: ours {va}; MiniGIS {vb}.',
                    f'Write coordinates with at least {min(int(vb), need)} decimals in {writer}.')
            continue
        level, advice = _fact_rule(kind, key, va, vb, writer)
        add(level, f'{key[0].upper() + key[1:]}: ours {va}; MiniGIS {vb}.', advice)
    return out


def _geometry_findings(a, b, ma, mb, ca, cb, pairs, shift, tol, add, writer, by_order) -> None:
    far, shape, corners, start, turned, worst_far, worst_shape = 0, 0, [], Counter(), 0, 0.0, 0.0
    closed = a.geom == 'polygon'
    for i, j, _ in pairs:
        off = (ca[i][0] - cb[j][0] - shift[0], ca[i][1] - cb[j][1] - shift[1])
        d = math.hypot(*off)
        if d > tol:
            far += 1
            worst_far = max(worst_far, d)
        pa, pb = ma[i], mb[j]
        if len(pa) != len(pb):
            corners.append((i, len(pa), len(pb)))
            continue
        if a.geom == 'point' or not pa:
            continue
        dx, dy = ca[i][0] - cb[j][0], ca[i][1] - cb[j][1]
        res, turn, rev = _align(pa, [(p[0] + dx, p[1] + dy) for p in pb], closed)
        if res > tol:
            shape += 1
            worst_shape = max(worst_shape, res)
        elif closed and turn:
            start[turn] += 1
        if rev and not closed and res <= tol:
            turned += 1
    n = len(pairs)
    if far:
        add(MUST, f'Position: {far} of {n} shapes lie more than {_fmt_m(tol)} from MiniGIS\'s'
                  + (' after the common offset is taken away' if math.hypot(*shift) > tol else '')
                  + f' (largest {_fmt_m(worst_far)}).',
            'Offsets that grow across the trial point at the angle or at plot and way widths; compare the design '
            'numbers (widths, lengths, ways, angle) used in the two programs.')
    if shape:
        add(MUST, f'Size or angle: {shape} of {n} shapes differ from MiniGIS\'s by up to {_fmt_m(worst_shape)} at a corner.',
            'Check plot width and length, the inset (trim) and the angle against MiniGIS\'s settings.')
    if corners:
        i, x, y = corners[0]
        add(MUST if not closed or abs(x - y) > 1 else CHECK,
            f'Number of corners: {len(corners)} of {n} shapes differ (e.g. no. {i + 1}: ours {x}, MiniGIS {y}).',
            f'Write the same corners as MiniGIS in {writer} (extra points along an edge, or a stroke across, are part of its layout).')
    if start:
        turn, k = start.most_common(1)[0]
        add(CHECK, f'First corner: {sum(start.values())} of {n} polygons start at another corner than MiniGIS\'s '
                   f'(most often MiniGIS\'s first corner is our corner {turn + 1}).',
            f'Start each ring at the corner MiniGIS starts at in {writer}.')
    if turned:
        add(MUST, f'Direction: {turned} of {n} lines run the other way than MiniGIS\'s.',
            f'Write each line from the same end as MiniGIS in {writer}; a guidance line\'s direction sets the A and B ends.')


def _fact_rule(kind: str, key: str, ours: str, theirs: str, writer: str) -> tuple:
    """(level, advice) for a difference in one format detail."""
    machine = kind in ('aggps', 'wintersteiger')
    if key.startswith('rings closed'):
        return MUST, f'Close rings the way MiniGIS does ({theirs} closed) in {writer}.'
    if key == 'ring direction':
        return (MUST if machine else CHECK), f'Write rings {theirs} in {writer}.'
    if key == 'shape type':
        return MUST, f'Write shape type "{theirs}" in {writer}.'
    if key == 'files beside the .shp':
        return (MUST if machine else CHECK), f'Write exactly these files beside the .shp: {theirs}.'
    if key.startswith('coordinate system text'):
        return CHECK, 'Copy MiniGIS\'s .prj text as it is (or leave the file out if MiniGIS writes none).'
    if key.startswith('text encoding'):
        return CHECK, f'Match MiniGIS: {theirs}. Letters such as æ, ø, å depend on it.'
    if key.startswith('attribute table: code page') or key.startswith('attribute table: version'):
        return CHECK, f'Write the same byte as MiniGIS ({theirs}) in the .dbf header.'
    if key.startswith('attribute table'):
        return (CHECK if machine else INFO), f'Follow MiniGIS ({theirs}).'
    if kind == 'mgis2x':
        if theirs == 'not written':
            return INFO, ''
        if key.startswith(('layer: field 17', 'layer: field 19')):
            return INFO, ''
        target = '_layer' if key.startswith('layer:') else '_table' if key.startswith('table:') else \
            '_polygon' if key.startswith('polygon:') else '_line' if key.startswith('polyline:') else \
            '_geopoint' if key.startswith('point:') else 'add_experiment'
        if ours == 'not written':
            return MUST, f'MiniGIS writes this and we do not: add it in {target} (formats/mgis2x_write.py) with MiniGIS\'s value.'
        return CHECK, f'Use MiniGIS\'s value in {target} (formats/mgis2x_write.py), unless the difference is meant (a colour of our own).'
    if kind == 'kml':
        return (CHECK, 'Follow MiniGIS here if the KML is opened in a program that MiniGIS\'s KML works in and ours does not.') \
            if key in ('attributes stored as', 'namespace', 'height in coordinates') else (INFO, '')
    if kind == 'geojson':
        return (CHECK, 'Name the coordinate system the way MiniGIS does.') if key.startswith('coordinate system') else (INFO, '')
    return (CHECK if machine else INFO), (f'Follow MiniGIS ({theirs}) in {writer}.' if machine else '')


# --- pairing layers and comparing whole sets ------------------------------------------

def _table_centre(t: Table) -> Optional[tuple]:
    f = _to_lonlat(t)
    pts = [fe.coords[0] for fe in t.features[:200] if fe.coords]
    if f is None or not pts:
        return None
    ll = [f(*p) for p in pts]
    return _centre(ll)


def _near(a: Table, b: Table) -> float:
    ca, cb = _table_centre(a), _table_centre(b)
    if ca is None or cb is None:
        return float('inf')
    return math.hypot((ca[0] - cb[0]) * 111320 * math.cos(math.radians(cb[1])), (ca[1] - cb[1]) * 110574)


def _likeness(a: Table, b: Table) -> tuple:
    """Smaller is more alike, for pairing layers without looking at where they lie."""
    kind = 'layer: field 15 (Userproperty)'
    return (a.facts.get(kind) != b.facts.get(kind), abs(len(a.features) - len(b.features)),
            [n for n, _ in a.columns] != [n for n, _ in b.columns])


def pair_tables(ours: list, theirs: list, forced: list = (), ignore_position: bool = False) -> tuple:
    """(pairs, ours without a partner, theirs without a partner). Same family only.

    With ``ignore_position`` layers left after pairing by name are paired by kind of shape, MiniGIS's
    kind of layer, number of shapes and columns instead of by where they lie.
    """
    pairs, left_a, left_b = [], list(ours), list(theirs)

    def take(a, b):
        pairs.append((a, b))
        left_a.remove(a)
        left_b.remove(b)

    for want_a, want_b in forced:
        a = next((t for t in left_a if want_a.lower() in t.name.lower() or want_a.lower() in t.path.lower()), None)
        b = next((t for t in left_b if want_b.lower() in t.name.lower() or want_b.lower() in t.path.lower()), None)
        if a is None or b is None:
            raise CompareError(f'--pair {want_a}={want_b}: no such layer on ' + ('our side.' if a is None else 'MiniGIS\'s side.'))
        take(a, b)
    for family in sorted({t.family for t in left_a} & {t.family for t in left_b}):
        key = (lambda t: t.name.lower()) if family in ('mgis2x', 'aggps') else (lambda t: name_key(t.name))
        for rule in ('name', 'place'):
            fa = [t for t in left_a if t.family == family]
            fb = [t for t in left_b if t.family == family]
            if rule == 'name':
                for a in fa:
                    same = [b for b in fb if key(b) == key(a) and b in left_b]
                    if len(same) > 1:
                        same.sort(key=lambda b: (b.geom != a.geom, (b.lonlat, b.epsg) != (a.lonlat, a.epsg), _near(a, b)))
                    if same:
                        take(a, same[0])
            elif ignore_position:
                cands = sorted(((_likeness(a, b), ia, ib) for ia, a in enumerate(fa) for ib, b in enumerate(fb)
                                if a.geom == b.geom and a.geom != 'empty'), key=lambda c: c[0])
                for _, ia, ib in cands:
                    if fa[ia] in left_a and fb[ib] in left_b:
                        take(fa[ia], fb[ib])
            else:
                cands = sorted(((_near(a, b), ia, ib) for ia, a in enumerate(fa) for ib, b in enumerate(fb)
                                if a.geom == b.geom and a.geom != 'empty'), key=lambda c: c[0])
                for d, ia, ib in cands:
                    a, b = fa[ia], fb[ib]
                    if a in left_a and b in left_b and d <= 500:
                        take(a, b)
                for geom in ('polygon', 'polyline', 'point'):
                    xa = [t for t in left_a if t.family == family and t.geom == geom]
                    xb = [t for t in left_b if t.family == family and t.geom == geom]
                    if len(xa) == 1 and len(xb) == 1 and _near(xa[0], xb[0]) == float('inf'):
                        take(xa[0], xb[0])
    return pairs, left_a, left_b


def _layout_key(path: str) -> Optional[str]:
    """A machine export's path with the names that always differ taken out; None for other files."""
    parts = path.split('/')
    low = [p.lower() for p in parts]
    if 'aggps' in low:
        k = low.index('aggps')
        rest = parts[k:]
        if len(rest) > 2 and rest[1].lower() == 'data':
            for n, tag in ((2, '<client>'), (3, '<farm>'), (4, '<field>')):
                if len(rest) > n and rest[n]:
                    rest[n] = tag
            if len(rest) == 7 and rest[6] == '':
                rest[5] = '<work to do>'
            if len(rest) == 6 and rest[5].lower().endswith('.pos'):
                rest[5] = '<position>.pos' if re.fullmatch(r'-?\d+\.\d+[EW]-?\d+\.\d+[NS]\.pos', rest[5]) else rest[5]
        return '/'.join(rest)
    return None


def _zip_key(path: str) -> str:
    return name_key(_stem(path))


def compare_bundles(ours: Bundle, theirs: Bundle, tol: float = 0.01, radius: float = 0.75, words: str = '',
                    forced: list = (), ignore_position: bool = False) -> Comparison:
    c = Comparison(ours=[], theirs=[])
    c.notes += ours.notes + theirs.notes
    from_trial = bool(ours.trials)
    if from_trial:
        host = next(iter(theirs.project_bytes.values()), None)
        for path, text_ in ours.trials:
            try:
                tables, notes = trial_tables(path, text_, host)
            except CompareError as ex:
                c.notes.append(f'ours: could not be used ({ex}).')
                continue
            ours.tables += tables
            c.notes += notes
    for path, _ in theirs.trials:
        c.notes.append(f'MiniGIS: {path}: a trial file of the field planner on MiniGIS\'s side was not compared.')
    want = [w.lower() for w in words.split()]
    keep = lambda t: all(w in t.name.lower() or w in t.path.lower() for w in want)  # noqa: E731
    ta, tb = [t for t in ours.tables if keep(t)], [t for t in theirs.tables if keep(t)]
    if not ta and not tb:
        raise CompareError('Nothing that can be compared was found: no .mgis2x, GeoJSON, KML or shapefile'
                           + (' matching ' + repr(words) if words else '') + '.')
    for t, side in [(t, 0) for t in ta] + [(t, 1) for t in tb]:
        c.counts.setdefault(t.family, [0, 0])[side] += 1
    for family, (x, y) in sorted(c.counts.items()):
        name = KIND_NAMES.get(family, family)
        if y and not x:
            c.findings.append(Finding(MUST, family, '', f'MiniGIS gave {y} {name} layer(s) and we gave none.',
                                      f'Make the same export with our tools and run the comparison again, or add a {name} export.'))
        elif x and not y:
            c.findings.append(Finding(INFO, family, '', f'We gave {x} {name} layer(s) and MiniGIS gave none, so these were not compared.'))
    pairs, lone_a, lone_b = pair_tables(ta, tb, forced, ignore_position)
    if ignore_position:
        pairs = _set_position_aside(pairs, c)
    same_projects = 0
    for a, b in pairs:
        found = compare_tables(a, b, tol, radius)
        c.findings += found
        if a.family == 'mgis2x' and not found:
            same_projects += 1
        else:
            c.pairs.append((a.family, a.name, b.name, len(found)))
    if same_projects:
        c.notes.append(f'{same_projects} layer(s) of the MiniGIS projects are the same on both sides, settings included.')
    both = set(c.counts) and {f for f, (x, y) in c.counts.items() if x and y}
    if from_trial:
        rest = [t for t in lone_b if t.family == 'mgis2x']
        lone_b = [t for t in lone_b if t.family != 'mgis2x']
        if rest:
            c.notes.append(f'{len(rest)} other layer(s) of MiniGIS\'s project were left out: only the trial is compared.')
    for t in lone_b:
        if t.family in both:
            c.findings.append(Finding(MUST if t.family != 'mgis2x' else CHECK, t.family, t.name,
                                      f'Only MiniGIS has this {t.geom} layer ({len(t.features)} shapes'
                                      + (', columns ' + ', '.join(n for n, _ in t.columns) if t.columns else '') + f'): {t.path}.',
                                      'Our export has no file for it. Add it, or pair it by hand with --pair if it is there under another name.'))
    for t in lone_a:
        if t.family in both:
            c.findings.append(Finding(CHECK if t.family in ('aggps', 'wintersteiger') else INFO, t.family, t.name,
                                      f'Only we have this {t.geom} layer ({len(t.features)} shapes): {t.path}.',
                                      'A file MiniGIS does not write may confuse a machine; leave it out unless it is wanted.'
                                      if t.family in ('aggps', 'wintersteiger') else ''))

    # projects as a whole (not when our side is a trial put into MiniGIS's own project: that holds MiniGIS's values)
    if ours.projects and theirs.projects and not from_trial:
        pa, pb = next(iter(ours.projects.values())), next(iter(theirs.projects.values()))
        for key in sorted(set(pa) | set(pb)):
            va, vb = pa.get(key, 'not written'), pb.get(key, 'not written')
            if va != vb:
                c.findings.append(Finding(MUST if va == 'not written' else INFO, 'mgis2x', 'the project itself',
                                          f'{key[0].upper() + key[1:]}: ours {va}; MiniGIS {vb}.',
                                          'MiniGIS stores something here that our file lacks. If it is the wizard\'s '
                                          'own pattern of the experiment, MiniGIS cannot reopen our trial in its wizard '
                                          'until we write it too.' if va == 'not written' else ''))

    # folder layout of machine exports
    la = Counter(k for k in map(_layout_key, ours.paths) if k)
    lb = Counter(k for k in map(_layout_key, theirs.paths) if k)
    if la and lb:
        for k in sorted(set(lb) - set(la)):
            c.findings.append(Finding(MUST, 'aggps', 'folder layout', f'Only in MiniGIS\'s folder: {k}',
                                      'Write this file or folder too (an empty folder counts: a display may look for it).'))
        for k in sorted(set(la) - set(lb)):
            c.findings.append(Finding(CHECK, 'aggps', 'folder layout', f'Only in our folder: {k}',
                                      'Leave it out unless MiniGIS writes it with other settings.'))
    za = {_zip_key(p): (p, i) for p, i in ours.zips.items()}
    zb = {_zip_key(p): (p, i) for p, i in theirs.zips.items()}
    for k in sorted(set(za) & set(zb)):
        (pa_, ia), (pb_, ib) = za[k], zb[k]
        fam = 'wintersteiger' if 'wintersteiger' in k else 'zip'
        na_, nb_ = Counter(name_key(n) + os.path.splitext(n)[1].lower() for n in ia['names']), \
            Counter(name_key(n) + os.path.splitext(n)[1].lower() for n in ib['names'])
        if na_ != nb_:
            c.findings.append(Finding(MUST if fam == 'wintersteiger' else CHECK, fam, _stem(pa_),
                                      f'Files inside the zip: ours {", ".join(sorted(ia["names"]))}; MiniGIS {", ".join(sorted(ib["names"]))}.',
                                      'Put the same files, under the same names and folders, in the zip.'))
        if ia['methods'] != ib['methods']:
            c.findings.append(Finding(CHECK if fam == 'wintersteiger' else INFO, fam, _stem(pa_),
                                      f'Packing inside the zip: ours {"/".join(ia["methods"]) or "empty"}; MiniGIS {"/".join(ib["methods"]) or "empty"}.',
                                      'Pack the zip the way MiniGIS does if the machine does not read ours.'))
        pat = lambda p: re.sub(r'\d', '9', p.split('/')[-1])  # noqa: E731
        if pat(pa_) != pat(pb_):
            c.findings.append(Finding(CHECK, fam, _stem(pa_), f'Name of the zip: ours {pa_.split("/")[-1]}; MiniGIS {pb_.split("/")[-1]}.',
                                      'Name the zip after MiniGIS\'s pattern.'))
    c.ours, c.theirs = ta, tb
    c.findings.sort(key=lambda f: (f.kind, f.where, _ORDER[f.level]))
    return c


def _set_position_aside(pairs: list, c: Comparison) -> list:
    """Lay MiniGIS's layers on ours with one turn and move, fitted on the largest pair of polygon layers.

    Every MiniGIS layer in the same coordinate system gets the same turn and move, so plots and lines
    keep their places relative to each other.
    """
    polys = [(a, b) for a, b in pairs if a.geom == b.geom == 'polygon' and (a.lonlat, a.epsg) == (b.lonlat, b.epsg)
             and not a.lonlat]
    if not polys:
        c.notes.append('Positions could not be set aside: there is no pair of polygon layers in metres in the '
                       'same coordinate system to fit on.')
        return pairs
    a0, b0 = max(polys, key=lambda p: min(len(p[0].features), len(p[1].features)))
    fit = fit_onto(a0, b0)
    if fit is None:
        c.notes.append('Positions could not be set aside: too few shapes to fit on.')
        return pairs
    turn = fit['angle']
    c.findings.append(Finding(INFO, a0.family, '', f'Position set aside: MiniGIS\'s layers were moved '
                              f'{math.hypot(fit["dx"], fit["dy"]):.2f} m and turned {turn:+.3f}° onto ours before comparing '
                              f'(fitted on {fit["n"]} plots of {a0.name}, paired by {fit["by"]}).'))
    if abs(turn) > 0.05:
        c.findings.append(Finding(CHECK, a0.family, a0.name, f'The two trials lie at angles {abs(turn):.2f}° apart.',
                                  'If both were made with the same angle, the angle is read or applied differently: '
                                  'compare the direction the rows run in, and which corner the trial is placed by.'))
    key = (b0.lonlat, b0.epsg)
    return [(a, moved(b, fit['fn']) if (b.lonlat, b.epsg) == key else b) for a, b in pairs]


def compare(ours_paths, minigis_paths, tol: float = 0.01, radius: float = 0.75, words: str = '',
            forced: list = (), ignore_position: bool = False) -> Comparison:
    """Read both sets and compare them. Paths are files, folders or zips.

    A trial file of the field planner on our side is written as our program would write it, into a copy
    of MiniGIS's project when one is given. ``ignore_position`` lays MiniGIS's layers on ours first, so
    trials placed in different spots are compared on everything but their place.
    """
    return compare_bundles(load(ours_paths, 'ours: '), load(minigis_paths, 'MiniGIS: '), tol, radius, words, forced,
                           ignore_position)


# --- the report ----------------------------------------------------------------------

def format_report(c: Comparison, ours_label: str = '', minigis_label: str = '') -> str:
    """The comparison as Markdown: what to change first, then every difference."""
    L = ['# Our exports against MiniGIS', '']
    if ours_label or minigis_label:
        L += [f'- Ours: {ours_label}', f'- MiniGIS: {minigis_label}', '']
    L += ['## What was read', '', '| Kind | Ours | MiniGIS |', '|---|---|---|']
    for family, (x, y) in sorted(c.counts.items()):
        L.append(f'| {KIND_NAMES.get(family, family)} | {x} layer(s) | {y} layer(s) |')
    n_fix = sum(1 for f in c.findings if f.level == MUST)
    n_check = sum(1 for f in c.findings if f.level == CHECK)
    L += ['', f'**{n_fix} to fix, {n_check} to check, {len(c.findings) - n_fix - n_check} notes.**'
              if c.findings else '**No differences found.**', '']

    advice = {}
    for f in c.findings:
        if f.advice and f.level != INFO:
            advice.setdefault((f.kind, f.level, f.advice), []).append(f.where)
    if advice:
        L += ['## What to change in our exports', '']
        last = None
        for (kind, level, text_), wheres in sorted(advice.items(), key=lambda kv: (kv[0][0], _ORDER[kv[0][1]])):
            if kind != last:
                L += ['', f'### {KIND_NAMES.get(kind, kind)}', '']
                last = kind
            names = sorted({w for w in wheres if w})
            tail = f' ({", ".join(names[:3])}{" and more" if len(names) > 3 else ""})' if names else ''
            L.append(f'- **{level.capitalize()}:** {text_}{tail}')
        L.append('')

    if c.findings:
        L += ['## Every difference', '']
        last = None
        for f in c.findings:
            head = (f.kind, f.where)
            if head != last:
                L += ['', f'### {KIND_NAMES.get(f.kind, f.kind)}' + (f': {f.where}' if f.where else ''), '']
                last = head
            L.append(f'- [{f.level}] {f.text}')
        L.append('')
    same = [(k, a, b) for k, a, b, n in c.pairs if n == 0]
    if same:
        L += ['## The same on both sides', ''] + [f'- {KIND_NAMES.get(k, k)}: {a}' + ('' if a == b else f' / {b}')
                                                   for k, a, b in same] + ['']
    if c.notes:
        L += ['## Notes', ''] + [f'- {n}' for n in c.notes] + ['']
    L += ['Positions are compared in metres. "fix" is a difference a program or machine reading the file is likely '
          'to notice, "check" one that may matter, "note" one that should not.', '']
    return '\n'.join(L)


def to_json(c: Comparison) -> dict:
    return {'counts': c.counts, 'pairs': [list(p) for p in c.pairs], 'notes': c.notes,
            'findings': [{'level': f.level, 'kind': f.kind, 'where': f.where, 'text': f.text, 'advice': f.advice}
                         for f in c.findings]}
