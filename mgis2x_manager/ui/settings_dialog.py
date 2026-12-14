"""Settings dialog: reader, DLL folder, default output folder, theme, field-group rules."""
from __future__ import annotations

import flet as ft

from ..ops.groups import DEFAULT_ROLE_TOKENS, parse_role_tokens, validate_regex
from ..settings import import_flighthub_settings
from ..vendor.clr import check_dll_dir
from .common import close_dialog, hint, pick_file, pick_folder, section_title, show_snack


class SettingsDialog:
    """Edits ``settings`` in place on Save, then calls ``on_saved()``."""

    def __init__(self, page, theme, settings, on_saved):
        self.page = page
        self.t = theme
        self.settings = settings
        self.on_saved = on_saved
        ch = lambda e: self._check()  # noqa: E731
        self.tf_dll = ft.TextField(label='MiniGIS DLL folder', value=settings.get('mgis_dll', ''), dense=True,
                                   expand=True, on_change=ch)
        self.dll_status = ft.Text('', size=11)
        self.dd_reader = ft.Dropdown(label='Read projects with', dense=True, width=360,
                                     value='dll' if settings.get('reader') == 'dll' else 'builtin',
                                     options=[ft.dropdown.Option('builtin', 'Built-in reader (recommended)'),
                                              ft.dropdown.Option('dll', 'MiniGIS program files (DLLs)')])
        self.dd_reader.on_select = ch
        self.tf_out = ft.TextField(label='Default output folder', value=settings.get('default_out_dir', ''),
                                   dense=True, expand=True)
        self.dd_theme = ft.Dropdown(label='Theme', dense=True, width=200, value=settings.get('theme', 'system'),
                                    options=[ft.dropdown.Option('system', 'Follow the system'),
                                             ft.dropdown.Option('light', 'Light'), ft.dropdown.Option('dark', 'Dark')])
        toks = settings.get('group_role_tokens') or DEFAULT_ROLE_TOKENS
        self.tf_tokens = ft.TextField(label='Role words', value=', '.join(toks), dense=True, multiline=True,
                                      min_lines=2, max_lines=4)
        self.tf_regex = ft.TextField(label='Field pattern (optional, regular expression)', dense=True,
                                     value=settings.get('group_regex', ''), on_change=ch,
                                     hint_text=r'e.g. ^(?P<field>[^_]+_\d{4})')
        self.btn_save = ft.Button('Save', icon=ft.Icons.CHECK, on_click=lambda e: self._save())

        async def _pick_dll(e):
            p = await pick_folder(self.tf_dll.value)
            if p:
                self.tf_dll.value = p
                self._check()

        async def _pick_out(e):
            p = await pick_folder(self.tf_out.value)
            if p:
                self.tf_out.value = p
                self._check()

        async def _import_fh(e):
            p = await pick_file(('json',))
            if not p:
                return
            try:
                got = import_flighthub_settings(p)
            except Exception as ex:
                show_snack(page, f'Import failed: {ex}', ft.Colors.RED_700)
                return
            if got.get('mgis_dll'):
                self.tf_dll.value = got['mgis_dll']
            self._check()

        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text('Settings'),
            content=ft.Container(width=640, content=ft.Column([
                section_title('MiniGIS', theme),
                self.dd_reader,
                hint('The built-in reader needs nothing else. The MiniGIS DLLs need their folder and .NET 8, '
                     'and on a PC with a decimal comma they read decimals wrongly (8.25 becomes 825).', theme),
                ft.Row([self.tf_dll, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_dll)]),
                self.dll_status,
                ft.TextButton('Take the folder from FlightHub…', icon=ft.Icons.DOWNLOAD, on_click=_import_fh,
                              tooltip='Reads the DLL folder from a FlightHub settings file (that file is only read)'),
                section_title('Exports', theme),
                ft.Row([self.tf_out, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick_out)]),
                hint('Offered in the export dialogs until a project has a folder of its own.', theme),
                section_title('Appearance', theme),
                self.dd_theme,
                section_title('Field groups', theme),
                hint('Layers of one field share a name apart from these words '
                     '(Vollebekk_2026_ruter and Vollebekk_2026_AB → vollebekk_2026).', theme),
                self.tf_tokens,
                ft.TextButton('Reset to the built-in words', icon=ft.Icons.RESTART_ALT,
                              on_click=lambda e: self._reset_tokens()),
                self.tf_regex,
                hint('If set and it matches a layer name, its "field" group is the field. '
                     'Other layers fall back to the role words.', theme),
            ], spacing=8, tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton('Cancel', on_click=lambda e: close_dialog(page)), self.btn_save])
        self._check()

    def _reset_tokens(self):
        self.tf_tokens.value = ', '.join(DEFAULT_ROLE_TOKENS)
        self._check()

    def _check(self):
        ok, msg = check_dll_dir((self.tf_dll.value or '').strip())
        need = self.dd_reader.value == 'dll'
        self.dll_status.value = msg if need else 'Not needed with the built-in reader.'
        self.dll_status.color = self.t.ok() if ok or not need else self.t.warn()
        err = validate_regex(self.tf_regex.value or '')
        self.tf_regex.error_text = err or None
        self.btn_save.disabled = bool(err)
        try:
            self.page.update()
        except Exception:
            pass

    def _save(self):
        if validate_regex(self.tf_regex.value or ''):
            return
        s = self.settings
        s['mgis_dll'] = (self.tf_dll.value or '').strip()
        s['reader'] = 'dll' if self.dd_reader.value == 'dll' else 'builtin'
        s['default_out_dir'] = (self.tf_out.value or '').strip()
        s['theme'] = self.dd_theme.value or 'system'
        toks = parse_role_tokens(self.tf_tokens.value)
        s['group_role_tokens'] = None if toks == DEFAULT_ROLE_TOKENS else list(toks)
        s['group_regex'] = (self.tf_regex.value or '').strip()
        close_dialog(self.page)
        self.on_saved()

    def open(self):
        self.page.show_dialog(self.dialog)
