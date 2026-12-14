"""Size text and the export of a built experiment to files."""
import json
import os

import pytest

from mgis2x_manager.jobs import JobRunner
from mgis2x_manager.ops import experiment as ex
from mgis2x_manager.ops.experiment import ExperimentError, ExperimentPattern, ValuesPattern
from mgis2x_manager.ops.experiment_export import (ExperimentExportOptions, experiment_layers,
                                                  planned_files, run_experiment_export)
from mgis2x_manager.ops.experiment_presets import get_preset


def test_one_number_is_a_fixed_size():
    assert ex.values_from_text('1.5') == 1.5
    assert ex.values_from_text(' 1,5 ') == 1.5
    assert ex.values_to_text(1.5) == '1.5' and ex.values_to_text(8.0) == '8'


def test_sequence_and_repeat_make_a_pattern():
    p = ex.values_from_text('3x1,5; 6')
    assert isinstance(p, ValuesPattern)
    assert [(c.count, c.value) for c in p.counts_and_values] == [(3, 1.5), (1, 6.0)]
    assert p.expand(5) == [1.5, 1.5, 1.5, 6.0, 1.5]
    assert ex.values_to_text(p) == '3x1.5 6' and p.name == '3x1.5 6'
    assert isinstance(ex.values_from_text('2x4'), ValuesPattern)   # a repeat stays a pattern


@pytest.mark.parametrize('text', ['', '  ', 'abc', '0x3', 'ax3', '-2', '3x'])
def test_bad_size_text_is_refused(text):
    with pytest.raises(ExperimentError):
        ex.values_from_text(text)


def _run(exp, opts):
    runner = JobRunner(spawn=lambda fn: fn())
    runner.start('Export experiment', lambda ctx: run_experiment_export(exp, opts, ctx))
    return runner.last_result


def test_layers_follow_the_minigis_names():
    exp = ex.build(get_preset({}, 'Spray trial 3 x 10 m').pattern)
    layers = experiment_layers(exp, 'Trial A', 25832)
    assert [(l.name, l.source_name, l.geom_type) for l, _ in layers] == [
        ('Trial A', 'Trial A.shp', 'polygon'), ('Trial A_AB', 'Trial A_AB.shp', 'polyline'),
        ('Trial A_AB_points', 'Trial A_AB_points.shp', 'point')]
    assert layers[0][0].columns == list(exp.parcel_columns) and layers[0][0].epsg == 25832
    plain = ex.build(ExperimentPattern())
    assert len(experiment_layers(plain, 'x')) == 2      # no lane points
    opts = ExperimentExportOptions(name='x', out_dir='o', geojson=True, shp=True)
    assert planned_files(plain, opts) == ['x.geojson', 'x.shp', 'x_AB.geojson', 'x_AB.shp']


def test_geojson_export_writes_plots_with_attributes(tmp_path):
    exp = ex.build(ExperimentPattern(rows=2, cols=3), origin=(600000.0, 6600000.0))
    res = _run(exp, ExperimentExportOptions(name='T1', out_dir=str(tmp_path), src_epsg=25832))
    assert res.status == 'ok' and not res.failed, res.error
    assert sorted(os.listdir(tmp_path)) == ['T1.geojson', 'T1_AB.geojson']
    doc = json.loads((tmp_path / 'T1.geojson').read_text(encoding='utf-8'))
    assert len(doc['features']) == 6
    first = doc['features'][0]
    assert first['properties']['ROW'] == 1 and first['properties']['COL'] == 1
    assert first['properties']['AREA'] == 25
    ring = first['geometry']['coordinates'][0]
    assert ring[0] == ring[-1] and [600000.0, 6600005.0] in [list(map(float, p[:2])) for p in ring]


def test_shapefile_export(tmp_path):
    pytest.importorskip('shapefile')
    exp = ex.build(ExperimentPattern(rows=2, cols=2))
    res = _run(exp, ExperimentExportOptions(name='T2', out_dir=str(tmp_path), geojson=False, shp=True))
    assert res.status == 'ok' and not res.failed
    assert {'T2.shp', 'T2.dbf', 'T2_AB.shp'} <= set(os.listdir(tmp_path))
    assert res.warnings                                  # no EPSG, so no .prj


def test_options_are_checked():
    o = ExperimentExportOptions()
    assert len(o.validate()) == 2
    assert ExperimentExportOptions('a', 'b', geojson=False).validate() == ['Choose at least one format.']
    assert ExperimentExportOptions('a', 'b', dst_epsg=4326).validate()
    assert ExperimentExportOptions('a', 'b', src_epsg=25832, dst_epsg=4326).validate() == []
    res = _run(ex.build(ExperimentPattern()), o)
    assert res.status == 'failed'
