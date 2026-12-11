import os
from datetime import datetime
from html.parser import HTMLParser

from mgis2x_manager.jobs import JobRunner
from mgis2x_manager.model import Column, Feature, Layer, ProjectSession
from mgis2x_manager.ops.groups import assign_groups
from mgis2x_manager.ops.report import ReportOptions, collect, render_html, render_markdown, run_report

NOW = datetime(2026, 12, 12, 9, 0)


def _session():
    s = ProjectSession(name='Season <2026>', path='C:/p/s.mgis2x', map_epsg=25832, layers=[
        Layer(0, 'Vollebekk_ruter', 'Vollebekk_ruter.shp', 'polygon', 2, [Column('Nr'), Column('A|B')], 1),
        Layer(1, 'Vollebekk_AB', 'Vollebekk_AB.shp', 'polyline', 1),
        Layer(2, 'old', 'old', 'empty', 0),
        Layer(3, 'odd', 'odd', 'unknown', 1, first_type='MiniGIS_V2.cNew'),
        Layer(4, 'Vollebekk_AB', 'Vollebekk_AB', 'polyline', 1),
    ])
    s.set_features(0, [Feature('polygon', [(0, 0), (10, 0), (10, 5)]), Feature('polygon', [(20, 0), (30, 0), (30, 5)])])
    s.set_features(1, [Feature('polyline', [(0, 0), (5, 5)])])
    s.set_features(4, [Feature('polyline', [(0, 0), (5, 5)])])
    return s


def test_collect():
    s = _session()
    d = collect(s, assign_groups(s.layers), now=NOW)
    facts = dict(d['facts'])
    assert facts['Layers'] == 5 and facts['Objects'] == 5 and facts['Map EPSG'] == 25832
    assert '2 line' in facts['By type'] and facts['Generated'] == '2026-12-12 09:00'
    row0 = d['layers'][1][0]
    assert row0[:6] == [0, 'Vollebekk_ruter', 'Polygon', 'Plots', 2, 1] and row0[8] == '0.0, 0.0 – 30.0, 5.0'
    att = dict((n, m) for n, m in d['attention'])
    assert att['old'] == 'empty layer (no objects)' and 'cNew' in att['odd']
    assert ('Vollebekk_ruter', '2 objects but 1 attribute rows') in d['attention']
    assert ('Vollebekk_AB', 'name used by more than one layer') in d['attention']
    g = {r[0]: r for r in d['groups'][1]}
    assert g['vollebekk'][1:] == [3, 1, 2, 0, 4]
    assert collect(s, {}, with_extents=False, now=NOW)['layers'][1][0][8] == ''


def test_render_markdown_and_html():
    s = _session()
    d = collect(s, assign_groups(s.layers), now=NOW)
    md = render_markdown(d)
    assert md.startswith('# Project report: Season <2026>') and 'Nr, A\\|B' in md and '## Field groups' in md
    h = render_html(d)
    assert 'Season &lt;2026&gt;' in h and '<script' not in h

    class P(HTMLParser):
        rows = 0

        def handle_starttag(self, tag, attrs):
            self.rows += tag == 'tr'
    p = P()
    p.feed(h)
    assert p.rows == 2 + len(d['groups'][1]) + len(d['layers'][1])
    empty = collect(ProjectSession(name='E'), {}, now=NOW)
    assert 'Nothing found.' in render_markdown(empty) and 'Nothing found.' in render_html(empty)


def test_run_report(tmp_path):
    s = _session()
    r = JobRunner(spawn=lambda fn: fn())
    r.start('Project report', lambda ctx: run_report(s, assign_groups(s.layers), ReportOptions(str(tmp_path), 'md'), ctx, NOW))
    assert r.last_result.status == 'ok', r.last_result.error
    assert os.listdir(tmp_path) == ['Season_2026_report_20261212_0900.md']
    assert len(r.last_result.warnings) == 5
    r.start('Project report', lambda ctx: run_report(s, {}, ReportOptions('', 'pdf'), ctx, NOW))
    assert r.last_result.status == 'failed' and 'Unknown format' in r.last_result.error
