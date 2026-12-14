"""Start screen: first-run setup, Open, recent projects."""
from __future__ import annotations

import flet as ft

from ..settings import recent_projects, uses_dlls
from ..vendor.clr import check_dll_dir
from .common import hint, section_title


class HomeView:
    """Callbacks: ``on_open_path(path)``, ``on_pick`` (async click handler),
    ``on_settings()``, ``on_remove(path)``."""

    def __init__(self, theme, settings, on_open_path, on_pick, on_settings, on_remove):
        self.t = theme
        self.settings = settings
        self.on_open_path = on_open_path
        self.on_pick = on_pick
        self.on_settings = on_settings
        self.on_remove = on_remove
        self.rows = []
        self.setup_card = None
        self.btn_open = None
        self.col = ft.Column(spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)
        self.control = ft.Container(self.col, expand=True, padding=ft.Padding.only(top=8))
        self.refresh()

    def _recent_row(self, r):
        t = self.t
        ok = r['exists']
        color = t.text() if ok else t.disabled()
        n = r.get('layers') or 0
        row = ft.Row([
            ft.Icon(ft.Icons.MAP_OUTLINED if ok else ft.Icons.REPORT_GMAILERRORRED, size=18, color=color),
            ft.Column([
                ft.Text(r.get('name') or r['path'], size=13, weight=ft.FontWeight.BOLD, color=color),
                ft.Text(r['path'] if ok else f"File not found: {r['path']}", size=10, color=t.muted(),
                        max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ], spacing=0, tight=True, expand=True),
            ft.Text(f'{n} layers' if n else '', size=11, color=t.muted()),
            ft.Text(r.get('opened', ''), size=11, color=t.muted()),
            ft.IconButton(ft.Icons.CLOSE, icon_size=16, tooltip='Remove from this list (the file is not touched)',
                          on_click=lambda e, p=r['path']: self.on_remove(p)),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        return ft.Container(row, padding=ft.Padding.only(left=10, right=4, top=4, bottom=4), border_radius=6,
                            bgcolor=t.surface(), border=ft.Border.all(1, t.border()),
                            on_click=(lambda e, p=r['path']: self.on_open_path(p)) if ok else None,
                            tooltip='Open this project' if ok else None)

    def refresh(self):
        t = self.t
        # the DLL folder only matters when Settings says to read through the MiniGIS DLLs
        ok, msg = check_dll_dir(self.settings.get('mgis_dll', '')) if uses_dlls(self.settings) else (True, '')
        items = []
        self.setup_card = None
        if not ok:
            self.setup_card = ft.Container(
                padding=14, border_radius=8, border=ft.Border.all(1, t.warn()),
                content=ft.Column([
                    ft.Row([ft.Icon(ft.Icons.WARNING_AMBER, color=t.warn()),
                            ft.Text('Choose the MiniGIS DLL folder', size=14, weight=ft.FontWeight.BOLD,
                                    color=t.text())]),
                    ft.Text('Settings say to read projects through the MiniGIS program files (Modell.dll and the '
                            'DLLs next to it). Choose their folder, or switch to the built-in reader.', size=12,
                            color=t.text()),
                    ft.Text(msg, size=11, color=t.warn()),
                    ft.Button('Open Settings…', icon=ft.Icons.SETTINGS, on_click=lambda e: self.on_settings()),
                ], spacing=8))
            items.append(self.setup_card)
        self.btn_open = ft.Button('Open project…', icon=ft.Icons.FOLDER_OPEN, on_click=self.on_pick, disabled=not ok)
        items.append(ft.Row([self.btn_open, hint('Ctrl+O · projects are opened read-only', t)], spacing=12,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER))
        items.append(section_title('Recent projects', t))
        self.rows = [self._recent_row(r) for r in recent_projects(self.settings)]
        items += self.rows or [hint('Projects you open appear here.', t)]
        self.col.controls = items
