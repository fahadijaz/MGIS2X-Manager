"""KML writer for Google My Maps.

Coordinates must already be WGS 84 lon/lat. Files are split so each
stays under My Maps' import limits (2,000 features, 5 MB unzipped).
"""
from __future__ import annotations

import os
import zipfile
from xml.sax.saxutils import escape, quoteattr

MAX_FEATURES = 2000          # My Maps: rows per imported file
MAX_BYTES = 5 * 1000 * 1000  # My Maps: unzipped KML size


def kml_color(hex_rgb: str, alpha: int = 255) -> str:
    """'#RRGGBB' -> KML 'aabbggrr'."""
    h = (hex_rgb or '').lstrip('#')
    if len(h) != 6:
        h = '1565C0'
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f'{alpha:02x}{b}{g}{r}'.lower()


def style(style_id: str, line_hex: str, width: float, fill_alpha: int, label_scale: float = 0.0) -> str:
    """A shared <Style>: outline colour/width, translucent fill of the same colour."""
    lbl = f'<LabelStyle><scale>{label_scale}</scale></LabelStyle>' if label_scale else ''
    return (f'<Style id={quoteattr(style_id)}>{lbl}'
            f'<LineStyle><color>{kml_color(line_hex)}</color><width>{width}</width></LineStyle>'
            f'<PolyStyle><color>{kml_color(line_hex, fill_alpha)}</color><fill>1</fill><outline>1</outline></PolyStyle>'
            f'</Style>')


def _coords(ring, decimals: int) -> str:
    return ' '.join(f'{x:.{decimals}f},{y:.{decimals}f}' for x, y in ring)


def placemark(name: str, ring, style_id: str, decimals: int = 7, description: str = '',
              data: dict = None) -> str:
    """One polygon Placemark. ``ring`` is lon/lat and is closed if it is not."""
    ring = list(ring)
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    ext = ''
    if data:
        ext = '<ExtendedData>' + ''.join(
            f'<Data name={quoteattr(str(k))}><value>{escape("" if v is None else str(v))}</value></Data>'
            for k, v in data.items()) + '</ExtendedData>'
    desc = f'<description>{escape(description)}</description>' if description else ''
    return (f'<Placemark><name>{escape(str(name))}</name>{desc}<styleUrl>#{style_id}</styleUrl>{ext}'
            f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{_coords(ring, decimals)}</coordinates>'
            f'</LinearRing></outerBoundaryIs></Polygon></Placemark>')


def document(name: str, styles: list, placemarks: list) -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f'<name>{escape(name)}</name>' + ''.join(styles) + ''.join(placemarks)
            + '</Document></kml>\n')


def chunk(placemarks: list, name: str, styles: list, max_features: int = MAX_FEATURES,
          max_bytes: int = MAX_BYTES) -> list:
    """Split placemarks into documents within both limits. Returns [document text]."""
    overhead = len(document(name, styles, []).encode('utf-8')) + 64
    parts, cur, size = [], [], overhead
    for pm in placemarks:
        b = len(pm.encode('utf-8'))
        if cur and (len(cur) >= max_features or size + b > max_bytes):
            parts.append(cur)
            cur, size = [], overhead
        cur.append(pm)
        size += b
    if cur or not parts:
        parts.append(cur)
    if len(parts) == 1:
        return [document(name, styles, parts[0])]
    return [document(f'{name} (part {i} of {len(parts)})', styles, p) for i, p in enumerate(parts, 1)]


def write_documents(docs: list, out_dir: str, stem: str, kmz: bool = False) -> list:
    """Write ``stem.kml`` (or ``stem_partN.kml`` when split). Returns [(path, bytes, placemark count)]."""
    out = []
    ext = '.kmz' if kmz else '.kml'
    for i, text in enumerate(docs, 1):
        name = stem + (f'_part{i}' if len(docs) > 1 else '') + ext
        path = os.path.join(out_dir, name)
        data = text.encode('utf-8')
        if kmz:
            with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('doc.kml', data)
        else:
            with open(path, 'wb') as f:
                f.write(data)
        out.append((path, len(data), text.count('<Placemark>')))
    return out
