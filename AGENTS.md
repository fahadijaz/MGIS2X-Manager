# Agent instructions

## Recording changes

Before you commit anything to this repository, read `.patchpilot/AGENT_WORKFLOW.md` and follow it. For a routine commit after that, `.patchpilot/QUICK.md` holds the steps on one screen. Every change is committed through `python .patchpilot/kit/patchpilot_record.py`, which keeps the version, changelog and change history in step. Everything you need is in this repository.

## Project rules

- **Current work:** `docs/SPEC_v0.2.md` is the development brief. Follow its milestone order: work that can be verified with fakes and CI first, vendor-API-dependent work last. Delete the spec once v0.2 is implemented.
- **No personal names** in code, docs, commits, pull requests or issues. Refer to "the user" or "the operator".
- **FlightHub is read-only.** Never edit, branch or commit to it.
- **Never commit** vendor DLLs, `.mgis2x` projects or other real data.
- **Real-data testing** is done by the operator locally. When a change needs it, end your report with a short checklist for them.
