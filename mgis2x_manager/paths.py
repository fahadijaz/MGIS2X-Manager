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


def bundled_runtime_version(root: str):
    """Newest ``Microsoft.NETCore.App`` version inside a bundled runtime, e.g. '8.0.34', or None."""
    base = os.path.join(root, 'shared', 'Microsoft.NETCore.App')
    best = None
    try:
        names = os.listdir(base)
    except OSError:
        return None
    for n in names:
        try:
            key = tuple(int(p) for p in n.split('-')[0].split('.'))
        except ValueError:
            continue
        if os.path.isdir(os.path.join(base, n)) and (best is None or key > best[0]):
            best = (key, n)
    return best[1] if best else None


def write_runtime_config(root: str, folder: str = None):
    """Write a runtimeconfig.json naming the bundled runtime's own version; returns its path or None.

    Without it the loader asks for the newest runtime installed on the PC,
    which the bundled folder may not contain.
    """
    import json
    import tempfile
    ver = bundled_runtime_version(root)
    if ver is None:
        return None
    major, minor = ver.split('.')[:2]
    cfg = {'runtimeOptions': {'tfm': f'net{major}.{minor}',
                              'framework': {'name': 'Microsoft.NETCore.App', 'version': ver}}}
    path = os.path.join(folder or tempfile.mkdtemp(prefix='mgis2x-'), 'mgis2x.runtimeconfig.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f)
    return path
