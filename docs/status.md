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

v0.1 and milestones M1-M4 of docs/SPEC_v0.2.md are on main, plus three M5 items (project report, export presets, command line), a run.bat launcher and a portable no-Python build published as the rolling release 'portable-latest'. Remaining M5 items, in order: merged exports, GPX and GeoPackage, CSV-WKT for My Maps. Then M6 offline rename. M7-M8 (writing .mgis2x) wait for the operator's inspection reports. A browser version on GitHub Pages is requested; it cannot read .mgis2x without the vendor DLLs, so it waits for the operator's choice of data source (see the latest history entry and chat). Open: field-group rules are defaults until real layer names arrive; nothing since M1 has been tried by the operator on real projects; the portable build has not been tried on a PC without .NET.
