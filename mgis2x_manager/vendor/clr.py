"""CLR start-up and vendor DLL loading (pythonnet).

Nothing here runs at import except the DOTNET_ROLL_FORWARD default, so the
package imports cleanly on machines without .NET.
"""
from __future__ import annotations

import os
import sys
from typing import Callable, Optional

from ..errors import INSTALL_HINT, MGISUnavailableError
from ..paths import bundled_dotnet_root, write_runtime_config

# Force CLR to pick the highest installed .NET runtime (7+ required;
# 8.0.x tested). Without this, a machine with both .NET 6 and 8 picks 6,
# which lacks the System.Runtime.CompilerServices.Unsafe type-forward that
# Modell.dll and protobuf-net.Core.dll require. setdefault so an explicit
# override is preserved.
os.environ.setdefault('DOTNET_ROLL_FORWARD', 'LatestMajor')

# The packaged build ships its own .NET runtime next to the program; use it
# so the PC needs no .NET installed. Must be set before the CLR loads.
_BUNDLED_DOTNET = bundled_dotnet_root()
if _BUNDLED_DOTNET:
    os.environ['DOTNET_ROOT'] = _BUNDLED_DOTNET

try:
    from pythonnet import load as _pn_load
    _PN_AVAILABLE = True
except ImportError:
    _pn_load = None
    _PN_AVAILABLE = False

# pythonnet's load('coreclr') may be called only once per process.
_DOTNET_LOADED = False
_DOTNET_ERROR: Optional[str] = None


def _ensure_dotnet() -> None:
    """Load the CLR on first use; raise MGISUnavailableError on failure.

    Idempotent. The first call performs the load; subsequent calls are a
    bool check. If the load failed previously, the cached error is
    re-raised so the caller always sees the original reason, not a
    downstream symptom.

    Raises
    ------
    MGISUnavailableError
        When pythonnet is not installed, or the CLR cannot be loaded.
    """
    global _DOTNET_LOADED, _DOTNET_ERROR
    if _DOTNET_LOADED:
        return
    if _DOTNET_ERROR is not None:
        raise MGISUnavailableError(_DOTNET_ERROR)
    if not _PN_AVAILABLE or _pn_load is None:
        _DOTNET_ERROR = (
            'pythonnet not installed. Install via: ' + INSTALL_HINT)
        raise MGISUnavailableError(_DOTNET_ERROR)
    try:
        # CoreCLR is the modern .NET runtime. The operator's environments
        # all have CoreCLR 6 or newer; netfx fallback would require a code
        # change and is not worth the complexity until a machine needs it.
        cfg = write_runtime_config(_BUNDLED_DOTNET) if _BUNDLED_DOTNET else None
        if cfg:
            # packaged build: load exactly the runtime shipped with the program
            _pn_load('coreclr', runtime_config=cfg, dotnet_root=_BUNDLED_DOTNET)
        else:
            _pn_load('coreclr')
        _DOTNET_LOADED = True
    except Exception as _ex:
        _DOTNET_ERROR = (
            'CLR could not be loaded: ' + str(_ex) +
            '. Install .NET runtime 7 or newer (8.0.x tested) via '
            '"winget install Microsoft.DotNet.Runtime.8" or from '
            'https://dotnet.microsoft.com/download')
        raise MGISUnavailableError(_DOTNET_ERROR)


def load_all_dlls(dll_dir: str,
                  log: Callable[[str, bool], None]) -> tuple:
    """Load every .dll in a folder into the CLR AppDomain.

    The folder is also appended to PATH; .NET native dependency
    resolution reads PATH when probing for side-by-side assemblies and
    native binaries alongside managed ones.

    Parameters
    ----------
    dll_dir : str
        Folder containing MiniGIS and protobuf-net .dll files.
    log : Callable[[str, bool], None]

    Returns
    -------
    tuple[int, list[tuple[str, str]]]
        (loaded_count, failed) where failed is a list of
        (filename, error_string) entries.

    Raises
    ------
    MGISUnavailableError
        When .NET is not available.
    """
    _ensure_dotnet()
    import clr

    if dll_dir not in sys.path:
        sys.path.append(dll_dir)
    os.environ['PATH'] = os.environ.get('PATH', '') + os.pathsep + dll_dir

    loaded = 0
    failed = []
    for f in os.listdir(dll_dir):
        if f.lower().endswith('.dll'):
            try:
                clr.AddReference(os.path.join(dll_dir, f))
                loaded += 1
            except Exception as e:
                failed.append((f, str(e)))

    log(f'[OK] Loaded DLLs: {loaded}')
    log(f'[WARN] Failed DLLs: {len(failed)}')
    if failed:
        for f, _ in failed[:15]:
            log(f'   FAILED: {f}', is_error=True)

    return loaded, failed


def get_assembly(name: str,
                 log: Callable[[str, bool], None]):
    """Return a loaded .NET assembly by simple name, or None.

    Iterates the current AppDomain's assemblies. Not every assembly is
    enumerable on all runtimes (some are dynamic), so a None return is
    not an error by itself.

    Parameters
    ----------
    name : str
        Simple name (e.g. 'Modell', 'protobuf-net'). Matched
        case-insensitively.
    log : Callable[[str, bool], None]
    """
    _ensure_dotnet()
    import System

    for asm in System.AppDomain.CurrentDomain.GetAssemblies():
        if asm.GetName().Name.lower() == name.lower():
            log(f'[OK] Found assembly: {asm.FullName}')
            return asm
    return None


def runtime_directory() -> str:
    """Folder of the loaded .NET runtime ('' when the CLR is not loaded)."""
    if not _DOTNET_LOADED:
        return ''
    try:
        from System.Runtime.InteropServices import RuntimeEnvironment
        return str(RuntimeEnvironment.GetRuntimeDirectory())
    except Exception:
        return ''


def check_dll_dir(path: str) -> tuple:
    """Does ``path`` look like the MiniGIS DLL folder? Returns (ok, message).

    Only looks at file names (needs Modell.dll); loads nothing.
    """
    if not path:
        return (False, 'No folder chosen yet.')
    if not os.path.isdir(path):
        return (False, 'Folder not found.')
    names = [n for n in os.listdir(path) if n.lower().endswith('.dll')]
    if not any(n.lower() == 'modell.dll' for n in names):
        return (False, f'No Modell.dll in this folder ({len(names)} DLLs found).')
    return (True, f'{len(names)} DLLs, including Modell.dll.')


def is_available() -> tuple:
    """Report whether the full pipeline can run in this environment.

    Returns
    -------
    tuple[bool, str]
        (available, reason). Reason is empty when available, otherwise a
        one-line fix instruction.
    """
    from ..formats.shp import SHP_AVAILABLE
    from ..formats.crs import PYPROJ_AVAILABLE
    if not _PN_AVAILABLE:
        return (False, 'pythonnet not installed. Install via: ' + INSTALL_HINT)
    if not SHP_AVAILABLE:
        return (False, 'pyshp not installed. Install via: ' + INSTALL_HINT)
    if not PYPROJ_AVAILABLE:
        return (False, 'pyproj not installed. Install via: ' + INSTALL_HINT)
    try:
        _ensure_dotnet()
    except MGISUnavailableError as _ex:
        return (False, str(_ex))
    return (True, '')
