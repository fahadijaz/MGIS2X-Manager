"""Where the program lives on disk (source tree or packaged folder)."""
from __future__ import annotations

import os
import sys


def is_frozen() -> bool:
    """True in the packaged (no-Python) build."""
    return bool(getattr(sys, 'frozen', False))


def app_dir() -> str:
    """Folder of the packaged program, or the repository root when run from source."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_dll_dir() -> str:
    """``_dll`` next to the program if it exists (the conventional place for the vendor DLLs), else ''."""
    d = os.path.join(app_dir(), '_dll')
    return d if os.path.isdir(d) else ''


def bundled_dotnet_root(base: str = None):
    """The .NET runtime shipped next to the program (``dotnet/``), or None.

    The packaged build carries its own runtime so the PC needs none installed.
    """
    d = os.path.join(base or app_dir(), 'dotnet')
    if os.path.isdir(os.path.join(d, 'host', 'fxr')):
        return d
    return None
