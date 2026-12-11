"""Project report dialog."""
from __future__ import annotations

import flet as ft

from ..ops.naming import is_under_onedrive
from ..ops.report import ReportOptions
from .common import close_dialog, hint, pick_folder


class ReportDialog:
    """``on_run(opts, remembered)`` starts the job."""

    def __init__(self, page, theme, n_layers, last: dict, on_run):
        self.page = page
        self.on_run = on_run
        last = last or {}
        ch = lambda e: self._update()  # noqa: E731
        self.dd_fmt = ft.Dropdown(label='Format', dense=True, width=300, value=last.get('fmt', 'html'),
                                  options=[ft.dropdown.Option('html', 'HTML (opens in a browser, prints well)'),
                                           ft.dropdown.Option('md', 'Markdown (plain text)')])
        self.dd_fmt.on_select = ch
        self.tf_dir = ft.TextField(label='Output folder', value=last.get('out_dir', ''), dense=True, expand=True,
                                   on_change=ch)
        self.cb_extents = ft.Checkbox(label='Include each layer\'s extent', value=last.get('with_extents', True))
        self.msg = ft.Text('', size=11, color=theme.warn())
        self.btn_run = ft.Button('Write report', icon=ft.Icons.PLAY_ARROW, on_click=lambda e: self._run())

        async def _pick(e):
            p = await pick_folder(self.tf_dir.value)
            if p:
                self.tf_dir.value = p
                self._update()

        self.dialog = ft.AlertDialog(
            modal=True, title=ft.Text('Project report'),
            content=ft.Container(width=560, content=ft.Column([
                ft.Text(f'One file listing all {n_layers} layers with type, role, object and attribute counts, '
                        f'the field groups, and anything that needs attention (empty or unsupported layers, '
                        f'object/row mismatches, repeated names).', size=12),
                self.dd_fmt,
                ft.Row([self.tf_dir, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=_pick)]),
                self.cb_extents,
                self.msg,
                hint('The file name carries the project name and a timestamp.', theme),
            ], spacing=10, tight=True)),
            actions=[ft.TextButton('Cancel', on_click=lambda e: close_dialog(page)), self.btn_run])
        self._update()

    def options(self) -> ReportOptions:
        return ReportOptions(out_dir=(self.tf_dir.value or '').strip(), fmt=self.dd_fmt.value or 'html',
                             with_extents=bool(self.cb_extents.value))

    def _update(self):
        opts = self.options()
        errs = opts.validate()
        self.btn_run.disabled = bool(errs)
        self.msg.value = errs[0] if errs else (
            'This folder is under OneDrive; a local folder is safer.' if is_under_onedrive(opts.out_dir) else '')
        try:
            self.page.update()
        except Exception:
            pass

    def _run(self):
        opts = self.options()
        if opts.validate():
            return
        close_dialog(self.page)
        self.on_run(opts, {'fmt': opts.fmt, 'out_dir': opts.out_dir, 'with_extents': opts.with_extents})

    def open(self):
        self.page.show_dialog(self.dialog)
