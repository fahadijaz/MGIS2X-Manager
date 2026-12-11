"""Compare two .mgis2x projects and print the semantic differences.

Usage (Windows, vendor DLLs available):

    python tools/mgis_diff.py --dll-dir C:\\MGIS\\_dll A.mgis2x B.mgis2x [--tol 0.001] [--no-features]

Exit code: 0 = no differences, 1 = differences, 2 = error.
Both files are opened read-only.
"""
from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('a')
    ap.add_argument('b')
    ap.add_argument('--dll-dir', required=True, help='folder with the MiniGIS vendor DLLs')
    ap.add_argument('--tol', type=float, default=1e-3,
                    help='coordinate tolerance in CRS units (default 0.001 = 1 mm)')
    ap.add_argument('--no-features', action='store_true',
                    help='compare layer metadata only, not every feature')
    args = ap.parse_args(argv)

    from mgis2x_manager.ops.diff import diff_sessions, format_report
    from mgis2x_manager.vendor.reader import open_project

    quiet = lambda *_a, **_k: None  # noqa: E731
    try:
        sa = open_project(args.a, args.dll_dir, quiet)
        sb = open_project(args.b, args.dll_dir, quiet)
    except Exception as ex:
        print(f'Error: {ex}', file=sys.stderr)
        return 2
    diffs = diff_sessions(sa, sb, tol=args.tol, compare_features=not args.no_features)
    print(format_report(diffs, args.a, args.b))
    return 1 if diffs else 0


if __name__ == '__main__':
    sys.exit(main())
