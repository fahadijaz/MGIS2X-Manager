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

(Describe in 3-10 sentences: purpose, who uses it, what problem it
solves.)

## How it works

(Key components, entry points, external services, major dependencies.)

## History before PatchPilot

(Prior development, prior handoffs, decisions, dead ends.)

## Known gotchas

(Things that will confuse a new developer. One per line.)

## External dependencies

(Services, binaries, data sources. Note anything that is not in the
repo.)

## Version control

(How versions are assigned, where they live, and when releases are
tagged. Once version-control-core ships this section becomes canonical
and is rewritten rather than edited by hand.)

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
