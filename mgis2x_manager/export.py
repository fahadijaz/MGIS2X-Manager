"""MGIS2X export backend.

Exports MiniGIS V2 project layers (.mgis2x files) to ESRI Shapefile or
GeoJSON. Bridges the MiniGIS .NET assemblies (MiniGIS_V2.cProject,
protobuf-net) to Python via pythonnet.

Ported from FlightHub's ``mgis_export.py``. The GUI lives in
:mod:`mgis2x_manager.page`. This module contains no Flet imports; it is
a pure library.

The export writers only touch the CLR through the objects they are
handed (duck-typed), so they can be exercised in tests with plain
Python stand-ins. Only :func:`load_all_dlls`, :func:`get_assembly` and
:func:`load_project` need the CLR itself.

Platform
--------
Windows only. Requires pythonnet, pyshp (import name ``shapefile``),
pyproj, and a .NET runtime. .NET 7 or newer is required; 8.0.x is the
tested baseline. Modell.dll and protobuf-net.Core.dll reference
System.Runtime.CompilerServices.Unsafe, a type-forward that exists in
.NET 7 and newer only; .NET 6.0.8 alone fails at assembly load with an
unsupported type reference. Install via:

    winget install Microsoft.DotNet.Runtime.8

DOTNET_ROLL_FORWARD is set to LatestMajor at module import so a machine
with both .NET 6 and .NET 8 installed selects .NET 8 automatically.
When any dependency is missing or the CLR cannot load, public functions
raise MGISUnavailableError with a specific fix.
All dependencies are imported lazily so ``import mgis_export`` succeeds
on any platform, including Linux and macOS, which lets tests import and
inspect the module structure without .NET installed.

Geometry type detection
-----------------------
MiniGIS does not expose a public geometry-type enum. The type is inferred
from the concrete .NET class name of the first object in a layer
(cGeopolygon, cGeoline, cGeopoint, cGeolabel). See
:func:`infer_geometry_type`.

Preserved behaviour
-------------------
Layer selection, filter semantics, coordinate transform and export
flow match FlightHub (itself a port of ``mgis_export_gui v5``).
Deliberate differences, each fixing a FlightHub defect:

- DBF field names that clash after the 10-character limit get a
  numeric suffix instead of colliding (:func:`dbf_field_names`).
- Int16/Byte/unsigned/Decimal columns are numeric, not text.
- A warning is logged when a layer's object and DB-row counts differ,
  because attributes are paired by position.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Callable, Optional

# Force CLR to pick the highest installed .NET runtime (7+ required;
# 8.0.x tested). Without this, a machine with both .NET 6.0.8 and 8.0.x
# picks 6.0.8, which lacks the System.Runtime.CompilerServices.Unsafe
# type-forward that Modell.dll and protobuf-net.Core.dll require, and
# assembly loading fails at first load_project() call. setdefault so an
# operator's explicit override is preserved.
os.environ.setdefault('DOTNET_ROLL_FORWARD', 'LatestMajor')


_logger = logging.getLogger('mgis2x_manager.export')

INSTALL_HINT = 'pip install -e .'


# ---------------------------------------------------------------------------
# Optional dependency probes
# ---------------------------------------------------------------------------
# Each import is attempted once at module load so the page can decide whether
# to render its full UI or a degraded "MGIS export unavailable" tile. Actual
# imports inside helpers are re-attempts; Python caches them, so the second
# import is a dict lookup.

try:
    from pythonnet import load as _pn_load
    _PN_AVAILABLE = True
except ImportError:
    _pn_load = None
    _PN_AVAILABLE = False

try:
    import shapefile as _shp_module  # pyshp
    _SHP_AVAILABLE = True
except ImportError:
    _shp_module = None
    _SHP_AVAILABLE = False

try:
    import pyproj as _pyproj_module
    _PYPROJ_AVAILABLE = True
except ImportError:
    _pyproj_module = None
    _PYPROJ_AVAILABLE = False


# Module-level cache. pythonnet's load('coreclr') may be called only once
# per process; subsequent calls raise. We guard with a bool plus the error
# string so repeat failures are cheap and diagnostic.
_DOTNET_LOADED = False
_DOTNET_ERROR: Optional[str] = None


class MGISUnavailableError(RuntimeError):
    """Raised when the MGIS export pipeline cannot run in this environment.

    Causes: pythonnet missing, CLR cannot load (no .NET runtime), pyshp or
    pyproj missing, or an unexpected platform. The message includes the
    fix command where applicable.
    """


def _ensure_dotnet() -> None:
    """Load the CLR on first use; raise MGISUnavailableError on failure.

    Idempotent. The first call performs the load; subsequent calls are a
    bool check. If the load failed previously, the cached error is
    re-raised so the caller always sees the original reason, not a
    downstream symptom.

    Raises
    ------
    MGISUnavailableError
        When pythonnet is not installed, or the CLR cannot be loaded.
    """
    global _DOTNET_LOADED, _DOTNET_ERROR
    if _DOTNET_LOADED:
        return
    if _DOTNET_ERROR is not None:
        raise MGISUnavailableError(_DOTNET_ERROR)
    if not _PN_AVAILABLE or _pn_load is None:
        _DOTNET_ERROR = (
            'pythonnet not installed. Install via: ' + INSTALL_HINT)
        raise MGISUnavailableError(_DOTNET_ERROR)
    try:
        # CoreCLR is the modern .NET runtime. The operator's environments
        # all have CoreCLR 6 or newer; netfx fallback would require a code
        # change and is not worth the complexity until a machine needs it.
        _pn_load('coreclr')
        _DOTNET_LOADED = True
    except Exception as _ex:
        _DOTNET_ERROR = (
            'CLR could not be loaded: ' + str(_ex) +
            '. Install .NET runtime 7 or newer (8.0.x tested) via '
            '"winget install Microsoft.DotNet.Runtime.8" or from '
            'https://dotnet.microsoft.com/download')
        raise MGISUnavailableError(_DOTNET_ERROR)


def _ensure_shp_deps() -> None:
    """Ensure pyshp and pyproj are importable.

    Separated from :func:`_ensure_dotnet` so SHP-only failures are
    diagnosable. A machine with .NET but no pyshp is a different problem
    from one without .NET.

    Raises
    ------
    MGISUnavailableError
        When pyshp or pyproj is missing.
    """
    if not _SHP_AVAILABLE:
        raise MGISUnavailableError(
            'pyshp not installed. Install via: ' + INSTALL_HINT)
    if not _PYPROJ_AVAILABLE:
        raise MGISUnavailableError(
            'pyproj not installed. Install via: ' + INSTALL_HINT)


# ---------------------------------------------------------------------------
# CRS constants
# ---------------------------------------------------------------------------

# ETRS89 / UTM zone 32N. The CRS used by Norwegian field-data sources.
# Kept as a WKT string (not a pyproj CRS object) because pyshp writes the
# .prj sidecar file as raw text. Source: EPSG registry entry 25832.
PRJ_25832 = """PROJCS["ETRS89 / UTM zone 32N",
GEOGCS["ETRS89",
DATUM["European_Terrestrial_Reference_System_1989",
SPHEROID["GRS 1980",6378137,298.257222101,
AUTHORITY["EPSG","7019"]],
AUTHORITY["EPSG","6258"]],
PRIMEM["Greenwich",0,
AUTHORITY["EPSG","8901"]],
UNIT["degree",0.0174532925199433,
AUTHORITY["EPSG","9122"]],
AUTHORITY["EPSG","4258"]],
PROJECTION["Transverse_Mercator"],
PARAMETER["latitude_of_origin",0],
PARAMETER["central_meridian",9],
PARAMETER["scale_factor",0.9996],
PARAMETER["false_easting",500000],
PARAMETER["false_northing",0],
UNIT["metre",1,
AUTHORITY["EPSG","9001"]],
AXIS["Easting",EAST],
AXIS["Northing",NORTH],
AUTHORITY["EPSG","25832"]]
"""


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def safe_name(name: str) -> str:
    """Replace filesystem-illegal characters in a layer name.

    Windows reserves <>:"/\\|?* in filenames. MiniGIS layer names can
    contain any of these (operators name layers freely). Replacing with
    underscore keeps the mapping obvious when the operator has to find
    the file.

    Parameters
    ----------
    name : str
        Raw layer filename from MiniGIS.

    Returns
    -------
    str
        Filename safe for any Windows path segment. Empty string when
        the input was empty or became empty after stripping.
    """
    bad = '<>:"/\\|?*'
    for c in bad:
        name = name.replace(c, '_')
    return name.strip()


def strip_shp_extension(name: str) -> str:
    """Remove a trailing .shp from a layer name.

    Why this exists: pyshp's Writer(out_base, ...) appends .shp
    automatically. If the incoming name already ends in .shp, the
    writer would produce name.shp.shp. Strip before passing to the
    writer.
    """
    if name.lower().endswith('.shp'):
        return name[:-4]
    return name


def is_dbnull(v) -> bool:
    """Return True when a .NET DataRow value is a System.DBNull.

    .NET DataTables signal missing values with a DBNull singleton, not
    None. A Python ``v is None`` check misses these entirely and the
    value flows downstream as a non-serializable sentinel. Type is
    checked by full name so we do not have to import System at module
    load (which would defeat the lazy-CLR pattern).
    """
    try:
        return (v is not None
                and v.GetType().FullName == 'System.DBNull')
    except Exception:
        return False


def clean_value(val):
    """Convert a .NET DataRow value to a Python-friendly primitive.

    DataRow cells come back as .NET types (System.Int32, System.Double,
    System.DateTime, ...) which pyshp cannot write and json.dump cannot
    serialize. This normalises to int, float, str, bool, or None.

    Parameters
    ----------
    val : Any
        A raw .NET DataRow cell value.

    Returns
    -------
    int, float, str, bool, or None
        Python primitive; None for DBNull and un-convertible values.
    """
    if val is None or is_dbnull(val):
        return None
    if isinstance(val, (int, float, str, bool)):
        return val
    try:
        if hasattr(val, 'ToString'):
            return val.ToString()
    except Exception:
        pass
    try:
        return str(val)
    except Exception:
        return None


def datarow_to_dict(row) -> dict:
    """Convert one .NET DataRow to a {column_name: cleaned_value} dict.

    Parameters
    ----------
    row : System.Data.DataRow
        Row from a MiniGIS layer's database table.

    Returns
    -------
    dict
        Keyed by ColumnName (str); values are cleaned via
        :func:`clean_value`.
    """
    d = {}
    table = row.Table
    for col in table.Columns:
        name = str(col.ColumnName)
        val = row[col]
        d[name] = clean_value(val)
    return d


def pointdbl_to_xy(p):
    """Extract (x, y) from a MiniGIS point object.

    MiniGIS's point_dbl class was written against a Java-style .NET
    binding: coordinates come back via get_X() / get_Y() methods, not
    X / Y properties. Some builds use lowercase x / y. This handles all
    three variants.

    Returns
    -------
    tuple[float, float] or None
        Coordinates, or None when the point is absent or unreadable.
    """
    if p is None:
        return None
    if hasattr(p, 'get_X'):
        return (float(p.get_X()), float(p.get_Y()))
    if hasattr(p, 'X'):
        return (float(p.X), float(p.Y))
    if hasattr(p, 'x'):
        return (float(p.x), float(p.y))
    return None


def get_coords(obj) -> list:
    """Extract the coordinate list from any MiniGIS geometry object.

    Handles three object shapes:

    - Polygons and polylines: get_Coordinates() returns an iterable of
      point objects, or a single point_dbl for degenerate shapes.
    - Points: get_Position() returns a single point object.

    Returns
    -------
    list[tuple[float, float]]
        Coordinates in source CRS. Empty when the object carries no
        geometry (for example an empty polygon).
    """
    if hasattr(obj, 'get_Coordinates'):
        coords = obj.get_Coordinates()
        if coords is None:
            return []
        # Degenerate case: some polygons return a single point_dbl instead
        # of a list. The class-name check avoids importing System here.
        try:
            if coords.GetType().FullName == 'MiniGIS_V2.point_dbl':
                xy = pointdbl_to_xy(coords)
                return [xy] if xy else []
        except Exception:
            pass
        out = []
        try:
            for i in range(coords.Count):
                xy = pointdbl_to_xy(coords[i])
                if xy:
                    out.append(xy)
        except Exception:
            pass
        return out
    if hasattr(obj, 'get_Position'):
        p = obj.get_Position()
        xy = pointdbl_to_xy(p)
        return [xy] if xy else []
    return []


def infer_geometry_type(obj) -> str:
    """Classify a MiniGIS geometry object by its .NET class name.

    Why class-name and not an enum: MiniGIS V2 does not expose a public
    geometry-type enum or discriminator property. The concrete .NET class
    (cGeopolygon, cGeoline, cGeopoint, cGeolabel) is the only reliable
    signal. cGeolabel is a point subtype; labels are rendered as point
    features in SHP and GeoJSON.

    Returns
    -------
    str
        One of 'polygon', 'polyline', 'point', 'unknown'. 'unknown'
        means the class name did not match any known pattern; the caller
        skips that layer with a diagnostic.
    """
    t = obj.GetType().FullName
    if 'cGeopolygon' in t:
        return 'polygon'
    if 'cGeoline' in t:
        return 'polyline'
    if 'cGeopoint' in t:
        return 'point'
    if 'cGeolabel' in t:
        return 'point'
    return 'unknown'


def _collect_objects(layer, max_limit: int = 200000) -> list:
    """Read every geometry object out of a MiniGIS layer.

    Iterates layer.GetObject(i) until it returns None or raises.

    Parameters
    ----------
    layer : MiniGIS_V2.cLayer
    max_limit : int, default 200000
        Hard ceiling on iterations. Guards against a malformed layer that
        returns non-None forever; MiniGIS has no public object-count API,
        so a runaway enumeration can only be bounded by this cap.

    Returns
    -------
    list
        Collected objects. Empty when the layer is empty or refuses to
        enumerate.
    """
    objects = []
    i = 0
    while i < max_limit:
        try:
            obj = layer.GetObject(i)
            if obj is None:
                break
            objects.append(obj)
            i += 1
        except Exception:
            break
    return objects


def _layer_has_database_rows(layer) -> bool:
    """True when a MiniGIS layer has a database table with at least 1 row.

    Not every layer carries a database; MiniGIS allows pure-geometry
    layers. Used by the only_db_rows filter to exclude such layers before
    any expensive export work happens.
    """
    try:
        db = layer.get_Database()
        if db is None:
            return False
        if not hasattr(db, 'get_DB'):
            return False
        table = db.get_DB()
        if table is None:
            return False
        return table.Rows.Count > 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Helpers added in the standalone port
# ---------------------------------------------------------------------------

def output_epsg(src_epsg: Optional[int],
                dst_epsg: Optional[int]) -> Optional[int]:
    """EPSG code the written coordinates are actually in.

    Reprojection only happens when both codes are set and differ, so the
    output CRS is DST in that case and SRC otherwise.
    """
    if src_epsg is not None and dst_epsg is not None:
        return dst_epsg
    return src_epsg


def prj_for_epsg(epsg: Optional[int]) -> str:
    """Return ESRI WKT for a .prj sidecar.

    EPSG 25832 uses the built-in :data:`PRJ_25832` string (identical to
    FlightHub's output). Other codes are generated with pyproj. Returns
    an empty string when ``epsg`` is None or pyproj cannot resolve it;
    the caller then skips the sidecar.
    """
    if epsg is None:
        return ''
    if epsg == 25832:
        return PRJ_25832
    if not _PYPROJ_AVAILABLE:
        return ''
    try:
        from pyproj import CRS
        return CRS.from_epsg(epsg).to_wkt('WKT1_ESRI')
    except Exception:
        return ''


def dbf_field_names(colnames, reserved=('_label',)) -> list:
    """Map column names to unique DBF field names (max 10 characters).

    FlightHub truncated every name to 10 characters, so two long columns
    sharing a prefix (``Behandling1``, ``Behandling2``) collided. Here a
    clash gets a numeric suffix: ``Behandlin1``, ``Behandlin2``...

    Parameters
    ----------
    colnames : iterable of str
    reserved : iterable of str
        Field names that are added later and must not be reused.

    Returns
    -------
    list[str]
        One DBF name per input column, in order.
    """
    used = {r.lower() for r in reserved}
    out = []
    for name in colnames:
        base = str(name)[:10] or 'field'
        cand = base
        n = 1
        while cand.lower() in used:
            suffix = str(n)
            cand = base[:10 - len(suffix)] + suffix
            n += 1
        used.add(cand.lower())
        out.append(cand)
    return out


def dbf_field_spec(dotnet_type_name: str) -> tuple:
    """Return (type, size, decimal) for a .NET column type.

    Integer types -> numeric, floating/decimal -> float, everything else
    -> 254-char text. Sizes match pyshp's defaults (and FlightHub output). FlightHub only recognised Int32/Int64 and
    Double/Single; Int16, Byte, unsigned ints and Decimal fell to text.
    """
    t = dotnet_type_name or ''
    ints = ('Int16', 'Int32', 'Int64', 'UInt16', 'UInt32', 'UInt64',
            'Byte', 'SByte')
    if any(k in t for k in ints):
        return ('N', 50, 0)
    if 'Double' in t or 'Single' in t or 'Decimal' in t:
        return ('F', 50, 6)
    return ('C', 254, 0)


def is_under_onedrive(path: str) -> bool:
    """True when ``path`` resolves inside a OneDrive sync root.

    Writes under OneDrive can fail or silently truncate (see
    FlightHub TROUBLESHOOTING). Checks the OneDrive* environment
    variables Windows sets, plus a 'OneDrive' path segment as fallback.
    """
    if not path:
        return False
    try:
        full = os.path.normcase(os.path.abspath(path))
    except Exception:
        return False
    for var in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        root = os.environ.get(var)
        if root:
            r = os.path.normcase(os.path.abspath(root))
            if full == r or full.startswith(r + os.sep):
                return True
    parts = full.replace('\\', '/').split('/')
    return any(p.startswith('onedrive') for p in (x.lower() for x in parts))


def layer_name(layer) -> str:
    """Filesystem-safe output base name for a layer."""
    return strip_shp_extension(safe_name(layer.get_Filename()))


def scan_layers(proj, should_stop: Optional[Callable[[], bool]] = None
                ) -> list:
    """Classify every layer of a loaded project.

    Returns
    -------
    list[dict]
        One entry per layer: ``index``, ``name``, ``geom`` ('point',
        'polyline', 'polygon', 'unknown' or 'empty'), ``count``
        (objects) and ``has_db`` (layer has at least one DB row).
    """
    out = []
    total = proj.Map.Layer.Count
    for i in range(total):
        if should_stop is not None and should_stop():
            break
        lyr = proj.Map.Layer[i]
        objs = _collect_objects(lyr)
        out.append({
            'index': i,
            'name': layer_name(lyr),
            'geom': 'empty' if not objs else infer_geometry_type(objs[0]),
            'count': len(objs),
            'has_db': _layer_has_database_rows(lyr),
        })
    return out


def select_layers(scan: list, allowed: set, name_filter: str = '',
                  min_objects: Optional[int] = None,
                  max_objects: Optional[int] = None,
                  only_db_rows: bool = False) -> list:
    """Apply the page filters to a :func:`scan_layers` result.

    Semantics are FlightHub's: geometry type in ``allowed``,
    case-insensitive substring on the name, object count strictly
    greater than ``min_objects`` and strictly less than ``max_objects``,
    and optionally only layers with DB rows.

    Returns
    -------
    list[dict]
        The matching scan entries, in layer order.
    """
    nm = (name_filter or '').strip().lower()
    sel = []
    for e in scan:
        if e['geom'] not in allowed:
            continue
        if nm and nm not in e['name'].lower():
            continue
        if min_objects is not None and e['count'] <= min_objects:
            continue
        if max_objects is not None and e['count'] >= max_objects:
            continue
        if only_db_rows and not e['has_db']:
            continue
        sel.append(e)
    return sel


def _make_transformer(src_epsg, dst_epsg):
    """pyproj Transformer when reprojection applies, else None."""
    if src_epsg is None or dst_epsg is None or src_epsg == dst_epsg:
        return None
    if not _PYPROJ_AVAILABLE:
        raise MGISUnavailableError(
            'pyproj not installed. Install via: ' + INSTALL_HINT)
    from pyproj import Transformer
    return Transformer.from_crs(src_epsg, dst_epsg, always_xy=True)


def _layer_dbtable(layer):
    """The layer's System.Data.DataTable, or None."""
    try:
        db = layer.get_Database()
    except Exception:
        return None
    if db is not None and hasattr(db, 'get_DB'):
        return db.get_DB()
    return None


def _label_text(obj) -> str:
    """Label text attached to a MiniGIS object, or ''."""
    if hasattr(obj, 'get_Label'):
        try:
            lab = obj.get_Label()
            if lab is not None and hasattr(lab, 'get_Text'):
                t = lab.get_Text()
                return '' if t is None else str(t)
        except Exception:
            pass
    return ''


def _check_row_count(filename, objects, dbtable, log):
    """Warn when object and DB-row counts differ.

    Attributes are matched to objects by position (FlightHub behaviour).
    A count mismatch means that pairing is probably wrong for this layer.
    """
    if dbtable is None:
        return
    try:
        rows = dbtable.Rows.Count
    except Exception:
        return
    if rows != len(objects):
        log(f'  [WARN] {filename}: {len(objects)} objects but {rows} DB '
            f'rows; attributes are paired by position and may be '
            f'misaligned', True)


def _iter_features(objects, geom_type, transformer, dbtable):
    """Yield (coords, attrs, label) for every writable object.

    Shared by both writers. Skips objects without geometry, polygons
    with fewer than 3 points and lines with fewer than 2. Polygon rings
    are closed.
    """
    nrows = dbtable.Rows.Count if dbtable is not None else 0
    for idx, obj in enumerate(objects):
        coords = get_coords(obj)
        if not coords:
            continue
        if transformer is not None:
            coords = [tuple(transformer.transform(x, y)) for (x, y) in coords]
        if geom_type == 'polygon':
            if len(coords) < 3:
                continue
            if coords[0] != coords[-1]:
                coords.append(coords[0])
        elif geom_type == 'polyline':
            if len(coords) < 2:
                continue
        attrs = {}
        if dbtable is not None and idx < nrows:
            attrs = datarow_to_dict(dbtable.Rows[idx])
        yield coords, attrs, _label_text(obj)


def _prepare_layer(proj, layer_index, log):
    """Common preamble. Returns (layer, filename, objects, geom) or a
    (status, message) tuple to return early."""
    layer = proj.Map.Layer[layer_index]
    filename = layer_name(layer)
    objects = _collect_objects(layer)
    if not objects:
        log(f'[{layer_index}] {filename}: no objects, skipped', True)
        return ('skipped', 'no objects')
    geom_type = infer_geometry_type(objects[0])
    log(f'[{layer_index}] {filename}: {len(objects)} objects, '
        f'geom={geom_type}')
    if geom_type == 'unknown':
        msg = (f'Unsupported geometry type: '
               f'{objects[0].GetType().FullName}')
        log(f'[WARN] {msg}', True)
        return ('failed', msg)
    return (layer, filename, objects, geom_type)


# ---------------------------------------------------------------------------
# Export implementations
# ---------------------------------------------------------------------------

def export_layer_to_shp(proj, layer_index: int, out_dir: str,
                        src_epsg: Optional[int],
                        dst_epsg: Optional[int],
                        epsg_prj: str,
                        log: Callable[[str, bool], None]) -> tuple:
    """Export one MiniGIS layer to an ESRI Shapefile.

    Parameters
    ----------
    proj : MiniGIS_V2.cProject
        Loaded project, from :func:`load_project`.
    layer_index : int
        Zero-based index into proj.Map.Layer.
    out_dir : str
        Destination folder. Created by the caller, not this function.
    src_epsg, dst_epsg : int or None
        Reprojection happens only when both are set and differ.
    epsg_prj : str
        WKT written to the .prj sidecar. Empty string skips the sidecar.
    log : Callable[[str, bool], None]
        Progress callback. Second argument is is_error.

    Returns
    -------
    tuple[str, str]
        (status, message), status one of 'ok', 'skipped', 'failed'.
    """
    if not _SHP_AVAILABLE:
        raise MGISUnavailableError(
            'pyshp not installed. Install via: ' + INSTALL_HINT)
    import shapefile

    prep = _prepare_layer(proj, layer_index, log)
    if len(prep) == 2:
        return prep
    layer, filename, objects, geom_type = prep
    out_base = os.path.join(out_dir, filename)

    transformer = _make_transformer(src_epsg, dst_epsg)
    dbtable = _layer_dbtable(layer)
    _check_row_count(filename, objects, dbtable, log)

    shape_type = {'polygon': shapefile.POLYGON,
                  'polyline': shapefile.POLYLINE}.get(geom_type,
                                                      shapefile.POINT)
    w = shapefile.Writer(out_base, shapeType=shape_type)

    fields = []
    if dbtable is not None:
        cols = [(str(c.ColumnName), c.DataType.FullName)
                for c in dbtable.Columns]
        names = dbf_field_names([c[0] for c in cols])
        for (colname, coltype), shpname in zip(cols, names):
            ftype, size, dec = dbf_field_spec(coltype)
            w.field(shpname, ftype, size=size, decimal=dec)
            if shpname != colname[:10]:
                log(f'  [INFO] column {colname!r} -> DBF field '
                    f'{shpname!r} (name clash after 10-char limit)')
            fields.append(colname)
    w.field('_label', 'C', size=254)

    written = 0
    try:
        for coords, attrs, label in _iter_features(
                objects, geom_type, transformer, dbtable):
            if geom_type == 'polygon':
                w.poly([coords])
            elif geom_type == 'polyline':
                w.line([coords])
            else:
                w.point(coords[0][0], coords[0][1])
            record = []
            for colname in fields:
                v = attrs.get(colname)
                record.append('' if v is None else v)
            record.append(label)
            w.record(*record)
            written += 1
    finally:
        w.close()

    if epsg_prj:
        with open(out_base + '.prj', 'w', encoding='utf-8') as f:
            f.write(epsg_prj.strip())

    log(f'  -> SHP wrote {written} features')
    return ('ok', f'wrote {written} features')


def export_layer_to_geojson(proj, layer_index: int, out_dir: str,
                             src_epsg: Optional[int],
                             dst_epsg: Optional[int],
                             geojson_crs_epsg: Optional[int],
                             log: Callable[[str, bool], None]) -> tuple:
    """Export one MiniGIS layer to a GeoJSON FeatureCollection.

    Parameters
    ----------
    proj, layer_index, out_dir, src_epsg, dst_epsg, log
        As :func:`export_layer_to_shp`.
    geojson_crs_epsg : int or None
        When set, emits a (pre-RFC 7946) ``crs`` member with this EPSG
        code. QGIS and ArcGIS still honour it for non-WGS84 data.

    Returns
    -------
    tuple[str, str]
        (status, message), status one of 'ok', 'skipped', 'failed'.
    """
    import json

    prep = _prepare_layer(proj, layer_index, log)
    if len(prep) == 2:
        return prep
    layer, filename, objects, geom_type = prep
    out_path = os.path.join(out_dir, filename + '.geojson')

    transformer = _make_transformer(src_epsg, dst_epsg)
    dbtable = _layer_dbtable(layer)
    _check_row_count(filename, objects, dbtable, log)

    features = []
    for coords, props, label in _iter_features(
            objects, geom_type, transformer, dbtable):
        coords = [list(c) for c in coords]
        if geom_type == 'polygon':
            geometry = {'type': 'Polygon', 'coordinates': [coords]}
        elif geom_type == 'polyline':
            geometry = {'type': 'LineString', 'coordinates': coords}
        else:
            geometry = {'type': 'Point', 'coordinates': coords[0]}
        props['_label'] = label
        features.append({
            'type': 'Feature',
            'geometry': geometry,
            'properties': props,
        })

    fc = {
        'type': 'FeatureCollection',
        'name': filename,
        'features': features,
    }
    if geojson_crs_epsg is not None:
        fc['crs'] = {
            'type': 'name',
            'properties': {
                'name': f'urn:ogc:def:crs:EPSG::{geojson_crs_epsg}',
            },
        }

    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(fc, f, ensure_ascii=False, indent=2)

    log(f'  -> GeoJSON wrote {len(features)} features')
    return ('ok', f'wrote {len(features)} features')


# ---------------------------------------------------------------------------
# Pipeline: DLL load + project load
# ---------------------------------------------------------------------------

def load_all_dlls(dll_dir: str,
                  log: Callable[[str, bool], None]) -> tuple:
    """Load every .dll in a folder into the CLR AppDomain.

    The folder is also appended to PATH; .NET native dependency
    resolution reads PATH when probing for side-by-side assemblies and
    native binaries alongside managed ones.

    Parameters
    ----------
    dll_dir : str
        Folder containing MiniGIS and protobuf-net .dll files.
    log : Callable[[str, bool], None]

    Returns
    -------
    tuple[int, list[tuple[str, str]]]
        (loaded_count, failed) where failed is a list of
        (filename, error_string) entries.

    Raises
    ------
    MGISUnavailableError
        When .NET is not available.
    """
    _ensure_dotnet()
    import clr

    if dll_dir not in sys.path:
        sys.path.append(dll_dir)
    os.environ['PATH'] = os.environ.get('PATH', '') + os.pathsep + dll_dir

    loaded = 0
    failed = []
    for f in os.listdir(dll_dir):
        if f.lower().endswith('.dll'):
            try:
                clr.AddReference(os.path.join(dll_dir, f))
                loaded += 1
            except Exception as e:
                failed.append((f, str(e)))

    log(f'[OK] Loaded DLLs: {loaded}')
    log(f'[WARN] Failed DLLs: {len(failed)}')
    if failed:
        for f, _ in failed[:15]:
            log(f'   FAILED: {f}', is_error=True)

    return loaded, failed


def get_assembly(name: str,
                 log: Callable[[str, bool], None]):
    """Return a loaded .NET assembly by simple name, or None.

    Iterates the current AppDomain's assemblies. Not every assembly is
    enumerable on all runtimes (some are dynamic), so a None return is
    not an error by itself.

    Parameters
    ----------
    name : str
        Simple name (e.g. 'Modell', 'protobuf-net'). Matched
        case-insensitively.
    log : Callable[[str, bool], None]
    """
    _ensure_dotnet()
    import System

    for asm in System.AppDomain.CurrentDomain.GetAssemblies():
        if asm.GetName().Name.lower() == name.lower():
            log(f'[OK] Found assembly: {asm.FullName}')
            return asm
    return None


def load_project(mgis_file: str,
                 log: Callable[[str, bool], None]):
    """Load a MiniGIS V2 project from disk.

    Uses protobuf-net's Serializer.Deserialize(Type, Stream) overload to
    decode the .mgis2x file into a MiniGIS_V2.cProject object.

    The file is opened with FileShare.ReadWrite so the same project can
    be open in the MGIS desktop application concurrently; operators
    routinely compare exports against the live project.

    Parameters
    ----------
    mgis_file : str
        Path to a .mgis2x file.
    log : Callable[[str, bool], None]

    Returns
    -------
    MiniGIS_V2.cProject
        Loaded project with .Map.Layer populated.

    Raises
    ------
    MGISUnavailableError
        When .NET is not available, or the required assemblies (Modell,
        protobuf-net) are not loaded. Call :func:`load_all_dlls` first.
    RuntimeError
        When the .NET types or method overloads cannot be resolved.
    """
    _ensure_dotnet()
    import System
    from System.IO import FileStream, FileMode, FileAccess, FileShare

    modell_asm = get_assembly('Modell', log)
    if modell_asm is None:
        raise RuntimeError('Modell.dll assembly not loaded.')

    protobuf_asm = get_assembly('protobuf-net', log)
    if protobuf_asm is None:
        raise RuntimeError('protobuf-net.dll assembly not loaded.')

    SerializerType = protobuf_asm.GetType('ProtoBuf.Serializer')
    if SerializerType is None:
        raise RuntimeError('Could not resolve ProtoBuf.Serializer type')

    ProjectType = modell_asm.GetType('MiniGIS_V2.cProject')
    if ProjectType is None:
        raise RuntimeError('Could not resolve MiniGIS_V2.cProject type')

    # Explicit Type array so .NET selects the (Type, Stream) overload;
    # the runtime has multiple Deserialize signatures and Type inference
    # from Python alone is unreliable.
    deserialize_method = SerializerType.GetMethod(
        'Deserialize',
        System.Array[System.Type]([System.Type, System.IO.Stream]))
    if deserialize_method is None:
        raise RuntimeError(
            'Could not find Deserialize(Type, Stream) overload')

    fs = FileStream(mgis_file, FileMode.Open, FileAccess.Read,
                    FileShare.ReadWrite)
    try:
        proj = deserialize_method.Invoke(None, [ProjectType, fs])
    finally:
        fs.Close()

    log('[OK] Project loaded successfully.')
    log(f'Project Name    : {proj.get_Name()}')
    log(f'Project Pfad    : {proj.get_Pfad()}')
    log(f'Project FullName: {proj.get_FullName()}')
    log(f'Map EPSG        : {proj.get_Map().get_Epsg()}')
    log(f'Exportable Layer Count: {proj.Map.Layer.Count}')

    return proj


def is_available() -> tuple:
    """Report whether MGIS export can run in this environment.

    Called by the page at build time to decide whether to render the full
    UI or a degraded 'unavailable' tile with the reason.

    Returns
    -------
    tuple[bool, str]
        (available, reason). Reason is empty when available, otherwise a
        one-line fix instruction.
    """
    if not _PN_AVAILABLE:
        return (False,
                'pythonnet not installed. Install via: ' + INSTALL_HINT)
    if not _SHP_AVAILABLE:
        return (False,
                'pyshp not installed. Install via: ' + INSTALL_HINT)
    if not _PYPROJ_AVAILABLE:
        return (False,
                'pyproj not installed. Install via: ' + INSTALL_HINT)
    try:
        _ensure_dotnet()
    except MGISUnavailableError as _ex:
        return (False, str(_ex))
    return (True, '')
