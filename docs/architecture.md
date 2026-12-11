# Architecture

The app reads a MiniGIS project once into a neutral, .NET-free model; every output format is a writer from that model, and every long task runs through one job runner.

## Parts

| Part | Purpose | Depends on |
|---|---|---|
| `mgis2x_manager/model.py` | Neutral model: `Feature`, `Column`, `Layer`, `ProjectSession` (lazy, cached features) | standard library |
| `mgis2x_manager/vendor/clr.py` | CLR start-up, loading every DLL in a folder, assembly lookup, `is_available()` | pythonnet, .NET 7+ |
| `mgis2x_manager/vendor/reader.py` | `.mgis2x` → `cProject` (protobuf-net) → `ProjectSession`; geometry, attribute and label extraction | `vendor/clr.py`, vendor DLLs |
| `mgis2x_manager/formats/` | `shp.py`, `geojson.py` writers; `crs.py` (EPSG, .prj WKT, transformers); `common.py` (ring closing, degenerate filtering) | pyshp, pyproj |
| `mgis2x_manager/ops/` | `naming.py` (safe names, OneDrive check), `filter.py` (layer selection), `diff.py` (semantic project diff) | model |
| `mgis2x_manager/jobs.py` | One-at-a-time background jobs: progress 0..1, cancel, log, end-of-job summary | standard library |
| `mgis2x_manager/export.py` | v0.1 API kept as a facade over the parts above; removed once nothing imports it | all of the above |
| `mgis2x_manager/page.py`, `app.py` | Flet UI and entry point | Flet 1.0.3 |
| `mgis2x_manager/settings.py` | Settings file; read-only import of MGIS paths from FlightHub | standard library |
| `tools/inspect_vendor.py` | Operator tool: dumps vendor types, protobuf tags, per-layer facts, in-memory round trip, schema | vendor DLLs |
| `tools/mgis_diff.py` | Operator tool: semantic diff of two projects | vendor DLLs |

## Data formats

| File | Read / written | Notes |
|---|---|---|
| `.mgis2x` | read | protobuf-net serialisation of `MiniGIS_V2.cProject`; opened read-only with shared access. Whether layers embed geometry or reference external files is Phase 0 question Q1 |
| Shapefile (`.shp/.shx/.dbf/.prj`) | written | one set per layer; attributes + `_label`; DBF names ≤ 10 chars, de-duplicated |
| GeoJSON | written | one FeatureCollection per layer; optional pre-RFC 7946 `crs` member |
| `%APPDATA%\MGIS2X-Manager\settings.json` | read/written | keys `mgis_dll`, `mgis_proj`, `mgis_shp`, `mgis_geo`, `theme`; `MGIS2X_SETTINGS` overrides the path |
| FlightHub `uav_app_settings.json` | read only | source of the "Import paths from FlightHub" button |
| `.patchpilot/changes/*.json` | written by the record tool | one record per change |

## Terms

| Term | Meaning |
|---|---|
| Layer | One MiniGIS layer: a list of geometry objects of one type plus an optional attribute table |
| Geometry type | `point`, `polyline`, `polygon`; scans also report `unknown` and `empty` |
| Field group | Layers belonging to one field (e.g. its plot polygons and AB lines), derived from layer names |
| AB line | A guidance line layer for a field; never exported to KML |
| Session | An open project in memory (`ProjectSession`) |
| Phase 0 | Discovery of the vendor API (questions Q1–Q9 in the spec) that gates every feature writing `.mgis2x` |
| Operator | The person running the app and the real-data checks |
