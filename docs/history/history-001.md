# Change history (part 1)

## 2026-12-11 21:10 — record-kit-and-project-docs-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Install the change-record kit and set up the project docs (status, development, architecture, troubleshooting).

**Why:** Set up change recording and the project documentation. Every change from now on bumps the version and writes the changelog and change history automatically, and the docs folder now holds the project status, development guide, architecture and troubleshooting notes. The app reads its version from the installed package, so the window title follows each bump.

**Files:**
- `.patchpilot/changes/record-kit-and-project-docs-v1.json`  `new` → `8a83c8299f0fd525`
- `.patchpilot/AGENT_WORKFLOW.md`  `new` → `572f9cbd5563c583`
- `.patchpilot/kit/KIT_VERSION`  `new` → `abe4409ef8dd3007`
- `.patchpilot/kit/patchpilot_devlog.py`  `new` → `1175695838de7471`
- `.patchpilot/kit/patchpilot_doclayout.py`  `new` → `34dbddd5266f4c70`
- `.patchpilot/kit/patchpilot_pipeline.py`  `new` → `d8bf056812c4b314`
- `.patchpilot/kit/patchpilot_record.py`  `new` → `2b81eab6d687d26b`
- `.patchpilot/kit/patchpilot_version.py`  `new` → `65b27e0a2d7247d8`
- `AGENTS.md`  `48e76cc5b85d866d` → `70944609187d6619`
- `README.md`  `89b2e49becb63fc5` → `e58aba08338e81dd`
- `docs/SPEC_v0.2.md`  `36b58745155c63bc` → `dd9a65d972031b34`
- `docs/TROUBLESHOOTING.md`  `new` → `39080c23e54b9afb`
- `docs/architecture.md`  `new` → `b3a8a989164b69e3`
- `docs/development.md`  `new` → `efe08fdf55951273`
- `mgis2x_manager/__init__.py`  `d6f28fdae6ba15ca` → `5c90d23a07b3cd8f`
- `tests/test_version.py`  `new` → `0fbe5f59eb243f8d`
- `pyproject.toml`  `0.1.0` → `0.2.0+b1`

**Tests:** 45/45 tests · 45 passed, 4 skipped

**Notes:**

Added .patchpilot/ (record kit, workflow) and AGENTS.md now points to it, keeping the project rules (spec order, no personal names, FlightHub read-only, no vendor DLLs or real data, operator does real-data testing). New docs/development.md, docs/architecture.md, docs/TROUBLESHOOTING.md (troubleshooting moved out of README; README now links to the docs). docs/SPEC_v0.2.md: milestone and definition-of-done lines now refer to the record workflow instead of 'one PR per milestone' and a hand-edited CHANGELOG. mgis2x_manager.__version__ now comes from importlib.metadata (fallback: pyproject.toml via tomllib), because the version is bumped in pyproject.toml by the record tool; test_version.py checks the two agree. Earlier hand-written CHANGELOG lines (0.1.0 and the M1 'Unreleased' list) are kept as they were. Verified with the full test suite on Linux.

---
## 2026-12-11 21:12 — line-endings-and-status-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Normalise line endings across machines and fill in the project status document.

**Why:** Files now have the same line endings on every machine (LF, with CRLF kept for Windows batch and PowerShell scripts), so diffs no longer show whole files as changed after a checkout on Windows. The project status document now describes the project, its current state and next steps instead of placeholder text.

**Files:**
- `.patchpilot/changes/line-endings-and-status-v1.json`  `new` → `8c2014a37a2cebdc`
- `.gitattributes`  `new` → `07975fd056e92afa`
- `pyproject.toml`  `0.2.0+b1` → `0.3.0+b1`

**Tests:** 45/45 tests · 45 passed, 4 skipped

**Notes:**

Added .gitattributes (text=auto eol=lf; .bat/.cmd/.ps1 as CRLF) and renormalised the index (no content changes found). docs/status.md: the previous change's bootstrap_sections were not applied because the kit only rewrites sections when docs/status.md already exists; on the first run it writes the template instead. The same sections are sent again here, now that the file exists.

---
## 2026-12-11 21:23 — layer-browser-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Replace the single export page with a layer browser: live filters, field groups, selection and selection sets, preview, and an Export dialog.

**Why:** The app now opens to a layer browser instead of the long export form. Opening a project lists every layer once; filters apply as you type, layers of the same field are grouped so a field's plots and AB lines can be selected together, a clicked layer shows a sketch, its labels and attributes, and named selections, filters and field-group changes are remembered per project. Shapefile and GeoJSON export moved into an Export dialog that works on the selected layers and ends with a summary of what was written, skipped or failed.

**Files:**
- `.patchpilot/changes/layer-browser-v1.json`  `new` → `d62d06a484fe02c4`
- `README.md`  `e58aba08338e81dd` → `d6c857420414da3c`
- `docs/architecture.md`  `b3a8a989164b69e3` → `7fd7ed51e9c22e04`
- `docs/development.md`  `efe08fdf55951273` → `e97d0af07baf2dc0`
- `mgis2x_manager/app.py`  `6d8a9d9f27d0afa5` → `0b3fb6617c70583e`
- `mgis2x_manager/model.py`  `db0efcc5c9652e4e` → `2eb662ad6ad75b9b`
- `mgis2x_manager/ops/export_job.py`  `new` → `9184c44e45f54ea1`
- `mgis2x_manager/ops/filter.py`  `ea7689c0d1d94ca8` → `a72d01bd742ef18c`
- `mgis2x_manager/ops/groups.py`  `new` → `0e29174268f7719d`
- `mgis2x_manager/ops/selection.py`  `new` → `57ed7b1527d73bd3`
- `mgis2x_manager/ops/sketch.py`  `new` → `97657a44f25d0aad`
- `mgis2x_manager/page.py`  `01889bbdbb6a4c36` → `deleted`
- `mgis2x_manager/settings.py`  `12929359a8aa2dc6` → `aaa1f2e7bb08f393`
- `mgis2x_manager/ui/__init__.py`  `new` → `9a801f34fce1a2bd`
- `mgis2x_manager/ui/common.py`  `new` → `a1354456ed744c7e`
- `mgis2x_manager/ui/export_dialog.py`  `new` → `1f5b27b230e05d73`
- `mgis2x_manager/ui/filter_panel.py`  `new` → `f0b27cea54eb011a`
- `mgis2x_manager/ui/layer_table.py`  `new` → `47e2b12f11a9f321`
- `mgis2x_manager/ui/preview.py`  `new` → `3edc97662bcfb60c`
- `mgis2x_manager/ui/project_view.py`  `new` → `a17bf459ac2543da`
- `mgis2x_manager/vendor/reader.py`  `7ae3eaf00917a15f` → `c70f966ef4b6ef6e`
- `tests/test_browser_ops.py`  `new` → `6e2cd4d25a55ced1`
- `tests/test_page.py`  `8d3c569d6edeb5f2` → `deleted`
- `tests/test_ui.py`  `new` → `2de7a8ea70be2994`
- `pyproject.toml`  `0.3.0+b1` → `0.4.0+b1`

**Tests:** 59/59 tests · 59 passed, 5 skipped

**Notes:**

Milestone M2 of docs/SPEC_v0.2.md. New pure modules: ops/groups.py (field key = normalised name minus role words, or regex group 'field'; roles; per-layer overrides keyed by raw layer name), ops/selection.py (selection with anchor/last for range select), ops/filter.py LayerFilter/apply_filter (word AND, -exclusion, type incl. 'label' via Layer.is_label, groups, inclusive count range, attributes, only selected; stable sorts), ops/export_job.py (ExportOptions, plan_summary, run_export through JobContext), ops/sketch.py (fit geometry into the preview box). settings.py: per-project state (filter, selection_sets, group_overrides, export) keyed by normalised path. vendor/reader.read_session gained on_progress. New ui/ package: project_view (open via injectable loader, JobRunner for open/export, result dialog with open-folder and copy-log, Ctrl+A/E/F, Esc), layer_table (rows built once; flat or grouped with group checkbox, expand, 'Plots + AB lines'), filter_panel, preview (flet.canvas sketch, DataTable of first 200 rows, group override), export_dialog (EPSG presets, OneDrive warning, live plan summary). page.py and tests/test_page.py removed; export.py stays as a facade used only by tests. Not done here: Home screen, recent projects, settings screen, first-run setup (M4); progressive table filling while layers load (table fills when loading finishes; progress shows per layer). Verified: 59 passed locally (UI tests skip without Flet); 78 passed on Windows CI including tests/test_ui.py with real Flet.

---
## 2026-12-11 22:57 — mymaps-kml-export-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** KML export of selected polygon layers for Google My Maps: plots per field, or one file of field outlines built from each layer's corners.

**Why:** Selected polygon layers can now be exported as KML for Google My Maps. Plots per field writes one file per layer with every plot, named from the MiniGIS label or an attribute; field outlines writes one file with one polygon per layer, the smallest rectangle around its plots (its four corners, even for a rotated field) or the convex hull, named after the layer, so all fields end up in a single My Maps layer. AB lines are never included. Files carry a timestamp in their names, large layers are split to stay under My Maps' import limits, and outlines much larger than their plots are flagged for checking.

**Files:**
- `.patchpilot/changes/mymaps-kml-export-v1.json`  `new` → `c5adeb7630a31536`
- `README.md`  `d6c857420414da3c` → `44e1b07c38969767`
- `docs/architecture.md`  `7fd7ed51e9c22e04` → `bdc64f4bc2cfbb38`
- `mgis2x_manager/formats/kml.py`  `new` → `da2085cef3fe1711`
- `mgis2x_manager/jobs.py`  `0324d5d4781fc7fd` → `b029e26386ef1e1d`
- `mgis2x_manager/ops/mymaps_job.py`  `new` → `a01b84fee11704d8`
- `mgis2x_manager/ops/naming.py`  `d255f35138624fb7` → `9493f9f8ab2c4996`
- `mgis2x_manager/ops/outline.py`  `new` → `7019262249557bed`
- `mgis2x_manager/settings.py`  `aaa1f2e7bb08f393` → `e0b1caf1c3dbf52e`
- `mgis2x_manager/ui/mymaps_dialog.py`  `new` → `6f7e2fff76311b41`
- `mgis2x_manager/ui/project_view.py`  `a17bf459ac2543da` → `0de9487b4e1e14e5`
- `tests/test_mymaps.py`  `new` → `5d01efdacc396d01`
- `tests/test_ui.py`  `2de7a8ea70be2994` → `6f230dd31372c3b8`
- `pyproject.toml`  `0.4.0+b1` → `0.5.0+b1`

**Tests:** 75/75 tests · 75 passed, 6 skipped

**Notes:**

Milestone M3 of docs/SPEC_v0.2.md. New: ops/outline.py (monotone-chain convex hull, rotating-calipers minimum-area rectangle, shoelace area, fit check outline/plot area > 1.5), formats/kml.py (aabbggrr colours, shared styles, Placemark with ExtendedData, chunking at 2,000 placemarks or 5 MB unzipped, _partN files, optional KMZ with doc.kml), ops/naming.render_template/unique_stem ({project},{layer},{field},{date},{time},{n}), ops/mymaps_job.py (MyMapsOptions, plan_summary, run_mymaps; polygon layers only, lines and points reported as skipped; outlines computed in the source CRS and only their corners reprojected to EPSG:4326), ui/mymaps_dialog.py (mode radio, plot-name source incl. attributes, outline method, folder, filename template, timestamped subfolder, advanced: source EPSG, decimals, attributes, KMZ). jobs.py: JobResult.warnings + JobContext.warn for done-but-check items, shown under 'Check' in the result dialog. Project view: Export for Google My Maps button (enabled when a polygon layer is selected), Ctrl+M, per-project memory of the dialog choices, result dialog generalised (folders and how-to note per job). Not included: CSV with WKT (P1 extra in the spec). Verified: 75 passed locally (UI and pyproj tests skip without those packages); 98 passed on Windows CI. The first CI run caught area_ha rounded to 3 decimals; now 4 (1 m2).

---
## 2026-12-11 23:08 — home-settings-epsg-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Start screen with first-run setup and recent projects, a settings dialog, an EPSG picker, keyboard help, and a theme switch that redraws everything.

**Why:** The app now starts on a screen that asks once for the MiniGIS DLL folder and then lists recent projects to open with one click. A settings dialog holds the DLL folder, a default output folder for exports, the theme and the rules that group layers by field. EPSG codes are chosen from a list of common systems or typed and checked, with the system's name shown. F1 lists the keyboard shortcuts, Ctrl+O opens a project, and switching between light and dark now recolours the whole window while keeping the open project and the selection.

**Files:**
- `.patchpilot/changes/home-settings-epsg-v1.json`  `new` → `5d52291a1dabef58`
- `README.md`  `44e1b07c38969767` → `a391a4c1819c1710`
- `docs/architecture.md`  `bdc64f4bc2cfbb38` → `cce9aaab493b8632`
- `docs/development.md`  `e97d0af07baf2dc0` → `be2ab40e750fe8da`
- `mgis2x_manager/app.py`  `0b3fb6617c70583e` → `b610527b77c7f252`
- `mgis2x_manager/formats/crs.py`  `4162b9374a5db68a` → `3e409361b13c01a8`
- `mgis2x_manager/ops/groups.py`  `0e29174268f7719d` → `4dc7d4fb241480e4`
- `mgis2x_manager/settings.py`  `e0b1caf1c3dbf52e` → `fc291390ba1d63c2`
- `mgis2x_manager/ui/epsg.py`  `new` → `5702e857ed6d2e51`
- `mgis2x_manager/ui/export_dialog.py`  `1f5b27b230e05d73` → `7c6395777ce17d9e`
- `mgis2x_manager/ui/home.py`  `new` → `28f1cb0d14843774`
- `mgis2x_manager/ui/mymaps_dialog.py`  `6f7e2fff76311b41` → `02b6eb43a9d3cbb4`
- `mgis2x_manager/ui/project_view.py`  `0de9487b4e1e14e5` → `8f444ee73fa1339f`
- `mgis2x_manager/ui/settings_dialog.py`  `new` → `b68063002d4a75d3`
- `mgis2x_manager/vendor/clr.py`  `d55caec502041a27` → `5d64b8daae70e827`
- `tests/test_m4_ops.py`  `new` → `7f698cb67dead9bd`
- `tests/test_ui.py`  `6f230dd31372c3b8` → `0a9f3532361dfaaf`
- `pyproject.toml`  `0.5.0+b1` → `0.6.0+b1`

**Tests:** 79/79 tests · 79 passed, 6 skipped

**Notes:**

Milestone M4 of docs/SPEC_v0.2.md. settings.py: default_out_dir, recent list (add_recent/remove_recent/recent_projects, max 12, 'exists' flag). vendor/clr.check_dll_dir (name check for Modell.dll only; open_project now refuses a folder without it). formats/crs.check_epsg (built-in names for common codes, pyproj for the rest; unknown codes rejected when pyproj is present). ops/groups.parse_role_tokens and validate_regex (pattern must compile and have a group named field). New ui/home.py (setup card, Open, recent rows; missing files listed but not clickable), ui/settings_dialog.py (DLL folder with status, FlightHub import moved here, default output folder, theme, role words with reset, field pattern), ui/epsg.py (EpsgPicker used by the Export and My Maps dialogs). project_view: DLL and project text fields removed from the top bar; Open button picks a file; home/close button; settings and shortcut buttons; open_help; close_project; _populate split out of show_session; _rebuild builds the controls again into the same root (theme colours are fixed at build time) and is used by the theme toggle and after saving settings; default output folder offered in both export dialogs when the project has none remembered. Not done: drag-and-drop of a project file onto the window (Flet has no file-drop target for desktop windows); a filename-template setting (the My Maps dialog remembers its template per project instead). Verified: 79 passed locally; 108 passed on Windows CI with real Flet.

---
## 2026-12-11 23:13 — project-report-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Project report: one HTML or Markdown file summarising every layer and field group, with a list of what needs attention.

**Why:** A new Project report button writes one HTML or Markdown file for the open project. It lists every layer with its type, role, object and attribute counts, columns, field group and extent, sums up the field groups, and points out what needs attention: empty or unsupported layers, layers whose object and attribute-row counts differ, and layer names used more than once. The file name carries the project name and a timestamp.

**Files:**
- `.patchpilot/changes/project-report-v1.json`  `new` → `005723015e241bae`
- `README.md`  `a391a4c1819c1710` → `67f51c8b07d31a1d`
- `docs/architecture.md`  `cce9aaab493b8632` → `8b55d84911d16760`
- `mgis2x_manager/ops/report.py`  `new` → `cc372cc8bd59f12a`
- `mgis2x_manager/settings.py`  `fc291390ba1d63c2` → `cac62ab46ec9cf95`
- `mgis2x_manager/ui/project_view.py`  `8f444ee73fa1339f` → `6d1e7734e6815784`
- `mgis2x_manager/ui/report_dialog.py`  `new` → `f4017fdf89588b8b`
- `tests/test_report.py`  `new` → `745844b7bd022b4f`
- `tests/test_ui.py`  `0a9f3532361dfaaf` → `34147a1ae33ed645`
- `pyproject.toml`  `0.6.0+b1` → `0.7.0+b1`

**Tests:** 82/82 tests · 82 passed, 6 skipped

**Notes:**

First item of milestone M5 in docs/SPEC_v0.2.md. New ops/report.py (collect -> plain data, render_markdown, render_html with escaping and no scripts, run_report as a job; attention items are also reported as job warnings so they show under 'Check' in the result dialog), ui/report_dialog.py (format, folder, extents), project view button and settings key 'report' (last choices, app-wide). Extents load every exportable layer's features, so the job shows per-layer progress and can be cancelled. Verified: 82 passed locally; 112 passed on Windows CI.

---
## 2026-12-12 00:20 — export-presets-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Named presets in the Export and My Maps dialogs: save the whole setup under a name and load it again in any project.

**Why:** Both export dialogs now have a preset row. The whole setup of a dialog (formats, folders, coordinate system, My Maps mode, file-name template and so on) can be saved under a name such as "My Maps per field" and filled back in with one choice, in any project. Presets can be overwritten and deleted from the same row.

**Files:**
- `.patchpilot/changes/export-presets-v1.json`  `new` → `c168811e0d056cb4`
- `README.md`  `67f51c8b07d31a1d` → `2a47ad9e03419dad`
- `docs/architecture.md`  `8b55d84911d16760` → `bb4cd3584c9595de`
- `mgis2x_manager/ops/presets.py`  `new` → `1f5370a6c52188b7`
- `mgis2x_manager/settings.py`  `cac62ab46ec9cf95` → `6e71177e2b261214`
- `mgis2x_manager/ui/export_dialog.py`  `7c6395777ce17d9e` → `7dad262e6e330724`
- `mgis2x_manager/ui/mymaps_dialog.py`  `02b6eb43a9d3cbb4` → `2a42d55fd2ea8165`
- `mgis2x_manager/ui/preset_bar.py`  `new` → `601ee1cf609878ac`
- `mgis2x_manager/ui/project_view.py`  `6d1e7734e6815784` → `fb42e39c99361b73`
- `tests/test_presets.py`  `new` → `367174f40b6e2249`
- `tests/test_ui.py`  `34147a1ae33ed645` → `94c1a2ddc5ee9ee9`
- `pyproject.toml`  `0.7.0+b1` → `0.8.0+b1`

**Tests:** 84/84 tests · 84 passed, 6 skipped

**Notes:**

Second item of milestone M5 in docs/SPEC_v0.2.md. New ops/presets.py (settings['presets'][kind][name], kinds 'export' and 'mymaps', only known keys stored and returned, tolerant of damaged settings) and ui/preset_bar.py (dropdown loads, save-as field and button, delete, status line). ExportDialog and MyMapsDialog gained apply(d) to load a setup into their fields (a plot-name attribute missing from the current selection falls back to the MiniGIS label) and an optional presets=(settings, persist) argument; the project view passes it. Verified: 84 passed locally; 117 passed on Windows CI.

---
## 2026-12-12 00:24 — command-line-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Command line: list layers, export, export for My Maps and write the project report from a terminal, with the browser's filters, saved selection sets and presets.

**Why:** The tool can now run from a terminal. With a command, mgis2x-manager lists layers or runs the Shapefile/GeoJSON export, the Google My Maps export or the project report without opening the window, using the same filters as the layer browser, selection sets and presets saved in the app, and a dry-run option that shows what would be written. Without a command it starts the app as before. The command line does not need the UI packages.

**Files:**
- `.patchpilot/changes/command-line-v1.json`  `new` → `adbd59b7cebd9f25`
- `README.md`  `2a47ad9e03419dad` → `ba24aae6f6bd8fa3`
- `docs/architecture.md`  `bb4cd3584c9595de` → `5522bb043eaa05b9`
- `docs/development.md`  `be2ab40e750fe8da` → `881c41b018e619da`
- `mgis2x_manager/__main__.py`  `28a26c00b43de118` → `61ea471365557ce5`
- `mgis2x_manager/cli.py`  `new` → `45c6500e6da76849`
- `mgis2x_manager/ui/project_view.py`  `fb42e39c99361b73` → `3450cd08189eaca7`
- `mgis2x_manager/vendor/reader.py`  `c70f966ef4b6ef6e` → `b150e651336472c9`
- `tests/test_cli.py`  `new` → `c2c7c613f8044e15`
- `pyproject.toml`  `0.8.0+b1` → `0.9.0+b1`

**Tests:** 92/92 tests · 92 passed, 6 skipped

**Notes:**

Third item of milestone M5 in docs/SPEC_v0.2.md. New mgis2x_manager/cli.py: argparse subcommands layers/export/mymaps/report, common filters (--name, --type, --group, --min/--max-objects, --with/--without-attrs, --set), --preset for export and mymaps with command-line values winning, --dry-run, layers --json, -v for the full log, exit codes 0/1/2/130. Jobs run synchronously through JobRunner. The console script now points at cli.entry, which starts the app only when there are no arguments; __main__ does the same. The project loader moved from ui/project_view.py to vendor/reader.load_session so the command line never imports Flet (test_cli_does_not_import_flet checks it in a subprocess). Verified: 92 passed locally; 125 passed on Windows CI.

---
## 2026-12-12 09:05 — record-kit-update-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Update the change-record kit to the version the operator supplied.

**Why:** The change-recording kit is updated to the newer version supplied by the operator. Changes are now previewed before they are committed, the test run is measured by the tool instead of reported by the author, each change lists its own files, and lessons learned can be recorded with a change.

**Files:**
- `.patchpilot/changes/record-kit-update-v1.json`  `new` → `eded9df3ba44ca85`
- `.patchpilot/AGENT_WORKFLOW.md`  `572f9cbd5563c583` → `e9deea7e11f0ac97`
- `.patchpilot/QUICK.md`  `new` → `c2748dbee3dfe0ce`
- `.patchpilot/kit/KIT_VERSION`  `abe4409ef8dd3007` → `878eeb6e4668af75`
- `.patchpilot/kit/patchpilot_devlog.py`  `1175695838de7471` → `0e7b1bff67bd8187`
- `.patchpilot/kit/patchpilot_doclayout.py`  `34dbddd5266f4c70` → `d5bd7702f46b6ebc`
- `.patchpilot/kit/patchpilot_pipeline.py`  `d8bf056812c4b314` → `6e69218dba0ea8f5`
- `.patchpilot/kit/patchpilot_record.py`  `2b81eab6d687d26b` → `0011c6e8d9c23083`
- `.patchpilot/kit/patchpilot_version.py`  `65b27e0a2d7247d8` → `91e365ed7fbb1d95`
- `AGENTS.md`  `70944609187d6619` → `5e151cd5433dca3a`
- `docs/development.md`  `881c41b018e619da` → `266096d8ce630f00`
- `pyproject.toml`  `0.9.0+b1` → `0.10.0+b1`

**Tests:** 92/92 tests · 92 passed, 6 skipped in 0.39s

**Notes:**

Replaced .patchpilot/kit/ and AGENT_WORKFLOW.md with the supplied kit, added QUICK.md, refreshed the 'Recording changes' section of AGENTS.md from the kit's AGENTS-section.md and the matching line in docs/development.md. .patchpilot/changes/ untouched. Before installing: unpacked in an empty folder, read the workflow, scanned the code (only git and the test command are run; one file removal in the doc-layout conversion), tried --help and --learnings on a scratch clone. From now on: --preview before --commit, --test-cmd "python -m pytest -q", 'files' listed, 'learnings' filled when there is one.

Learnings:
- [tool] The kit first installed here was older than the operator's guideline for it; running the record tool's --help showed the missing options, and the operator then supplied the newer kit.
- [worked] Unpacking a supplied tool in an empty folder, reading its workflow and trying it on a scratch clone before installing it.

---
## 2026-12-12 09:25 — launcher-and-portable-build-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** A one-click launcher that sets up its own environment, and a portable build that runs on PCs with no Python, no .NET and no installer.

**Why:** The app can now be started in two new ways. run.bat in the repository folder creates its own Python environment on first run, installs pip and every package, checks for .NET and starts the app; later runs start at once. For PCs without Python there is a portable build: one zip to download from the Releases page, unzip and start, with its own .NET runtime inside and nothing to install. It is rebuilt and tested automatically from every change. A new doctor command reports whether a PC is ready to read MiniGIS projects.

**Files:**
- `.patchpilot/changes/launcher-and-portable-build-v1.json`  `new` → `1063fec9180eef33`
- `.github/workflows/tests.yml`  `4320dedc13d31c9a` → `e0e6056135725b29`
- `README.md`  `ba24aae6f6bd8fa3` → `5cebaba324559f37`
- `docs/TROUBLESHOOTING.md`  `39080c23e54b9afb` → `c0547703c6385b40`
- `docs/architecture.md`  `5522bb043eaa05b9` → `4723acb7a9f52d36`
- `docs/development.md`  `266096d8ce630f00` → `14a91d0789e47012`
- `mgis2x_manager/app.py`  `b610527b77c7f252` → `10ccda32d622b5c1`
- `mgis2x_manager/cli.py`  `45c6500e6da76849` → `8d3331500fe78f19`
- `mgis2x_manager/paths.py`  `new` → `ea960e6c62d93683`
- `mgis2x_manager/vendor/clr.py`  `5d64b8daae70e827` → `0b669a91ea6fa23d`
- `packaging/README-portable.txt`  `new` → `4a45307f425ab1f7`
- `packaging/cli_main.py`  `new` → `ae1f68ed914bd15e`
- `packaging/gui_main.py`  `new` → `6c6e82f671015a78`
- `packaging/mgis2x.spec`  `new` → `6c393bb30da5c31f`
- `run.bat`  `new` → `5ed877624c11b10e`
- `tests/test_packaging.py`  `new` → `ad78f5eb2d66e0a9`
- `pyproject.toml`  `0.10.0+b1` → `0.11.0+b1`

**Tests:** 97/97 tests · 97 passed, 6 skipped in 0.37s

**Notes:**

run.bat: finds Python 3.12+ (py -3 or python), creates .venv, runs ensurepip and pip upgrade, pip install -e . when pyproject.toml differs from the copy kept in .venv, checks dotnet --list-runtimes for 7+, offers winget installs (skipped when MGIS2X_NO_PROMPT is set), passes arguments on. New mgis2x_manager/paths.py (is_frozen, app_dir, default_dll_dir, bundled_dotnet_root, bundled_runtime_version, write_runtime_config). vendor/clr.py: sets DOTNET_ROOT to the bundled runtime and loads the CLR with an explicit runtimeconfig for it; runtime_directory(). cli.py: doctor command (version, packaged or source, .NET origin and folder, readiness, DLL folder); default DLL folder falls back to _dll next to the program. app.py uses default_dll_dir. packaging/: PyInstaller spec with two programs (window, console) in one folder, entry scripts, readme for the zip. Workflow: test job also runs run.bat doctor and run.bat layers --help; new portable job (push only) downloads the UI toolkit's window archive into its package folder, builds, adds .NET runtime 8 with the official install script, smoke-tests (doctor ready, CLR from the bundled folder, window process started from the bundled archive after clearing the user cache), uploads the zip as an artifact and, on main, publishes it as the rolling pre-release 'portable-latest' (tag moved each time). Found on the way, all in CI: (1) the CLR loader asked the bundled .NET 8 for version 11 because it took the newest runtime installed on the build machine; (2) the UI toolkit downloads its window program on first start unless its archive is inside the package. Not verified: the portable build on a real PC without .NET and without internet (CI machines have both); the unsigned-program warning text; the vendor DLLs with the bundled runtime.

Learnings:
- [tool] A packaged Python program that loads .NET through pythonnet needs an explicit runtimeconfig for its bundled runtime; otherwise the loader asks for the newest runtime installed on the PC.
- [tool] Flet 1.0.3 downloads its desktop window program on first start unless flet-windows.zip is placed in flet_desktop/app before packaging.
- [worked] A smoke test in CI that starts the packaged programs and checks where the runtime and the window process were loaded from caught both packaging faults before any user saw them.

---
## 2026-12-14 10:46 — native-mgis2x-reader-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Read .mgis2x projects directly, without the MiniGIS DLLs or .NET, using the format description from the operator's inspection run; add a command that compares this reader with the DLL reader on a real project.

**Why:** Projects can now be read without the MiniGIS DLLs and without .NET. The operator's inspection of a real project showed that everything is stored inside the project file and gave its exact layout, so the tool now has its own reader. The command line uses it whenever the DLLs are not available, and a new check-reader command reads one project both ways and lists every difference, so the built-in reader can be confirmed on real projects before the app window relies on it. Field grouping now also pairs layers whose names differ only by brackets or missing spaces, and the findings are written up in docs/VENDOR_API.md.

**Files:**
- `.patchpilot/changes/native-mgis2x-reader-v1.json`  `new` → `356f4210666471d2`
- `README.md`  `5cebaba324559f37` → `8d8f6b7cd6b2e469`
- `docs/VENDOR_API.md`  `new` → `4e9f26a7e4f99b5e`
- `docs/architecture.md`  `4723acb7a9f52d36` → `1716dcca653c3de4`
- `docs/development.md`  `14a91d0789e47012` → `f9262271b73ea48e`
- `mgis2x_manager/cli.py`  `8d3331500fe78f19` → `2547ab4f3be4ac18`
- `mgis2x_manager/formats/mgis2x_native.py`  `new` → `cdbcdc70d302f2aa`
- `mgis2x_manager/formats/pbwire.py`  `new` → `727ad39e56935f7d`
- `mgis2x_manager/model.py`  `2eb662ad6ad75b9b` → `3483a36a83fc97a7`
- `mgis2x_manager/ops/groups.py`  `4dc7d4fb241480e4` → `5f60d3f94b5774e6`
- `tests/mgis_builder.py`  `new` → `810cc71060387a6d`
- `tests/test_cli.py`  `c2c7c613f8044e15` → `a92e4712b7bb9404`
- `tests/test_native_reader.py`  `new` → `ef0f1cbbe3968df4`
- `tools/inspect_vendor.py`  `92cb9ca021e17420` → `6e86075bb76f328e`
- `pyproject.toml`  `0.11.0+b1` → `0.12.0+b1`

**Tests:** 108/108 tests · 108 passed, 6 skipped in 0.35s

**Notes:**

Inputs: the operator's report.md, report.json and .proto from tools/inspect_vendor.py on one 157-layer project (not committed; they contain layer names and local paths). New formats/pbwire.py (protobuf wire reader on offsets, plus encoders) and formats/mgis2x_native.py (cProject/cMap/cLayer/cFileInformation/geometry/DataTableProtobuf/Folders by field number; metadata on open, features decoded on demand; attribute cells converted by column type with decimal comma accepted; Layer.folder from FolderGuid). model.Layer gained 'folder'. cli.py: --reader auto|dll|native (auto falls back to the built-in reader with a note on stderr), check-reader command (diff_sessions between both readers, tolerance 1e-6). ops/groups.py: brackets separate words; keys that differ only by separators merge (real names pair 'X.shp' with 'X_AB.shp', with variants such as 'X_AB(1).shp' and a missing space). tools/inspect_vendor.py v2: unloadable types are skipped instead of failing the whole type list (Modell.dll references Windows Forms), per-project errors are printed in report.md. docs/VENDOR_API.md answers Q1-Q9 (Q4 still open). Tests: tests/mgis_builder.py builds the same project as file bytes and as stand-in vendor objects; test_native_reader.py checks both readers agree, decodes the real file's first 16 bytes as the schema predicts, and covers the command line. Timing on a synthetic project of real size (5 MB, 22,620 objects): open 0.03 s, all features 0.6 s. Not verified: any real .mgis2x file (none is available here); object order within a layer that mixes geometry kinds; labels of label-layer objects (kept empty, as the DLL path does); multi-part geometries are flattened as in the DLL path. The app window is unchanged and still requires the DLL folder.

Learnings:
- [mistake] The inspection script lost its whole type listing because one type's namespace could not be loaded; the try/except was around describing a type, not around reading its namespace. Guard each item of a reflection loop separately.
- [mistake] The inspection report showed a project with a wrong path as an empty section with no error, because project-level errors were collected but never printed.
- [worked] Asking the vendor's own serialiser for its schema turned a proprietary-DLL dependency into a documented file format.

---
## 2026-12-14 11:01 — native-reader-fixes-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Fix three mismatches the operator's first check-reader run showed in the built-in reader, and make check-reader print a short grouped summary.

**Why:** The built-in project reader now agrees with the MiniGIS DLLs on the three points the first real comparison turned up: column types are named the same way, an empty cell counts as no value, and measures return their text. The comparison also showed that the DLLs misread decimal numbers on a PC that uses a decimal comma (a plot area of 8.25 came back as 825), which the built-in reader gets right. The check-reader command now prints a short summary with one example per kind of difference instead of hundreds of lines.

**Files:**
- `.patchpilot/changes/native-reader-fixes-v1.json`  `new` → `e076097d12674594`
- `README.md`  `8d8f6b7cd6b2e469` → `64e5db998ae2bc31`
- `docs/TROUBLESHOOTING.md`  `c0547703c6385b40` → `c53120bd7673a0ea`
- `docs/VENDOR_API.md`  `4e9f26a7e4f99b5e` → `ce03cae2bbc70783`
- `mgis2x_manager/cli.py`  `2547ab4f3be4ac18` → `73d2309ba3c7e72d`
- `mgis2x_manager/formats/mgis2x_native.py`  `cdbcdc70d302f2aa` → `ca31b83ffd53fb0d`
- `mgis2x_manager/ops/diff.py`  `44c5a28cc63be74e` → `63bd68bbc3c70476`
- `tests/mgis_builder.py`  `810cc71060387a6d` → `a1bfee722bc487be`
- `tests/test_native_reader.py`  `ef0f1cbbe3968df4` → `57d968ec37be6858`
- `pyproject.toml`  `0.12.0+b1` → `0.12.1+b1`

**Tests:** 110/110 tests · 110 passed, 6 skipped in 0.43s

**Notes:**

From the operator's check-reader output on a 157-layer project (20,759 objects; layers and counts matched). formats/mgis2x_native.py: clean_type keeps the type name before the first comma (file stores assembly-qualified names); convert_value returns None for an empty cell in every column type; measure objects return their label text. ops/diff.py: compare_readers and format_comparison group differences (layers, coordinates, labels, per attribute column with counts for 'empty vs no value' and 'decimal point lost', one example each); cli check-reader uses them. Docs: VENDOR_API.md section on the first comparison, TROUBLESHOOTING entry for the decimal misread. Still unexplained: positions of label-layer objects differed between the readers; the new output prints both values so the next run shows which side is off. The DLL reader's decimal misread is not fixed here (it is inside the vendor DLL's use of the PC's regional settings); the plan is to make the built-in reader the default once the next run confirms it.

Learnings:
- [mistake] The first check-reader printed every difference as a full line; a 157-layer project produced 461 lines and the report cut off after 60. A comparison tool should group differences by kind and show one example each.
- [note] MiniGIS stores decimals with a point; its DLLs parse them with the PC's regional settings, so on a decimal-comma PC 8.25 is read as 825.

---
## 2026-12-14 12:04 — builtin-reader-default-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** The app window and the command line read projects with the built-in reader by default; the MiniGIS DLLs become an option in Settings.

**Why:** Projects now open without the MiniGIS DLLs and without .NET

The program's own reader is used everywhere by default: in the app window, the portable build and the command line. The start screen no longer asks for a DLL folder. Reading through the MiniGIS DLLs is still possible: choose it under Settings (Read projects with), or use --reader dll on the command line.

Why: on two real projects (157 and 226 layers) both readers agreed on every layer, count, column and label. The only differences were decimals that the DLLs read wrongly on a PC with a decimal comma (8.25 came out as 825, in exports too) and label positions, which only the built-in reader returns.

**Files:**
- `.patchpilot/changes/builtin-reader-default-v1.json`  `new` → `be05a3d46109d128`
- `README.md`  `64e5db998ae2bc31` → `5710d34e7bd61a08`
- `packaging/README-portable.txt`  `6338326455436ca8` → `87788fa37f11e8c2`
- `mgis2x_manager/settings.py`  `6e71177e2b261214` → `c050861a1c32dc01`
- `mgis2x_manager/app.py`  `10ccda32d622b5c1` → `150f3ee94fa50a48`
- `mgis2x_manager/cli.py`  `73d2309ba3c7e72d` → `73e373d933c87095`
- `mgis2x_manager/ui/home.py`  `28f1cb0d14843774` → `9103258eac7691e0`
- `mgis2x_manager/ui/project_view.py`  `3450cd08189eaca7` → `530f96333b1c5455`
- `mgis2x_manager/ui/settings_dialog.py`  `b68063002d4a75d3` → `f18530192f907758`
- `tests/test_cli.py`  `a92e4712b7bb9404` → `29d369be7fadc8b5`
- `tests/test_native_reader.py`  `57d968ec37be6858` → `20a7175f8616b643`
- `tests/test_ui.py`  `94c1a2ddc5ee9ee9` → `c5724893b16ffcb8`
- `pyproject.toml`  `0.12.1+b1` → `0.12.2+b1`

**Tests:** 110/110 tests · 110 passed, 6 skipped in 0.55s

**Notes:**

settings.py: new key reader ('builtin' default, 'dll') and uses_dlls(). ui/project_view.py: default loader is ProjectView._load, which picks the reader from settings; the DLL folder is checked only with reader=dll. ui/home.py: setup card and disabled Open button only with reader=dll. app.py: .NET is probed only with reader=dll and falls back to the built-in reader for that run when it is missing. ui/settings_dialog.py: Read-projects-with drop-down; DLL status says 'Not needed' with the built-in reader. cli.py: --reader auto means built-in unless settings say dll; doctor prints which reader is used (its exit code still reports DLL support, the portable smoke test relies on it). Label layers now carry one point per label (the DLL reader returned none), so they can be exported as points. Not checked: the app window on the operator's PC after this change; Windows CI passed on the branch before recording.

Learnings:
- [note] On real projects the MiniGIS DLLs lose the decimal point of attribute numbers on a decimal-comma PC (8.25 becomes 825); the built-in reader parses the stored text itself and is right.
- [correction] The operator could not find Export in the web page: it only appeared after ticking a layer. Keep the main action visible from the start.

---
## 2026-12-14 12:42 — experiment-builder-core-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder core: plot grids, AB lines, maintenance lines and spray experiments from a pattern, as tested plain-Python logic.

**Why:** First part of the experiment builder, the replacement for MiniGIS's "Editor parcel experiment". The app can now work out a whole plot experiment from a pattern: the plot rectangles with their attribute rows, the AB lines for ways and alleys, maintenance lines, machine widths with sections, value patterns for widths and lengths, and spray experiments with their lane. Nothing is visible in the app yet: this is the calculation only, with tests; the screen, data import and saving follow.

**Files:**
- `.patchpilot/changes/experiment-builder-core-v1.json`  `new` → `2f29e992249587a5`
- `mgis2x_manager/ops/experiment.py`  `new` → `b7dc53113817471c`
- `tests/test_experiment.py`  `new` → `593dedc4130ac0aa`
- `docs/architecture.md`  `1716dcca653c3de4` → `a0048cf16b2c5512`
- `pyproject.toml`  `0.12.2+b1` → `0.13.0+b1`

**Tests:** 131/131 tests · 131 passed, 1 skipped in 0.46s

**Notes:**

New ops/experiment.py and tests/test_experiment.py, written from a behaviour spec of MiniGIS V2's parcel experiment editor (program files of April 2023), not from vendor code. Kept the same: value-list sizes (rows+1 for lengths and ways), plot ring order, attribute columns and feature ids (2100, 1101-1104), layer roles (1 lines, 2 parcel, 4 irrigation), colours, line naming with zero-based zero-padded numbers, the machine rules (one alley per pass with sections > 1, floor(width/machine) alleys per plot with one section, way lines ending at the centre of an incomplete last pass), maintenance line filter, spray lane and its points. Deliberate differences: section count 0 is refused (MiniGIS divides by zero); a chosen but missing pattern is an error instead of a stale preview; maintenance alley lines end at the real top of the grid (MiniGIS uses the pattern value after the last row); DATE and TIME use a fixed format (dd.mm.yyyy, HH:MM) instead of the PC's; line names default to English (Alley, Way, Maintenance) and are options, MiniGIS uses its interface language. Not verified against a project made by MiniGIS itself: the operator still has to supply one. Work is on the branch experiment-builder at the operator's request; main is untouched. Next: pattern XML files compatible with MiniGIS, clipboard and file import, the builder screen with preview, export, then writing experiments into .mgis2x.

---
## 2026-12-14 12:44 — experiment-builder-import-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder: plot data from the clipboard or a delimited file, including files that carry plot and gap sizes.

**Why:** The experiment builder can now take plot data from outside: a block of cells copied from a spreadsheet, where each cell names a plot and an empty cell leaves the plot out, or a file with a row and a column number per line (Schlingmann, Haldrup, piaf and WINTERSTEIGER layouts are built in). Files can also set the plot widths, plot lengths and way widths. Mistakes in a file are reported with the line number. Still calculation only: the screen follows.

**Files:**
- `.patchpilot/changes/experiment-builder-import-v1.json`  `new` → `4eb6f5011bfe7305`
- `mgis2x_manager/ops/experiment_import.py`  `new` → `937ed879a842ee08`
- `tests/test_experiment_import.py`  `new` → `b6ab7716b2d58b35`
- `docs/architecture.md`  `a0048cf16b2c5512` → `7cd67f40bbe76da6`
- `pyproject.toml`  `0.13.0+b1` → `0.14.0+b1`

**Tests:** 139/139 tests · 139 passed, 1 skipped in 0.52s

**Notes:**

New ops/experiment_import.py and tests. Same matching rules as MiniGIS: clipboard lines reversed so the top line is the top row; row-and-column files set the grid size from the highest numbers, give every other column to the plot as text, and plots the file does not mention are removed, then '||' is renumbered. Dimension lists become ops.experiment.Overrides; base widths default to 0 when widths are given. Differences from MiniGIS, all deliberate: clipboard lines of unequal length are padded (MiniGIS flattens the cells and shifts every later plot); dimension values are compared as numbers, so 150 and 150.0 agree; a non-numeric row or column is an error with its line number instead of a silent failure; a row or column with no dimension value is an error; a UTF-8 byte order mark is ignored. Not done: MiniGIS's 'import with coordinates' assignment (not offered in the experiment editor), the import preview dialog of the Haldrup pattern, user-defined import patterns on disk and the pattern editor. The name used when an imported column clashes with a typed column is '<name>_1'; MiniGIS's exact suffix is unknown and should be checked on a real import.

---
## 2026-12-14 12:57 — experiment-builder-presets-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder: starter designs, saved designs, and MiniGIS pattern files in and out.

**Why:** The experiment builder now has designs to start from: eleven starter designs in categories (small-plot yield trials, mixed plot sizes, machine-width trials, demonstration, maintenance, spray trials), and designs, width and length patterns and machines can be saved under a name for all projects. Pattern files from MiniGIS can be read and written, so existing patterns can be brought across. Still without a screen.

**Files:**
- `.patchpilot/changes/experiment-builder-presets-v1.json`  `new` → `2deba1494e0e0538`
- `mgis2x_manager/ops/experiment_presets.py`  `new` → `daecaced0528f4fd`
- `tests/test_experiment_presets.py`  `new` → `bccef07d8aa9021d`
- `docs/architecture.md`  `7cd67f40bbe76da6` → `0fd99b157c70673d`
- `pyproject.toml`  `0.14.0+b1` → `0.15.0+b1`

**Tests:** 154/154 tests · 154 passed, 1 skipped in 0.44s

**Notes:**

New ops/experiment_presets.py and tests. MiniGIS ships only one experiment pattern (Default) and one machine, so the starter designs are our own; every one builds and passes the machine width check (tested). Saved designs live in settings under experiment_presets, value patterns under experiment_value_patterns[kind], machines under experiment_machines; reading is tolerant of damaged entries. A saved design replaces the starter design of the same name (case ignored) until it is deleted. The XML layout (ArrayOfExperimentPattern / ExperimentPattern with elements named after the MiniGIS properties, ArrayOfValuesPattern, ArrayOfMachinePattern, xsi:nil for missing patterns) follows what .NET's XmlSerializer writes for those classes; it has NOT been checked against a real file, because the operator's PC had none. Check with a real experiment_patterns.xml as soon as one is available. MiniGIS's older pattern format (parcel_pattern.xml) is not read.

---
## 2026-12-14 12:57 — experiment-builder-placement-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder: place a built experiment on the map, pivot it around a corner, align it to one or two drawn lines.

**Why:** A built experiment can now be placed: any of its four corners goes to a chosen point at a chosen angle, it can be turned around any corner, one edge can be laid along a drawn line (with a start point, a sideways distance and either side of the line), and a corner can be put exactly where two drawn lines cross, with the rows along the first line. Plot attributes, areas and line lengths are unchanged by placing. Still calculation only; the map view will call this.

**Files:**
- `.patchpilot/changes/experiment-builder-placement-v1.json`  `new` → `22141f91ec35e9bb`
- `mgis2x_manager/ops/experiment_place.py`  `new` → `44360b0519b97d23`
- `tests/test_experiment_place.py`  `new` → `4cf2e979c6d15312`
- `mgis2x_manager/ops/experiment.py`  `b7dc53113817471c` → `87172c6d1f2641c9`
- `pyproject.toml`  `0.15.0+b1` → `0.16.0+b1`

**Tests:** 154/154 tests · 154 passed, 1 skipped in 0.44s

**Notes:**

New ops/experiment_place.py and tests; ops/experiment.py gained Experiment.angle, translate(), grid_size(), and rotate() now also moves the origin and adds to the angle. Angles are degrees counter-clockwise, 0 = rows run west to east. In MiniGIS the builder always creates the grid north-up at the screen centre and the user rotates it on the map afterwards; aligning to lines is new. With two lines that are not at a right angle the grid follows the first line and Alignment.skew reports the difference. Work in the map's projected CRS (metres); nothing here reprojects. MiniGIS stores a layer's rotation as cLayer.LayerAngle (field 31); its sign convention is unknown and matters only once experiments are written into .mgis2x.

---
## 2026-12-14 13:05 — experiment-builder-export-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder: export a built experiment to GeoJSON and Shapefile; sizes typed as text.

**Why:** A built experiment can now be written to files: the plots as <name>, the guidance and maintenance lines as <name>_AB and the lane points of a spray experiment as <name>_AB_points, as GeoJSON, Shapefile or both, optionally converted to another coordinate system. Plot attributes (row, column, name, area and any imported data) go with the plots. A size can now be given as text: one number, or a repeating sequence such as "8 4" or "3x1.5 6".

**Files:**
- `.patchpilot/changes/experiment-builder-export-v1.json`  `new` → `db88ae781527b0ea`
- `mgis2x_manager/ops/experiment_export.py`  `new` → `fae7971a830b33f8`
- `tests/test_experiment_export.py`  `new` → `61ae010e65294921`
- `mgis2x_manager/ops/experiment.py`  `87172c6d1f2641c9` → `fcd126a4a7bfa609`
- `docs/architecture.md`  `0fd99b157c70673d` → `6c232040e71b4bc0`
- `pyproject.toml`  `0.16.0+b1` → `0.17.0+b1`

**Tests:** 196/196 tests · 196 passed in 0.82s

**Notes:**

New ops/experiment_export.py (ExperimentExportOptions, experiment_layers, planned_files, run_experiment_export as a job) reusing the existing GeoJSON and Shapefile writers; ops/experiment.py gained values_from_text() and values_to_text(). In size text a comma is always a decimal comma; values are separated by spaces or semicolons. Layer names follow MiniGIS (<name>.shp, <name>_AB.shp); MiniGIS keeps lane points inside the line layer, files cannot mix geometry types so they get their own layer. Without an EPSG the Shapefile has no .prj and the job warns.

---
## 2026-12-14 13:06 — experiment-builder-screen-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder screen: designs by category, live drawing, settings, plot data, placement and export.

**Why:** New Experiment builder screen (button at the top). Pick a starter design or one of your own, change rows, columns, sizes, machine, maintenance lines or spray lane, and the drawing and the plot count follow at once. Sizes take one number or a repeating sequence such as "8 4". Designs can be saved under a name and category, and read from a MiniGIS pattern file. Plot names and data can be pasted from a spreadsheet or loaded from a seeder file. The experiment is placed by one corner, an angle and a coordinate system, and exported as GeoJSON or Shapefile.

**Files:**
- `.patchpilot/changes/experiment-builder-screen-v1.json`  `new` → `6eba3a89053e4129`
- `mgis2x_manager/ui/experiment_builder.py`  `new` → `a9880acbf2f4dbc2`
- `mgis2x_manager/ui/project_view.py`  `530f96333b1c5455` → `ddd66c6ed448c8c0`
- `tests/test_ui.py`  `c5724893b16ffcb8` → `9b716902020f7109`
- `docs/architecture.md`  `6c232040e71b4bc0` → `a30506cc594de50e`
- `README.md`  `5710d34e7bd61a08` → `4953141be4ff2c89`
- `pyproject.toml`  `0.17.0+b1` → `0.18.0+b1`

**Tests:** 208/208 tests · 208 passed in 1.39s

**Notes:**

New ui/experiment_builder.py (ExperimentBuilderView, draw_experiment, summary_text), wired into ui/project_view.py as a third view beside the start screen and the layer list (open_builder / close_builder; a theme rebuild keeps what was typed via restore()). There is no basic/advanced switch as in MiniGIS: advanced mode is set when a sequence or a path between columns is typed, which gives the same output for every starter design (tested). The drawing shows the grid outline only above 4000 plots. Placement by typed coordinates is a stand-in until the map view exists; align-to-line and pivot are in ops/experiment_place.py and not on the screen yet. Not on the screen yet either: managing saved value patterns, editing import layouts, MiniGIS's export tab. Looked at in a browser build of the app in light and dark theme; not tried in the Windows desktop window.

---
## 2026-12-14 13:19 — experiment-builder-colours-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Experiment builder: the drawing gets its own colours and a colour key.

**Why:** The experiment builder's drawing has new colours of its own instead of the MiniGIS ones: plots in two alternating green tones per row (blue for a spray experiment), guidance lines in indigo, maintenance lines dashed in amber, and a pink ring on the corner the experiment is placed by. A colour key under the drawing names what is shown. The colours follow the light and dark theme.

**Files:**
- `.patchpilot/changes/experiment-builder-colours-v1.json`  `new` → `7b99fd6fd810938e`
- `mgis2x_manager/ui/experiment_builder.py`  `a9880acbf2f4dbc2` → `5038b9d9cde7bde5`
- `tests/test_ui.py`  `9b716902020f7109` → `bf5cad02fcaf944e`
- `pyproject.toml`  `0.18.0+b1` → `0.18.1+b1`

**Tests:** 209/209 tests · 209 passed in 1.16s

**Notes:**

ui/experiment_builder.py: palette(theme, spray) and legend_row(); draw_experiment() no longer uses ops.experiment.COLOR_*. Those constants stay: they are the colours MiniGIS gives the layers and are meant for writing projects. Exported files carry no colours, so nothing outside the screen changes. Looked at in a browser build in light and dark theme.

---
## 2026-12-14 13:39 — experiment-builder-test-fix-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Fix a placement test that failed in the Windows test run.

**Why:** Fixed a test of experiment placement that failed in the automatic Windows test run. The program itself is unchanged.

**Files:**
- `.patchpilot/changes/experiment-builder-test-fix-v1.json`  `new` → `58466ab17e9eab43`
- `tests/test_experiment_place.py`  `4cf2e979c6d15312` → `84334a977eb6bd09`
- `pyproject.toml`  `0.18.1+b1` → `0.18.2+b1`

**Tests:** 209/209 tests · 209 passed in 1.46s

**Notes:**

tests/test_experiment_place.py compared a list of coordinate pairs with pytest.approx in one go, which the pytest version in the Windows run refuses (nested data). It now compares pair by pair. The three commits before this one show a failed run for this reason only.

---
## 2026-12-14 15:34 — add-trial-to-project-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Write a trial from the field planner into a new copy of a MiniGIS project

**Why:** New button "Add a trial…" (and command add-trial): a trial made in the field planner, saved there as "Trial file for MiniGIS", is put into a new copy of the open project as a plot layer and a line layer in a folder of its own. The open project is never changed, and the new file is read back and compared before it is kept. Not yet tried: opening such a file in MiniGIS.

**Files:**
- `.patchpilot/changes/add-trial-to-project-v1.json`  `new` → `050b219b2e350087`
- `mgis2x_manager/formats/mgis2x_write.py`  `new` → `2ac16f83f646f67f`
- `mgis2x_manager/ops/trial_file.py`  `new` → `8b1d9cb8b16e7cb2`
- `mgis2x_manager/cli.py`  `73e373d933c87095` → `f599eb4e2f0049e6`
- `mgis2x_manager/ui/project_view.py`  `ddd66c6ed448c8c0` → `4e60acb0fa5c77a2`
- `tests/test_trial_file.py`  `new` → `8150f79a331462ed`
- `tests/test_ui.py`  `bf5cad02fcaf944e` → `dc31e8086cb280e4`
- `README.md`  `4953141be4ff2c89` → `d72cf4c295020444`
- `docs/architecture.md`  `a30506cc594de50e` → `b69669c70b7997b1`
- `docs/status.md`  `57c83535c23bf553` → `6f9ec206982fa271`
- `pyproject.toml`  `0.18.2+b1` → `0.19.0+b1`

**Tests:** 216/216 tests · 216 passed in 1.41s

**Notes:**

First code that writes .mgis2x. formats/mgis2x_write.py copies the source byte for byte and inserts two layers, the experiment name (map field 6) and a folder entry (project field 20) where MiniGIS's AddExperiment puts them (index 3 when the first folder is the special one, else 0). Column type names and the decimal sign are copied from the project's own tables because MiniGIS writes and reads decimals with the PC's culture; with no decimal to copy, non-whole floats are left empty. Coordinate system fields 32/33 are copied from an existing layer. ExperimentPattern (38) is not written. Whether MiniGIS opens the result is unverified (Q4).

---
## 2026-12-14 20:22 — compare-exports-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** New command compare-exports: our export files against the same made by MiniGIS, with a list of what to change in ours.

**Why:** New command compare-exports: give it the files our tools wrote and the same trial or layers as MiniGIS wrote them, and it lists every difference and what to change in our exports. It reads MiniGIS projects, GeoJSON, KML, shapefiles, the WINTERSTEIGER zip and the Trimble AgGPS folder, as files, folders or zips. Shapes are paired by where they lie, so another order or a constant offset is reported once. Tried on made-up files only; the real comparison needs files made in MiniGIS.

**Files:**
- `.patchpilot/changes/compare-exports-v1.json`  `new` → `0b3452f756e53938`
- `mgis2x_manager/ops/export_compare.py`  `new` → `65137bb5fe420d23`
- `mgis2x_manager/cli.py`  `f599eb4e2f0049e6` → `e47cffe390dfef21`
- `tests/export_files.py`  `new` → `7ba39ba27a2f4a62`
- `tests/test_export_compare.py`  `new` → `5f5e45a7708548ac`
- `README.md`  `d72cf4c295020444` → `d5b4b5def724f2f3`
- `docs/architecture.md`  `b69669c70b7997b1` → `8e554b211119acbe`
- `pyproject.toml`  `0.19.0+b1` → `0.20.0+b1`

**Tests:** 188/188 tests · 188 passed, 1 skipped in 0.57s

**Notes:**

ops/export_compare.py is self-contained: own stdlib readers for .shp/.dbf (keeps raw field types, widths, ring closure and direction, sidecars), GeoJSON, KML, and a wire-level census of .mgis2x layers (layer scalar fields, per-shape scalar fields with value counts, table name, raw column types, decimal sign) plus project and map level fields. Layers pair by name key (dates, part numbers and utm/lonlat tails removed; exact name for projects and AgGPS) then by distance under 500 m; shapes pair by nearest centre within --match after a common offset is removed. Findings carry level fix/check/note and advice; rules per format detail are in _fact_rule. Machine layouts: AgGPS paths are normalised (<client>/<farm>/<field>, <position>.pos, <work to do>/) and compared as sets; zips with the same name key are compared on member names and packing. pyproj is only used when one side is metres and the other degrees. Identical project layers are counted in a note, not listed. tests/export_files.py writes shapefiles independently of the program's writers. Verified: 15 new tests; by hand, the planner's real export functions run under node (GeoJSON, KML, Shapefile, WINTERSTEIGER zip, AgGPS folder, trial file through add-trial) compared with themselves give no differences, and against a copy placed 30 cm east give exactly one offset finding per layer. Not verified: anything against a file made by MiniGIS; field names beyond those in docs/VENDOR_API.md are shown by number only. No guess is made about which unknown layer fields matter: all are listed.

Learnings:
- [note] Counting decimals of coordinates from parsed binary doubles gives noise (a round coordinate reads as 0 decimals); only text formats are compared on decimals, and only when ours is coarser than a millimetre.

---
## 2026-12-15 21:16 — made-up-example-names-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** Example names in the docs, help texts and tests are made up; no real farm or institution is named.

**Why:** The example names in the README, the spec, the help texts and the tests are now made up (Lindmark, Granholt, Northlab). No real farm or institution is named any more. Nothing in the app works differently.

**Files:**
- `.patchpilot/changes/made-up-example-names-v1.json`  `new` → `c2827b45830f7db8`
- `README.md`  `d5b4b5def724f2f3` → `4f7b58c38718fe40`
- `docs/SPEC_v0.2.md`  `dd9a65d972031b34` → `b0c9819b275fb4a8`
- `mgis2x_manager/cli.py`  `e47cffe390dfef21` → `580b94349b980e88`
- `mgis2x_manager/ops/filter.py`  `a72d01bd742ef18c` → `102bbf498492a262`
- `mgis2x_manager/ops/groups.py`  `5f60d3f94b5774e6` → `c184fb963798e973`
- `mgis2x_manager/ui/settings_dialog.py`  `f18530192f907758` → `a23863e251bf2e77`
- `tests/test_browser_ops.py`  `6e2cd4d25a55ced1` → `5114275a00ad9031`
- `tests/test_cli.py`  `29d369be7fadc8b5` → `6f046bed468c5939`
- `tests/test_export.py`  `136a29761b16f4fe` → `1cf294887cf4b977`
- `tests/test_export_compare.py`  `5f5e45a7708548ac` → `d7df10f8c67f92c5`
- `tests/test_mymaps.py`  `5d01efdacc396d01` → `f64188a59ef2949a`
- `tests/test_report.py`  `745844b7bd022b4f` → `2772b176e8006365`
- `tests/test_tools.py`  `414646cd0261b533` → `0652308c6fa6f610`
- `tests/test_ui.py`  `dc31e8086cb280e4` → `1e8b26380fc545a4`
- `pyproject.toml`  `0.20.0+b1` → `0.20.1+b1`

**Tests:** 231/231 tests · 231 passed in 1.71s

**Notes:**

Text-only swap of example names: Vollebekk -> Lindmark, Staur -> Granholt, NMBU -> Northlab, VB26 -> LM26, in every case form. Touches the README, docs/SPEC_v0.2.md, docstrings and one help text in settings_dialog.py, and test data. No behaviour changes; the default role words and grouping rules are as before. Keep to made-up names in examples from here on.

Learnings:
- [correction] Examples in docs, help texts and tests must use made-up place and institution names, not the names of real farms or institutions.

---
## 2026-12-18 18:51 — compare-trial-file-v1  (applied)

Project orientation: see `docs/status.md`.

**What:** compare-exports takes the planner's trial file against a MiniGIS project, and can set the trials' positions aside.

**Why:** The export comparison now takes the field planner's trial file directly: it is written into a copy of MiniGIS's project the way "Add a trial…" writes it, and only the trial's layers are compared with MiniGIS's. With --ignore-position, a trial placed somewhere else is first turned and moved onto ours, so sizes, spacing, columns, values and settings are compared and the report says how far apart and at what angle the two lay. Tried on made-up files only.

**Files:**
- `.patchpilot/changes/compare-trial-file-v1.json`  `new` → `307fd8a5d9ea6393`
- `mgis2x_manager/ops/export_compare.py`  `65137bb5fe420d23` → `455115123af70254`
- `mgis2x_manager/cli.py`  `580b94349b980e88` → `5e015c436fe432bf`
- `tests/test_export_compare.py`  `d7df10f8c67f92c5` → `fe66a871cf1252f0`
- `README.md`  `4f7b58c38718fe40` → `5d473f5e2ff100aa`
- `docs/architecture.md`  `8e554b211119acbe` → `a727d06f3ba5e564`
- `pyproject.toml`  `0.20.1+b1` → `0.20.2+b1`

**Tests:** 192/192 tests · 192 passed, 1 skipped in 0.61s

**Notes:**

ops/export_compare.py: Bundle gains trials (files ending .trial.json or holding the pheno-trial-file schema) and project_bytes. compare_bundles turns each of our trial files into tables with trial_tables(): read_trial_file + to_experiment (reprojected to the host's EPSG like add_trial_to_project) + add_experiment into MiniGIS's first project (or an empty project), then read_mgis2x and keep only the new layers. When our side is a trial, MiniGIS's other project layers are only counted in a note and project-level facts are not compared (the host is MiniGIS's own file). ignore_position: pair_tables pairs leftover layers by _likeness (Userproperty fact, shape count, columns) instead of distance; _set_position_aside fits a 2D rigid transform (Kabsch on centres, pairs by ROW/COL else order) on the largest polygon pair and applies it to every MiniGIS layer in the same CRS, adding a note with the move and turn and a check when the turn exceeds 0.05 degrees. Fields 17 and 19 of a layer (MiniGIS's running numbers) always differ in this mode and stay notes. CLI: --ignore-position. 4 new tests; by hand, a real planner trial file against a project holding the same trial 30 cm away gives no fixes or checks.

Learnings:
- [note] A trial built in the planner and in MiniGIS is rarely placed in the same spot; comparing them needs a fitted turn and move, not a tolerance.

---
