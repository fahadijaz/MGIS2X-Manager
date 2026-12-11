"""UI smoke test: builds the full page against real Flet (skipped if Flet
is not installed). Catches constructor/keyword errors after Flet changes."""
import pytest

ft = pytest.importorskip('flet')

from mgis2x_manager import page as pg


class _StubPage:
    theme_mode = ft.ThemeMode.LIGHT
    platform_brightness = None

    def update(self):
        pass

    def run_thread(self, fn, *a):
        fn(*a)

    def show_dialog(self, d):
        pass


def test_full_page_builds(monkeypatch):
    monkeypatch.setattr(pg, 'is_available', lambda: (True, ''))
    p = pg.MGISPage(_StubPage(), {'mgis_dll': 'C:/dll'}, None)
    ctrl = p.build()
    assert isinstance(ctrl, ft.Column)
    assert p.tf_dll.value == 'C:/dll'
    assert p.tf_prj.disabled  # auto .prj on by default


def test_unavailable_page_builds(monkeypatch):
    monkeypatch.setattr(pg, 'is_available', lambda: (False, 'pythonnet not installed'))
    assert isinstance(pg.MGISPage(_StubPage(), {}, None).build(), ft.Column)


def test_filters_and_preview(monkeypatch):
    from fakes import Project, Layer, Point, Line
    from mgis2x_manager.export import scan_layers
    monkeypatch.setattr(pg, 'is_available', lambda: (True, ''))
    p = pg.MGISPage(_StubPage(), {}, None)
    p.build()
    p._scan = scan_layers(Project([Layer('gcp', [Point(0, 0)]), Layer('road', [Line([(0, 0), (1, 1)])])]))
    p.cb_ln.value = False
    p._do_preview()
    marks = [r.cells[0].content.value for r in p.table.rows]
    assert marks == ['✓', '']
