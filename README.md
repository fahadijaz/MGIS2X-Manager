# MGIS2X Manager

Desktop tool that exports MiniGIS V2 project layers (`.mgis2x`) to ESRI Shapefile and/or GeoJSON.

It is the MGIS Export page from FlightHub, lifted out into its own app. The export pipeline is the same, a few FlightHub defects are fixed (see [Differences from FlightHub](#differences-from-flighthub)), and the UI is the same Flet layout.

## Requirements

- Windows (the MiniGIS vendor DLLs are .NET assemblies)
- Python 3.12 or newer
- .NET runtime 7 or newer, 8.x tested: `winget install Microsoft.DotNet.Runtime.8`
  .NET 6 alone does **not** work: `Modell.dll` and `protobuf-net.Core.dll` need the `System.Runtime.CompilerServices.Unsafe` type-forward added in .NET 7. The app sets `DOTNET_ROLL_FORWARD=LatestMajor`, so .NET 8 is picked even when .NET 6 is also installed.
- The MiniGIS vendor DLLs (`Modell.dll`, `protobuf-net.dll`, `protobuf-net.Core.dll`, `GeoAPI.*`, `NetTopologySuite.*`, `gdal_csharp`, `ogr_csharp`, `osr_csharp`, ...). They are proprietary and are **not** in this repository.

## Install

```bat
git clone <repository URL> MGIS2X-Manager
cd MGIS2X-Manager
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

Put the vendor DLLs in a `_dll` folder at the repository root (git-ignored, picked up automatically), or point the app at any folder that holds them.

## Run

```bat
mgis2x-manager
```

or `python -m mgis2x_manager`.

## Use

1. **Project:** choose the DLL folder and the `.mgis2x` file, then **Load Project** and **Scan Geometry**. The project file is opened read-only with shared access, so it can stay open in MiniGIS. Already set up in FlightHub? **Import paths from FlightHub…** copies the four MGIS paths from its `uav_app_settings.json` (that file is only read).
2. **Outputs:** tick SHP and/or GeoJSON and pick a folder for each. Avoid OneDrive folders; the app warns if you pick one.
3. **Options / Filters:** geometry types, SRC/DST EPSG (leave DST blank for no reprojection), split by geometry type, only layers with DB rows, object-count limits (strictly more than / fewer than), name substring.
4. **Layers:** **Preview selection** marks the layers the current settings will export.
5. **Run Export.** Cancel stops after the layer in progress.

One `.shp` set or one `.geojson` per layer, named after the layer. Each feature carries the layer's attribute-table row plus a `_label` field with the MiniGIS label text.

Settings are saved to `%APPDATA%\MGIS2X-Manager\settings.json`. Set `MGIS2X_SETTINGS` to use another file.

## Differences from FlightHub

| | FlightHub | MGIS2X Manager |
|---|---|---|
| Progress bars | Mixed 0–1 and 0–100 scales, so the bars sat at full | Correct |
| `.prj` / GeoJSON `crs` after reprojection | Still labelled 25832 | Follow the output EPSG (the `.prj` can still be overridden by hand) |
| DBF names clashing after the 10-character limit | Collided | Numeric suffix (`Behandling`, `Behandlin1`), logged |
| Int16 / Byte / unsigned / Decimal columns | Written as text | Numeric |
| Object count ≠ DB row count | Silent | Warning (attributes are paired by position) |
| Output under OneDrive | Not checked | Warning |
| Header | Scrolls away | Stays fixed |
| Layer overview | Summary line only | Table with filter preview |
| "Unknown" / "Empty" geometry checkboxes | Present (such layers always fail or are skipped) | Removed; still counted in the scan summary |

Everything else (how layers are read, filter rules, coordinate transform, field types for Int32/Int64/Double, `_label`, file naming) matches FlightHub.

## Troubleshooting

- **"CLR could not be loaded" or an unsupported-type error on load:** install the .NET 8 runtime (see Requirements).
- **"Failed DLLs: N" in the log:** some native or unrelated DLLs in the folder can't be loaded as .NET assemblies. That is harmless as long as the project then loads.
- **Export fails or files are truncated:** the output folder is probably under OneDrive. Use a local folder such as `C:\MGIS\exports`.
- **`WARNING: Ignoring invalid distribution ~ythonnet`:** an interrupted pip install left `~*` folders in `site-packages`. Delete every `~*` folder there (both the package and its `.dist-info`), then retry. Don't uninstall pythonnet to fix this.

## Development

```bat
pip install -e ".[dev]"
python -m pytest
```

The backend tests use plain-Python stand-ins for the MiniGIS .NET objects (`tests/fakes.py`), so they run on any OS without .NET or the DLLs. CI runs the full suite on Windows.

Layout:

- `mgis2x_manager/model.py`: neutral layer model (`Feature`, `Column`, `Layer`, `ProjectSession`). No .NET, no UI.
- `mgis2x_manager/vendor/`: `clr.py` (CLR start-up, DLL loading), `reader.py` (MiniGIS project to the neutral model).
- `mgis2x_manager/formats/`: SHP and GeoJSON writers, CRS helpers.
- `mgis2x_manager/ops/`: naming, filters, semantic diff.
- `mgis2x_manager/jobs.py`: background job runner (progress, cancel, summary).
- `mgis2x_manager/export.py`: v0.1 API kept as a thin facade over the modules above.
- `mgis2x_manager/page.py`, `app.py`, `settings.py`: Flet UI, entry point, settings.
- `tools/`: operator tools (below).

## Operator tools

Both need Windows, .NET 8 and the vendor DLLs, and only read the projects.

**Inspect the vendor API and projects** (Phase 0 of `docs/SPEC_v0.2.md`):

```bat
python tools\inspect_vendor.py --dll-dir C:\MGIS\_dll --project D:\p\a.mgis2x --project D:\p\b.mgis2x --out C:\MGIS\inspect
```

Writes `report.md`, `report.json` and, if protobuf-net can produce it, a `.proto` schema per project. Add `--no-values` to leave out attribute and string values before sharing the report. Add `--write-roundtrip C:\MGIS\roundtrip` to also save each project re-serialised (as `<name>.roundtrip.mgis2x`, never over an existing file or in the project's own folder) so it can be test-opened in MiniGIS.

**Compare two projects:**

```bat
python tools\mgis_diff.py --dll-dir C:\MGIS\_dll A.mgis2x B.mgis2x
```

Prints layer, attribute, label and coordinate differences (tolerance 1 mm, `--tol` to change). Exit code 0 = identical, 1 = differences, 2 = error.

## Licence

AGPL-3.0, see [LICENSE](LICENSE).
