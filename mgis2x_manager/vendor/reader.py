"""Read MiniGIS V2 projects into the neutral model (:mod:`mgis2x_manager.model`).

Everything except :func:`load_project` is duck-typed against the vendor
objects, so it runs in tests with the plain-Python fakes in
``tests/fakes.py``.
"""
from __future__ import annotations

from typing import Callable, Optional

from ..model import Column, Feature, Layer, ProjectSession
from ..ops.naming import layer_base_name
from .clr import _ensure_dotnet, get_assembly


# ---------------------------------------------------------------------------
# Value and geometry helpers (unchanged from v0.1)
# ---------------------------------------------------------------------------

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


def collect_objects(layer, max_limit: int = 200000) -> list:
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


def layer_has_database_rows(layer) -> bool:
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
# Layer and project readers
# ---------------------------------------------------------------------------

def layer_dbtable(layer):
    """The layer's System.Data.DataTable, or None."""
    try:
        db = layer.get_Database()
    except Exception:
        return None
    if db is not None and hasattr(db, 'get_DB'):
        try:
            return db.get_DB()
        except Exception:
            return None
    return None


def label_text(obj) -> str:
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


def table_columns(dbtable) -> list:
    """Columns of a DataTable as :class:`Column` objects (empty if None)."""
    if dbtable is None:
        return []
    out = []
    for c in dbtable.Columns:
        try:
            typ = c.DataType.FullName
        except Exception:
            typ = 'System.String'
        out.append(Column(str(c.ColumnName), str(typ)))
    return out


def table_row_count(dbtable) -> int:
    if dbtable is None:
        return 0
    try:
        return int(dbtable.Rows.Count)
    except Exception:
        return 0


def layer_name(layer) -> str:
    """Filesystem-safe output base name for a vendor layer."""
    return layer_base_name(layer.get_Filename())


def features_from_objects(objects, geom_type: str, dbtable) -> list:
    """Convert vendor objects to :class:`Feature` objects, one per object.

    Attributes are paired with objects by position (v0.1 behaviour; the
    pairing rule is a Phase 0 question). Objects beyond the row count get
    no attributes. Coordinates are kept as read: empty or degenerate
    geometry is left for the writers to drop.
    """
    nrows = table_row_count(dbtable)
    feats = []
    for idx, obj in enumerate(objects):
        attrs = datarow_to_dict(dbtable.Rows[idx]) if (dbtable is not None and idx < nrows) else {}
        feats.append(Feature(geom_type=geom_type, coords=get_coords(obj),
                             attrs=attrs, label=label_text(obj)))
    return feats


def read_layer(layer, index: int, epsg: Optional[int] = None) -> tuple:
    """Read one vendor layer's metadata.

    Returns
    -------
    tuple[Layer, list]
        The :class:`Layer` and the raw vendor objects (kept so features
        can be built later without enumerating the layer again).
    """
    objs = collect_objects(layer)
    dbtable = layer_dbtable(layer)
    if objs:
        geom = infer_geometry_type(objs[0])
        try:
            first_type = str(objs[0].GetType().FullName)
        except Exception:
            first_type = ''
    else:
        geom, first_type = 'empty', ''
    raw = str(layer.get_Filename())
    lyr = Layer(index=index, name=layer_base_name(raw), source_name=raw,
                geom_type=geom, count=len(objs), columns=table_columns(dbtable),
                db_rows=table_row_count(dbtable), epsg=epsg, first_type=first_type)
    return lyr, objs


def _map_epsg(proj) -> Optional[int]:
    try:
        return int(proj.get_Map().get_Epsg())
    except Exception:
        return None


def read_session(proj, path: str = '',
                 should_stop: Optional[Callable[[], bool]] = None,
                 on_progress: Optional[Callable[[int, int], None]] = None) -> ProjectSession:
    """Build a :class:`ProjectSession` from a loaded vendor project.

    Every layer is enumerated once. The raw objects are cached so
    ``session.features(i)`` does not read the layer a second time.
    ``on_progress(done, total)`` is called after each layer.
    """
    try:
        name = str(proj.get_Name())
    except Exception:
        name = ''
    epsg = _map_epsg(proj)
    session = ProjectSession(path=path, name=name, map_epsg=epsg, handle=proj)
    raw = {}
    tables = {}
    total = proj.Map.Layer.Count
    for i in range(total):
        if should_stop is not None and should_stop():
            break
        vl = proj.Map.Layer[i]
        lyr, objs = read_layer(vl, i, epsg)
        session.layers.append(lyr)
        raw[i] = objs
        tables[i] = vl
        if on_progress is not None:
            on_progress(i + 1, total)

    def _load(index):
        lyr = session.layer(index)
        return features_from_objects(raw.get(index, []), lyr.geom_type,
                                     layer_dbtable(tables[index]))

    session.loader = _load
    return session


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




def open_project(mgis_file: str, dll_dir: str,
                 log: Callable[[str, bool], None]) -> ProjectSession:
    """Load DLLs (once), deserialise ``mgis_file`` and read a session."""
    from .clr import load_all_dlls
    load_all_dlls(dll_dir, log)
    proj = load_project(mgis_file, log)
    return read_session(proj, path=mgis_file)


_LOADED_DLL_DIRS = set()


def load_session(dll_dir: str, path: str, ctx) -> ProjectSession:
    """Open a project as a job step: DLLs once per folder, deserialise, read layers.

    ``ctx`` is a :class:`mgis2x_manager.jobs.JobContext` (progress, log, cancel).
    """
    import os
    from .clr import load_all_dlls
    key = os.path.normcase(os.path.abspath(dll_dir))
    if key not in _LOADED_DLL_DIRS:
        ctx.progress(0.02, 'Loading MiniGIS DLLs')
        load_all_dlls(dll_dir, ctx.log)
        _LOADED_DLL_DIRS.add(key)
    ctx.progress(0.05, 'Reading project file')
    proj = load_project(path, ctx.log)
    session = read_session(proj, path=path, should_stop=lambda: ctx.cancelled,
                           on_progress=lambda d, t: ctx.progress(0.05 + 0.95 * d / max(t, 1),
                                                                 f'Reading layer {d} of {t}'))
    ctx.check_cancel()
    return session
