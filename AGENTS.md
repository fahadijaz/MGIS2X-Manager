# Agent instructions

- **Current work:** `docs/SPEC_v0.2.md` is the development brief. Follow its milestone order (work that can be verified with fakes and CI first, vendor-API-dependent work last). Delete the spec once v0.2 is implemented.
- **No personal names** in code, docs, commits, PRs or issues. Refer to "the user" or "the operator".
- **FlightHub is read-only.** Never edit, branch or commit to it.
- **Never commit** vendor DLLs, `.mgis2x` projects or other real data.
- **Testing on real data** is done by the operator locally. Every PR includes a short checklist for them.
- **One PR per milestone.** Merge it yourself once Windows CI is green. Update `CHANGELOG.md` in each PR.
