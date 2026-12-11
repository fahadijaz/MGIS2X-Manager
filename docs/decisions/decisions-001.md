# Decisions (part 1)

## D1 — Change recording and tool-owned version history

*2026-12-11*

Every change is committed through the record kit in .patchpilot/kit/. The version in pyproject.toml, CHANGELOG.md, docs/history/ and docs/decisions/ are written only by that tool; nobody edits them by hand. The app derives __version__ from package metadata so there is a single source. Changes that only edit existing code go straight to main; changes that add, delete or rename files go through a pull request so Windows CI runs first, after which the agent moves main forward itself. This replaces the earlier 'one pull request per milestone, CHANGELOG updated by hand' rule in AGENTS.md and the spec.

---

