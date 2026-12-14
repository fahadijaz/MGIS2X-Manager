"""Application entry point: ``python -m mgis2x_manager`` or ``mgis2x-manager``."""
import flet as ft

from . import __version__
from .paths import default_dll_dir
from .settings import load_settings, save_settings, uses_dlls
from .ui.project_view import ProjectView
from .vendor.clr import is_available

_THEMES = {'light': ft.ThemeMode.LIGHT, 'dark': ft.ThemeMode.DARK, 'system': ft.ThemeMode.SYSTEM}


async def main(page: ft.Page):
    settings = load_settings()
    if not settings.get('mgis_dll') and default_dll_dir():
        settings['mgis_dll'] = default_dll_dir()  # `_dll` next to the program

    page.title = 'MGIS2X Manager ' + __version__
    page.window.width = 1440
    page.window.height = 900
    for attr, val in (('min_width', 1000), ('min_height', 700)):
        try:
            setattr(page.window, attr, val)
        except Exception:
            pass
    page.padding = 12
    page.theme_mode = _THEMES.get(settings.get('theme', 'system'), ft.ThemeMode.SYSTEM)

    def _save(s):
        try:
            save_settings(s)
        except Exception as ex:
            print('Warning: could not save settings: ' + str(ex))

    if uses_dlls(settings):  # the built-in reader needs neither .NET nor the DLLs
        ok, why = is_available()
        if not ok:
            settings['reader'] = 'builtin'
            print('MiniGIS DLL support is not available (' + why + '); using the built-in reader.')
    view = ProjectView(page, settings, _save)
    page.add(view.build())


def run():
    ft.run(main)


if __name__ == '__main__':
    run()
