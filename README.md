# MGIS2X Manager

Desktop tool that exports MiniGIS V2 project layers (`.mgis2x`) to ESRI Shapefile and/or GeoJSON.

It is the MGIS Export page from FlightHub, lifted out into its own app. The export pipeline is the same, a few FlightHub defects are fixed (see [Differences from FlightHub](#differences-from-flighthub)), and the UI is the same Flet layout.

## Three ways to run it

| Way | Needs on the PC | How |
|---|---|---|
| **Portable build** | Nothing: no Python, no .NET, no installer | On the repository's **Releases** page open *Portable build (latest)*, download `MGIS2X-Manager-portable.zip`, unzip it anywhere outside OneDrive and start `MGIS2X-Manager.exe`. Windows may warn that the program is not signed: *More info* → *Run anyway*. `mgis2x-cli.exe` in the same folder is the command line. |
| **`run.bat`** | Python 3.12+ (the file offers to install it and .NET with winget) | Double-click `run.bat` in the repository folder. The first run creates a private environment in `.venv`, installs pip and every package, then starts the app; later runs start at once. Arguments are passed on: `run.bat layers --project D:\p\season.mgis2x`. |
| **Manual** | Python 3.12+, .NET 8 | The steps under Install below. |

Projects are read by the program's own reader: no MiniGIS DLLs and no .NET are needed. Reading through the MiniGIS DLLs is still available (Settings → Read projects with); then the DLLs are yours to supply, in a folder you choose or one named `_dll` next to the program. `mgis2x-manager doctor` (`mgis2x-cli.exe doctor` in the portable build) reports whether the PC is ready.

The portable build is rebuilt and tested automatically from every change on `main`.

## Requirements

- Windows
- Python 3.12 or newer

Only when Settings say to read through the MiniGIS DLLs:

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

If you use the MiniGIS DLLs: put them in a `_dll` folder at the repository root (git-ignored, picked up automatically), or point the app at any folder that holds them.

## Run

```bat
mgis2x-manager
```

or `python -m mgis2x_manager`.

## Use

1. **Start screen:** lists your recent projects: click one to open it, or use **Open project…** (Ctrl+O). Projects are read once, read-only and with shared access, so they can stay open in MiniGIS. The house icon closes the project and returns to this screen.
2. **Find layers:** the table lists every layer with its type, object count, attribute columns and field group. Filters on the left apply as you type:
   - *Name contains*: all words must match; `-word` excludes (`lindmark -old`).
   - *Types*: point, line, polygon, label.
   - *Min / max objects*, *with / without attributes*, *only selected*.
   - *Field groups*: layers that belong to the same field (for example `Lindmark_2026_ruter` and `Lindmark_2026_AB` both belong to `lindmark_2026`).
   Click a column header to sort. **Group by field** shows one row per field; its **Plots + AB lines** button selects that field's plot polygons and AB lines in one click.
3. **Select:** tick rows, or the header box for every shown layer (Ctrl+A). **Select range** ticks every shown layer between the last two you ticked. Selected layers stay selected when a filter hides them; the bottom bar says how many are hidden. Save a selection under a name (**Selection sets**) to reload it later for this project.
4. **Check a layer:** click a row to see a sketch of its shapes, its extent, labels and the first 200 attribute rows. The preview also lets you move a layer to another field group; that choice is saved for the project.
5. **Export…** (Ctrl+E): GeoJSON and/or Shapefile for the selected layers, one file per layer. The dialog shows what will be written before you run it; reprojection, subfolders per geometry type and `.prj` options are under *Advanced*. Avoid OneDrive folders; the app warns if you pick one. Cancel stops after the layer in progress, and a summary lists what was written, skipped or failed.

6. **Export for Google My Maps…** (Ctrl+M): KML of the selected **polygon** layers. Line layers (AB lines) are never included. Two modes:
   - *Plots per field*: one KML per layer with every plot polygon; each file becomes one My Maps layer. Plot names come from the MiniGIS label, an attribute, or the layer name + number. Layers with more than 2,000 plots are split into parts to stay under My Maps' import limit.
   - *Field outlines*: one KML with one polygon per selected layer, named after the layer, so all fields land in a single My Maps layer. The outline is the smallest rectangle around the layer's plots (its 4 corners, even for a rotated field), or the convex hull for irregular fields. Outlines much larger than their plots are flagged for checking.
   File names follow a template with a timestamp, by default `{project}_{layer}_{date}_{time}` (e.g. `Season_2026_Lindmark_ruter_20261211_1430.kml`). Shapes are converted to WGS 84 from the project's EPSG. In My Maps: *Add layer → Import → choose the file*.

**Presets:** both export dialogs have a preset row at the top. *Save this setup as* stores the whole dialog (formats, folders, EPSG, mode, file-name template…) under a name; choosing a preset fills the dialog again. Presets are shared by all projects.

7. **Project report…**: one HTML or Markdown file listing every layer (type, role, object and attribute counts, columns, field group, extent), the field groups, and what needs attention: empty or unsupported layers, layers whose object and attribute-row counts differ, and repeated layer names. The file name carries the project name and a timestamp.

8. **Experiment builder** (button at the top, with or without a project open): design a plot or spray experiment and export it. It replaces MiniGIS's *Editor parcel experiment*.
   - *Designs* (left): starter designs by category and your own saved designs. Click one to load it; *Save design* stores the current settings under a name and category; *From MiniGIS…* reads designs from a MiniGIS `experiment_patterns.xml`.
   - *Drawing* (middle): redrawn on every change, with plot count, grid size and plot area. Problems are explained under the drawing.
   - *Settings* (right): rows and columns; plot width and length, the way between rows and the path between columns, each as one number or as a repeating sequence (`8 4` alternates 8 m and 4 m, `3x1.5 6` is three of 1.5 m then one of 6 m); a machine (working width and sections) for the guidance lines; maintenance lines; and for a spray experiment the run-in, run-out and lane distance.
   - *Plot data*: paste a block of cells from a spreadsheet (one plot name per cell, an empty cell means no plot) or load a seeder file (Schlingmann, Haldrup, piaf, WINTERSTEIGER layouts).
   - *Place and export*: the easting and northing of one corner, an angle and the EPSG, then GeoJSON and/or Shapefile: `<name>` (plots), `<name>_AB` (lines) and, for spray experiments, `<name>_AB_points`. Nothing here is written into a `.mgis2x` project.
9. **Add a trial…** puts a trial made in the field planner into the project. In the planner, export the trial as *Trial file for MiniGIS* (a `.trial.json` file), then pick that file here. The open project is not changed: a new file `<project> with <trial>.mgis2x` is saved beside it, with the trial as a plot layer and a line layer in a folder of its own, placed where MiniGIS puts a new experiment. Before the file is kept it is read back and compared: every layer that was there must be unchanged. A trial in another coordinate system is moved into the project's. Not yet tried: opening such a file in MiniGIS. MiniGIS will show the trial as layers but cannot reopen it in its own wizard.

Each feature carries the layer's attribute-table row plus a `_label` field with the MiniGIS label text. Filters, selection sets, field-group changes and export choices are remembered per project.

**Settings** (cog icon): the DLL folder (can be taken from a FlightHub settings file, which is only read), a default output folder for exports, the theme, and the field-group rules: the role words removed from layer names, or a regular expression with a group named `field`. **F1** lists the keyboard shortcuts. EPSG codes are picked from a list of common ones or typed and checked, with the system's name shown.

Settings are saved to `%APPDATA%\MGIS2X-Manager\settings.json`. Set `MGIS2X_SETTINGS` to use another file.

## Command line

The same filters and exports run without the window, for scripts and batch jobs. `mgis2x-manager` with no arguments starts the app; with a command it runs in the terminal:

```bat
mgis2x-manager layers --project D:\p\season.mgis2x --type polygon
mgis2x-manager export --project D:\p\season.mgis2x --group lindmark_2026 --geojson C:\MGIS\out
mgis2x-manager mymaps --project D:\p\season.mgis2x --name lindmark --mode outlines --out C:\MGIS\kml
mgis2x-manager report --project D:\p\season.mgis2x --out C:\MGIS\reports --format md
mgis2x-manager add-trial --project D:\p\season.mgis2x --trial C:\MGIS\oats.trial.json
```

- **Filters** (all commands): `--name "lindmark -old"`, `--type polygon|polyline|point|label`, `--group KEY`, `--min-objects N`, `--max-objects N`, `--with-attrs` / `--without-attrs`, and `--set NAME` for a selection set saved in the app.
- `--preset NAME` (export, mymaps) loads a preset saved in the app; options given on the command line win over it.
- `--dry-run` (export, mymaps) prints what would be written and writes nothing. `layers --json` gives machine-readable output.
- The DLL folder and field-group rules come from the app's settings; `--dll-dir` overrides the folder.
- **Reader:** the built-in reader, in the app window and on the command line. It needs no DLLs and no .NET. The MiniGIS DLLs are used only when Settings say so, or with `--reader dll`. On a PC with a decimal comma the DLLs read decimals wrongly (8.25 becomes 825); the built-in reader does not.
- `mgis2x-manager compare-exports --ours <files, folders or zips> --minigis <the same made by MiniGIS> --out report.md` compares what our tools write with what MiniGIS writes for the same trial or layers: `.mgis2x` projects, GeoJSON, KML, shapefiles, the WINTERSTEIGER zip and the Trimble `AgGPS` folder. Layers are paired by name and then by place, shapes by where they lie, so another order is one difference. The report starts with what to change in our exports and then lists every difference as *fix*, *check* or *note*. Exit code 0 means nothing to fix or check. To compare a trial built in both programs, give the planner's trial file (`.trial.json`) as ours and MiniGIS's project as theirs: the trial is written into a copy of that project the way *Add a trial…* writes it, and only the trial's layers are compared. Add `--ignore-position` when the two trials were placed in different spots: MiniGIS's layers are first turned and moved onto ours (fitted on the plots, paired by row and column), and the report says by how much. `--layer "oats 2027"` narrows it to layers with those words; `--pair OURS=MINIGIS` pairs two layers by hand. A report names layers and columns of the files it read: keep reports of real files out of the repository.
- `mgis2x-manager check-reader --project <file>` reads one project both ways and lists every difference (layers, columns, coordinates, attribute values, labels). It prints a short summary with one example per kind of difference. On two real projects (157 and 226 layers) everything matched except the decimals the DLLs got wrong and label positions, which only the built-in reader returns.
- Exit codes: 0 done, 1 a layer failed or nothing matched, 2 bad arguments or the project could not be opened.

Run `mgis2x-manager <command> --help` for every option.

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
| Layer overview | Summary line only | Layer browser: live filters, field groups, selection, preview |
| Empty / unsupported layers | Selectable (always fail or are skipped) | Listed greyed out, not selectable |

Everything else (how layers are read, filter rules, coordinate transform, field types for Int32/Int64/Double, `_label`, file naming) matches FlightHub.

## Troubleshooting

Known failures and fixes are in [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Development

Setup, tests and conventions: [docs/development.md](docs/development.md). How the code is organised: [docs/architecture.md](docs/architecture.md). Current state and next steps: [docs/status.md](docs/status.md).

Layout:

- `mgis2x_manager/model.py`: neutral layer model (`Feature`, `Column`, `Layer`, `ProjectSession`). No .NET, no UI.
- `mgis2x_manager/vendor/`: `clr.py` (CLR start-up, DLL loading), `reader.py` (MiniGIS project to the neutral model).
- `mgis2x_manager/formats/`: built-in `.mgis2x` reader (`mgis2x_native.py`, `pbwire.py`), SHP, GeoJSON and KML writers, CRS helpers.
- `mgis2x_manager/ops/`: naming, filters, field groups, selection, export job, preview sketch, semantic diff.
- `mgis2x_manager/jobs.py`: background job runner (progress, cancel, summary).
- `mgis2x_manager/cli.py`: command line (and the entry point that starts the app when there are no arguments).
- `mgis2x_manager/export.py`: v0.1 API kept as a thin facade over the modules above (used by tests only).
- `mgis2x_manager/ui/`: Flet UI (start screen, project view, layer table, filters, preview, export and My Maps dialogs, settings); `app.py` entry point; `settings.py` settings and per-project state.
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
