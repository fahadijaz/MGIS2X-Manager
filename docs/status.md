# Project Bootstrap

One-time orientation document for this project, written the first time
any package was applied through PatchPilot.

This file is maintained by packages via bootstrap_sections. New
agents read it before their first package. Manual edits are allowed
but may be overwritten by the next package that rewrites the same
section. Do not delete sections; every section is used by some rule
somewhere in the project.

Handoff-ready at all times: this file, DEVLOG.md, and
patchpilot_agent_guide.md are the primary handover artifact.
Every package keeps them current so a new agent can pick up the
project without any conversation history.

## What this project is

MGIS2X Manager is a Windows desktop app (Python, Flet) for MiniGIS V2 projects (.mgis2x). It started as FlightHub's MGIS Export page, lifted into its own app: it reads projects through the proprietary MiniGIS .NET assemblies (via pythonnet) and exports layers to ESRI Shapefile and GeoJSON. Version 0.2 turns it into a workbench: a layer browser with filters and field groups, KML export for Google My Maps, bulk layer rename via CSV, and rebuilding a project from external layers. The development brief is docs/SPEC_v0.2.md.

## How it works

See docs/architecture.md. vendor/reader.py deserialises a .mgis2x into MiniGIS_V2.cProject via protobuf-net and converts it into a ProjectSession (neutral model, each layer read once, features on demand). ops/ holds pure logic (filters, field groups, selection, export job, sketch, diff); formats/ writes files; jobs.py runs open/export in the background. ui/project_view.py is the main screen; app.py starts it. export.py is a facade kept for the v0.1 tests.

## History before PatchPilot

v0.1 was ported from FlightHub (a separate, read-only repository) mgis_export.py and mgis_page.py, with fixes: progress bar scale, CRS labels after reprojection, DBF name clashes, numeric types for Int16/Byte/Decimal, row-count warning, OneDrive warning. M1 refactored the backend without visible change. Before the record kit, changes were merged as pull requests #1-#3 and the CHANGELOG was edited by hand.

## Known gotchas

The vendor DLLs are not in the repository and cannot run in CI; real-data testing is the operator's.
pythonnet can load the CLR only once per process.
.NET 7+ is required; DOTNET_ROLL_FORWARD=LatestMajor is set so .NET 8 beats 6.
Attributes are paired with objects by position until Phase 0 says otherwise.
Never overwrite a source .mgis2x; never write into FlightHub; never use personal names in the repository.

## External dependencies

MiniGIS vendor DLLs (Modell.dll, protobuf-net, NetTopologySuite, GDAL wrappers): proprietary, supplied by the operator, kept in a git-ignored _dll folder. .NET runtime 8. Python packages: flet 1.0.3, flet-desktop, pythonnet, clr_loader, pyshp, pyproj. Google My Maps (import of KML exports) is checked by the operator.

## Version control

Version lives in pyproject.toml and is bumped by the record tool on every recorded change (new files: minor; edits: patch; docs only: build number). CHANGELOG.md and docs/history/ are written by the same tool. The app reads its version from package metadata. GitHub Actions runs the tests on Windows for every push and pull request.

## Rescue

If PatchPilot itself will not start after an apply:

1. Open a terminal in the PatchPilot folder.
2. Run `python -m patchpilot_rescue --list` to see available snapshots.
3. Run `python -m patchpilot_rescue --snapshot <core_id>` using the
   newest snapshot that predates the break.
4. The rescued app uses the real settings, projects, ledger, and git.
   Apply the fix package from there.
5. Nothing was copied or moved out of place. The broken state stays in
   git history and the ledger.

## Project state

v0.1 and milestones M1-M4 of docs/SPEC_v0.2.md are on main, plus three M5 items (project report, export presets, command line), a run.bat launcher, a portable no-Python build, and a built-in .mgis2x reader that needs no DLLs or .NET, which is the default everywhere; the MiniGIS DLLs are an option in Settings. In progress on the branch experiment-builder (not on main until the operator says so): an experiment builder that replaces MiniGIS's "Editor parcel experiment". Done there, all with tests: the calculation core (ops/experiment.py), plot data import (ops/experiment_import.py), starter and saved designs and MiniGIS pattern XML (ops/experiment_presets.py), placement, pivot and alignment to one or two lines (ops/experiment_place.py), export to GeoJSON and Shapefile (ops/experiment_export.py), and the builder screen (ui/experiment_builder.py). Next on that branch: put a built experiment on the map view as a layer and place it there by dragging, pivoting on a corner and aligning to drawn lines (the map view is being built separately and is not in the repository yet; ops/experiment_place.py is ready for it); an editor for saved value patterns and machines; then writing experiments into .mgis2x (needs the still-open Q4: does MiniGIS open a file we changed). Also done: a trial from the field planner (its "Trial file for MiniGIS") is written into a NEW copy of a project (ops/trial_file.py, formats/mgis2x_write.py; button "Add a trial…" and command add-trial). This is the first code that writes .mgis2x; it only adds, and checks its result by reading it back, but whether MiniGIS opens the new file is NOT verified (open question Q4) and the wizard's own pattern is not written, so MiniGIS cannot reopen the trial in its wizard. Not verified: coordinates against an experiment made in MiniGIS; the pattern XML layout against a real file; the builder screen in the Windows desktop window. Waiting on the operator: one small experiment made in MiniGIS with known settings; the pattern XML files from the PC that has saved patterns; screenshots of the Machine, Maintenance ways and Import/Export tabs. Earlier open items stand: try the app window after the reader switch, the web version with a real project and one My Maps import. After the builder: rename (names CSV, then Save As as a wire-level edit), remaining M5 items, rebuild. Also done: command compare-exports (ops/export_compare.py) compares our export files with MiniGIS's for the same trial or layers (projects, GeoJSON, KML, shapefiles, WINTERSTEIGER zip, Trimble AgGPS folder) and lists what to change in ours; tested on made-up files only. It also takes the planner's trial file against a MiniGIS project, and --ignore-position for trials placed in different spots. Waiting on the operator: a MiniGIS-made project with a trial and the same trial's planner file (announced), then the MiniGIS exports in the other formats; the export fixes follow from those reports.
