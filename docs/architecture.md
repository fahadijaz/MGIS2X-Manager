# Architecture

The app reads a MiniGIS project once into a neutral, .NET-free model; every output format is a writer from that model, and every long task runs through one job runner.

## Parts

| Part | Purpose | Depends on |
|---|---|---|
| `mgis2x_manager/model.py` | Neutral model: `Feature`, `Column`, `Layer`, `ProjectSession` (lazy, cached features) | standard library |
| `mgis2x_manager/vendor/clr.py` | CLR start-up, loading every DLL in a folder, assembly lookup, `is_available()` | pythonnet, .NET 7+ |
| `mgis2x_manager/vendor/reader.py` | `.mgis2x` → `cProject` (protobuf-net) → `ProjectSession`; geometry, attribute and label extraction; `load_session` opens a project as a job step (used by the app and the command line) | `vendor/clr.py`, vendor DLLs |
| `mgis2x_manager/formats/mgis2x_native.py`, `pbwire.py` | Built-in reader: `.mgis2x` bytes → `ProjectSession` with no DLLs or .NET (protobuf wire format, field numbers from `docs/VENDOR_API.md`); metadata on open, features on demand | model |
| `mgis2x_manager/formats/` | `shp.py`, `geojson.py`, `kml.py` (My Maps KML/KMZ, split at 2,000 features / 5 MB) writers; `crs.py` (EPSG, .prj WKT, transformers); `common.py` (ring closing, degenerate filtering) | pyshp, pyproj |
| `mgis2x_manager/ops/` | `naming.py` (safe names, OneDrive check), `filter.py` (v0.1 filters and the browser's `LayerFilter`, sorting), `groups.py` (field groups and roles), `selection.py`, `export_job.py` (SHP/GeoJSON export as a job), `mymaps_job.py` (KML export: plots per field or field outlines), `outline.py` (minimum rotated rectangle and convex hull of a layer's plots), `report.py` (project summary as Markdown or HTML), `presets.py` (named export setups), `sketch.py` (preview geometry), `diff.py` (semantic project diff) | model, formats |
| `mgis2x_manager/ops/experiment.py` | Experiment builder core: experiment, value and machine patterns; `build()` turns a pattern into plot polygons with attribute rows, AB lines for ways and alleys, maintenance lines and the lane of a spray experiment; `validate()`, `machine_width_mismatch()`, `rotate()`; `values_from_text()` / `values_to_text()` for sizes typed as one number or a repeating sequence. Same rules and outputs as MiniGIS's "Editor parcel experiment". No project writing yet | model |
| `mgis2x_manager/ops/experiment_import.py` | Plot data for the experiment builder: import patterns (the five MiniGIS ships with), `read_clipboard()` (a pasted block of cells, one plot name per cell), `read_table()` (delimited file with row and column numbers, optionally plot and gap sizes), `apply()` (attributes onto the plots, plots without data removed) | `ops/experiment.py` |
| `mgis2x_manager/formats/mgis2x_write.py` | Adds an experiment to a project as bytes of a new file: everything already there is copied byte for byte; a plot layer, a line layer, the experiment name and its folder are added where MiniGIS's wizard puts them. Type names and the decimal sign are copied from the project's own tables | `formats/pbwire.py` |
| `mgis2x_manager/ops/trial_file.py` | Reads the field planner's trial file (`pheno-trial-file`), reprojects when the project uses another EPSG, and saves a NEW project with the trial added; reads the result back and compares it before the file gets its name. Command `add-trial`, button *Add a trial…* | `formats/mgis2x_write.py`, `formats/mgis2x_native.py` |
| `mgis2x_manager/ops/export_compare.py` | Compares two sets of export files, ours and MiniGIS's (files, folders, zips): reads `.mgis2x` (layer and shape settings field by field), GeoJSON, KML and shapefiles with its own small readers, pairs layers by name then place and shapes by place, and returns findings (fix / check / note) each with advice for our writers. A planner trial file on our side is written into a copy of MiniGIS's project with `formats/mgis2x_write.py` first; `--ignore-position` fits one turn and move (on plot centres paired by ROW and COL) and applies it to all of MiniGIS's layers. Command `compare-exports` | `formats/pbwire.py`, `formats/mgis2x_native.py`, `formats/crs.py` (pyproj only when metres meet degrees) |
| `mgis2x_manager/ops/experiment_presets.py` | Experiment designs: starter designs by category, saved designs, value patterns and machines in the settings, and reading and writing MiniGIS's pattern XML files | `ops/experiment.py` |
| `mgis2x_manager/ops/experiment_place.py` | Placing a built experiment on the map: a corner to a point at an angle (`place`), turning around a corner (`pivot`), an edge along a drawn line (`align_to_line`), a corner on the crossing of two lines (`align_to_two_lines`) | `ops/experiment.py` |
| `mgis2x_manager/ops/experiment_export.py` | A built experiment as files: `experiment_layers()` (plots `<name>`, lines `<name>_AB`, lane points `<name>_AB_points`), `run_experiment_export()` (GeoJSON and Shapefile, optional reprojection) | `ops/experiment.py`, formats, crs |
| `mgis2x_manager/jobs.py` | One-at-a-time background jobs: progress 0..1, cancel, log, end-of-job summary | standard library |
| `mgis2x_manager/export.py` | v0.1 API kept as a facade over the parts above; only tests import it now | all of the above |
| `mgis2x_manager/ui/` | Flet UI: `project_view.py` (main screen, opening, jobs, selection sets), `layer_table.py`, `filter_panel.py`, `preview.py` (canvas sketch, attributes), `home.py` (first-run setup, recent projects), `settings_dialog.py`, `epsg.py` (EPSG picker), `export_dialog.py`, `mymaps_dialog.py`, `report_dialog.py`, `preset_bar.py`, `experiment_builder.py` (experiment builder screen: designs, live drawing, settings, plot data, placement, export), `common.py` (theme colours, dialogs, pickers) | Flet 1.0.3, ops, jobs |
| `mgis2x_manager/app.py` | Starts the window: settings, availability check | ui |
| `mgis2x_manager/paths.py` | Program folder (source tree or packaged folder), `_dll` default, bundled .NET runtime lookup and its runtimeconfig | standard library |
| `run.bat` | Launcher from source: private `.venv`, pip, packages, .NET check, then the app | Python 3.12+ |
| `packaging/` | Portable build: PyInstaller spec (window program + console program in one folder), entry scripts, the readme shipped in the zip | PyInstaller (build time only) |
| `.github/workflows/tests.yml` | `test`: pytest and `run.bat` on Windows. `portable`: builds the folder, adds the .NET runtime and the window program, smoke-tests both programs, publishes the zip from `main` as the rolling release `portable-latest` | GitHub Actions |
| `mgis2x_manager/cli.py` | Console entry point: no arguments starts the app; `doctor` reports readiness; `layers`, `export`, `mymaps`, `report` run the same filters and jobs in the terminal without importing Flet | ops, jobs, vendor |
| `mgis2x_manager/settings.py` | Settings file; read-only import of MGIS paths from FlightHub | standard library |
| `tools/inspect_vendor.py` | Operator tool: dumps vendor types, protobuf tags, per-layer facts, in-memory round trip, schema | vendor DLLs |
| `tools/mgis_diff.py` | Operator tool: semantic diff of two projects | vendor DLLs |

## Data formats

| File | Read / written | Notes |
|---|---|---|
| `.mgis2x` | read | one protobuf message (`cProject`), no header or compression; geometry, attribute tables, labels, styles and folders are embedded (see `docs/VENDOR_API.md`). Read either through the vendor DLLs (`vendor/reader.py`) or directly (`formats/mgis2x_native.py`); opened read-only |
| Shapefile (`.shp/.shx/.dbf/.prj`) | written | one set per layer; attributes + `_label`; DBF names ≤ 10 chars, de-duplicated |
| KML / KMZ | written | for Google My Maps: WGS 84 lon/lat, polygons only, attributes as ExtendedData, one Document per file, `_partN` when split |
| GeoJSON | written | one FeatureCollection per layer; optional pre-RFC 7946 `crs` member |
| `%APPDATA%\MGIS2X-Manager\settings.json` | read/written | keys `mgis_dll`, `mgis_proj`, `theme`, `default_out_dir`, `recent` (up to 12 recent projects: path, name, layer count, last opened), `presets` (`export` / `mymaps`: name → dialog setup, shared by all projects), `experiment_presets` (saved experiment designs: name → category, description, pattern), `experiment_value_patterns` (per kind `parcel_width` / `parcel_length` / `way_width` / `base_width`: name → counts and values), `experiment_machines` (name → working width, section count), `report` (last report choices), `group_role_tokens`, `group_regex`, and `projects`: per project (keyed by normalised path) the last `filter`, `selection_sets` (raw layer names), `group_overrides` (raw layer name → group) and `export` choices. `MGIS2X_SETTINGS` overrides the path |
| FlightHub `uav_app_settings.json` | read only | source of the "Import paths from FlightHub" button |
| `.patchpilot/changes/*.json` | written by the record tool | one record per change |

## Terms

| Term | Meaning |
|---|---|
| Layer | One MiniGIS layer: a list of geometry objects of one type plus an optional attribute table |
| Geometry type | `point`, `polyline`, `polygon`; scans also report `unknown` and `empty` |
| Field group | Layers belonging to one field (e.g. its plot polygons and AB lines). Key = normalised layer name minus role words (`ab`, `ruter`, `plots`, …), or a regex's `field` group; overridable per layer |
| Role | A layer's part in its field group: Plots (polygons), AB lines (lines named with an AB word), Lines, Points, Other |
| Field outline | One polygon per layer around all its plots: the minimum-area rotated rectangle (4 corners) or the convex hull, computed in the projected CRS before conversion to WGS 84 |
| Selection set | A named, saved selection of layers for one project |
| AB line | A guidance line layer for a field; never exported to KML |
| Experiment | A plot grid made by the experiment builder: a plot layer and a line layer that belong together |
| Parcel, way, base | MiniGIS words used by the experiment builder: a parcel is a plot, a way is the gap between rows, a base is the gap between columns |
| Session | An open project in memory (`ProjectSession`) |
| Phase 0 | Discovery of the vendor API (questions Q1–Q9 in the spec) that gates every feature writing `.mgis2x` |
| Operator | The person running the app and the real-data checks |
