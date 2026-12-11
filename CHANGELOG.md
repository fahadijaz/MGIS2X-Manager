# Changelog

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
