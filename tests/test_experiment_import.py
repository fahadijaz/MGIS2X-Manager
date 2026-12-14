"""Plot data import for the experiment builder: clipboard and files."""
import pytest

from mgis2x_manager.ops import experiment as ex
from mgis2x_manager.ops import experiment_import as imp
from mgis2x_manager.ops.experiment import ExperimentError, ExperimentPattern


def pattern(name):
    return next(p for p in imp.builtin_patterns() if p.name == name)


def build_with(data, base=None):
    pat = imp.sized_pattern(base or ExperimentPattern(), data)
    return imp.apply(ex.build(pat, overrides=data.overrides), data)


def test_clipboard_top_line_is_the_top_row():
    data = imp.read_clipboard('A1\tA2\tA3\r\nB1\t\tB3\r\n')
    assert (data.rows, data.cols) == (2, 3)
    exp = build_with(data)
    got = {(f.attrs['ROW'], f.attrs['COL']): f.attrs['NAME'] for f in exp.parcels}
    assert got == {(1, 1): 'B1', (1, 3): 'B3', (2, 1): 'A1', (2, 2): 'A2', (2, 3): 'A3'}
    # the empty cell removed its plot; the rest are numbered again without a gap
    assert [f.attrs['||'] for f in exp.parcels] == [1, 2, 3, 4, 5]


def test_clipboard_short_lines_leave_plots_out_and_empty_is_an_error():
    data = imp.read_clipboard('a\tb\tc\nd')
    assert (data.rows, data.cols) == (2, 3)
    assert sorted(data.values) == [(1, 1), (2, 1), (2, 2), (2, 3)]
    with pytest.raises(ExperimentError):
        imp.read_clipboard('\t\t\n\n')


def test_row_col_file_fills_attributes_and_removes_missing_plots():
    text = 'col;row;Variety;ID\n1;1;Mirakel;7\n2;1;Zebra;8\n1;2;;9\n'
    data = imp.read_table(text, pattern('Haldrup'))
    assert (data.rows, data.cols) == (2, 2)
    assert not data.carries_dimensions
    exp = build_with(data)
    assert len(exp.parcels) == 3                       # (2, 2) is not in the file
    first = exp.parcels[0].attrs
    assert first['Variety'] == 'Mirakel'
    # ID is a number column of the plot table: the file's ID goes beside it
    assert first['ID'] == 2100 and first['ID_1'] == '7'
    assert exp.parcels[2].attrs['Variety'] is None
    assert [c.name for c in exp.parcel_columns][-2:] == ['Variety', 'ID_1']


def test_wintersteiger_file_sets_the_dimensions_in_centimetres():
    text = ('PlotsWideX,PlotsDeepY,PlotWidth,PlotLength,Alley,Entry\n'
            '1,1,150,800,220,a\n2,1,150,800,220,b\n'
            '1,2,150,400,100,c\n2,2,150,400,100,d\n')
    data = imp.read_table(text, pattern('WINTERSTEIGER'))
    assert data.carries_dimensions
    assert data.overrides.parcel_widths == [1.5, 1.5]
    assert data.overrides.base_widths == [0.0, 0.0]
    assert data.overrides.parcel_lengths == [8.0, 4.0]
    assert data.overrides.way_widths == [2.2, 1.0]
    exp = build_with(data)
    top_right = exp.parcels[3]
    assert top_right.coords[3] == pytest.approx((1.5, 10.2))
    assert top_right.coords[1] == pytest.approx((3.0, 14.2))
    assert top_right.attrs['Entry'] == 'd'


def test_piaf_columns_by_position():
    text = 'a;b;c;d;row;col;w;l;way\nx;x;x;x;1;1;2,5;6;1\nx;x;x;x;1;2;2,5;6;1\n'
    pat = pattern('piaf')
    pat.decimal_separator = ','
    data = imp.read_table(text, pat)
    assert data.overrides.parcel_widths == [2.5, 2.5]
    assert data.overrides.parcel_lengths == [6.0]


def test_file_errors_name_the_line():
    hal = pattern('Haldrup')
    with pytest.raises(ExperimentError, match='Line 3'):
        imp.read_table('c;r\n1;1\nx;2\n', hal)
    with pytest.raises(ExperimentError, match='no data'):
        imp.read_table('c;r\n', hal)
    with pytest.raises(ExperimentError, match='PlotsDeepY'):
        imp.read_table('a,b\n1,1\n', pattern('WINTERSTEIGER'))
    clash = ('PlotsWideX,PlotsDeepY,PlotWidth,PlotLength,Alley\n'
             '1,1,150,800,220\n1,2,160,800,220\n')
    with pytest.raises(ExperimentError, match='Column 1 has more than one'):
        imp.read_table(clash, pattern('WINTERSTEIGER'))


def test_same_number_written_two_ways_is_one_value():
    text = ('PlotsWideX,PlotsDeepY,PlotWidth,PlotLength,Alley\n'
            '1,1,150,800,220\n1,2,150.0,800,220\n')
    assert imp.read_table(text, pattern('WINTERSTEIGER')).overrides.parcel_widths == [1.5]


def test_apply_needs_the_matching_size():
    data = imp.read_clipboard('a\tb')
    with pytest.raises(ExperimentError):
        imp.apply(ex.build(ExperimentPattern()), data)
