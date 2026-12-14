# Decisions (part 1)

## D1 — Change recording and tool-owned version history

*2026-12-11*

Every change is committed through the record kit in .patchpilot/kit/. The version in pyproject.toml, CHANGELOG.md, docs/history/ and docs/decisions/ are written only by that tool; nobody edits them by hand. The app derives __version__ from package metadata so there is a single source. Changes that only edit existing code go straight to main; changes that add, delete or rename files go through a pull request so Windows CI runs first, after which the agent moves main forward itself. This replaces the earlier 'one pull request per milestone, CHANGELOG updated by hand' rule in AGENTS.md and the spec.

---

## D2 — Layer browser replaces the export page; range selection by button

*2026-12-11*

The v0.1 form-style page is replaced by a project view whose centre is the layer table; export became a dialog acting on the selection, so every later task (My Maps, rename, rebuild) starts from a selection too. Flet click events carry no modifier keys, so shift-click ranges are not possible; a 'Select range' button selects every shown layer between the last two ticked rows instead. Rejected: tracking Shift through keyboard events (Flet reports key-down only, so the released state is unknown). Field groups default to removing role words (ab, abline, ablinje, ruter, plots, polygon, grense, boundary, ...) from the normalised layer name, with a regex option and per-layer overrides saved per project, until real layer names are available to tune the rules.

---

## D3 — Rebuild the view on theme or settings change

*2026-12-11*

Colours are computed when controls are built, so the theme toggle used to leave borders and text in the old colours. Instead of threading colour updates through every control, a theme or settings change rebuilds the whole view into the same root and refills it from the view object's state (session, selection, sort, grouping, log). Rejected: Flet's theme-aware colour roles everywhere, which would have meant restyling every control and giving up the explicit palette. Consequence: state that must survive a theme change lives on the view object, never only in a control.

---

## D4 — Portable folder build with its own .NET runtime

*2026-12-12*

The no-install build is a zipped folder (not a single self-extracting file and not an installer): the window program, a console program and a private .NET 8 runtime in dotnet/, published as one rolling release rebuilt from main. Chosen because it needs no admin rights, starts faster than a single-file build that unpacks on every start, and lets the operator drop the vendor DLLs in _dll next to the program. The bundled runtime always wins over one installed on the PC, so behaviour is the same everywhere. Rejected: requiring .NET on the PC (not dependency-free); an installer (the operator asked for none); a single-file program (slow start, and antivirus tools distrust them more).

---

## D5 — Own reader for .mgis2x; rename will edit the file at wire level

*2026-12-14*

The inspection showed a .mgis2x is one self-contained protobuf message and yielded its schema. The tool therefore gets its own reader instead of depending on the proprietary DLLs and .NET for reading; this is also what lets a browser version open projects. The DLL reader stays as the reference until the operator's check-reader run shows no differences on real projects, and the app window keeps using it until then. For rename, the file will be edited at wire level (replace the layer-name bytes, fix the enclosing lengths) rather than loaded and re-saved through the DLLs, because the DLL round trip changes the bytes (2,312 fewer on the inspected project) and could drop fields it does not model. Rejected: generating code from the .proto with a protobuf library (adds a dependency and a build step, and the wire-level edit needs offsets anyway).

---

## D6 — Experiment builder lives in this app, built from a behaviour spec

*2026-12-14*

The operator chose to build the replacement for MiniGIS's parcel experiment editor into MGIS2X Manager instead of a separate web app, including spray experiments and every other feature of the original. The logic is written from a written spec of the original's behaviour; no vendor code is copied. Where the original has defects (division by zero with 0 sections, silent failures, PC-dependent date format) the builder fixes them and the change history lists each difference.

---

## D7 — Experiment builder is a full screen with live preview, not a dialog

*2026-12-14*

MiniGIS uses a modal tabbed dialog with a basic/advanced switch and separate pattern editors. One screen: designs left, drawing in the middle, settings right; every change rebuilds; sizes are typed as text sequences instead of a separate pattern editor; advanced mode is implied. Fewer clicks and no hidden state. MiniGIS's named value patterns are still stored and read from its files but have no editor on the screen.

---

## D8 — Writing .mgis2x only adds and only to a new file

*2026-12-14*

The writer never re-encodes existing content: it splices new fields into a byte copy, saves under a temporary name, reads the result back with the built-in reader and compares every old layer before renaming. The target must not exist and must not be the source.

---

