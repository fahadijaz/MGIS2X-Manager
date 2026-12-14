# Development

**Start here.**

## What this is

MGIS2X Manager is a Windows desktop app (Python, Flet) for MiniGIS V2 projects (`.mgis2x`). It reads projects through the vendor .NET assemblies via pythonnet and exports layers to Shapefile and GeoJSON; v0.2 adds a layer browser, KML export for Google My Maps, bulk rename and project rebuild. The current development brief is `docs/SPEC_v0.2.md` (temporary; deleted once v0.2 is implemented).

## Set up and run

Windows, Python 3.12+, .NET runtime 8 (`winget install Microsoft.DotNet.Runtime.8`).

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
mgis2x-manager
```

The MiniGIS vendor DLLs are proprietary and never committed. Put them in `_dll\` at the repository root (git-ignored, picked up automatically) or choose a folder in the app.

## Test

```bat
python -m pytest
```

Everything must pass. The backend tests use plain-Python stand-ins for the MiniGIS .NET objects (`tests/fakes.py`), so they also run on Linux; tests that need pyshp, pyproj or Flet skip when those are missing. GitHub Actions runs the full suite on Windows on every push and pull request. Nothing in the suite needs the vendor DLLs.

Real-data checks (vendor DLLs, real projects, MiniGIS, Google My Maps) are done by the operator on their machine. Each change that needs one ends with a short checklist for them.

## Conventions

- **No personal names** in code, docs, commits or pull requests. Say "the user" or "the operator".
- **FlightHub is read-only.** Its code may be read for reference; nothing is ever written to it.
- **Never commit** vendor DLLs, `.mgis2x` projects or other real data.
- **Never overwrite a source `.mgis2x`.** Writes are Save As to a new file, verified by reloading.
- Backends (`model`, `vendor`, `formats`, `ops`, `jobs`) import nothing from Flet, so their tests run anywhere. Only `ui/` and `app.py` import Flet.
- UI tests (`tests/test_ui.py`) build the real Flet controls against a stub page with synchronous jobs and fake projects; they run where Flet is installed (Windows CI). Views take a `loader` and a `runner` so tests never need .NET.
- Theme colours are fixed when controls are built, so a theme or settings change calls `ProjectView._rebuild()`, which builds the controls again and refills them; project, selection, sort and log are kept. New state that must survive a theme change belongs on the view object, not in a control.
- Flet events carry no modifier keys for clicks, so shift-click range selection is not possible; the browser has a **Select range** button instead.
- `cli.py` must never import Flet (a test checks this), so the command line works on machines without the UI packages. Put anything both the app and the command line need in the backends, not in `ui/`.
- Flet is pinned to 1.0.3 because its API changes between releases.
- Extend `tests/fakes.py` rather than mocking .NET objects ad hoc.
- Every change is recorded and committed with `python .patchpilot/kit/patchpilot_record.py`; see `.patchpilot/AGENT_WORKFLOW.md` (`.patchpilot/QUICK.md` for a routine commit). Preview first, list the change's files in the record, and commit with `--test-cmd "python -m pytest -q"` so the test result is measured. The version in `pyproject.toml`, `CHANGELOG.md`, `docs/history/` and `docs/decisions/` are written by that tool, never by hand. The app reads its version from package metadata.

## Portable build

`packaging/mgis2x.spec` builds `dist/MGIS2X-Manager/` with PyInstaller; the workflow then adds a .NET runtime in `dotnet/` and zips the folder. Three things make it self-contained, each learned from a failed build:

- The UI toolkit downloads its window program on first start unless `flet-windows.zip` sits in `flet_desktop/app/`; the workflow downloads that file (same version as the installed package) before building.
- The CLR loader asks for the newest runtime installed on the PC; `paths.write_runtime_config` writes a runtimeconfig naming the bundled runtime's own version and `vendor/clr.py` passes it with `dotnet_root`.
- `__version__` comes from package metadata, so the spec copies the metadata of `mgis2x-manager`.

The workflow's smoke test fails the build if `doctor` is not ready, if the CLR was not loaded from the bundled folder, or if the window process came from a download. Build locally with `pip install pyinstaller` and `pyinstaller --noconfirm packaging/mgis2x.spec` (then add a runtime yourself to test without .NET).

## Things that bit earlier developers

- pythonnet's `load('coreclr')` may run only once per process; `vendor/clr.py` caches the result and the first error.
- With .NET 6 and 8 both installed, the CLR picks 6 unless `DOTNET_ROLL_FORWARD=LatestMajor` is set; the vendor DLLs need 7+. `vendor/clr.py` sets it at import.
- MiniGIS has no object-count API: layers are enumerated with `GetObject(i)` until it returns null or raises (capped at 200,000).
- Attribute rows are paired with objects by position. Whether that is how MiniGIS links them is a Phase 0 question; a warning is logged when the counts differ.
- DBF field names are limited to 10 characters; clashes get a numeric suffix.

## Two readers

`vendor/reader.py` (MiniGIS DLLs through .NET) and `formats/mgis2x_native.py` (direct) must give the same `ProjectSession`. `tests/mgis_builder.py` builds a project once as file bytes and as stand-in vendor objects, and `test_native_reader.py` checks the two readers agree on it. On real projects the operator runs `mgis2x-manager check-reader`. The app window still uses the DLL reader; it switches once the operator confirms no differences.

## Read next

1. `docs/status.md`: where things stand
1. `docs/VENDOR_API.md`: the file format and what the inspection found
2. `docs/architecture.md`: how it is built
3. `docs/decisions/`: why, in number order
4. `docs/history/`: what changed, in number order
