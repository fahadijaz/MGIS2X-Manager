# PyInstaller spec for the portable (no-Python) build.
# Build:  pyinstaller --noconfirm packaging/mgis2x.spec
# Result: dist/MGIS2X-Manager/ with MGIS2X-Manager.exe (window) and
#         mgis2x-cli.exe (command line). The build workflow then adds a
#         .NET runtime in dist/MGIS2X-Manager/dotnet/.
import os

from PyInstaller.utils.hooks import collect_all, copy_metadata

HERE = os.path.abspath(SPECPATH)
ROOT = os.path.dirname(HERE)

datas, binaries, hidden = [], [], []
for pkg in ('flet', 'flet_desktop', 'pythonnet', 'clr_loader', 'pyproj', 'shapefile'):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d
    binaries += b
    hidden += h
for dist in ('mgis2x-manager', 'flet', 'flet-desktop'):
    try:
        datas += copy_metadata(dist)
    except Exception:
        pass
datas += [(os.path.join(HERE, 'README-portable.txt'), '.')]

common = dict(pathex=[ROOT], binaries=binaries, datas=datas, hiddenimports=hidden, noarchive=False)
a_gui = Analysis([os.path.join(HERE, 'gui_main.py')], **common)
a_cli = Analysis([os.path.join(HERE, 'cli_main.py')], **common)

gui = EXE(PYZ(a_gui.pure), a_gui.scripts, [], exclude_binaries=True, name='MGIS2X-Manager',
          console=False, upx=False)
cli = EXE(PYZ(a_cli.pure), a_cli.scripts, [], exclude_binaries=True, name='mgis2x-cli',
          console=True, upx=False)
COLLECT(gui, cli, a_gui.binaries, a_gui.datas, a_cli.binaries, a_cli.datas, name='MGIS2X-Manager', upx=False)
