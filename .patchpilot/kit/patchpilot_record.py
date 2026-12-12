"""Write the history for a git-first change, before it is committed.

    python -m patchpilot_record --root PROJECT RECORD.json [--commit]

A change record is a package without ops: the description, commit
message, version bump and DEVLOG text for one commit. This tool:

  1. validates the record and fills in ``files`` (from ``git status``
     when the record leaves it out),
  2. saves it to ``PROJECT/.patchpilot/changes/<change_id>.json``,
  3. runs the same history steps as an apply (patchpilot_pipeline):
     version bump, VERSION_LOG / RELEASE, bootstrap sections, DEVLOG,
  4. with ``--commit``, stages exactly those files and commits them with
     the record's message, a ``Tests:`` line and any ``--trailer`` lines.

Safeguards:

- ``--preview`` prints what would be staged and every warning, and
  writes nothing.
- Files that look like secrets (``SENSITIVE_PATTERNS``: ``.env``,
  private keys, credential files) stop the run before anything is
  written, whether they were picked up from ``git status`` or listed
  in ``files``. A file that is safe to commit is named in the record's
  ``allow_sensitive`` list.
- The ``Tests:`` line says who measured the result. With
  ``--test-cmd "CMD"`` the tool runs the tests itself, refuses to
  continue when they fail, and writes "run by the record tool". Without
  it the line says "reported by the author, not measured": the
  author's ``tests_author`` text is a claim until the owner's PC has
  run the tests.
- A project without a version file gets a printed warning instead of
  a silently missing version bump and changelog entry.

``learnings`` in a record (mistakes, corrections, preferences, what
worked, tool problems) are kept in the record and the change history;
``--learnings`` prints every learning recorded in the project.

PatchPilot Sync reads the saved record after ``git pull`` and turns the
commit into a ledger entry, so both paths end in the same history.
No GUI imports.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fnmatch
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace

# Run from a project's .patchpilot/kit/ folder, importing the sibling
# modules would leave a __pycache__ there, inside the repository being
# recorded. Never write bytecode from this tool.
sys.dont_write_bytecode = True

import patchpilot_pipeline as pipe  # noqa: E402

RECORD_SCHEMA = "patchpilot-change-record"
CHANGES_DIR = os.path.join(".patchpilot", "changes")
_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_BUMPS = ("major", "minor", "patch", "none", "skip")
# Files the history steps own. A record must not list them: they are
# written here, after the change itself.
PIPELINE_OWNED = {"pyproject.toml"}

# File names (matched on the last path part, case-insensitive) that
# usually hold secrets. A commit is public or at least permanent, so
# these stop the run; see find_sensitive.
SENSITIVE_PATTERNS = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks",
    "*.keystore", "*.kdbx", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "credentials.json", "credentials.y*ml", "secrets.json", "secrets.y*ml",
    "secret.json", "token.json", "service-account*.json", ".npmrc",
    ".pypirc", ".netrc", ".htpasswd", "*.ovpn")
# Templates that carry the names of settings but no values.
SENSITIVE_EXCEPT = (".env.example", ".env.sample", ".env.template",
                    ".env.dist", ".env.defaults")
LARGE_FILE_BYTES = 5 * 1024 * 1024
LEARNING_KINDS = ("mistake", "correction", "preference", "worked", "tool",
                  "note")
TEST_TIMEOUT_S = 1800


class RecordError(ValueError):
    pass


def _git(root, *args, check=True, text=True):
    return subprocess.run(["git", "-C", root, *args], capture_output=True,
                          text=text, check=check)


def find_sensitive(paths, allow=()):
    """The paths whose file name matches ``SENSITIVE_PATTERNS`` and that
    are not listed in ``allow``."""
    allowed = {a.replace("\\", "/") for a in allow}
    hits = []
    for p in paths:
        norm = p.replace("\\", "/")
        base = norm.rsplit("/", 1)[-1].lower()
        if norm in allowed or base in SENSITIVE_EXCEPT:
            continue
        if any(fnmatch.fnmatchcase(base, pat) for pat in SENSITIVE_PATTERNS):
            hits.append(norm)
    return hits


def normalize_learnings(value):
    """``learnings`` as a list of ``{"kind", "text"}`` dicts. A plain
    string counts as kind ``note``. Raises ValueError on anything else."""
    out = []
    for item in value or []:
        if isinstance(item, str) and item.strip():
            out.append({"kind": "note", "text": item.strip()})
        elif (isinstance(item, dict) and isinstance(item.get("text"), str)
              and item["text"].strip()
              and item.get("kind", "note") in LEARNING_KINDS):
            out.append({"kind": item.get("kind", "note"),
                        "text": item["text"].strip()})
        else:
            raise ValueError(item)
    return out


def validate_record(rec, owned=None):
    """Return a list of problems (empty when the record is valid).

    ``owned`` is the set of paths the history steps write (the
    project's version file); ``files`` must not list them. Without a
    project to look at it defaults to ``PIPELINE_OWNED``.
    """
    owned = PIPELINE_OWNED if owned is None else owned
    errs = []
    if not isinstance(rec, dict):
        return ["record must be a JSON object"]
    if rec.get("schema") != RECORD_SCHEMA:
        errs.append(f"schema must be {RECORD_SCHEMA!r}")
    if rec.get("version") != 1:
        errs.append("version must be 1")
    cid = rec.get("change_id")
    if not isinstance(cid, str) or not _ID_RE.match(cid or ""):
        errs.append("change_id must be kebab-case (a-z, 0-9, -)")
    if not (isinstance(rec.get("description"), str)
            and rec["description"].strip()):
        errs.append("description is required")
    msg = (rec.get("commit") or {}).get("message")
    if not (isinstance(msg, str) and msg.strip()):
        errs.append("commit.message is required")
    vb = rec.get("version_bump")
    if vb is not None and vb not in _BUMPS:
        errs.append(f"version_bump must be one of {', '.join(_BUMPS)}")
    files = rec.get("files")
    if files is not None:
        if not (isinstance(files, list)
                and all(isinstance(f, str) and f for f in files)):
            errs.append("files must be a list of relative paths")
        else:
            for f in files:
                norm = f.replace("\\", "/")
                if os.path.isabs(f) or norm.startswith("../") or "/../" in norm:
                    errs.append(f"files: {f!r} escapes the project")
                if norm in owned:
                    errs.append(f"files: {f!r} is written by the history "
                                f"steps; leave it out")
    dec = rec.get("decision")
    if dec is not None and not (
            isinstance(dec, dict) and isinstance(dec.get("title"), str)
            and dec["title"].strip() and isinstance(dec.get("body"), str)
            and dec["body"].strip()):
        errs.append('decision must be {"title": "...", "body": "..."}')
    allow = rec.get("allow_sensitive")
    if allow is not None and not (isinstance(allow, list) and all(
            isinstance(a, str) and a for a in allow)):
        errs.append("allow_sensitive must be a list of relative paths")
    if rec.get("learnings") is not None:
        try:
            if not isinstance(rec["learnings"], list):
                raise ValueError(rec["learnings"])
            normalize_learnings(rec["learnings"])
        except ValueError:
            errs.append('learnings must be a list of strings or '
                        '{"kind": "...", "text": "..."} with kind one of '
                        + ", ".join(LEARNING_KINDS))
    bs = rec.get("bootstrap_sections")
    if bs is not None and not (isinstance(bs, dict) and all(
            isinstance(k, str) and isinstance(v, str) for k, v in bs.items())):
        errs.append("bootstrap_sections must map section names to text")
    return errs


def record_path(root, change_id):
    return os.path.join(root, CHANGES_DIR, f"{change_id}.json")


def changed_paths(root, owned=None):
    """Paths with uncommitted changes (tracked and untracked), excluding
    files the history steps write (``owned``)."""
    owned = PIPELINE_OWNED if owned is None else owned
    out = _git(root, "status", "--porcelain", "-z",
               "--untracked-files=all").stdout
    paths, parts, i = [], out.split("\0"), 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            i += 1  # the original path follows a rename/copy entry
        norm = path.replace("\\", "/")
        if "__pycache__/" in norm or norm.endswith((".pyc", ".pyo")):
            continue  # bytecode is never part of a change
        if norm not in owned:
            paths.append(norm)
    return sorted(set(paths))


def _head_bytes(root, rel):
    r = _git(root, "show", f"HEAD:{rel}", check=False, text=False)
    return r.stdout if r.returncode == 0 else None


# What a .gitignore needs when one of its rules (a blanket *.json, or a
# rule for dot-folders) would hide the records or the kit.
GITIGNORE_EXCEPTION = "!.patchpilot/\n!.patchpilot/**\n"


def ignored_paths(root, rels):
    """Those of ``rels`` that git would ignore (the files need not
    exist)."""
    if not rels:
        return []
    r = subprocess.run(["git", "-C", root, "check-ignore", "--no-index",
                        "--", *rels], capture_output=True, text=True)
    return [ln.strip().strip('"') for ln in r.stdout.splitlines()
            if ln.strip()]


def _sha16(data):
    """Same fingerprint as project_scanner._sha16: first 16 hex chars of
    the sha256 of the raw bytes."""
    return hashlib.sha256(data).hexdigest()[:16]


def file_changes(root, files):
    """(path, old_sha, new_sha) per file; old ``new`` for added files and
    new ``deleted`` for removed ones, as the apply pipeline reports."""
    rows = []
    for rel in files:
        old = _head_bytes(root, rel)
        full = os.path.join(root, rel)
        new = None
        if os.path.isfile(full):
            with open(full, "rb") as fh:
                new = _sha16(fh.read())
        rows.append((rel, _sha16(old) if old is not None else "new",
                     new if new is not None else "deleted"))
    return rows


def synth_ops(changes):
    """Op types for the version heuristic: added files count as
    create_file, removed ones as delete_file."""
    ops = []
    for rel, old, new in changes:
        if new == "deleted":
            ops.append({"type": "delete_file", "path": rel})
        elif old == "new":
            ops.append({"type": "create_file", "path": rel})
        else:
            ops.append({"type": "replace_file", "path": rel})
    return ops


def core_id_of(root, ref=None):
    """core_id of the working tree, or of commit ``ref`` (checked out in
    a temporary worktree so the working tree is untouched).

    Returns None when the scanner is not available: in a project's
    .patchpilot/kit/ copy only the record modules exist, and Sync fills
    in the fingerprint on the operator's PC."""
    try:
        import project_scanner as ps
    except ImportError:
        return None
    excl = pipe.scan_excludes_for(root)
    if ref is None:
        with contextlib.redirect_stdout(io.StringIO()):
            return ps.build_manifest(root, extra_excludes=excl)["core_id"]
    tmp = tempfile.mkdtemp(prefix="pp_rec_")
    wt = os.path.join(tmp, "wt")
    try:
        if _git(root, "worktree", "add", "--detach", wt, ref,
                check=False).returncode != 0:
            return None
        # Scan as if the worktree were the project, so the
        # PatchPilot-only excludes still apply.
        with contextlib.redirect_stdout(io.StringIO()):
            return ps.build_manifest(wt, extra_excludes=excl)["core_id"]
    except Exception:
        return None
    finally:
        _git(root, "worktree", "remove", "--force", wt, check=False)
        try:
            os.rmdir(tmp)
        except OSError:
            pass


def _now_z():
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tests_counts(rec):
    t = rec.get("tests_author") or {}
    summary = t.get("summary") or ""
    m = re.search(r"(\d+)\s+passed", summary)
    passed = int(m.group(1)) if m else None
    f = re.search(r"(\d+)\s+failed", summary)
    failed = int(f.group(1)) if f else 0
    total = (passed + failed) if passed is not None else None
    return passed, total, summary


def _version_file(root):
    try:
        import patchpilot_version as pv
        return pv.version_file(root)
    except Exception:
        return None


def plan_files(root, rec):
    """Work out what a run would stage, without writing anything.

    Returns ``{"files", "listed", "version_file", "sensitive",
    "warnings"}``: ``listed`` is True when the record named its files,
    False when every uncommitted path was taken; ``sensitive`` are the
    paths that stop the run (see ``find_sensitive``).
    """
    root = os.path.abspath(root)
    vfile = _version_file(root)
    owned = {vfile} if vfile else set()
    errs = validate_record(rec, owned=owned)
    if errs:
        raise RecordError("; ".join(errs))
    if _git(root, "rev-parse", "--is-inside-work-tree",
            check=False).returncode != 0:
        raise RecordError(f"{root} is not a git working tree")
    rpath = record_path(root, rec["change_id"])
    rel_record = os.path.relpath(rpath, root).replace("\\", "/")
    if os.path.exists(rpath) and _head_bytes(root, rel_record) is not None:
        raise RecordError(f"change_id {rec['change_id']!r} is already "
                          f"committed; pick a new id")
    listed = rec.get("files") is not None
    files = rec.get("files")
    if files is None:
        files = [p for p in changed_paths(root, owned) if p != rel_record]
    files = [f.replace("\\", "/") for f in files]
    warnings = []
    if not listed and files:
        warnings.append(
            "the record lists no files, so every uncommitted file is "
            "taken. Check the list; name the files under \"files\" to "
            "take only those")
    for f in files:
        full = os.path.join(root, f)
        try:
            if os.path.isfile(full) and \
                    os.path.getsize(full) > LARGE_FILE_BYTES:
                warnings.append(f"{f} is larger than "
                                f"{LARGE_FILE_BYTES // (1024 * 1024)} MB")
        except OSError:
            pass
    if vfile is None and rec.get("version_bump") != "skip":
        try:
            import patchpilot_version as pv
            warnings.append(pv.NO_VERSION_FILE_HINT)
        except Exception:
            pass
    return {"files": files, "listed": listed, "version_file": vfile,
            "record": rel_record, "warnings": warnings,
            "sensitive": find_sensitive(files,
                                        rec.get("allow_sensitive") or ())}


def run_tests(root, cmd, log=print):
    """Run the project's tests with ``cmd`` (a shell command) in
    ``root``. Returns ``{"command", "exit_code", "summary"}``; the
    summary is the last non-empty output line. Raises RecordError when
    the command fails, so a failing change cannot be committed."""
    log(f"running tests: {cmd}")
    try:
        r = subprocess.run(cmd, shell=True, cwd=root, capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           timeout=TEST_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RecordError(f"tests did not finish in {TEST_TIMEOUT_S}s: "
                          f"{cmd}")
    lines = [ln.strip() for ln in ((r.stdout or "") + "\n"
                                   + (r.stderr or "")).splitlines()
             if ln.strip()]
    summary = lines[-1].strip("= ") if lines else ""
    if r.returncode != 0:
        tail = "\n".join(lines[-15:])
        raise RecordError(f"tests failed (exit {r.returncode}), nothing "
                          f"was recorded or committed:\n{tail}")
    return {"command": cmd, "exit_code": 0, "summary": summary}


def tests_line(rec):
    """The commit-message line about tests, or "". It always says who
    measured: the record tool (``tests_measured``) or only the author."""
    m = rec.get("tests_measured")
    if m:
        return ("Tests: run by the record tool before this commit "
                f"(`{m['command']}`): {m['summary'] or 'passed'}")
    summary = ((rec.get("tests_author") or {}).get("summary") or "").strip()
    if summary:
        return ("Tests: reported by the author, not measured by the "
                f"record tool: {summary}")
    return ""


def collect_learnings(root):
    """Every learning recorded in ``root``'s change records, oldest
    first: ``[{"created", "change_id", "author", "kind", "text"}]``."""
    folder = os.path.join(os.path.abspath(root), CHANGES_DIR)
    out = []
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                rec = json.load(fh)
            for item in normalize_learnings(rec.get("learnings")):
                out.append({"created": rec.get("created", ""),
                            "change_id": rec.get("change_id", name[:-5]),
                            "author": rec.get("author", ""), **item})
        except (OSError, ValueError):
            continue  # an unreadable record must not hide the others
    out.sort(key=lambda x: x["created"])
    return out


def learnings_markdown(items):
    if not items:
        return "No learnings recorded yet.\n"
    lines = ["# Learnings", ""]
    for kind in LEARNING_KINDS:
        rows = [i for i in items if i["kind"] == kind]
        if not rows:
            continue
        lines += [f"## {kind.capitalize()}", ""]
        lines += [f"- {i['text']} ({i['created'][:10]}, {i['change_id']})"
                  for i in rows]
        lines.append("")
    return "\n".join(lines)


def record_change(root, rec, log=print, commit=False, trailers=(),
                  test_cmd=None):
    """Validate, save and write history for ``rec``. Returns a dict with
    the record path, version change, the files to stage, warnings and
    (when ``commit``) the new commit SHA. With ``test_cmd`` the tests
    run first and a failure stops everything."""
    root = os.path.abspath(root)
    plan = plan_files(root, rec)
    if plan["sensitive"]:
        raise RecordError(
            "these files look like secrets and would be committed: "
            + ", ".join(plan["sensitive"]) + ". Nothing was written. Add "
            "them to .gitignore, or, if a file is safe to commit, list it "
            "under \"allow_sensitive\" in the record")
    rec = dict(rec)
    rec.setdefault("created", _now_z())
    if rec.get("learnings") is not None:
        rec["learnings"] = normalize_learnings(rec["learnings"])
    if test_cmd:
        rec["tests_measured"] = run_tests(root, test_cmd, log=log)
        # the test run may have created files; take them into account
        plan = plan_files(root, rec)
        if plan["sensitive"]:
            raise RecordError("the test run created files that look like "
                              "secrets: " + ", ".join(plan["sensitive"]))
    else:
        rec.pop("tests_measured", None)  # only this tool may set it
    rpath = record_path(root, rec["change_id"])
    rel_record = plan["record"]
    vfile = plan["version_file"]
    files = list(plan["files"])
    # A change may consist of the author's edit to the version file
    # alone (a new dependency); that file is kept out of ``files``
    # because the history steps write it, so check it separately.
    if not files and not (vfile and vfile in changed_paths(root, set())):
        raise RecordError("nothing changed: no files to record")
    if rel_record not in files:
        files.append(rel_record)
    rec["files"] = files
    ignored = ignored_paths(root, [rel_record])
    if ignored:
        raise RecordError(
            f"{rel_record} is ignored by this repository's .gitignore, so "
            "the change record would never be committed and the owner's "
            "history would miss this change. Add these two lines to the "
            "end of .gitignore, then run this again:\n"
            + GITIGNORE_EXCEPTION)
    os.makedirs(os.path.dirname(rpath), exist_ok=True)
    with open(rpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rec, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    changes = file_changes(root, files)
    # The record file is new in every change; left in, the version
    # heuristic would call every change a minor bump. It joins the list
    # after the version step, so DEVLOG still shows it.
    own = [c for c in changes if c[0] == rel_record]
    work = [c for c in changes if c[0] != rel_record]
    passed, total, summary = _tests_counts(rec)
    if rec.get("tests_measured"):
        summary = rec["tests_measured"]["summary"]
        m = re.search(r"(\d+)\s+passed", summary)
        passed = int(m.group(1)) if m else None
        f = re.search(r"(\d+)\s+failed", summary)
        total = (passed + (int(f.group(1)) if f else 0)) \
            if passed is not None else None
    result = SimpleNamespace(
        status="applied", changed=list(work), tests_run=passed,
        tests_total=total, test={"summary": summary} if summary else None,
        elapsed_s=None, core_id_before=core_id_of(root, "HEAD"),
        core_id_after=core_id_of(root), applied_at=rec["created"],
        op_summaries=[])
    pkg = dict(rec, package_id=rec["change_id"], ops=synth_ops(work))
    if rec.get("learnings"):
        # into the change history too, so they are read with the change
        pkg["devlog_note"] = ((rec.get("devlog_note") or "").rstrip()
                              + "\n\nLearnings:\n" + "\n".join(
            f"- [{i['kind']}] {i['text']}" for i in rec["learnings"])
        ).strip()
    vc = pipe.apply_version_step(root, pkg, result, log=log,
                                 update_ledger=False)
    result.changed = own + list(result.changed)
    pipe.apply_docs_step(root, pkg, result, log=log)
    stage = []
    for rel, _o, new in result.changed:
        if rel not in stage:
            stage.append(rel)
    # The author's own edits to the version file (a new dependency in
    # package.json, say) belong to the change even when no bump wrote it.
    if vfile and vfile not in stage and vfile in changed_paths(root, set()):
        stage.append(vfile)
    out = {"record": rpath, "version_change": vc, "files": stage,
           "commit": None, "warnings": plan["warnings"],
           "tests": tests_line(rec)}
    if commit:
        # a path that is neither on disk nor known to git (written and
        # removed again within this run) would make git refuse the lot
        known = set(_git(root, "ls-files", "-z", "--", *stage,
                         check=False).stdout.split("\0"))
        stage = [rel for rel in stage
                 if rel in known or os.path.lexists(os.path.join(root, rel))]
        out["files"] = stage
        _git(root, "add", "-A", "--", *stage)
        body = [out["tests"]] if out["tests"] else []
        args = ["commit", "-q", "-m", rec["commit"]["message"].strip()]
        if body:
            args += ["-m", "\n".join(body)]
        if trailers:
            args += ["-m", "\n".join(trailers)]
        _git(root, *args)
        out["commit"] = _git(root, "rev-parse", "HEAD").stdout.strip()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="python -m patchpilot_record",
        description="Write history (version, changelog, record) for a "
                    "git-first change.")
    ap.add_argument("record", nargs="?", help="change record JSON file")
    ap.add_argument("--root", default=".", help="project root (git repo)")
    ap.add_argument("--commit", action="store_true",
                    help="stage the change and its history, then commit")
    ap.add_argument("--preview", action="store_true",
                    help="print what would be staged and every warning; "
                         "write nothing")
    ap.add_argument("--test-cmd", default=None, metavar="CMD",
                    help="run the tests with CMD first; stop if they fail; "
                         "the commit then says the tool measured them")
    ap.add_argument("--learnings", action="store_true",
                    help="print every learning recorded in this project")
    ap.add_argument("--trailer", action="append", default=[],
                    help="extra line for the commit message (repeatable)")
    args = ap.parse_args(argv)
    if args.learnings:
        sys.stdout.write(learnings_markdown(collect_learnings(args.root)))
        return 0
    if not args.record:
        ap.error("a change record file is required")
    try:
        with open(args.record, encoding="utf-8") as fh:
            rec = json.load(fh)
        if args.preview:
            plan = plan_files(args.root, rec)
            print("preview: nothing was written")
            print(f"version file: {plan['version_file'] or 'none'}")
            print("files that would be staged" + ("" if plan["listed"]
                  else " (every uncommitted file)") + ":")
            for f in plan["files"]:
                print(f"  {f}")
            for f in plan["sensitive"]:
                print(f"BLOCKED: {f} looks like a secret")
            for w in plan["warnings"]:
                print(f"WARNING: {w}")
            return 1 if plan["sensitive"] else 0
        out = record_change(args.root, rec, commit=args.commit,
                            trailers=args.trailer, test_cmd=args.test_cmd)
    except (OSError, json.JSONDecodeError, RecordError,
            subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", None) or ""
        print(f"patchpilot_record: {exc} {detail}".strip(), file=sys.stderr)
        return 2
    vc = out["version_change"] or {}
    print(f"record: {out['record']}")
    if vc.get("written"):
        print(f"version: {vc['old']} -> {vc['new']} ({vc.get('kind')})")
    print("files:")
    for f in out["files"]:
        print(f"  {f}")
    if out["tests"]:
        print(out["tests"])
    for w in out["warnings"]:
        print(f"WARNING: {w}")
    if out["commit"]:
        print(f"commit: {out['commit']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
