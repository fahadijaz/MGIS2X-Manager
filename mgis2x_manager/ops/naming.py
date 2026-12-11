"""File and layer naming helpers."""
from __future__ import annotations

import os
import re
from datetime import datetime


def safe_name(name: str) -> str:
    """Replace Windows-illegal filename characters ``<>:"/\\|?*`` with ``_``.

    Returns the stripped result; empty when the input was empty.
    """
    for c in '<>:"/\\|?*':
        name = name.replace(c, '_')
    return name.strip()


def strip_shp_extension(name: str) -> str:
    """Remove a trailing ``.shp`` (any case).

    pyshp's Writer appends .shp itself, so a layer named ``x.shp`` would
    otherwise become ``x.shp.shp``.
    """
    if name.lower().endswith('.shp'):
        return name[:-4]
    return name


def layer_base_name(raw_name) -> str:
    """Output base name for a raw layer filename: safe, without ``.shp``."""
    return strip_shp_extension(safe_name(str(raw_name)))


def is_under_onedrive(path: str) -> bool:
    """True when ``path`` resolves inside a OneDrive sync root.

    Writes under OneDrive can fail or be truncated. Checks the OneDrive*
    environment variables Windows sets, plus a path segment starting with
    'OneDrive' as a fallback.
    """
    if not path:
        return False
    try:
        full = os.path.normcase(os.path.abspath(path))
    except Exception:
        return False
    for var in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        root = os.environ.get(var)
        if root:
            r = os.path.normcase(os.path.abspath(root))
            if full == r or full.startswith(r + os.sep):
                return True
    parts = full.replace('\\', '/').split('/')
    return any(p.lower().startswith('onedrive') for p in parts)


TEMPLATE_TOKENS = ('project', 'layer', 'field', 'date', 'time', 'n')


def _token_value(v) -> str:
    """Filename-safe token value: illegal characters and whitespace to '_'."""
    return re.sub(r'\s+', '_', safe_name(str(v)))


def render_template(template: str, now: datetime = None, **values) -> str:
    """Fill ``{project}``, ``{layer}``, ``{field}``, ``{date}`` (YYYYMMDD),
    ``{time}`` (HHMM) and ``{n}`` in a filename template.

    Unknown tokens are left as written; the result is filename-safe, with
    no repeated or trailing underscores.
    """
    now = now or datetime.now()
    vals = {'date': now.strftime('%Y%m%d'), 'time': now.strftime('%H%M')}
    vals.update({k: v for k, v in values.items() if v is not None})

    def sub(m):
        k = m.group(1)
        return _token_value(vals[k]) if k in vals else m.group(0)

    out = re.sub(r'\{(\w+)\}', sub, template or '')
    out = safe_name(out)
    out = re.sub(r'_+', '_', out).strip('_ .')
    return out or 'export'


def unique_stem(stem: str, used: set) -> str:
    """``stem``, or ``stem_2``, ``stem_3``... if already in ``used`` (case-insensitive). Adds the result to ``used``."""
    cand, n = stem, 2
    while cand.lower() in used:
        cand = f'{stem}_{n}'
        n += 1
    used.add(cand.lower())
    return cand
