"""Neutral layer model shared by readers, writers and the UI.

Plain dataclasses with no .NET or UI imports. Readers (``vendor.reader``,
later SHP/GeoJSON readers for rebuild) produce these objects; writers in
``formats`` consume them. A new format is one reader or writer, not a new
pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

#: Geometry types that can be exported. 'unknown' and 'empty' layers exist
#: in a scan but are never written.
GEOM_TYPES = ('point', 'polyline', 'polygon')


@dataclass
class Feature:
    """One geometry with its attributes.

    ``coords`` holds the outer ring (polygon), the vertices (polyline) or a
    single position (point), in the layer's source CRS, exactly as read.
    Rings are not closed and degenerate geometry is not removed here; the
    writers do that, so a reader never loses information.
    """
    geom_type: str
    coords: list
    attrs: dict = field(default_factory=dict)
    label: str = ''
    holes: list = field(default_factory=list)


@dataclass
class Column:
    """An attribute column: name and .NET type name (e.g. 'System.Int32')."""
    name: str
    dotnet_type: str = 'System.String'


@dataclass
class Layer:
    """Metadata of one layer. Features are loaded on demand via the session.

    ``name`` is the filesystem-safe base name used for output files;
    ``source_name`` is the raw layer filename as stored in the project.
    ``geom_type`` is one of :data:`GEOM_TYPES`, 'unknown' or 'empty'.
    """
    index: int
    name: str
    source_name: str
    geom_type: str
    count: int
    columns: list = field(default_factory=list)
    db_rows: int = 0
    epsg: Optional[int] = None
    group: Optional[str] = None
    style: Optional[dict] = None
    first_type: str = ''
    folder: str = ''  # MiniGIS folder name (built-in reader only)

    @property
    def has_db(self) -> bool:
        return self.db_rows > 0

    @property
    def is_label(self) -> bool:
        """Layer of MiniGIS label objects (read as points)."""
        return 'cGeolabel' in (self.first_type or '')

    @property
    def exportable(self) -> bool:
        return self.geom_type in GEOM_TYPES

    def as_scan_entry(self) -> dict:
        """The v0.1 scan dict shape (used by the page and select_layers)."""
        return {'index': self.index, 'name': self.name, 'geom': self.geom_type,
                'count': self.count, 'has_db': self.has_db}


@dataclass
class ProjectSession:
    """An open project: metadata, layers and pending changes.

    ``handle`` is the live vendor object (``MiniGIS_V2.cProject``) or None
    for sessions built from other sources. Features are loaded lazily
    through ``loader(index)`` and cached.
    """
    path: str = ''
    name: str = ''
    map_epsg: Optional[int] = None
    layers: list = field(default_factory=list)
    handle: Any = field(default=None, repr=False, compare=False)
    dirty: dict = field(default_factory=dict)
    loader: Optional[Callable[[int], list]] = field(default=None, repr=False, compare=False)
    _features: dict = field(default_factory=dict, repr=False, compare=False)

    def layer(self, index: int) -> Layer:
        for lyr in self.layers:
            if lyr.index == index:
                return lyr
        raise KeyError(index)

    def features(self, index: int) -> list:
        """Features of a layer, loaded once and cached."""
        if index not in self._features:
            if self.loader is None:
                raise RuntimeError('session has no feature loader')
            self._features[index] = self.loader(index)
        return self._features[index]

    def set_features(self, index: int, features: list) -> None:
        self._features[index] = list(features)

    def scan_entries(self) -> list:
        return [lyr.as_scan_entry() for lyr in self.layers]
