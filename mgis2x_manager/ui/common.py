"""Theme colours, small widgets and dialogs shared by the views."""
from __future__ import annotations

import os
import subprocess
import sys

import flet as ft

TYPE_ICONS = {
    'polygon': ft.Icons.PENTAGON_OUTLINED,
    'polyline': ft.Icons.TIMELINE,
    'point': ft.Icons.PLACE_OUTLINED,
    'label': ft.Icons.LABEL_OUTLINE,
    'empty': ft.Icons.CHECK_BOX_OUTLINE_BLANK,
    'unknown': ft.Icons.HELP_OUTLINE,
}
TYPE_LABELS = {'polygon': 'Polygon', 'polyline': 'Line', 'point': 'Point', 'label': 'Label',
               'empty': 'Empty', 'unknown': 'Unknown'}


class Theme:
    """Colours that follow the page's light/dark mode. No hex at render sites."""

    def __init__(self, page):
        self.page = page

    @property
    def dark(self) -> bool:
        tm = getattr(self.page, 'theme_mode', None)
        if tm == ft.ThemeMode.DARK:
            return True
        if tm == ft.ThemeMode.SYSTEM:
            try:
                return self.page.platform_brightness == ft.Brightness.DARK
            except Exception:
                return False
        return False

    def muted(self):
        return ft.Colors.GREY_500 if self.dark else ft.Colors.GREY_700

    def border(self):
        return ft.Colors.GREY_800 if self.dark else ft.Colors.GREY_300

    def surface(self):
        return (ft.Colors.with_opacity(0.04, ft.Colors.WHITE) if self.dark
                else ft.Colors.with_opacity(0.02, ft.Colors.BLACK))

    def selected(self):
        return (ft.Colors.with_opacity(0.18, ft.Colors.BLUE_300) if self.dark
                else ft.Colors.with_opacity(0.12, ft.Colors.BLUE_700))

    def group_bg(self):
        return (ft.Colors.with_opacity(0.08, ft.Colors.WHITE) if self.dark
                else ft.Colors.with_opacity(0.05, ft.Colors.BLACK))

    def accent(self):
        return ft.Colors.BLUE_300 if self.dark else ft.Colors.BLUE_800

    def error(self):
        return ft.Colors.RED_400 if self.dark else ft.Colors.RED_800

    def ok(self):
        return ft.Colors.GREEN_400 if self.dark else ft.Colors.GREEN_800

    def warn(self):
        return ft.Colors.AMBER_400 if self.dark else ft.Colors.AMBER_900

    def text(self):
        return ft.Colors.GREY_200 if self.dark else ft.Colors.GREY_900

    def disabled(self):
        return ft.Colors.GREY_600 if self.dark else ft.Colors.GREY_500


def hint(text: str, theme: Theme, size: int = 10):
    return ft.Text(text, size=size, italic=True, color=theme.muted())


def section_title(text: str, theme: Theme):
    return ft.Text(text, size=12, weight=ft.FontWeight.BOLD, color=theme.text())


def int_or_none(value) -> tuple:
    """Parse a whole number field. Returns (value or None, error text or '')."""
    v = (value or '').strip()
    if not v:
        return None, ''
    try:
        return int(v), ''
    except ValueError:
        return None, 'Whole number'


def open_folder(path: str) -> None:
    """Open a folder in the system file browser (best effort)."""
    if not path or not os.path.isdir(path):
        return
    try:
        if sys.platform.startswith('win'):
            os.startfile(path)  # noqa: S606 - opens Explorer on a folder the user chose
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
    except Exception:
        pass


def show_snack(page, message: str, color=None):
    try:
        page.show_dialog(ft.SnackBar(ft.Text(message), bgcolor=color or ft.Colors.GREY_700))
    except Exception:
        pass


def close_dialog(page):
    try:
        page.pop_dialog()
    except Exception:
        pass


def unavailable_card(reason: str):
    """Shown instead of the app when pythonnet, pyshp, pyproj or .NET is missing."""
    return ft.Column([
        ft.Text('MGIS2X Manager', size=24, weight=ft.FontWeight.BOLD),
        ft.Container(padding=20, border_radius=8, bgcolor=ft.Colors.AMBER_100, content=ft.Column([
            ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=ft.Colors.AMBER_800),
                    ft.Text('MiniGIS support is not available', size=14, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.AMBER_900)]),
            ft.Text(reason, size=12, selectable=True, color=ft.Colors.BLACK),
            ft.Text('Fix:\n'
                    '  1. pip install --upgrade --upgrade-strategy eager -e .\n'
                    '  2. winget install Microsoft.DotNet.Runtime.8\n'
                    '  3. Restart MGIS2X Manager\n'
                    'Windows + .NET 7 or newer is required. See docs/TROUBLESHOOTING.md.',
                    size=11, selectable=True, color=ft.Colors.BLACK),
        ], spacing=6))], scroll=ft.ScrollMode.ADAPTIVE, expand=True)


async def pick_folder(initial: str = ''):
    try:
        return await ft.FilePicker().get_directory_path(initial_directory=initial or None)
    except Exception:
        return None


async def pick_file(extensions):
    try:
        fs = await ft.FilePicker().pick_files(allowed_extensions=list(extensions), allow_multiple=False)
        return fs[0].path if fs else None
    except Exception:
        return None
