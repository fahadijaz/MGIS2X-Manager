# MGIS2X Manager: development spec (v0.2)

Dec 11, 2026

## Context

MGIS2X Manager v0.2 grows from a one-shot SHP/GeoJSON exporter into a desktop workbench for MiniGIS V2 projects: browse and filter layers, export to Google My Maps, bulk-rename layers, and write a new `.mgis2x`. This spec is the brief for the implementing agent. It is temporary: delete it from the repository once v0.2 is implemented.

**What exists (v0.1, merged into `main`):**

- `mgis2x_manager/export.py`: pythonnet bridge (loads every DLL in a folder, deserialises `MiniGIS_V2.cProject` with protobuf-net), layer scan, filters, SHP and GeoJSON writers.
- `mgis2x_manager/page.py`: one long scrolling Flet 1.0.3 page of eight cards.
- `mgis2x_manager/settings.py`: JSON settings in `%APPDATA%`, read-only import from FlightHub.
- 27 tests (plain-Python fakes of the .NET objects in `tests/fakes.py`), Windows CI.

**Hard constraints:**

1. **FlightHub is read-only.** Never edit, branch, commit to or write files into the FlightHub repository. Reading its code for reference is fine.
2. **Never overwrite a source `.mgis2x`.** Every write is Save As to a new file, verified before it is reported as done (see Architecture).
3. **Vendor DLLs and real projects are never committed.** The operator keeps them locally.
4. **Stay on Flet 1.0.3** and Python ≥ 3.12, Windows + .NET 8 at run time. Keep backends free of UI imports so tests run on Linux.
5. **Write features are gated on Phase 0.** Nothing that writes a `.mgis2x` ships until the vendor API has been mapped and a round trip passes on real projects.
6. **No personal names** in code, docs, commits, PRs or issues. Refer to "the user" or "the operator".

**Working agreement:**

- **Doable first.** Build what can be finished and verified with fakes and CI before anything that depends on vendor-API discovery or could take long. The milestone order in Testing reflects this.
- **The operator tests on real data.** The agent cannot run the vendor DLLs. The operator runs the inspection script and all real-data testing locally, including Google My Maps imports and MiniGIS opens. The agent supplies the scripts and a test checklist in every PR, and fixes what the reports find.
- **Changes land on `main` through the record workflow** in `.patchpilot/AGENT_WORKFLOW.md`: structural changes go through a pull request so Windows CI runs, then the agent moves `main` forward itself. Findings from the operator's testing come back as issues or follow-up changes.

**Reading this spec:** each feature section gives the user flow, the backend contract, edge cases and acceptance criteria. Where the vendor API is unknown, the section names the Phase 0 finding it depends on. Decisions marked *(decide)* are open; take the stated default unless the operator says otherwise.

## Phase 0: vendor API discovery

Rename, rebuild and every other write feature depend on facts about `Modell.dll` that nobody has written down yet. Phase 0 finds them with a throwaway inspection tool and records them in `docs/VENDOR_API.md`. The agent writes the inspection script; the operator runs it locally on real projects and returns the reports. Write features wait for those reports; all other work proceeds meanwhile.

**Known today (from the v0.1 reader):** `cProject` with `get_Name`, `get_Pfad`, `get_FullName`, `get_Map().get_Epsg()`; `Map.Layer` is an indexable list; a layer has `get_Filename()`, `GetObject(i)`, `get_Database().get_DB()` (a `System.Data.DataTable`); objects are `cGeopolygon`, `cGeoline`, `cGeopoint`, `cGeolabel` with `get_Coordinates()` / `get_Position()` returning `point_dbl`; labels via `get_Label().get_Text()`. The file is read with `ProtoBuf.Serializer.Deserialize(Type, Stream)`.

**The single most important unknown:** layer filenames often end in `.shp`. That suggests a `.mgis2x` may *reference* external files (shapefiles beside the project, or under `get_Pfad()`) rather than embed all geometry. If so, "rebuild" means writing a project that points at new files, and renaming a layer may also mean renaming files on disk. Answer this first.

**Build `tools/inspect_vendor.py`** (dev-only, not shipped in the UI). Given a DLL folder and a project, it writes a JSON + Markdown report of:

1. Every public type in `Modell.dll` under `MiniGIS_V2`: properties (with setter yes/no), methods with signatures, constructors, base types, and protobuf attributes (`ProtoContract`, `ProtoMember` numbers, `ProtoInclude` subtypes).
2. For one real project: the full object graph to depth 3 with values (truncated), per layer: filename, type, object count, DB columns, and any path-like strings.
3. Whether `Serializer.Serialize<T>(Stream, T)` / `Serialize(Stream, object)` resolves for `cProject`.
4. Byte-level facts: file size, whether the file is raw protobuf or has a header/compression (check the first bytes), and whether files referenced by layers exist on disk.

**Questions Phase 0 must answer, each with evidence in `docs/VENDOR_API.md`:**

| # | Question | Blocks |
| --- | --- | --- |
| Q1 | Is geometry embedded in the `.mgis2x`, referenced from external files, or both per layer type? | Rename, rebuild |
| Q2 | Which property is the layer's display name: `Filename`, a separate `Name`, or both? Does it have a setter? | Rename |
| Q3 | Does deserialise → serialise with no changes produce an identical file, or a semantically equal one? | All writes |
| Q4 | Does a re-serialised file open in the MiniGIS desktop app? (manual check by the operator) | All writes |
| Q5 | How are new layers and objects constructed: public constructors, factory methods, or only via the app? | Rebuild |
| Q6 | How is the attribute table tied to objects: row order, an ID column, or a key on the object? | Rebuild, rename of DB-backed layers |
| Q7 | Where are styles (colour, line width, label font) stored, and are they per layer or per object? | Rebuild, KML styling |
| Q8 | Do layers carry their own EPSG, or only the map? | KML reprojection, rebuild |
| Q9 | Are there groups/folders of layers, a layer order, visibility flags? | Layer browser, rebuild |

**Fallbacks if the API is hostile:**

- *No setters / no constructors:* set private fields by reflection (`GetField(..., BindingFlags.NonPublic)`), documented per field.
- *protobuf-net serialisation of `cProject` fails:* extract the `.proto` schema with `RuntimeTypeModel.Default.GetSchema(typeof(cProject))` and read/write with a pure-Python protobuf library. This also removes the .NET dependency for reading, a large future win.
- *Re-serialised files will not open in MiniGIS:* write features are dropped from v0.2 and the spec falls back to read-only features plus a rename CSV that the operator applies in MiniGIS by hand.

**Exit criteria:** `docs/VENDOR_API.md` answers Q1–Q9; a round-trip script loads 3 real projects, saves each to a new file, reloads it, and the semantic diff (see Testing) is empty; the operator confirms the 3 files open in MiniGIS.

## Architecture

All features share one in-memory **project session** and one **neutral layer model**, so each new format is one reader or writer rather than a new pipeline. Every write goes through a single safe-write path.

**Neutral model** (`mgis2x_manager/model.py`, plain dataclasses, no .NET):

- `Feature`: `geom_type` (point/line/polygon), `coords` (list of rings or a point), `attrs` (ordered dict), `label` (str).
- `Layer`: `index`, `name`, `source_name` (the raw filename), `geom_type`, `epsg`, `columns` (name + type), `features` (loaded lazily), `has_db`, `group` (derived, see Layer browser), `style` (if Phase 0 finds one).
- `ProjectSession`: path, map EPSG, list of `Layer`, the live .NET `cProject` handle, and a `dirty` set of pending changes (renames, added or removed layers).

**Module layout:**

| Module | Role |
| --- | --- |
| `vendor/clr.py` | DLL loading and CLR start (today's `load_all_dlls`, `get_assembly`, `_ensure_dotnet`) |
| `vendor/reader.py` | `cProject` → `ProjectSession`; geometry and attribute extraction |
| `vendor/writer.py` | `ProjectSession` changes → `cProject` → new `.mgis2x` (Phase 2+) |
| `formats/shp.py`, `geojson.py`, `kml.py`, `csv_wkt.py` | Writers from the neutral model; `shp`/`geojson` also readers for rebuild |
| `ops/filter.py`, `ops/rename.py`, `ops/rebuild.py`, `ops/naming.py` | Pure logic: filters, rename plans, rebuild plans, output file names |
| `jobs.py` | Background job runner: progress, cancel, log, result summary |
| `ui/` | Flet views and shared widgets (see UI/UX) |

Move existing code, don't rewrite it: `export.py` splits into `vendor/` and `formats/`. Keep a thin `export.py` re-exporting the old names until the tests are migrated.

**Safe-write rules (every `.mgis2x` write):**

1. Target path must differ from the source path. The UI offers `<name> (renamed).mgis2x` / `<name> (rebuilt).mgis2x` by default.
2. Write to `<target>.tmp`, flush, close.
3. Reload the temp file in the same process and run the semantic diff against the expected result. Any unexpected difference aborts and deletes the temp file.
4. Replace the target atomically (`os.replace`). If the target exists, ask first and keep `<target>.bak`.
5. Write a sidecar log `<target>.changes.json` listing every change (old → new names, layers added/removed, source files, app version, timestamp).
6. Refuse targets under OneDrive with a clear message (writes there can be truncated), with an explicit override.
7. If Phase 0 shows layers reference external files, the writer copies or renames those files too, and the same rules apply to each file.

**Jobs:** load, scan, export, rename and rebuild all run through `jobs.py` on a worker thread: one job at a time, cancel between units of work, per-job log, and an end-of-job summary (done / skipped / failed with reasons) that the UI shows in a dialog with "Open folder" and "Copy log". This replaces today's ad hoc threads and progress-bar handling.

## UI/UX review and redesign

The v0.1 page is a faithful port of a settings form: eight stacked cards, all options visible at once, and the layer list as an afterthought below the filters. v0.2 makes the **layer list the centre of the app** and turns each task (export, My Maps, rename, rebuild) into a short guided flow that starts from a selection.

**Review of v0.1, by severity:**

| Issue | Effect on the user | Fix in v0.2 |
| --- | --- | --- |
| Load and Scan are two buttons; Scan is required but optional-looking | Users export without scanning, or wonder why the table is empty | Opening a project loads and scans in one job; the table fills as layers are read |
| DLL folder asked on the main page every session | Setup noise on every visit; easy to break | Asked once in a first-run setup screen, then in Settings; validated (looks for `Modell.dll`) |
| Filters, options and the table are far apart | Change a filter, scroll down to see the effect, scroll back | Filters sit directly above the table and apply live (no Preview button) |
| No way to pick layers by hand | Only filter-driven exports; can't export "these 4" | Checkbox per row, shift-click ranges, select all filtered, selection count in a bottom bar |
| Export target options always visible (EPSG, WKT, split, PRJ) | Intimidating; most users never change them | Export dialog with sensible defaults; advanced options collapsed |
| Progress shown as two bars + a status line + a log, far from the action | Hard to tell if it worked | One progress strip in the bottom bar; end-of-job summary dialog with Open folder |
| Errors as snackbars that vanish | Users miss why nothing happened | Inline field errors; buttons disabled with a tooltip saying why |
| Free-text EPSG fields | Typos give confusing pyproj errors | EPSG picker with presets (25832, 25833, 4326, 3857) plus a validated custom field showing the CRS name |
| No recent projects | Re-browse every time | Recent projects list on the home screen and in the Open menu |
| Live log open by default | Visual noise | Log in a collapsible bottom drawer, auto-opens on error |

**Information architecture:**

1. **Home** (no project open): Open project, recent projects (name, path, last opened, layer count), drag-and-drop a `.mgis2x` onto the window if Flet supports it, otherwise the picker.
2. **Project view** (main screen): top bar with project name, map EPSG, layer count and an **Actions** row; left panel of filters and field groups; centre layer table; bottom bar with selection count, progress and log toggle.
3. **Task dialogs/panels**, each opened from the Actions row on the current selection: Export (SHP/GeoJSON), Export for My Maps (KML/CSV), Rename layers, Rebuild project.
4. **Settings:** DLL folder, default output folder, theme, filename template, OneDrive override.

**Actions row:** `Export…` · `Export for Google My Maps…` · `Rename layers…` · `Rebuild project…`. Actions that need a selection are disabled with a tooltip until one exists; Rename and Rebuild work on the whole project.

**Interaction rules:**

- Every task dialog shows, before running, a plain summary: "Export 12 layers (8 polygons, 4 lines) to KML in `C:\MGIS\exports`, one file per layer."
- Defaults cover the common case so a task is two clicks: open dialog, Run.
- Destructive or file-writing steps name the exact file path they will write.
- Keyboard: Ctrl+O open, Ctrl+A select all filtered, Ctrl+F focus name filter, Ctrl+E export, Esc closes dialogs.
- Remember per-project choices (last filters, last output folder) in settings, keyed by project path.
- Light and dark themes both checked; no hardcoded colours at render sites (keep v0.1's rule).
- Window minimum 1000 × 700; table scrolls inside its panel; header and bottom bar never scroll away.

**Deliverable for review:** before building the new UI, produce a clickable mock (static Flet screens with fake data via `tests/fakes.py`) of Home, Project view, the My Maps dialog and the Rename flow, and attach screenshots to the PR for the operator to review before the full build.

## Feature: layer browser, filters and field groups

Opening a project lists every layer in a sortable, filterable table, and groups layers that belong to the same field so a polygon layer and its AB lines can be picked together in one click. This screen is the starting point for every other task.

**Table columns:** select checkbox · # (layer order) · name · type icon + label (point, line, polygon, label, empty, unknown) · objects · attribute columns (count, hover lists names) · field group · extent (hover shows bbox). Sort by any column. Empty and unknown layers are shown greyed and cannot be selected for export.

**Filters (left panel, live):**

- Name contains (case-insensitive; space-separated words all must match; prefix `-` excludes, e.g. `vollebekk -old`).
- Type chips: Point · Line · Polygon · Label (multi-select).
- Field group: dropdown of detected groups, multi-select.
- Object count range, has attributes yes/no.
- "Show only selected" toggle.
- Clear filters button; a counter: "Showing 23 of 140 layers · 5 selected".

**Field groups ("polygon and AB lines for the same field"):** layers are grouped by a *field key* derived from the layer name.

1. Default rule: normalise the name (lowercase, strip `.shp`, unify `-`/space to `_`), remove known **role tokens**, and what remains is the field key. Default role tokens *(tune with the operator's real layer names)*: `ab`, `abline`, `ab_line`, `ablinje`, `line`, `linjer`, `plots`, `ruter`, `polygon`, `poly`, `grense`, `boundary`, `kant`. Example: `Vollebekk_2026_ruter` and `Vollebekk_2026_AB` → key `vollebekk_2026`.
2. Each layer in a group gets a **role**: `boundary/plots` if polygon, `AB lines` if line and a role token matches, `points`, `other`.
3. Users can edit the rules in Settings (role token list, or a custom regex with a named group `field`), and can override the group of any layer by hand (right-click → Set field group…). Overrides are saved per project.
4. The table can be switched to **grouped view**: one expandable row per field showing its layers and roles, with a checkbox that selects the whole group.
5. Quick actions on a group row: "Select polygons + AB lines", "Select all".

**Selection:** row checkboxes, shift-click range, Ctrl+A selects all *filtered* layers, header checkbox toggles all filtered. Selection survives filter changes (selected rows hidden by a filter stay selected; the bottom bar says "5 selected (2 hidden by filters)"). Selections can be saved as a named **selection set** per project ("Vollebekk spray 2026") and reloaded.

**Layer preview:** clicking a row opens a side panel with a small map sketch (feature outlines drawn on a Flet canvas in the layer's own coordinates, no basemap), the attribute table (first 200 rows), and label text. Purpose: confirm "is this the right layer?" before exporting.

**Acceptance:**

- A 300-layer project opens and becomes browsable (names and types) in under 10 s; object counts and extents may fill in progressively.
- On the operator's sample project, the default rules group ≥ 90% of polygon/AB-line pairs correctly; the rest are fixable with overrides that persist across restarts.
- Filter changes update the table in under 200 ms for 300 layers.

## Feature: KML export for Google My Maps

Selected polygon layers export to KML for import into Google My Maps in one of two modes, reprojected to WGS84 and named with a timestamp. AB lines and other line layers are never exported to KML. The operator does all My Maps import testing.

| Mode | Output | Each My Maps layer holds | Use |
| --- | --- | --- | --- |
| Plots per field (default) | One KML per selected polygon layer, with every plot polygon of that layer | One field's plots | Plot-level maps |
| Field outlines | One KML for all selected polygon layers, one polygon per layer built from its corners and named after the layer | All selected fields | Overview map of fields |

**Field outline geometry (`ops/outline.py`, pure, unit-tested):**

1. Collect every vertex of every polygon in the layer, in the project's projected CRS (metres), before any reprojection.
2. Default method **corners**: the minimum-area rotated rectangle around those vertices (convex hull + rotating calipers, no shapely needed). This gives the 4 field corners of the rectangular plot layouts typical of trials, even when the field is rotated.
3. Option **hull**: the convex hull, for fields that are not rectangular.
4. Fit check: outline area vs the summed plot area. Above a ratio of 1.5 *(decide)*, flag "outline much larger than plots: check for stray plots or use hull" in the summary.
5. Reproject the outline's corners to EPSG:4326 last, so the rectangle stays true on the ground.
6. Placemark name = layer name (`.shp` stripped); ExtendedData: plot count, outline area (ha), method, source project. Layers with no polygons are skipped with a reason.

**Dialog flow (Export for Google My Maps…):**

1. Summary: "6 polygon layers selected (2 line layers ignored: KML never includes AB lines)."
2. Mode: Plots per field · Field outlines. The app remembers the last choice.
3. Plots mode: feature name from the MiniGIS label (default), an attribute column, or layer name + number. Outlines mode: corner method, corners (default) or hull.
4. Output folder (remembered) and filename template with live preview. Plots mode default `{project}_{layer}_{date}_{time}.kml`; outlines mode default `{project}_field_outlines_{date}_{time}.kml`. Tokens: `{project}`, `{layer}`, `{field}`, `{date}` (YYYYMMDD), `{time}` (HHMM), `{n}`. Option: put files in a timestamped subfolder `export_20261211_1430/`.
5. Advanced (collapsed): source EPSG (defaults to the map EPSG; refuse to run if unknown), coordinate decimals (default 7, about 1 cm), include attributes (default on), fill and outline colours.
6. Run → summary dialog: each file with feature count and size, flags from the fit check, Open folder, and the how-to *My Maps → Add layer → Import → pick the file*.

**Google My Maps limits** ([Google support: Import map features from a file](https://support.google.com/mymaps/answer/3024836)):

| Limit | Value | Exporter behaviour |
| --- | --- | --- |
| Rows per imported file | 2,000 max | Plots mode splits into `_part1`, `_part2`… above 2,000 plots, with a warning |
| Unzipped KML/KMZ size | 5 MB | Estimate before writing; offer fewer decimals; split if still too big |
| Layers per map | Believed to be 10; verify against current Google docs | Warn when plots mode writes more than 10 files |

**KML writer (`formats/kml.py`):** one `<Document>` per file; `lon,lat` order in EPSG:4326; closed outer rings (holes as inner rings if Phase 0 finds them); attributes in `<ExtendedData><Data name=…>`, MiniGIS label in `<description>`; shared styles (plots: outline + light fill; outlines: thicker outline, light fill, name label); UTF-8 and XML-escaped so æ ø å survive; optional KMZ output (the 5 MB limit is on unzipped content).

**CSV with WKT** stays an optional second format with the same two modes (column named `WKT`, WGS84, UTF-8 with BOM). It is a P1 extra, not part of this milestone.

**Acceptance (the operator runs the import checks):**

- Plots mode: each KML imports as one My Maps layer; 3 spot-checked plots sit within 1 m of satellite imagery; names, attributes and æøå display correctly.
- Outlines mode: one KML imports as one layer with one polygon per selected field, named after its layer, corners on the field corners within 1 m.
- Unit tests: rotated rectangle on synthetic plot grids rotated 0°, 17°, 45° and 90° returns the exact 4 corners; hull method; fit-check flag; line layers excluded; filename templates render as previewed; splitting at 2,000; KML parses with the expected structure.

## Feature: bulk rename via CSV and Save As

Users export every layer name to a CSV, fill in new names in column B (in Excel or anywhere), import it back, review a colour-coded preview, and save a renamed copy of the project. The source file is never touched. Depends on Phase 0 Q1, Q2, Q3 and Q4.

**CSV format** (UTF-8 with BOM, comma-separated, opens cleanly in Norwegian Excel too: also accept `;` on import):

```csv
original_name,new_name,type,objects,index
Vollebekk_2026_ruter.shp,VB26_plots,polygon,412,0
Vollebekk_2026_AB.shp,VB26_AB,line,38,1
Staur_old.shp,,polygon,96,2
```

- Column A `original_name` and B `new_name` are the contract, as requested. C–E are read-only context to help the user; ignored on import.
- Blank `new_name` = keep the original.
- Matching on import is by `original_name`; `index` breaks ties when two layers share a name.
- Optional: export only the selected/filtered layers; import still accepts a partial list.

**User flow (Rename layers…):**

1. **Step 1, Export names:** button writes `<project>_layer_names_<date>.csv` and offers to open it in Excel.
2. **Step 2, Import:** pick the edited CSV (or drag it in). Also allowed: **edit inline** in the preview table without a CSV, and **find/replace** with optional regex across all names (e.g. `Vollebekk_2026` → `VB26`), with a live preview.
3. **Step 3, Review:** table of every layer: original → new, status chip per row: Unchanged · Renamed · Not found in project · Duplicate · Invalid. Filters for each status. Run is disabled while any row is Duplicate or Invalid, with the count shown.
4. **Step 4, Save As:** target defaults to `<project> (renamed).mgis2x` next to the source; safe-write rules apply; summary shows N renamed and the sidecar `.changes.json`.
5. Also save a **reverse mapping CSV** (new → original) so the rename can be undone by importing it.

**Validation rules (`ops/rename.py`, pure and unit-tested):**

- Duplicate new names (case-insensitive, after `.shp` normalisation) are errors.
- Characters illegal in Windows filenames `<>:"/\|?*`, leading/trailing spaces, and reserved names (`CON`, `PRN`, `NUL`, `COM1`…) are errors, with an "auto-fix" button that replaces them with `_`.
- Rows whose `original_name` isn't in the project are warnings, not errors.
- Keep the `.shp` suffix behaviour consistent with the project: if originals end in `.shp`, new names get it added automatically unless present.
- Length limit: whatever MiniGIS accepts (Phase 0); warn above 64 characters by default.
- If layers reference external files (Q1), the plan also lists file renames, and a target folder is required so the originals stay intact.

**Acceptance:**

- Round trip on a real project: export names, change 10, import, save as; reload the new file in the app and in MiniGIS (the operator) → exactly those 10 names differ; geometry, attributes, styles and layer order are identical (semantic diff).
- Importing the reverse CSV into the renamed project and saving produces a file semantically equal to the original.
- CSV edited and saved by Excel (Norwegian locale, `;` separators, BOM) imports correctly.

## Feature: rebuild a .mgis2x from external layers

Users assemble a new `.mgis2x` from a base project plus external Shapefile/GeoJSON (later KML) layers: replace existing layers with edited versions, add new ones, drop or reorder others, then Save As. This is the riskiest feature and ships last, behind Phase 0 Q1–Q9.

**Typical jobs it must cover:**

1. *Round trip:* export layers to SHP/GeoJSON, edit them in QGIS (move AB lines, fix plot edges), and put them back into the same project under the same names.
2. *Season roll-over:* start from last year's project, swap in this year's plot polygons and AB lines, remove obsolete fields.
3. *Assemble:* build a project from scratch out of a folder of shapefiles, using an existing project only as a template for map settings and styles.

**User flow (Rebuild project…):**

1. **Base:** the open project (default), or "empty project from template" (copies map EPSG and settings only).
2. **Add sources:** pick files or a whole folder (`.shp`, `.geojson`; `.kml` later). Each source is read into the neutral model and shown in a list with type, feature count, CRS (from `.prj` / GeoJSON `crs`) and attribute columns.
3. **Plan table**, one row per output layer, with a `Action` column: Keep · Replace with source · Add from source · Remove. Auto-matching proposes Replace when a source file's name equals an existing layer name (after the same normalisation as rename); unmatched sources are proposed as Add. Rows can be dragged to set layer order.
4. **Checks** shown per row before Run: geometry type matches the layer it replaces (else error), CRS known and reprojected to the map EPSG (shown), attribute columns differ from the original (warning with a column diff), feature count change (info), empty geometries dropped (info), DBF-truncated column names (info; offer a column-name mapping).
5. **Save As** with the safe-write rules, then an automatic reload and a summary: per layer kept / replaced / added / removed, feature counts before → after.

**Backend (`ops/rebuild.py` + `vendor/writer.py`):**

- `RebuildPlan` is pure data and fully unit-tested without .NET: actions, order, column mappings, CRS transforms, validation results.
- The writer applies the plan to a *fresh deserialisation* of the base file (never the live session object), then serialises.
- New layers are created by **cloning an existing layer of the same geometry type** from the base project (or template) and replacing its objects and attribute table, so styles and hidden settings carry over. This is the default strategy because Phase 0 may show that constructing layers from scratch is impractical; constructing from scratch is used only if Q5 shows it is safe.
- Attribute table: rebuild the `DataTable` with typed columns (int, double, string, date) and rows in the same order as objects, or keyed as Q6 dictates.
- Labels: if the source has a `_label` column (as our own exports write), restore it as the MiniGIS label.
- If layers are file-backed (Q1), the rebuild writes those files into a new project folder alongside the new `.mgis2x` instead of touching the originals.

**Acceptance:**

- Exporting every layer of a real project to GeoJSON and rebuilding with all-Replace yields a project whose semantic diff against the original is empty (except float noise below 1 mm).
- A rebuilt project with 2 replaced, 1 added and 1 removed layer opens in MiniGIS (the operator checks), shows correct geometry and attributes, and styles of kept and replaced layers are unchanged.
- Mismatched geometry types and unknown CRS are blocked with a clear message; nothing is written.

## Further features, prioritised

These extend the core four. P1 items are cheap once the neutral model exists and should land in v0.2; P2 and P3 are candidates for later releases, to be confirmed by the operator.

| Priority | Feature | What it does | Depends on |
| --- | --- | --- | --- |
| P1 | Project summary report | One-click Markdown/HTML report: layers, types, counts, field groups, extents, empty/unknown layers | Layer browser |
| P1 | Export presets | Save a full export setup (format, grouping, template, folder) under a name, e.g. "My Maps per field" | Export dialogs |
| P1 | Command-line interface | `mgis2x-manager export --project X --format kml --filter "vollebekk" --group-by field` for scripting and batch runs | Neutral model, jobs |
| P1 | Merge selected layers on export | Write several selected layers into one SHP/GeoJSON/KML with a `layer` column | Formats |
| P1 | KMZ, GPX and GeoPackage export | GPX for AB lines on handheld/tractor tools; GeoPackage as one file for QGIS | Formats |
| P2 | Compare two projects | Diff two `.mgis2x` files: layers added/removed/renamed, feature count and attribute changes | Semantic diff |
| P2 | Delete / duplicate / reorder layers + Save As | Simple project housekeeping without a full rebuild | Writer |
| P2 | Edit attributes in bulk | Set or replace a column value across selected layers, Save As | Writer, Q6 |
| P2 | Batch over many projects | Run the same export or rename on a folder of `.mgis2x` files | CLI, jobs |
| P2 | Basemap preview | Satellite/OSM tiles under the layer preview to sanity-check location | Preview, network allowed |
| P3 | Native reader without .NET | Read `.mgis2x` with an extracted protobuf schema in pure Python; works on Mac/Linux and without DLLs | Phase 0 schema |
| P3 | Import from KML / My Maps back into a project | Close the loop: edits made in My Maps come back via rebuild | Rebuild, KML reader |
| P3 | Packaged installer | Single Windows installer (`flet build windows` or PyInstaller) with a bundled Python; DLL folder chosen at first run | Stable v0.2 |

## Testing, acceptance and milestones

Work runs in order of certainty: everything that can be built and verified with fakes and CI comes first; features that depend on vendor-API discovery come last. The operator runs all real-data testing locally and reports back.

**Test layers:**

- **Unit (any OS):** filters, field grouping, outline geometry, rename validation, rebuild plans, filename templates, KML output, splitting at 2,000 features. Extend `tests/fakes.py` rather than mocking ad hoc.
- **Semantic diff tool** (`tools/mgis_diff.py`, also used by safe-write step 3): compares two projects layer by layer: names, order, types, object count, coordinates (tolerance 1 mm), attribute tables, labels, and styles once known. Readable report; non-zero exit code on difference.
- **Windows CI:** full suite with real dependencies; UI smoke tests build every screen with fake data.
- **Real-data checks (the operator, locally):** a `tests/real/` suite skipped unless `MGIS2X_DLL_DIR` and `MGIS2X_SAMPLE_PROJECTS` are set, plus a manual checklist the agent writes into each PR (My Maps imports, MiniGIS opens, UI walk-through).

**Milestones (each recorded and landed on `main` as `AGENTS.md` and `.patchpilot/AGENT_WORKFLOW.md` describe):**

1. **M1: Refactor + inspection script.** Neutral model, `vendor/` + `formats/` split, `jobs.py`, semantic diff tool. Also ship `tools/inspect_vendor.py` here, so the operator can run it on real projects while M2–M6 proceed. No visible change; all v0.1 tests still pass.
2. **M2: Layer browser.** Project view, live filters, field groups, selection and selection sets, preview panel; existing SHP/GeoJSON export moves into the Export dialog. Screenshots in the PR.
3. **M3: KML export.** Both modes, outline geometry, naming templates, splitting, summary dialog. The operator checks My Maps imports.
4. **M4: UI/UX polish.** Home screen with recent projects, first-run setup and Settings screen, EPSG picker, end-of-job summary dialogs, log drawer, keyboard shortcuts, light/dark check.
5. **M5: Read-only extras.** Project report, export presets, CLI, merged exports, GPX and GeoPackage, CSV-WKT for My Maps.
6. **M6: Rename, offline part.** Names CSV export/import, inline edit, find/replace, validation, review table, reverse CSV. Save As stays disabled with a tooltip until M7.
7. **M7: Phase 0 + write path.** From the operator's inspection reports, write `docs/VENDOR_API.md`, the writer and safe-write path, then enable rename Save As. *Gate: the operator confirms re-saved files open in MiniGIS.*
8. **M8: Rebuild.** Plan table, checks, writer. *Gate: opens in MiniGIS; all-Replace round-trip diff empty.*

If Phase 0 shows that writing `.mgis2x` is impossible, M7–M8 become a read-only rename helper (a CSV the operator applies in MiniGIS by hand). Everything before M7 stands.

**Definition of done for every PR:** tests added and green on Windows CI; README and the docs under `docs/` updated where the change makes them wrong (version, changelog and history are written by the record tool); no FlightHub file touched; no vendor DLL or real project committed; screenshots of UI changes in light and dark; a test checklist for the operator; no personal names anywhere.

## Inputs from the operator

The agent can start M1–M3 now without any input. These make later milestones faster; until they arrive, the defaults in this spec apply.

**To supply:**

- [ ] Reports from `tools/inspect_vendor.py` run on 2–3 real projects (once M1 lands).
- [ ] Real layer names from one project (the layer browser's CSV or a v0.1 scan) to tune the field-group rules.
- [ ] Results of each PR's test checklist, including My Maps imports and MiniGIS opens.
- [ ] The MiniGIS version that created the projects.

**Decisions (defaults in brackets):**

1. Field grouping: what plot and AB-line layers of one field share in their names. \[Same name apart from role words such as `AB`, `ruter`, `plots`.\]
2. KML default mode. \[Plots per field; the app remembers the last choice.\]
3. Field outline method. \[Minimum rotated rectangle (4 corners); convex hull as an option.\]
4. Fit-check threshold for outlines. \[Outline area more than 1.5× the summed plot area.\]
5. Filename timestamp format. \[`YYYYMMDD_HHMM`, e.g. `_20261211_1430`.\]
6. Rename CSV columns. \[`original_name`, `new_name` + read-only context columns.\]
7. Rebuild scope for v0.2. \[Round trip + season roll-over.\]
8. Which P1/P2 extras matter most, and whether a .NET-free reader (P3) is worth prioritising.
