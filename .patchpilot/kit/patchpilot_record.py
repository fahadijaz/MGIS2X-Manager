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
     the record's message, body ``Post-apply: N/M tests`` and any
     ``--trailer`` lines.

PatchPilot Sync reads the saved record after ``git pull`` and turns the
commit into a ledger entry, so both paths end in the same history.
No GUI imports.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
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


class RecordError(ValueError):
    pass


def _git(root, *args, check=True, text=True):
    return subprocess.run(["git", "-C", root, *args], capture_output=True,
                          text=text, check=check)


def validate_record(rec):
    """Return a list of problems (empty when the record is valid)."""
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
                if norm in PIPELINE_OWNED:
                    errs.append(f"files: {f!r} is written by the history "
                                f"steps; leave it out")
    dec = rec.get("decision")
    if dec is not None and not (
            isinstance(dec, dict) and isinstance(dec.get("title"), str)
            and dec["title"].strip() and isinstance(dec.get("body"), str)
            and dec["body"].strip()):
        errs.append('decision must be {"title": "...", "body": "..."}')
    bs = rec.get("bootstrap_sections")
    if bs is not None and not (isinstance(bs, dict) and all(
            isinstance(k, str) and isinstance(v, str) for k, v in bs.items())):
        errs.append("bootstrap_sections must map section names to text")
    return errs


def record_path(root, change_id):
    return os.path.join(root, CHANGES_DIR, f"{change_id}.json")


def changed_paths(root):
    """Paths with uncommitted changes (tracked and untracked), excluding
    files the history steps write."""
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
        if norm not in PIPELINE_OWNED:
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


def record_change(root, rec, log=print, commit=False, trailers=()):
    """Validate, save and write history for ``rec``. Returns a dict with
    the record path, version change, the files to stage and (when
    ``commit``) the new commit SHA."""
    root = os.path.abspath(root)
    errs = validate_record(rec)
    if errs:
        raise RecordError("; ".join(errs))
    if _git(root, "rev-parse", "--is-inside-work-tree",
            check=False).returncode != 0:
        raise RecordError(f"{root} is not a git working tree")
    rec = dict(rec)
    rec.setdefault("created", _now_z())
    rpath = record_path(root, rec["change_id"])
    rel_record = os.path.relpath(rpath, root).replace("\\", "/")
    if os.path.exists(rpath) and _head_bytes(root, rel_record) is not None:
        raise RecordError(f"change_id {rec['change_id']!r} is already "
                          f"committed; pick a new id")
    files = rec.get("files")
    if files is None:
        files = [p for p in changed_paths(root) if p != rel_record]
    files = [f.replace("\\", "/") for f in files]
    if not files:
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
    result = SimpleNamespace(
        status="applied", changed=list(work), tests_run=passed,
        tests_total=total, test={"summary": summary} if summary else None,
        elapsed_s=None, core_id_before=core_id_of(root, "HEAD"),
        core_id_after=core_id_of(root), applied_at=rec["created"],
        op_summaries=[])
    pkg = dict(rec, package_id=rec["change_id"], ops=synth_ops(work))
    vc = pipe.apply_version_step(root, pkg, result, log=log,
                                 update_ledger=False)
    result.changed = own + list(result.changed)
    pipe.apply_docs_step(root, pkg, result, log=log)
    stage = []
    for rel, _o, new in result.changed:
        if rel not in stage:
            stage.append(rel)
    out = {"record": rpath, "version_change": vc, "files": stage,
           "commit": None}
    if commit:
        # a path that is neither on disk nor known to git (written and
        # removed again within this run) would make git refuse the lot
        known = set(_git(root, "ls-files", "-z", "--", *stage,
                         check=False).stdout.split("\0"))
        stage = [rel for rel in stage
                 if rel in known or os.path.lexists(os.path.join(root, rel))]
        out["files"] = stage
        _git(root, "add", "-A", "--", *stage)
        body = []
        if passed is not None and total:
            body.append(f"Post-apply: {passed}/{total} tests")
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
        description="Write history (version, DEVLOG, record) for a "
                    "git-first change.")
    ap.add_argument("record", help="change record JSON file")
    ap.add_argument("--root", default=".", help="project root (git repo)")
    ap.add_argument("--commit", action="store_true",
                    help="stage the change and its history, then commit")
    ap.add_argument("--trailer", action="append", default=[],
                    help="extra line for the commit message (repeatable)")
    args = ap.parse_args(argv)
    try:
        with open(args.record, encoding="utf-8") as fh:
            rec = json.load(fh)
        out = record_change(args.root, rec, commit=args.commit,
                            trailers=args.trailer)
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
    if out["commit"]:
        print(f"commit: {out['commit']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
