# Changelog

## [0.20.2+b1] - 2026-12-18

- compare-exports takes the planner's trial file against a MiniGIS project, and can set the trials' positions aside.
  (`compare-trial-file-v1`, patch, from 0.20.1+b1)

## [0.20.1+b1] - 2026-12-15

- Example names in the docs, help texts and tests are made up; no real farm or institution is named.
  (`made-up-example-names-v1`, patch, from 0.20.0+b1)

## [0.20.0+b1] - 2026-12-14

- New command compare-exports: our export files against the same made by MiniGIS, with a list of what to change in ours.
  (`compare-exports-v1`, minor, from 0.19.0+b1)

## [0.19.0+b1] - 2026-12-14

- Write a trial from the field planner into a new copy of a MiniGIS project
  (`add-trial-to-project-v1`, minor, from 0.18.2+b1)

## [0.18.2+b1] - 2026-12-14

- Fix a placement test that failed in the Windows test run.
  (`experiment-builder-test-fix-v1`, patch, from 0.18.1+b1)

## [0.18.1+b1] - 2026-12-14

- Experiment builder: the drawing gets its own colours and a colour key.
  (`experiment-builder-colours-v1`, patch, from 0.18.0+b1)

## [0.18.0+b1] - 2026-12-14

- Experiment builder screen: designs by category, live drawing, settings, plot data, placement and export.
  (`experiment-builder-screen-v1`, minor, from 0.17.0+b1)

## [0.17.0+b1] - 2026-12-14

- Experiment builder: export a built experiment to GeoJSON and Shapefile; sizes typed as text.
  (`experiment-builder-export-v1`, minor, from 0.16.0+b1)

## [0.16.0+b1] - 2026-12-14

- Experiment builder: place a built experiment on the map, pivot it around a corner, align it to one or two drawn lines.
  (`experiment-builder-placement-v1`, minor, from 0.15.0+b1)

## [0.15.0+b1] - 2026-12-14

- Experiment builder: starter designs, saved designs, and MiniGIS pattern files in and out.
  (`experiment-builder-presets-v1`, minor, from 0.14.0+b1)

## [0.14.0+b1] - 2026-12-14

- Experiment builder: plot data from the clipboard or a delimited file, including files that carry plot and gap sizes.
  (`experiment-builder-import-v1`, minor, from 0.13.0+b1)

## [0.13.0+b1] - 2026-12-14

- Experiment builder core: plot grids, AB lines, maintenance lines and spray experiments from a pattern, as tested plain-Python logic.
  (`experiment-builder-core-v1`, minor, from 0.12.2+b1)

## [0.12.2+b1] - 2026-12-14

- The app window and the command line read projects with the built-in reader by default; the MiniGIS DLLs become an option in Settings.
  (`builtin-reader-default-v1`, patch, from 0.12.1+b1)

## [0.12.1+b1] - 2026-12-14

- Fix three mismatches the operator's first check-reader run showed in the built-in reader, and make check-reader print a short grouped summary.
  (`native-reader-fixes-v1`, patch, from 0.12.0+b1)

## [0.12.0+b1] - 2026-12-14

- Read .mgis2x projects directly, without the MiniGIS DLLs or .NET, using the format description from the operator's inspection run; add a command that compares this reader with the DLL reader on a real project.
  (`native-mgis2x-reader-v1`, minor, from 0.11.0+b1)

## [0.11.0+b1] - 2026-12-12

- A one-click launcher that sets up its own environment, and a portable build that runs on PCs with no Python, no .NET and no installer.
  (`launcher-and-portable-build-v1`, minor, from 0.10.0+b1)

## [0.10.0+b1] - 2026-12-12

- Update the change-record kit to the version the operator supplied.
  (`record-kit-update-v1`, minor, from 0.9.0+b1)

## [0.9.0+b1] - 2026-12-12

- Command line: list layers, export, export for My Maps and write the project report from a terminal, with the browser's filters, saved selection sets and presets.
  (`command-line-v1`, minor, from 0.8.0+b1)

## [0.8.0+b1] - 2026-12-12

- Named presets in the Export and My Maps dialogs: save the whole setup under a name and load it again in any project.
  (`export-presets-v1`, minor, from 0.7.0+b1)

## [0.7.0+b1] - 2026-12-11

- Project report: one HTML or Markdown file summarising every layer and field group, with a list of what needs attention.
  (`project-report-v1`, minor, from 0.6.0+b1)

## [0.6.0+b1] - 2026-12-11

- Start screen with first-run setup and recent projects, a settings dialog, an EPSG picker, keyboard help, and a theme switch that redraws everything.
  (`home-settings-epsg-v1`, minor, from 0.5.0+b1)

## [0.5.0+b1] - 2026-12-11

- KML export of selected polygon layers for Google My Maps: plots per field, or one file of field outlines built from each layer's corners.
  (`mymaps-kml-export-v1`, minor, from 0.4.0+b1)

## [0.4.0+b1] - 2026-12-11

- Replace the single export page with a layer browser: live filters, field groups, selection and selection sets, preview, and an Export dialog.
  (`layer-browser-v1`, minor, from 0.3.0+b1)

## [0.3.0+b1] - 2026-12-11

- Normalise line endings across machines and fill in the project status document.
  (`line-endings-and-status-v1`, minor, from 0.2.0+b1)

## [0.2.0+b1] - 2026-12-11

- Install the change-record kit and set up the project docs (status, development, architecture, troubleshooting).
  (`record-kit-and-project-docs-v1`, minor, from 0.1.0)

## Unreleased
- M1: backend split into `model`, `vendor/`, `formats/` and `ops/`; `export.py` kept as a facade with unchanged behaviour.
- Neutral layer model (`ProjectSession`, `Layer`, `Feature`): each layer is read once and its features loaded on demand.
- Job runner (`jobs.py`) with clamped 0..1 progress, cancel, per-job log and summary. Not yet used by the UI.
- Semantic diff (`ops/diff.py`) and `tools/mgis_diff.py`.
- `tools/inspect_vendor.py` for Phase 0: vendor types, members and protobuf tags, per-layer facts and file references, in-memory round trip with semantic diff, protobuf schema export.
- Packaging includes subpackages.
- Development spec for v0.2 (`docs/SPEC_v0.2.md`), agent instructions (`AGENTS.md`).

## 0.1.0
- Standalone Flet app ported from FlightHub's MGIS Export page: SHP/GeoJSON export, filters, layers table with preview, fixed header, settings import from FlightHub (read-only).
