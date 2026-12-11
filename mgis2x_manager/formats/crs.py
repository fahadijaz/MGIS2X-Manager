"""Coordinate reference helpers: output EPSG, .prj WKT, transformers."""
from __future__ import annotations

from typing import Optional

from ..errors import INSTALL_HINT, MGISUnavailableError

try:
    import pyproj as _pyproj  # noqa: F401
    PYPROJ_AVAILABLE = True
except ImportError:
    PYPROJ_AVAILABLE = False

# ETRS89 / UTM zone 32N (EPSG 25832), kept as raw WKT because pyshp writes
# the .prj sidecar as text. Identical to FlightHub's output.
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

def output_epsg(src_epsg: Optional[int], dst_epsg: Optional[int]) -> Optional[int]:
    """EPSG the written coordinates are in: DST when both are set, else SRC."""
    if src_epsg is not None and dst_epsg is not None:
        return dst_epsg
    return src_epsg


def prj_for_epsg(epsg: Optional[int]) -> str:
    """ESRI WKT for a .prj sidecar; '' when unknown or pyproj is missing."""
    if epsg is None:
        return ''
    if epsg == 25832:
        return PRJ_25832
    if not PYPROJ_AVAILABLE:
        return ''
    try:
        from pyproj import CRS
        return CRS.from_epsg(epsg).to_wkt('WKT1_ESRI')
    except Exception:
        return ''


def make_transformer(src_epsg: Optional[int], dst_epsg: Optional[int]):
    """pyproj Transformer (always_xy) when reprojection applies, else None."""
    if src_epsg is None or dst_epsg is None or src_epsg == dst_epsg:
        return None
    if not PYPROJ_AVAILABLE:
        raise MGISUnavailableError('pyproj not installed. Install via: ' + INSTALL_HINT)
    from pyproj import Transformer
    return Transformer.from_crs(src_epsg, dst_epsg, always_xy=True)


KNOWN_EPSG = {
    25832: 'ETRS89 / UTM zone 32N', 25833: 'ETRS89 / UTM zone 33N', 25835: 'ETRS89 / UTM zone 35N',
    32632: 'WGS 84 / UTM zone 32N', 32633: 'WGS 84 / UTM zone 33N',
    4326: 'WGS 84', 4258: 'ETRS89', 3857: 'WGS 84 / Pseudo-Mercator',
}


def check_epsg(code) -> tuple:
    """(ok, name or error text) for an EPSG code.

    Common codes are known without pyproj. Without pyproj an unknown code
    is accepted with an empty name, since it cannot be checked.
    """
    if code in KNOWN_EPSG:
        return (True, KNOWN_EPSG[code])
    if not PYPROJ_AVAILABLE:
        return (True, '')
    try:
        from pyproj import CRS
        return (True, str(CRS.from_epsg(int(code)).name))
    except Exception:
        return (False, 'Unknown EPSG code')
