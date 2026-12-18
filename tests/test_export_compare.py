"""Our exports against MiniGIS's: every kind of file, on made-up data only."""
import io
import json
import os

import pytest

from mgis2x_manager import cli
from mgis2x_manager.formats import mgis2x_write as mw
from mgis2x_manager.formats import pbwire as w
from mgis2x_manager.formats.crs import PYPROJ_AVAILABLE
from mgis2x_manager.ops import export_compare as ec
from export_files import PRJ_UTM32, PRJ_WGS84, geojson_text, kml_text, shapefile_bytes, write_shapefile, zip_bytes
from mgis_builder import build

X0, Y0 = 600000.0, 6614000.0
FIELDS = [('ROW', 'N', 10, 0), ('COL', 'N', 10, 0), ('NAME', 'C', 20, 0)]


def plots(dx=0.0, dy=0.0, width=1.5):
    """Six plots, 2 rows of 3: closed clockwise rings from the top left, and their rows."""
    rings, rows = [], []
    for r in range(2):
        for c in range(3):
            x, y = X0 + dx + 2.0 * c, Y0 + dy + 10.0 * r
            rings.append([(x, y + 8), (x + width, y + 8), (x + width, y), (x, y), (x, y + 8)])
            rows.append([r + 1, c + 1, f'P{r * 3 + c + 1}'])
    return rings, rows


def texts(found, level=None):
    return [f.text for f in found if level is None or f.level == level]


def has(found, *words, level=None):
    return any(all(wd in t for wd in words) for t in texts(found, level))


def both(tmp_path):
    a, b = tmp_path / 'ours', tmp_path / 'minigis'
    a.mkdir()
    b.mkdir()
    return str(a), str(b)


def table(folder, name='plots'):
    return next(t for t in ec.load([folder]).tables if t.name == name)


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(argv, out=out, err=err), out.getvalue(), err.getvalue()


# --- shapefiles ----------------------------------------------------------------------

def test_identical_shapefiles_have_no_differences_and_exit_zero(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    for folder in (a, b):
        write_shapefile(folder, 'plots', 'polygon', rings, FIELDS, rows, prj=PRJ_UTM32)
    c = ec.compare([a], [b])
    assert c.findings == [] and c.counts == {'shapefile': [1, 1]} and c.pairs == [('shapefile', 'plots', 'plots', 0)]
    code, out, _ = run(['compare-exports', '--ours', a, '--minigis', b])
    assert code == 0 and 'No differences found' in out and 'The same on both sides' in out


def test_shapes_are_paired_by_place_so_another_order_is_one_difference(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    write_shapefile(a, 'plots', 'polygon', rings, FIELDS, rows, prj=PRJ_UTM32)
    write_shapefile(b, 'plots', 'polygon', rings[::-1], FIELDS, rows[::-1], prj=PRJ_UTM32)
    found = ec.compare([a], [b]).findings
    assert [f.level for f in found] == [ec.CHECK] and 'Order of shapes differs: our no. 1 is MiniGIS\'s no. 6' in found[0].text
    assert 'order' in found[0].advice


def test_a_constant_offset_is_named_once_with_its_size_and_direction(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    write_shapefile(a, 'plots', 'polygon', rings, FIELDS, rows, prj=PRJ_UTM32)
    write_shapefile(b, 'plots', 'polygon', plots(dx=0.25, dy=-0.1)[0], FIELDS, rows, prj=PRJ_UTM32)
    found = ec.compare([a], [b]).findings
    assert len(found) == 1 and found[0].level == ec.MUST
    assert '-0.250 m east, +0.100 m north' in found[0].text and 'coordinate conversion' in found[0].advice


def test_size_corner_count_first_corner_and_ring_details(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    write_shapefile(a, 'plots', 'polygon', rings, FIELDS, rows, prj=PRJ_UTM32)
    wider = plots(width=1.75)[0]
    write_shapefile(b, 'plots', 'polygon', wider, FIELDS, rows, prj=PRJ_UTM32)
    found = ec.compare_tables(table(a), table(b))
    assert has(found, 'Size or angle: 6 of 6', '125 mm', level=ec.MUST), 'half the extra width at each corner'
    assert has(found, 'Every shape of ours sits 125 mm'), 'the centres move by half the extra width too'

    other = [[r[2], r[3], r[0], r[1]] for r in rings]            # not closed, starts two corners on
    write_shapefile(b, 'plots', 'polygon', other, FIELDS, rows, prj=PRJ_UTM32)
    found = ec.compare_tables(table(a), table(b))
    assert has(found, 'First corner: 6 of 6', 'our corner 3', level=ec.CHECK)
    assert has(found, 'Rings closed', 'ours all; MiniGIS none', level=ec.MUST)

    back = [r[::-1] for r in rings]
    write_shapefile(b, 'plots', 'polygon', back, FIELDS, rows, prj=PRJ_UTM32)
    found = ec.compare_tables(table(a), table(b))
    assert has(found, 'Ring direction: ours clockwise; MiniGIS counter-clockwise')

    more = [r[:1] + [((r[0][0] + r[1][0]) / 2, r[0][1])] + r[1:] for r in rings]
    write_shapefile(b, 'plots', 'polygon', more, FIELDS, rows, prj=PRJ_UTM32)
    assert has(ec.compare_tables(table(a), table(b)), 'Number of corners: 6 of 6', 'ours 4, MiniGIS 5')


def test_columns_types_values_and_files_beside_the_shp(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    ours = [('ROW', 'C', 5, 0), ('COL', 'N', 10, 0), ('Name', 'C', 20, 0), ('label', 'C', 5, 0)]
    write_shapefile(a, 'plots', 'polygon', rings, ours, [[r[0], r[1], r[2].lower(), 'x'] for r in rows], prj=PRJ_UTM32, cpg='UTF-8')
    theirs = FIELDS + [('AREA', 'F', 20, 4)]
    write_shapefile(b, 'plots', 'polygon', rings, theirs, [r + ['12.0000'] for r in rows])
    found = ec.compare([a], [b]).findings
    assert has(found, 'Columns only MiniGIS writes: AREA [F(20,4)]', level=ec.MUST)
    assert has(found, 'Columns only we write: label [C(5)]', level=ec.INFO)
    assert has(found, 'spelled differently: Name (ours) / NAME (MiniGIS)')
    assert has(found, 'Column types differ: ROW: ours C(5), MiniGIS N(10,0)')
    assert has(found, 'Column NAME: 6 of 6 differ', 'capital letters differ', "ours 'p1', MiniGIS 'P1'")
    assert has(found, 'Files beside the .shp: ours cpg, dbf, prj, shx; MiniGIS dbf, shx')
    assert has(found, 'Coordinate system: ours is EPSG 25832, MiniGIS\'s is not named')
    assert not has(found, 'Column ROW'), 'the same number in a text column and in a number column is the same value'
    report = ec.format_report(ec.compare([a], [b]))
    assert '## What to change in our exports' in report and 'Add these columns' in report and '[fix]' in report


def test_missing_and_extra_shapes_and_lines_that_run_the_other_way(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    write_shapefile(a, 'plots', 'polygon', rings[:5], FIELDS, rows[:5], prj=PRJ_UTM32)
    write_shapefile(b, 'plots', 'polygon', rings, FIELDS, rows, prj=PRJ_UTM32)
    found = ec.compare([a], [b]).findings
    assert has(found, 'Number of shapes: ours has 5, MiniGIS\'s has 6')
    assert has(found, 'Shapes without a partner', '0 of ours, 1 of MiniGIS\'s (e.g. no. 6 "P6")')

    lines = [[(X0, Y0), (X0, Y0 + 18)], [(X0 + 2, Y0), (X0 + 2, Y0 + 18)]]
    lf = [('ID', 'N', 10, 0)]
    write_shapefile(a, 'ab', 'line', lines, lf, [[1101], [1101]], prj=PRJ_UTM32)
    write_shapefile(b, 'ab', 'line', [lines[0], lines[1][::-1]], lf, [[1101], [1102]], prj=PRJ_UTM32)
    found = ec.compare_tables(table(a, 'ab'), table(b, 'ab'))
    assert has(found, 'Direction: 1 of 2 lines run the other way', level=ec.MUST)
    assert has(found, 'Column ID: 1 of 2 differ', "ours '1101', MiniGIS '1102'")


# --- machines ------------------------------------------------------------------------

def lonlat(rings):
    return [[(10.77 + (x - X0) / 56000, 59.65 + (y - Y0) / 111000) for x, y in r] for r in rings]


def test_trimble_folder_layout_and_strict_columns(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    area = [('DATE', 'C', 10, 0), ('TIME', 'C', 5, 0), ('ID', 'N', 10, 0), ('NAME', 'C', 20, 0)]
    for folder, client, date, extra in ((a, 'Client', '03.05.2027', True), (b, 'Northlab', '01.02.2026', False)):
        field = os.path.join(folder, 'AgGPS', 'Data', client, 'Farm', 'Field 1')
        write_shapefile(field, 'AreaFeature', 'polygon', lonlat(rings),
                        area + ([('EXTRA', 'C', 3, 0)] if extra else []),
                        [[date, '09:30', 2100 + 10 * (r[1] % 2 == 0 and extra), r[2]] + (['x'] if extra else []) for r in rows])
        open(os.path.join(field, '10.77000E59.65000N.pos'), 'wb').close()
        os.makedirs(os.path.join(field, 'Sowing' if extra else 'Saaen'))
        if extra:
            write_shapefile(field, 'Swaths', 'line', lonlat([rings[0][:2]]), [('ID', 'N', 10, 0)], [[0]])
        else:
            os.makedirs(os.path.join(folder, 'AgGPS', 'Prescriptions'))
    c = ec.compare([a], [b])
    assert c.counts == {'aggps': [2, 1]}
    found = c.findings
    assert has(found, 'Only in MiniGIS\'s folder: AgGPS/Prescriptions/', level=ec.MUST)
    assert has(found, 'Only in our folder: AgGPS/Data/<client>/<farm>/<field>/Swaths.shp', level=ec.CHECK)
    assert not has(found, '.pos') and not has(found, '<work to do>'), 'names that always differ are not differences'
    assert has(found, 'Columns only we write: EXTRA', level=ec.CHECK), 'strict for a machine'
    assert has(found, 'Column ID: 2 of 6 differ', level=ec.MUST)
    assert has(found, 'Column DATE', level=ec.INFO), 'the day the file was made is not a difference to fix'
    assert has(found, 'Only we have this polyline layer')
    assert 'Trimble AgGPS folder' in ec.format_report(c)


def test_wintersteiger_zip_is_opened_and_its_contents_compared(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    ours = shapefile_bytes('polygon', lonlat(rings), FIELDS, rows)
    theirs = shapefile_bytes('polygon', lonlat(rings), FIELDS, rows)
    import zipfile
    with open(os.path.join(a, 'WINTERSTEIGER_03_05_2027.zip'), 'wb') as f:
        f.write(zip_bytes({f'WINTERSTEIGER_03_05_2027.{e}': d for e, d in {**ours, 'prj': PRJ_WGS84.encode()}.items()}))
    with open(os.path.join(b, 'WINTERSTEIGER_01_02_2026.zip'), 'wb') as f:
        f.write(zip_bytes({f'WINTERSTEIGER_01_02_2026.{e}': d for e, d in theirs.items()}, zipfile.ZIP_STORED))
    c = ec.compare([a], [b])
    assert c.counts == {'wintersteiger': [1, 1]} and c.pairs[0][:3] == ('wintersteiger', 'WINTERSTEIGER_03_05_2027', 'WINTERSTEIGER_01_02_2026')
    assert has(c.findings, 'Files inside the zip', level=ec.MUST)
    assert has(c.findings, 'Packing inside the zip: ours deflated; MiniGIS stored')
    assert has(c.findings, 'Files beside the .shp: ours dbf, prj, shx; MiniGIS dbf, shx', level=ec.MUST)
    assert not has(c.findings, 'Name of the zip'), 'only the date differs'
    assert not has(c.findings, 'Position')


# --- GeoJSON and KML -----------------------------------------------------------------

def test_geojson_members_and_value_types(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    ours = [('Polygon', [r[::-1]], {'plot_row': x[0], 'label': x[2]}) for r, x in zip(rings, rows)]
    theirs = [('MultiPolygon', [[r]], {'ROW': str(x[0]), 'label': x[2]}) for r, x in zip(rings, rows)]
    open(os.path.join(a, 'T_20270503_0930_plots_utm32.geojson'), 'w').write(geojson_text(ours, crs=25832, name='T'))
    open(os.path.join(b, 'T plots.geojson'), 'w').write(geojson_text(theirs, crs=25832))
    c = ec.compare([a], [b])
    assert c.pairs[0][:3] == ('geojson', 'T_20270503_0930_plots_utm32', 'T plots'), 'paired without date and zone tail'
    assert has(c.findings, 'Columns only MiniGIS writes: ROW [text]')
    assert has(c.findings, 'Geometry types: ours Polygon x6; MiniGIS MultiPolygon x6')
    assert has(c.findings, 'Ring direction: ours counter-clockwise; MiniGIS clockwise')
    assert has(c.findings, 'Name member: ours yes; MiniGIS no', level=ec.INFO)
    assert not has(c.findings, 'Position') and not has(c.findings, 'Size')


@pytest.mark.skipif(not PYPROJ_AVAILABLE, reason='needs pyproj to bring metres and degrees together')
def test_metres_against_longitude_and_latitude(tmp_path):
    from pyproj import Transformer
    a, b = both(tmp_path)
    rings, rows = plots()
    tr = Transformer.from_crs(25832, 4326, always_xy=True)
    ll = [[tr.transform(x + 0.05, y) for x, y in r] for r in rings]
    open(os.path.join(a, 'plots.geojson'), 'w').write(geojson_text([('Polygon', [r], {}) for r in rings], crs=25832))
    open(os.path.join(b, 'plots.geojson'), 'w').write(geojson_text([('Polygon', [r], {}) for r in ll]))
    found = ec.compare([a], [b]).findings
    assert has(found, 'Coordinate system: ours is EPSG 25832, MiniGIS\'s is longitude and latitude')
    assert has(found, 'Every shape of ours sits 50 mm from MiniGIS\'s'), 'the 5 cm survives the conversion'
    assert not has(found, 'Size or angle')


def test_kml_names_attributes_and_style(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    ll = lonlat(rings)
    open(os.path.join(a, 'T.kml'), 'w').write(kml_text([(x[2], r, {'plot_row': x[0]}) for r, x in zip(ll, rows)]))
    open(os.path.join(b, 'T.kml'), 'w').write(kml_text([(f'Parcel {i + 1}', r, {'ROW': x[0]}) for i, (r, x) in enumerate(zip(ll, rows))],
                                                       simple=True, style=False, altitude=True))
    found = ec.compare([a], [b]).findings
    assert has(found, 'Names of the shapes: 6 of 6 differ', "ours 'P1', MiniGIS 'Parcel 1'")
    assert has(found, 'Attributes stored as: ours Data; MiniGIS SimpleData', level=ec.CHECK)
    assert has(found, 'Height in coordinates: ours no; MiniGIS yes')
    assert has(found, 'Placemarks pointing to a shared style: ours all; MiniGIS none')


# --- MiniGIS projects ----------------------------------------------------------------

BASE = [{'name': 'Old field.shp', 'kind': 'polygon', 'objects': [{'coords': [(X0 - 50, Y0), (X0 - 40, Y0), (X0 - 40, Y0 + 2)]}],
         'columns': [('||', 'System.Int32, mscorlib'), ('AREA', 'System.Double, mscorlib')], 'rows': [['1', '15,5']]}]


def experiment(area='12,25'):
    rings, rows = plots()
    return mw.NewExperiment(name='Oats', plots=[r[:4] for r in rings],
                            plot_table=mw.NewTable([('||', 'int'), ('ROW', 'int'), ('COL', 'int'), ('NAME', 'str'), ('AREA', 'float')],
                                                   [[i + 1] + r + [12.25] for i, r in enumerate(rows)]),
                            lines=[((X0, Y0), (X0, Y0 + 18))], line_table=mw.NewTable([('||', 'int')], [[1]]))


def wizard_project():
    """A project as MiniGIS's own wizard might leave it: one more setting on the layer, another fill, its pattern on the map."""
    data, _ = mw.add_experiment(build(BASE), experiment(), new_guid=bytes(range(16)))
    buf = memoryview(data)
    span = next((p, q) for n, wt, p, q in w.fields(buf) if n == 1)
    out_map = b''
    for n, wt, p, q in w.fields(buf, *span):
        if n == 2:
            out_map += w.enc_int(2, p)
        elif n == 3:
            layer = bytes(buf[p:q])
            if b'Oats.shp' in layer:
                layer = layer.replace(w.enc_int(7, mw.PLOT_GREEN), w.enc_int(7, mw.argb(144, 238, 144))) + w.enc_int(21, 3)
                layer = layer.replace(b'12,25', b'12.25')
            out_map += w.enc_bytes(3, layer)
        else:
            out_map += w.enc_bytes(n, bytes(buf[p:q]))
    out_map += w.enc_bytes(7, w.enc_int(1, 2) + w.enc_double(2, 1.5))
    rest = b''.join(w.enc_bytes(n, bytes(buf[p:q])) if wt == 2 else w.enc_int(n, p) for n, wt, p, q in w.fields(buf) if n != 1)
    return w.enc_bytes(1, out_map) + rest


def test_projects_layer_settings_shape_settings_and_what_only_the_wizard_stores(tmp_path):
    a, b = both(tmp_path)
    ours, _ = mw.add_experiment(build(BASE), experiment(), new_guid=bytes(range(16)))
    open(os.path.join(a, 'ours.mgis2x'), 'wb').write(ours)
    open(os.path.join(b, 'wizard.mgis2x'), 'wb').write(wizard_project())
    c = ec.compare([a], [b])
    assert c.counts == {'mgis2x': [3, 3]}
    found = c.findings
    assert has(found, 'Layer: field 21: ours not written; MiniGIS 3', level=ec.MUST)
    assert has(found, 'Polygon: field 7 (fill colour): ours #FFB3DDBC x6; MiniGIS #FF90EE90 x6', level=ec.CHECK)
    assert has(found, 'Table: decimal sign in numbers: ours \',\'; MiniGIS \'.\'')
    assert has(found, 'Column AREA: 6 of 6 differ', 'same number written differently', level=ec.CHECK)
    assert has(found, 'Map: field 7: ours not written', level=ec.MUST)
    assert any('_layer (formats/mgis2x_write.py)' in f.advice for f in found)
    assert any('2 layer(s) of the MiniGIS projects are the same' in n for n in c.notes), 'unchanged layers are only counted'
    assert not has(found, 'Position') and not has(found, 'Old field')


def test_a_trial_under_another_name_is_paired_by_where_it_lies(tmp_path):
    a, b = both(tmp_path)
    exp = experiment()
    exp.name = 'Havre'
    open(os.path.join(a, 'p.mgis2x'), 'wb').write(mw.add_experiment(build(BASE), exp, new_guid=bytes(16))[0])
    open(os.path.join(b, 'p.mgis2x'), 'wb').write(mw.add_experiment(build(BASE), experiment(), new_guid=bytes(16))[0])
    c = ec.compare([a], [b])
    assert sorted(p[1:3] for p in c.pairs) == []
    assert not c.findings, 'same shapes and settings under two names: nothing to report but the names'
    c = ec.compare([a], [b], words='havre')
    assert c.counts == {'mgis2x': [2, 0]} and has(c.findings, 'MiniGIS gave none')


# --- the command ---------------------------------------------------------------------

def test_command_saves_the_report_and_answers_with_exit_codes(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    write_shapefile(a, 'plots', 'polygon', rings, FIELDS, rows, prj=PRJ_UTM32)
    write_shapefile(b, 'plots', 'polygon', rings, FIELDS + [('AREA', 'N', 5, 0)], [r + [12] for r in rows], prj=PRJ_UTM32)
    md, js = str(tmp_path / 'r.md'), str(tmp_path / 'r.json')
    code, out, _ = run(['compare-exports', '--ours', a, '--minigis', b, '--out', md])
    assert code == 1 and '1 to fix' in out and open(md, encoding='utf-8').read() + '\n' == out
    code, out, _ = run(['compare-exports', '--ours', a, '--minigis', b, '--json', '--out', js])
    assert code == 1 and json.loads(out) == json.load(open(js, encoding='utf-8'))
    assert json.loads(out)['findings'][0]['level'] == 'fix'
    code, _, err = run(['compare-exports', '--ours', a, '--minigis', str(tmp_path / 'nothing')])
    assert code == 2 and 'Not found' in err
    empty = tmp_path / 'empty'
    empty.mkdir()
    code, _, err = run(['compare-exports', '--ours', str(empty), '--minigis', str(empty)])
    assert code == 2 and 'Nothing that can be compared' in err
    code, _, err = run(['compare-exports', '--ours', a, '--minigis', b, '--pair', 'plots=nope'])
    assert code == 2 and 'no such layer' in err
    code, out, _ = run(['compare-exports', '--ours', a, '--minigis', b, '--pair', 'plots=plots', '--layer', 'plots'])
    assert code == 1


def test_files_that_cannot_be_read_are_noted_not_fatal(tmp_path):
    a, b = both(tmp_path)
    rings, rows = plots()
    for folder in (a, b):
        write_shapefile(folder, 'plots', 'polygon', rings, FIELDS, rows)
        open(os.path.join(folder, 'broken.shp'), 'wb').write(b'not a shapefile')
        open(os.path.join(folder, 'bad.kml'), 'w').write('<kml')
        open(os.path.join(folder, 'x.trial.json'), 'w').write('{}')
    c = ec.compare([a], [b])
    assert not c.differences and len(c.notes) == 6 and any('broken.shp: could not be read' in n for n in c.notes)


# --- a planner trial file against a trial MiniGIS made somewhere else ---------------

def trial_json(width=1.5):
    rings, rows = plots(width=width)
    return json.dumps({
        'schema': 'pheno-trial-file', 'version': 1, 'name': 'Oats', 'epsg': 32632, 'design': {'pattern': {}}, 'record': {},
        'plot_columns': ['||', 'ROW', 'COL', 'NAME', 'AREA'], 'line_columns': ['||'],
        'plots': [{'id': f'r{r[0]}c{r[1]}', 'label': r[2], 'category': 'research',
                   'attrs': {'||': i + 1, 'ROW': r[0], 'COL': r[1], 'NAME': r[2], 'AREA': 12.25},
                   'coords': [list(p) for p in ring[:4]]} for i, (ring, r) in enumerate(zip(rings, rows))],
        'lines': [{'type': 'base', 'attrs': {'||': 1}, 'coords': [[X0, Y0], [X0, Y0 + 18]]}], 'points': []})


def turned(p, deg=30.0, dx=850.0, dy=-420.0):
    import math
    t = math.radians(deg)
    x, y = p[0] - X0, p[1] - Y0
    return (X0 + dx + x * math.cos(t) - y * math.sin(t), Y0 + dy + x * math.sin(t) + y * math.cos(t))


def minigis_trial(deg=30.0, extra_field=True, order=None):
    """MiniGIS's trial: the same design placed elsewhere and turned, in a project with another layer."""
    exp = experiment()
    exp.name = 'Havre 2027'
    exp.plots = [[turned(p, deg) for p in r] for r in exp.plots]
    exp.lines = [tuple(turned(p, deg) for p in ln) for ln in exp.lines]
    if order:
        exp.plots = [exp.plots[i] for i in order]
        exp.plot_table.rows = [exp.plot_table.rows[i] for i in order]
    data, _ = mw.add_experiment(build(BASE), exp, new_guid=bytes(range(16)))
    if extra_field:
        data = data.replace(w.enc_str(5, 'Havre 2027.shp'), w.enc_str(5, 'Havre 2027.shp') + w.enc_int(21, 3))
        data = _fix_lengths(data)
    return data


def _fix_lengths(data):
    """Re-encode project > map > layers so lengths are right after a byte edit inside one layer."""
    buf = memoryview(data)
    out = b''
    for n, wt, p, q in _loose_fields(buf, 0, len(buf)):
        if n == 1:
            m = b''
            for n2, w2, p2, q2 in _loose_fields(buf, p, q):
                m += w.enc_bytes(n2, bytes(buf[p2:q2])) if w2 == 2 else w.enc_int(n2, p2)
            out += w.enc_bytes(1, m)
        else:
            out += w.enc_bytes(n, bytes(buf[p:q])) if wt == 2 else w.enc_int(n, p)
    return out


def _loose_fields(buf, a, b):
    """Like pbwire.fields, but a length that runs past the end of its parent is taken as running to its parent's end."""
    pos = a
    while pos < b:
        key, pos = w.read_varint(buf, pos, b)
        num, wt = key >> 3, key & 7
        if wt == 0:
            v, pos = w.read_varint(buf, pos, b)
            yield num, wt, v, 0
        else:
            n, pos = w.read_varint(buf, pos, b)
            end = min(pos + n, b)
            yield num, wt, pos, end
            pos = end


def test_trial_file_is_written_as_our_program_would_and_compared_without_its_place(tmp_path):
    a, b = both(tmp_path)
    open(os.path.join(a, 'oats.trial.json'), 'w', encoding='utf-8').write(trial_json())
    open(os.path.join(b, 'season.mgis2x'), 'wb').write(minigis_trial(extra_field=False))
    c = ec.compare([a], [b], ignore_position=True)
    assert c.counts == {'mgis2x': [2, 3]}
    assert sorted(p[1:3] for p in c.pairs) == [('Oats.shp', 'Havre 2027.shp'), ('Oats_AB.shp', 'Havre 2027_AB.shp')]
    assert {f.text for f in c.findings if f.where.startswith('Oats')} - {'The two trials lie at angles 30.00° apart.'} == \
        {'Layer: field 17: ours 1; MiniGIS 0.', 'Layer: field 19: ours 1; MiniGIS 0.'}, \
        'shapes, sizes, columns, values and settings all match; only the numbers MiniGIS counts per experiment differ'
    assert has(c.findings, 'Position set aside', '30.000°', 'paired by row and column')
    assert has(c.findings, 'angles 30.00° apart', level=ec.CHECK)
    assert not c.differences - 1, 'the angle is the only thing to look at'
    assert any('written as our program would write it' in n and 'into a copy of MiniGIS' in n for n in c.notes)
    assert any('1 other layer(s) of MiniGIS\'s project were left out' in n for n in c.notes)
    assert not has(c.findings, 'Map:') and not has(c.findings, 'Project:'), 'MiniGIS\'s own project is the host'


def test_without_ignore_position_a_far_trial_is_not_paired_by_place(tmp_path):
    a, b = both(tmp_path)
    open(os.path.join(a, 'oats.trial.json'), 'w', encoding='utf-8').write(trial_json())
    open(os.path.join(b, 'season.mgis2x'), 'wb').write(minigis_trial(deg=0.0))
    c = ec.compare([a], [b])
    assert not any('Havre' in p[2] for p in c.pairs), 'a trial 850 m away is not taken as the same trial'


def test_differences_survive_setting_position_aside(tmp_path):
    a, b = both(tmp_path)
    open(os.path.join(a, 'oats.trial.json'), 'w', encoding='utf-8').write(trial_json(width=1.25))
    open(os.path.join(b, 'season.mgis2x'), 'wb').write(minigis_trial(deg=0.0, order=[5, 4, 3, 2, 1, 0]))
    c = ec.compare([a], [b], ignore_position=True)
    assert has(c.findings, 'Size or angle: 6 of 6', '125 mm', level=ec.MUST), 'plots 25 cm narrower than MiniGIS\'s'
    assert has(c.findings, 'Layer: field 21: ours not written; MiniGIS 3', level=ec.MUST)
    assert has(c.findings, 'Order of shapes differs')
    assert not has(c.findings, 'angles'), 'no turn, no angle to check'
    code, out, _ = run(['compare-exports', '--ours', a, '--minigis', b, '--ignore-position'])
    assert code == 1 and 'Position set aside' in out


def test_fit_onto_by_order_when_there_are_no_rows_and_columns():
    rings, _ = plots()
    a = ec.Table('shapefile', 'shapefile', 'a', 'a', 'polygon', 25832, False, [], [ec.Feat(r[:4]) for r in rings])
    b = ec.Table('shapefile', 'shapefile', 'b', 'b', 'polygon', 25832, False, [], [ec.Feat([turned(p, -12.5) for p in r[:4]]) for r in rings])
    fit = ec.fit_onto(a, b)
    assert fit['by'] == 'their order in the file' and abs(fit['angle'] - 12.5) < 1e-6
    m = ec.moved(b, fit['fn'])
    assert all(abs(p[0] - q[0]) < 1e-6 and abs(p[1] - q[1]) < 1e-6 for f, g in zip(a.features, m.features)
               for p, q in zip(f.coords, g.coords))
    assert ec.fit_onto(a, ec.Table('shapefile', 'shapefile', 'b', 'b', 'polygon', features=[ec.Feat([(0, 0)])])) is None
