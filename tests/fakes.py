"""Plain-Python stand-ins for the MiniGIS .NET objects.

They expose only the members the exporter touches (get_X/get_Y,
get_Coordinates, get_Position, get_Label, GetType().FullName, DataTable
Columns/Rows, ...), so the export pipeline can be tested without
Windows, .NET or the vendor DLLs.
"""


class _Type:
    def __init__(self, full_name):
        self.FullName = full_name


class Typed:
    _full_name = 'System.Object'

    def GetType(self):
        return _Type(self._full_name)


class Pt(Typed):
    _full_name = 'MiniGIS_V2.point_dbl'

    def __init__(self, x, y):
        self._x, self._y = x, y

    def get_X(self):
        return self._x

    def get_Y(self):
        return self._y


class NetList:
    def __init__(self, items):
        self._items = list(items)
        self.Count = len(self._items)

    def __getitem__(self, i):
        return self._items[i]

    def __iter__(self):
        return iter(self._items)


class Label:
    def __init__(self, text):
        self._t = text

    def get_Text(self):
        return self._t


class Geom(Typed):
    def __init__(self, kind, coords, label=None):
        self._full_name = 'MiniGIS_V2.' + kind
        self._coords = coords
        self._label = label

    def get_Label(self):
        return None if self._label is None else Label(self._label)


class Poly(Geom):
    def __init__(self, coords, label=None, kind='cGeopolygon'):
        super().__init__(kind, coords, label)

    def get_Coordinates(self):
        return NetList(Pt(x, y) for x, y in self._coords)


class Line(Poly):
    def __init__(self, coords, label=None):
        super().__init__(coords, label, kind='cGeoline')


class Point(Geom):
    def __init__(self, x, y, label=None):
        super().__init__('cGeopoint', [(x, y)], label)

    def get_Position(self):
        return Pt(*self._coords[0])


class Weird(Geom):
    def __init__(self):
        super().__init__('cGeoSomethingNew', [])


class Col:
    def __init__(self, name, dotnet_type):
        self.ColumnName = name
        self.DataType = _Type(dotnet_type)


class Row:
    def __init__(self, table, values):
        self.Table = table
        self._v = values

    def __getitem__(self, col):
        return self._v.get(col.ColumnName)


class Table:
    def __init__(self, cols, rows):
        self.Columns = NetList(Col(n, t) for n, t in cols)
        self.Rows = NetList(Row(self, r) for r in rows)


class Database:
    def __init__(self, table):
        self._t = table

    def get_DB(self):
        return self._t


class Layer:
    def __init__(self, filename, objects, table=None):
        self._fn = filename
        self._objs = objects
        self._db = None if table is None else Database(table)

    def get_Filename(self):
        return self._fn

    def GetObject(self, i):
        if i >= len(self._objs):
            raise IndexError(i)
        return self._objs[i]

    def get_Database(self):
        return self._db


class _Map:
    def __init__(self, layers, epsg=None):
        self.Layer = NetList(layers)
        self._epsg = epsg

    def get_Epsg(self):
        if self._epsg is None:
            raise AttributeError('no EPSG')
        return self._epsg


class Project:
    def __init__(self, layers, name='', epsg=None):
        self.Map = _Map(layers, epsg)
        self._name = name

    def get_Name(self):
        return self._name

    def get_Map(self):
        return self.Map


class Log:
    def __init__(self):
        self.lines = []

    def __call__(self, msg, is_error=False):
        self.lines.append((msg, is_error))

    def errors(self):
        return [m for m, e in self.lines if e]
