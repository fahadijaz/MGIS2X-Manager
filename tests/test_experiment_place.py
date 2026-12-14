"""Placing an experiment: corner to point, pivot, align to drawn lines."""
import math

import pytest

from mgis2x_manager.ops import experiment as ex
from mgis2x_manager.ops import experiment_place as pl
from mgis2x_manager.ops.experiment import ExperimentError, ExperimentPattern


@pytest.fixture
def grid():
    # 2 x 2 plots of 5 x 5 m, 2.5 m way: the grid is 10 m wide and 12.5 m high
    return ex.build(ExperimentPattern(rows=2, cols=2))


def near(got: dict, want: dict):
    for k, v in want.items():
        assert got[k] == pytest.approx(v, abs=1e-9), k


def test_corners_of_a_fresh_grid(grid):
    assert ex.grid_size(grid) == (10.0, 12.5)
    near(pl.corners(grid), {'bl': (0, 0), 'br': (10, 0), 'tr': (10, 12.5),
                            'tl': (0, 12.5)})


def test_place_puts_the_chosen_corner_on_the_point(grid):
    placed = pl.place(grid, (500.0, 800.0), angle=90.0, corner='br')
    near(pl.corners(placed), {'br': (500, 800), 'bl': (500, 790), 'tr': (487.5, 800)})
    assert placed.angle == 90.0
    assert len(placed.parcels) == 4 and len(placed.lines) == len(grid.lines)
    assert placed.parcels[0].attrs == grid.parcels[0].attrs
    # placing again sets the angle, it does not add to it
    again = pl.place(placed, (0.0, 0.0), angle=0.0, corner='bl')
    near(pl.corners(again), pl.corners(grid))
    for got, want in zip(again.parcels[3].coords, grid.parcels[3].coords):
        assert got == pytest.approx(want)


def test_pivot_turns_around_a_corner(grid):
    turned = pl.pivot(pl.place(grid, (100.0, 100.0)), 'tr', 180.0)
    near(pl.corners(turned), {'tr': (110, 112.5), 'bl': (120, 125)})
    assert turned.angle == 180.0


def test_align_bottom_edge_to_a_line(grid):
    fit = pl.align_to_line(grid, [(0.0, 0.0), (10.0, 10.0)])
    assert fit.angle == pytest.approx(45.0) and fit.corner == 'bl'
    c = pl.corners(fit.experiment)
    assert c['bl'] == pytest.approx((0, 0))
    assert c['br'] == pytest.approx((10 / math.sqrt(2), 10 / math.sqrt(2)))


def test_align_start_offset_and_flip(grid):
    line = [(0.0, 0.0), (100.0, 0.0)]
    fit = pl.align_to_line(grid, line, start=(30.0, 7.0), offset=2.0)
    near(pl.corners(fit.experiment), {'bl': (30, 2), 'tr': (40, 14.5)})
    flipped = pl.align_to_line(grid, line, flip=True)      # grid below the line
    near(pl.corners(flipped.experiment), {'bl': (100, 0), 'br': (90, 0),
                                          'tl': (100, -12.5)})
    left = pl.align_to_line(grid, [(0.0, 0.0), (0.0, -50.0)], edge='left')
    near(pl.corners(left.experiment), {'tl': (0, 0), 'bl': (0, -12.5), 'br': (10, -12.5)})


def test_two_lines_put_a_corner_on_the_crossing(grid):
    east, north, south = [(5.0, 0.0), (50.0, 0.0)], [(0.0, 3.0), (0.0, 50.0)], \
        [(0.0, -3.0), (0.0, -50.0)]
    fit = pl.align_to_two_lines(grid, east, north)
    assert (fit.corner, fit.skew) == ('bl', 0.0)
    near(pl.corners(fit.experiment), {'bl': (0, 0), 'tr': (10, 12.5)})
    fit = pl.align_to_two_lines(grid, east, south)
    assert fit.corner == 'tl'
    near(pl.corners(fit.experiment), {'tl': (0, 0), 'br': (10, -12.5)})
    # the wanted quarter can be pointed at
    fit = pl.align_to_two_lines(grid, east, north, toward=(-20.0, 30.0))
    near(pl.corners(fit.experiment), {'tl': (0, 0), 'bl': (0, 12.5), 'br': (-10, 12.5)})


def test_two_lines_report_skew_and_parallel_lines(grid):
    fit = pl.align_to_two_lines(grid, [(0.0, 0.0), (50.0, 0.0)], [(0.0, 0.0), (5.0, 50.0)])
    assert fit.skew == pytest.approx(math.degrees(math.atan2(5, 50)))
    assert fit.angle == pytest.approx(0.0)
    with pytest.raises(ExperimentError, match='parallel'):
        pl.align_to_two_lines(grid, [(0, 0), (1, 0)], [(0, 1), (1, 1)])
    with pytest.raises(ExperimentError):
        pl.align_to_line(grid, [(1, 1), (1, 1)])
    with pytest.raises(ExperimentError):
        pl.place(grid, (0, 0), corner='middle')
