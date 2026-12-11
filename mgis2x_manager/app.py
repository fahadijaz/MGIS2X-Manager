"""Application entry point: ``python -m mgis2x_manager`` or ``mgis2x-manager``."""
import os

import flet as ft

from . import __version__
from .settings import load_settings, save_settings
from .ui.common import unavailable_card
from .ui.project_view import ProjectView
from .vendor.clr import is_available

# A `_dll` folder at the repository root is the conventional place for the
# MiniGIS vendor DLLs (git-ignored). Used only when no DLL folder is saved.
_REPO_DLL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '_dll')

_THEMES = {'light': ft.ThemeMode.LIGHT, 'dark': ft.ThemeMode.DARK, 'system': ft.ThemeMode.SYSTEM}


async def main(page: ft.Page):
    settings = load_settings()
    if not settings.get('mgis_dll') and os.path.isdir(_REPO_DLL_DIR):
        settings['mgis_dll'] = _REPO_DLL_DIR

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

    ok, why = is_available()
    if not ok:
        page.add(unavailable_card(why))
        return
    view = ProjectView(page, settings, _save)
    page.add(view.build())
    if settings.get('mgis_dll') and settings.get('mgis_proj') and os.path.isfile(settings['mgis_proj']):
        view.subtitle.value = 'Press Open to load the last project.'
        page.update()


def run():
    ft.run(main)


if __name__ == '__main__':
    run()
