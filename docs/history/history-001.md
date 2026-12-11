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
