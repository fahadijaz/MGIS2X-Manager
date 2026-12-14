"""Experiment builder: plots, AB lines, maintenance lines, spray experiment."""
from datetime import datetime

import pytest

from mgis2x_manager.ops import experiment as ex
from mgis2x_manager.ops.experiment import (
    BuildOptions, CountAndValue, ExperimentError, ExperimentPattern,
    MachinePattern, Overrides, ValuesPattern)

NOW = BuildOptions(now=datetime(2026, 12, 14, 9, 5))


def vp(name, *pairs, special=None):
    return ValuesPattern(name, [CountAndValue(c, v) for c, v in pairs],
                         special is not None, special or 0.0)


def lines_named(exp, prefix):
    return [f for f in exp.lines if f.attrs['NAME'].startswith(prefix)]


def test_default_pattern_grid():
    exp = ex.build(ExperimentPattern(), origin=(100.0, 200.0), options=NOW)
    assert len(exp.parcels) == 50
    first, last = exp.parcels[0], exp.parcels[-1]
    # closed ring: top-left, top-right, bottom-right, bottom-left, top-left
    assert first.coords == [(100, 205), (105, 205), (105, 200), (100, 200), (100, 205)]
    assert first.attrs == {'||': 1, 'ROW': 1, 'COL': 1, 'DATE': '14.12.2026',
                           'TIME': '09:05', 'ID': 2100, 'NAME': None, 'AREA': 25.0}
    # row 10 starts after 9 plots and 9 ways; base width is 0 in basic mode
    assert last.coords[3] == (120.0, 200 + 9 * 7.5)
    assert (last.attrs['ROW'], last.attrs['COL'], last.attrs['||']) == (10, 5, 50)
    assert exp.parcel_role == ex.ROLE_PARCEL_EXPERIMENT
    assert exp.parcel_color == ex.COLOR_PARCEL


def test_default_pattern_lines():
    exp = ex.build(ExperimentPattern(rows=2, cols=3), options=NOW)
    names = [f.attrs['NAME'] for f in exp.lines]
    assert names == ['Alley', 'Way', 'Way 0', 'Way 1', 'Way 2',
                     'Alley 0', 'Alley 1', 'Alley 2']
    master_alley, master_way = exp.lines[0], exp.lines[1]
    # start: half a plot in, half a way below; top = 2 plots + 2 ways
    assert master_alley.coords == [(2.5, -1.25), (2.5, 15.0)]
    assert master_way.coords == [(2.5, -1.25), (15.0, -1.25)]
    ways = lines_named(exp, 'Way ')
    assert [f.coords[0][1] for f in ways] == [-1.25, 6.25, 13.75]
    alleys = lines_named(exp, 'Alley ')
    assert [f.coords[0][0] for f in alleys] == [2.5, 7.5, 12.5]
    assert master_alley.attrs['ID'] == 1101 and master_way.attrs['ID'] == 1102
    assert master_alley.attrs['LENGTH'] == 16.0      # 16.25 rounded to whole metres
    assert [f.attrs['||'] for f in exp.lines] == list(range(1, 9))


def test_line_numbers_are_zero_padded():
    exp = ex.build(ExperimentPattern(rows=10, cols=12), options=NOW)
    assert lines_named(exp, 'Way ')[0].attrs['NAME'] == 'Way 00'
    assert lines_named(exp, 'Way ')[-1].attrs['NAME'] == 'Way 10'
    assert lines_named(exp, 'Alley ')[-1].attrs['NAME'] == 'Alley 11'


def test_pattern_expand_repeats_and_cuts():
    assert vp('p', (2, 1.0), (1, 3.0)).expand(5) == [1.0, 1.0, 3.0, 1.0, 1.0]
    with pytest.raises(ExperimentError):
        vp('empty').expand(3)


def test_patterns_only_count_in_advanced_mode_except_way():
    widths, way = vp('w', (1, 2.0), (1, 4.0)), vp('way', (1, 1.0), (1, 3.0))
    pat = ExperimentPattern(rows=3, cols=3, use_parcel_width_pattern=True,
                            parcel_width_pattern=widths, base_width=0.5,
                            use_way_width_pattern=True, way_width_pattern=way)
    basic = ex.dimensions(pat)
    assert basic.parcel_widths == [5.0, 5.0, 5.0]
    assert basic.base_widths == [0.0, 0.0, 0.0]
    assert basic.way_widths == [1.0, 3.0, 1.0, 3.0]      # rows + 1 values
    pat.advanced_mode = True
    adv = ex.dimensions(pat)
    assert adv.parcel_widths == [2.0, 4.0, 2.0]
    assert adv.base_widths == [0.5, 0.5, 0.5]
    assert len(adv.parcel_lengths) == 4


def test_advanced_grid_with_length_pattern_and_base():
    pat = ExperimentPattern(rows=3, cols=2, advanced_mode=True, parcel_width=1.65,
                            base_width=1.0, way_width=2.2,
                            use_parcel_length_pattern=True,
                            parcel_length_pattern=vp('8 and 4', (1, 8.0), (1, 4.0)))
    exp = ex.build(pat, options=NOW)
    rows = sorted({(f.coords[3][1], f.coords[0][1]) for f in exp.parcels})
    assert rows == [(0.0, 8.0), (10.2, 14.2), (16.4, 24.4)]
    second_col = exp.parcels[1]
    assert second_col.coords[3][0] == pytest.approx(2.65)
    assert second_col.attrs['AREA'] == 13.2


def test_custom_first_way_width_moves_only_the_line_start():
    way = vp('way', (1, 2.0), special=6.0)
    pat = ExperimentPattern(rows=2, cols=1, use_way_width_pattern=True,
                            way_width_pattern=way)
    exp = ex.build(pat, options=NOW)
    assert exp.parcels[0].coords[3] == (0.0, 0.0)
    assert [f.coords[0][1] for f in lines_named(exp, 'Way ')] == [-3.0, 6.0, 13.0]


def test_machine_with_sections_draws_one_alley_per_pass():
    pat = ExperimentPattern(rows=1, cols=5, parcel_width=1.5, use_machine_pattern=True,
                            machine_pattern=MachinePattern('drill', 3.0, 2))
    exp = ex.build(pat, options=NOW)
    alleys = lines_named(exp, 'Alley ')
    assert [f.attrs['NAME'] for f in alleys] == ['Alley 0', 'Alley 2', 'Alley 4']
    assert [f.coords[0][0] for f in alleys] == [1.5, 4.5, 7.5]
    # 5 columns is not a whole number of passes: the way lines end at the
    # centre of the last, incomplete pass
    assert exp.lines[1].coords == [(1.5, -1.25), (7.5, -1.25)]


def test_machine_with_one_section_fills_wide_plots():
    pat = ExperimentPattern(rows=1, cols=2, parcel_width=3.0, advanced_mode=True,
                            use_machine_pattern=True,
                            machine_pattern=MachinePattern('narrow', 1.5, 1))
    exp = ex.build(pat, options=NOW)
    alleys = lines_named(exp, 'Alley ')
    assert [f.attrs['NAME'] for f in alleys] == ['Alley 0-0', 'Alley 0-1',
                                                 'Alley 1-0', 'Alley 1-1']
    assert [f.coords[0][0] for f in alleys] == [0.75, 2.25, 3.75, 5.25]


def test_machine_width_check_applies_in_basic_mode_only():
    pat = ExperimentPattern(parcel_width=5.0, use_machine_pattern=True,
                            machine_pattern=MachinePattern('m', 3.0, 2))
    assert ex.machine_width_mismatch(pat) == 1.5
    pat.parcel_width = 1.5
    assert ex.machine_width_mismatch(pat) is None
    pat.parcel_width, pat.advanced_mode = 5.0, True
    assert ex.machine_width_mismatch(pat) is None
    pat.advanced_mode, pat.use_machine_pattern = False, False
    assert ex.machine_width_mismatch(pat) is None


def test_maintenance_lines_skip_narrow_gaps():
    pat = ExperimentPattern(rows=2, cols=2, maintenance_ways=True,
                            maintenance_ways_distance_to_parcels=1.0)
    exp = ex.build(pat, options=NOW)
    ways = lines_named(exp, 'Maintenance_Way')
    alleys = lines_named(exp, 'Maintenance_Alley')
    # way width 2.5 >= 1: all four row lines; base width 0 < 1: outer two only
    assert [f.attrs['NAME'][-1] for f in ways] == ['0', '1', '2', '3']
    assert [f.coords[0][1] for f in ways] == [-1.0, 6.0, 6.5, 13.5]
    assert [f.attrs['NAME'][-1] for f in alleys] == ['0', '3']
    assert ways[0].coords == [(-1.0, -1.0), (11.0, -1.0)]
    assert alleys[0].coords == [(-1.0, -1.0), (-1.0, 13.5)]
    assert ways[0].attrs['ID'] == 1104 and alleys[0].attrs['ID'] == 1103
    types = {t for t in exp.line_types if t.startswith('maintenance')}
    assert types == {ex.LINE_MAINTENANCE_WAY, ex.LINE_MAINTENANCE_BASE}
    pat.maintenance_ways_allow_in_parcels = True
    assert len(lines_named(ex.build(pat, options=NOW), 'Maintenance_Alley')) == 4


def test_spray_experiment():
    pat = ExperimentPattern(rows=2, cols=2, irrigation_experiment=True,
                            irrigation_pre_bed_start=1.0, irrigation_pre_bed_end=4.0,
                            irrigation_distance_to_swath=3.0)
    exp = ex.build(pat, options=NOW)
    assert exp.parcel_role == ex.ROLE_IRRIGATION_EXPERIMENT
    assert exp.parcel_color == ex.COLOR_IRRIGATION
    assert [c.name for c in exp.parcel_columns][-4:] == ['CROP', 'ACTUAL', 'TARGET',
                                                         'ACTIVE']
    assert exp.parcels[0].attrs['ACTIVE'] is True
    # only the two master lines; the last way counts as at least the end pre-bed
    assert [f.attrs['NAME'] for f in exp.lines] == ['Alley', 'Way']
    assert exp.lines[0].coords == [(-3.0, -1.0), (-3.0, 16.5)]
    assert exp.lines[1].coords == [(-3.0, -1.0), (10.0, -1.0)]
    assert [f.coords[0] for f in exp.points] == [
        (-3.0, -1.0), (-3.0, 0.0), (-3.0, 5.0), (-3.0, 7.5), (-3.0, 12.5),
        (-3.0, 16.5)]
    assert exp.point_widths == [0, 2, 2, 2, 2, 0]


def test_plots_only_without_lines():
    exp = ex.build(ExperimentPattern(maintenance_ways=True),
                   options=BuildOptions(lines=False))
    assert len(exp.parcels) == 50 and exp.lines == [] and exp.points == []


def test_overrides_from_an_import_win_over_the_pattern():
    pat = ExperimentPattern(rows=2, cols=2)
    ov = Overrides(parcel_widths=[1.0, 2.0], parcel_lengths=[3.0, 4.0],
                   way_widths=[0.5, 0.5], base_widths=[0.25, 0.25])
    exp = ex.build(pat, overrides=ov, options=NOW)
    assert exp.dimensions.parcel_lengths == [3.0, 4.0, 3.0]   # spare value added
    assert exp.parcels[3].coords[3] == (1.25, 3.5)
    assert exp.parcels[3].coords[1] == (3.25, 7.5)
    with pytest.raises(ExperimentError):
        ex.build(pat, overrides=Overrides(parcel_widths=[1.0]))


def test_validate_names_what_is_wrong():
    pat = ExperimentPattern(rows=0, parcel_width=0.0, use_way_width_pattern=True,
                            use_machine_pattern=True,
                            machine_pattern=MachinePattern('m', 3.0, 0))
    problems = ex.validate(pat)
    assert any(p.startswith('Rows') for p in problems)
    assert any(p.startswith('Parcel width') for p in problems)
    assert 'Choose a way width pattern.' in problems
    assert any(p.startswith('Section count') for p in problems)
    with pytest.raises(ExperimentError):
        ex.build(pat)
    assert ex.validate(ExperimentPattern()) == []


def test_rotate_keeps_sizes_and_attributes():
    exp = ex.build(ExperimentPattern(rows=1, cols=1), origin=(10.0, 20.0), options=NOW)
    turned = ex.rotate(exp, 90.0)
    ring = turned.parcels[0].coords
    assert ring[3] == pytest.approx((10.0, 20.0))            # pivot stays
    assert ring[0] == pytest.approx((5.0, 20.0))             # top-left swung left
    assert turned.parcels[0].attrs == exp.parcels[0].attrs
    assert exp.parcels[0].coords[0] == (10.0, 25.0)          # original untouched
    assert turned.extent[0] < exp.extent[0]                  # reaches further left
    assert turned.lines[0].attrs['LENGTH'] == exp.lines[0].attrs['LENGTH']
