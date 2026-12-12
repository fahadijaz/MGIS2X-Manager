# Quick card: one routine commit

Full rules: `.patchpilot/AGENT_WORKFLOW.md`. Read that once per repository, and again whenever a step here fails or the case is not routine.

1. `git fetch origin && git switch main && git merge --ff-only origin/main`
2. `git fetch origin patchpilot/reports 2>/dev/null && git show FETCH_HEAD:sync_report.json` — if `status` is `tests_failed`, fix only that.
3. Make the change. Update the docs it makes wrong. Run the tests.
4. Write `/tmp/change.json` (outside the repository):
   `{"schema": "patchpilot-change-record", "version": 1, "change_id": "kebab-name-v1", "author": "you", "description": "one line", "commit": {"message": "what changed for the user, no tool names"}, "devlog_note": "notes for the next developer", "files": ["only/your/files"], "learnings": [{"kind": "correction", "text": "..."}]}`
5. `python .patchpilot/kit/patchpilot_record.py /tmp/change.json --preview` — check the file list; fix every `BLOCKED` and `WARNING`.
6. `python .patchpilot/kit/patchpilot_record.py /tmp/change.json --commit --test-cmd "<the project's test command>"`
7. `git push origin HEAD:main` for a `patch` or `none` bump; for `minor` or `major` with automated checks, push a branch, open a pull request, wait for the checks, then push `main` yourself.
8. Tell the owner what changed, in plain words, and what you could not test.

Never: edit the version, `CHANGELOG.md`, `docs/history/`, `docs/decisions/` or `.patchpilot/` by hand; commit secrets; push to `patchpilot/reports`; amend pushed commits.
