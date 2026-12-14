"""Write small export files for tests: shapefiles, GeoJSON, KML and zips, from plain data.

Nothing here comes from a real project. The shapefile writer is deliberately
separate from the program's own, so the comparison is tested against files
it did not make itself.
"""
import io
import json
import os
import struct
import zipfile

PRJ_UTM32 = ('PROJCS["ETRS_1989_UTM_Zone_32N",GEOGCS["GCS_ETRS_1989",DATUM["D_ETRS_1989",SPHEROID["GRS_1980",'
             '6378137.0,298.257222101]],PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],'
             'PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",500000.0],PARAMETER["False_Northing",0.0],'
             'PARAMETER["Central_Meridian",9.0],PARAMETER["Scale_Factor",0.9996],PARAMETER["Latitude_Of_Origin",0.0],'
             'UNIT["Meter",1.0]]')
PRJ_WGS84 = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
             'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')


def shapefile_bytes(kind, shapes, fields, rows):
    """{'shp', 'shx', 'dbf'} for shapes [[(x, y)]] written exactly as given; fields [(name, type, width, decimals)]."""
    code = {'point': 1, 'line': 3, 'polygon': 5}[kind]
    recs = []
    for pts in shapes:
        if kind == 'point':
            body = struct.pack('<i2d', code, *pts[0])
        else:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            body = struct.pack('<i4d3i', code, min(xs), min(ys), max(xs), max(ys), 1, len(pts), 0)
            body += b''.join(struct.pack('<2d', *p) for p in pts)
        recs.append(body)
    shp, shx, at = b'', b'', 100
    for i, body in enumerate(recs):
        shx += struct.pack('>2i', at // 2, len(body) // 2)
        shp += struct.pack('>2i', i + 1, len(body) // 2) + body
        at += 8 + len(body)

    def header(length):
        return struct.pack('>i20xi', 9994, length // 2) + struct.pack('<2i8d', 1000, code, *([0.0] * 8))
    head = 32 + 32 * len(fields) + 1
    width = 1 + sum(f[2] for f in fields)
    dbf = struct.pack('<4BIHH20x', 3, 126, 1, 1, len(rows), head, width)
    for name, typ, w, d in fields:
        dbf += name.encode('ascii')[:10].ljust(11, b'\0') + typ.encode() + b'\0' * 4 + bytes([w, d]) + b'\0' * 14
    dbf += b'\r'
    for row in rows:
        dbf += b' '
        for v, (_, typ, w, _) in zip(row, fields):
            cell = str(v).encode('utf-8')[:w]
            dbf += cell.ljust(w) if typ == 'C' else cell.rjust(w)
    dbf += b'\x1a'
    return {'shp': header(100 + len(shp)) + shp, 'shx': header(100 + len(shx)) + shx, 'dbf': dbf}


def write_shapefile(folder, name, kind, shapes, fields, rows, prj=None, cpg=None):
    os.makedirs(folder, exist_ok=True)
    parts = shapefile_bytes(kind, shapes, fields, rows)
    if prj:
        parts['prj'] = prj.encode()
    if cpg:
        parts['cpg'] = cpg.encode()
    for ext, data in parts.items():
        with open(os.path.join(folder, f'{name}.{ext}'), 'wb') as f:
            f.write(data)
    return parts


def geojson_text(features, crs=None, name=None):
    """features: [(geometry type, coordinates, properties)]"""
    fc = {'type': 'FeatureCollection'}
    if name:
        fc['name'] = name
    if crs:
        fc['crs'] = {'type': 'name', 'properties': {'name': f'urn:ogc:def:crs:EPSG::{crs}'}}
    fc['features'] = [{'type': 'Feature', 'properties': p, 'geometry': {'type': t, 'coordinates': c}} for t, c, p in features]
    return json.dumps(fc)


def kml_text(placemarks, simple=False, style=True, altitude=False):
    """placemarks: [(name, ring [(lon, lat)], {column: value})]"""
    out = '<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>T</name>'
    if style:
        out += '<Style id="p"><LineStyle><color>ff00ff00</color><width>2</width></LineStyle><PolyStyle><color>4000ff00</color></PolyStyle></Style>'
    for name, ring, data in placemarks:
        if simple:
            ext = '<ExtendedData><SchemaData schemaUrl="#s">' + ''.join(f'<SimpleData name="{k}">{v}</SimpleData>' for k, v in data.items()) + '</SchemaData></ExtendedData>'
        else:
            ext = '<ExtendedData>' + ''.join(f'<Data name="{k}"><value>{v}</value></Data>' for k, v in data.items()) + '</ExtendedData>'
        coords = ' '.join(f'{x:.7f},{y:.7f}' + (',0' if altitude else '') for x, y in ring)
        out += (f'<Placemark><name>{name}</name>' + ('<styleUrl>#p</styleUrl>' if style else '') + ext
                + f'<Polygon><outerBoundaryIs><LinearRing><coordinates>{coords}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>')
    return out + '</Document></kml>'


def zip_bytes(files, method=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', method) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()
