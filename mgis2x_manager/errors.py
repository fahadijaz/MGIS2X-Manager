"""Shared exceptions and constants. No imports beyond the standard library."""

INSTALL_HINT = 'pip install -e .'


class MGISUnavailableError(RuntimeError):
    """Raised when the MGIS pipeline cannot run in this environment.

    Causes: pythonnet missing, CLR cannot load (no .NET runtime), pyshp or
    pyproj missing. The message includes the fix where applicable.
    """
