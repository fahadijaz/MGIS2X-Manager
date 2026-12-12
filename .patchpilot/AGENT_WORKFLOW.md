# Recording changes: workflow for assistants with push access

You are developing **this project**. You commit directly to its GitHub repository. This file tells you how to record each change so the project's history (version, changelog, change history, decisions) stays complete, and how the project's docs are organised so the next assistant can pick up where you stopped.

Everything you need is in this repository, under `.patchpilot/`. You never need any other repository.

**Routine commit and you have read this file before?** `.patchpilot/QUICK.md` holds the same steps on one screen.

Background, so the names make sense: the project owner runs a desktop tool called PatchPilot on their PC. After they pull your commits it runs the tests and lists each change in its history. You do not run, install or modify PatchPilot, and you do not develop it. You only leave it a small record with each commit.

---

## What is in `.patchpilot/`

| Path | What it is | Do you edit it? |
|---|---|---|
| `.patchpilot/AGENT_WORKFLOW.md` | This file | No |
| `.patchpilot/QUICK.md` | The steps for one routine commit, on one screen | No |
| `.patchpilot/kit/` | The record tool: five Python files, standard library only | No |
| `.patchpilot/kit/KIT_VERSION` | Which version of the tool this is | No |
| `.patchpilot/changes/<change_id>.json` | One record per change, written by the tool | No (the tool writes it) |

If `.patchpilot/kit/patchpilot_record.py` is missing, stop and tell the owner: "the record kit is not installed in this repository". Do not look for it elsewhere.

Everything under `.patchpilot/` must be committed. If the record tool says a path is ignored by `.gitignore` (a blanket `*.json` rule is the usual cause), add the two lines it prints to the end of `.gitignore` as part of your change, and run it again.

## The project's docs

Read them in this order when you start, before changing anything.

| File | Holds | Who writes it |
|---|---|---|
| `README.md` | What the project is and how to run it, for a person | You, when it becomes wrong |
| `docs/status.md` | Where the project stands now: current state, what is in progress, known problems, next steps | You, through `bootstrap_sections` in the record |
| `docs/development.md` | How to work on the project: setup, how to run the tests, conventions, things that bit earlier developers | You, when it becomes wrong |
| `docs/architecture.md` | How it is built: parts, data formats, terms | You, when it becomes wrong |
| `docs/TROUBLESHOOTING.md` | Known failures and their fixes | You, when you solve one |
| `docs/decisions/decisions-NNN.md` | Why things are the way they are: one numbered entry per decision, oldest first | The tool, from the `decision` field |
| `docs/history/history-NNN.md` | What happened, change by change, with each author's notes | The tool, every change |
| `CHANGELOG.md` | One line per version, newest first | The tool, every change |

The decisions and history files are numbered. When the current file reaches its size limit the tool starts the next number; old files are never rewritten or deleted. To understand the past, read `docs/decisions/` from 001 upward, then the latest history file. Decision numbers (D1, D2, ...) run on across files.

If the repository still has the older file names (`HANDOFF.md`, `BOOTSTRAP.md`, `DEVLOG.md`, `VERSION_LOG.md`, `RELEASE.md`, `DECISIONS.md`, `MODULE_MAP.md`, `SCHEMA_REFERENCE.md`, `GLOSSARY.md`), the tool converts them with your next recorded change. Every line is carried over into the files above; you do nothing by hand.

## Every change

Run everything from the repository root.

1. **Start from the latest state.**
   ```
   git fetch origin && git switch main && git merge --ff-only origin/main
   ```
2. **Check for a reported failure.**
   ```
   git fetch origin patchpilot/reports 2>/dev/null && git show FETCH_HEAD:sync_report.json
   ```
   If the branch does not exist, nothing has been reported: carry on. If the report's `status` is `tests_failed` and it has not been fixed since, fixing it is the only thing you may push to `main`. See "When a failure is reported".
3. **Make the change and run the project's tests.** `README.md` and `docs/development.md` say how.
4. **Write a change record** to a file outside the repository, for example `/tmp/change.json`:
   ```json
   {
     "schema": "patchpilot-change-record",
     "version": 1,
     "change_id": "short-kebab-case-name-v1",
     "author": "your name or model",
     "description": "One line: what changed and why.",
     "commit": {"message": "Two to four sentences: what, why, what the owner will notice."},
     "devlog_note": "Technical notes for the next developer: what you touched, what you verified, what you left out.",
     "decision": {"title": "Short name of the decision", "body": "What was decided, why, and what was rejected. Only when this change settles a question a later developer would otherwise reopen."},
     "files": ["src/app.py", "tests/test_app.py"],
     "learnings": [{"kind": "correction", "text": "What the owner corrected, or what you learned, in one sentence."}],
     "tests_author": {"summary": "120 passed, 2 skipped", "skipped_reason": "why, if any were skipped"}
   }
   ```
5. **Preview.** Nothing is written; you see exactly what would be staged:
   ```
   python .patchpilot/kit/patchpilot_record.py /tmp/change.json --preview
   ```
   Fix every `BLOCKED` line (a file that looks like a secret: add it to `.gitignore`) and read every `WARNING`.
6. **Record and commit.** One command. It runs the tests, bumps the version, writes the history files, stages exactly your change plus that history, and commits with your message:
   ```
   python .patchpilot/kit/patchpilot_record.py /tmp/change.json --commit --test-cmd "python -m pytest -q"
   ```
   Use the project's own test command. If the tests fail, nothing is recorded or committed. Without `--test-cmd` the commit message says the test result is "reported by the author, not measured": use that only when the tests cannot run where you work, and say why in `tests_author.skipped_reason`.
   Add `--trailer "..."` once for each extra commit-message line your environment requires (co-author or session lines).
7. **Get it onto `main` yourself.** The owner does not merge pull requests; never leave one waiting for them unless they asked to review that change.
   - If the repository has no automated checks on GitHub, or the tool printed a `patch` or `none` bump (fixes, docs, edits to existing code): `git push origin HEAD:main`.
   - If it has automated checks and the tool printed `minor` or `major` (new files, deleted or renamed files, structural changes): push a branch and open a pull request so the checks run, wait until they pass, then move `main` forward yourself with `git push origin HEAD:main` (the pull request closes by itself). If a check fails, fix it on the branch first.
8. **Tell the owner** what changed, in plain language, and what you could not test. You do not wait for them to sync.

Chain steps 3 to 7 so that a failure stops the chain (`&&` or `set -e`). A commit must never run after a failed test or a failed edit.

## Change record fields

| Field | Required | Notes |
|---|---|---|
| `schema`, `version` | yes | `patchpilot-change-record`, `1` |
| `change_id` | yes | kebab-case, never reused in this project |
| `description` | yes | one line |
| `commit.message` | yes | used verbatim as the commit message |
| `version_bump` | no | `major`, `minor`, `patch`, `none`, `skip`. Left out, the tool decides: new file = minor, deleted file = major, edits = patch, docs only = build number |
| `devlog_note` | no | goes into the change history; write it for someone with no access to this conversation |
| `decision` | no | `{"title": "...", "body": "..."}`. The tool numbers it and appends it to the current decisions file. Use it when the owner chose between options, or when you picked an approach for a reason that is not obvious from the code |
| `devlog_between` | no | what happened since the previous change (decisions, owner requests) |
| `bootstrap_sections` | no | `{"Section name": "new text"}` rewrites sections of `docs/status.md`; refresh `Project state` when it changes |
| `files` | no | the paths that belong to this change. **List them.** Left out, the tool takes every uncommitted file in the working tree, including ones you did not mean to commit. Never list the version file (`pyproject.toml`, `package.json` or `VERSION`) |
| `allow_sensitive` | no | paths the tool may commit although their names look like secrets (`.env`, `*.pem`, `*.key`, `credentials.json`, ...). Only for files that hold no secret, such as a public test certificate |
| `learnings` | no | what this change taught you: a list of `{"kind": "...", "text": "..."}` with kind `mistake`, `correction` (the owner corrected you), `preference` (how the owner wants things), `worked`, `tool` (a tool problem) or `note`. Kept in the record and the change history. `python .patchpilot/kit/patchpilot_record.py --learnings` prints all of them |
| `tests_author` | no | your own test run, shown to the owner next to theirs. It is your claim, and the commit message says so unless `--test-cmd` measured it |

## Versions

The tool keeps the version in the first of these files that exists and holds a version: `pyproject.toml` (`[project]` `version`), `package.json` (top-level `"version"`), `VERSION` (one line, for example `0.1.0`). If the project has none, the tool prints a warning and writes no version bump and no `CHANGELOG.md` entry; the change history is still written. To turn versions on in such a project, add a `VERSION` file as its own change. `package-lock.json` and `Cargo.toml` are not rewritten.

## Rules

- **One change, one record, one commit.** Do not squash several records into one commit. Do not amend or rebase commits that are already pushed.
- **Never commit secrets.** Keys, passwords and tokens stay out of the repository; the tool refuses files whose names look like secrets, but it cannot see a secret pasted into an ordinary file. Check your diff.
- **Never edit by hand:** the version in the version file, `CHANGELOG.md`, anything under `docs/history/` or `docs/decisions/`, or anything under `.patchpilot/`. To correct an earlier decision, record a new one that says which number it replaces.
- **Update the other docs yourself, in the same commit,** when your change makes them wrong: `README.md`, `docs/development.md`, `docs/architecture.md`, `docs/TROUBLESHOOTING.md`. Keep `docs/status.md` true through `bootstrap_sections`.
- **Do not add other doc files** for things these files cover. A new doc is for a subject none of them holds.
- **Commit messages name no tools.** Say what changed for the user: no tool names, no change ids, no prefixes. The same goes for `README.md`, code comments and docstrings.
- **Ship tests with behaviour.** A change to behaviour includes its test change in the same commit.
- **Never push to the `patchpilot/reports` branch.**
- **Read files from the repository, not from memory.** After a fetch, the repository is the truth.
- **First time in a repository without `.gitattributes`:** add one as its own change, so file contents are identical on every machine:
  ```
  * text=auto eol=lf
  *.bat text eol=crlf
  *.cmd text eol=crlf
  *.ps1 text eol=crlf
  ```

## When a failure is reported

The owner's PC never resets or reverts your commits. If the tests fail there, it finds the first commit at which they fail and puts `sync_report.json` on the `patchpilot/reports` branch:

| Field | Meaning |
|---|---|
| `status` | `ok` or `tests_failed` |
| `culprit` | the first commit at which the failing tests fail (may be null) |
| `failed_tests` | the failing test ids |
| `preexisting_failures` | failing before your commits too; not yours to fix unless asked |
| `open_failures` | change ids still marked failed |
| `test_tail` | the end of the test output |

What to do:

1. Reproduce it. The owner's PC is Windows and may run tests you cannot.
2. Fix forward with a normal change whose `devlog_note` names the culprit commit. If a quick fix is not possible, `git revert <culprit>` (that one commit only), record that as its own change, and redo the work later.
3. Push nothing else to `main` until the fix is in.

## What the owner sees

After they pull, each of your commits appears in their history with a status: `applied` (tests passed), `tests_failed` (the first commit at which tests fail), `synced_unverified` (came after a failing commit), or `tests_failed_resolved` (failed earlier, fixed since).

A commit pushed without a change record still shows up, but it gets no history entry and no version bump. Always use the record tool.
