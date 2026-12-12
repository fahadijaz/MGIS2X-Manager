"""History steps shared by every way a change reaches a project.

A package applied in the GUI (single or batch) and a git-first change
recorded with ``python -m patchpilot_record`` must leave the same
history behind: version bump, VERSION_LOG / RELEASE rows, bootstrap
sections, DEVLOG entry. This module holds those steps so both paths run
the same code. No GUI imports.

Two steps, called in this order by the GUI with feedback built between
them (feedback shows the version change but not the doc artefacts):

    apply_version_step(root, pkg, result, manual_major=..., log=...)
    apply_docs_step(root, pkg, result, log=...)

Both mutate ``result`` the way the GUI always has: ``version_change``
is set, and ``changed`` gains ``pyproject.toml`` and the doc artefacts
so the auto-commit stages them. Every failure is logged, never raised:
a history write must never undo or block an applied change.
"""
from __future__ import annotations

import os

# This module, patchpilot_version, patchpilot_devlog,
# patchpilot_doclayout and patchpilot_record are copied verbatim into a project's
# .patchpilot/kit/ folder (see patchpilot_kit), where the rest of
# PatchPilot does not exist. So nothing here may import another
# PatchPilot module at the top level.
UPDATER_DIR = ".updater"

SCAN_EXCLUDES = (UPDATER_DIR, "scan_manifest.json", "manifest_share_*")


def scan_excludes_for(root):
    """Scanner excludes for ``root``: SCAN_EXCLUDES, plus projects/ and
    logs/ when ``root`` is PatchPilot itself (it archives its own scans,
    packages and logs there). Every core_id the app, the record tool and
    Sync compute must use this, or the ids won't match."""
    base = list(SCAN_EXCLUDES)
    try:
        if os.path.isfile(os.path.join(os.path.abspath(root),
                                       "patchpilot_app.py")):
            base.extend(["projects", "logs"])
    except Exception:
        pass
    return tuple(base)


def _say(log, msg):
    try:
        log(msg)
    except Exception:
        pass


def _gate_major(pkg, result, manual_major, log):
    """Return the package to bump with: major downgraded to minor when
    the project asks for manual major bumps and the package did not
    ask for one explicitly."""
    if not manual_major or (pkg.get("version_bump") or "").strip():
        return pkg
    try:
        import patchpilot_version as pv
        if pv._bump_type(pkg, result) == "major":
            gated = dict(pkg)
            gated["version_bump"] = "minor"
            _say(log, "[PP] major bump gated by manual_major_bump; "
                      "downgraded to minor. Add version_bump: major "
                      "to the package to force a major.")
            return gated
    except Exception as exc:
        _say(log, f"[PP] manual_major_bump pre-check failed: {exc}")
    return pkg


def apply_version_step(root, pkg, result, manual_major=False, log=print,
                       app_dir=None, update_ledger=True):
    """Bump the version, record it in the ledger and VERSION_LOG.

    Only runs for ``result.status == "applied"``. Returns the version
    change dict (or None).
    """
    if getattr(result, "status", None) != "applied":
        return None
    vc = None
    convert_docs_layout(root, result, log=log)
    try:
        import patchpilot_version as pv
        to_bump = _gate_major(pkg, result, manual_major, log)
        vc = pv.bump_for(to_bump, result,
                         app_dir=app_dir if app_dir is not None else root)
        if vc is None and pv.version_file(
                app_dir if app_dir is not None else root) is None:
            # said out loud: a project in another language would
            # otherwise lose its version and changelog without a word
            _say(log, "[PP] WARNING: " + pv.NO_VERSION_FILE_HINT)
        if vc:
            result.version_change = vc
            if vc.get("written"):
                _say(log, f"[PP] version: {vc['old']} -> {vc['new']}")
                if update_ledger:
                    try:
                        import patchpilot_core as core
                        lg = core._load_ledger(root)
                        pid = pkg.get("package_id")
                        if pid in lg:
                            lg[pid]["version"] = vc["new"]
                            core._save_ledger(root, lg)
                    except Exception:
                        pass
    except Exception as exc:
        _say(log, f"[PP] version bump skipped: {exc}")
    vc = getattr(result, "version_change", None)
    if vc and vc.get("written"):
        try:
            import patchpilot_version as pv
            vl = pv.append_version_log(root, vc, pkg)
            if vl:
                _say(log, f"[PP] version log: {vl}")
        except Exception as exc:
            _say(log, f"[PP] version log skipped: {exc}")
        files = list(getattr(result, "changed", None) or [])
        vfile = vc.get("file") or "pyproject.toml"
        if not any(c[0] == vfile for c in files):
            files.append((vfile, vc.get("old", ""), vc.get("new", "")))
            result.changed = files
    return vc


def convert_docs_layout(root, result, log=print):
    """An old-layout managed project is converted to the modern docs
    layout with its next change; every line is kept. Runs before
    anything else writes docs, so nothing is written in the old names
    first. Adds the removed and created paths to ``result.changed``."""
    try:
        import patchpilot_doclayout as dlay
        if not dlay.should_migrate(root):
            return
        mig = dlay.migrate(root, log=log)
        files = list(getattr(result, "changed", None) or [])
        for rel in mig["removed"]:
            if not any(c[0] == rel for c in files):
                files.append((rel, "prev", "deleted"))
        for rel in mig["created"]:
            if not any(c[0] == rel for c in files):
                files.append((rel, "prev", "new"))
        result.changed = files
    except Exception as exc:
        _say(log, f"[PP] docs layout conversion failed: {exc}")


def apply_docs_step(root, pkg, result, log=print):
    """Write bootstrap sections, doc templates and the DEVLOG entry, and
    add the written docs (and any doc paths deleted by the docs/
    migration) to ``result.changed``. Returns the DEVLOG path or None."""
    devlog_path = None
    try:
        import patchpilot_doclayout as dlay
        convert_docs_layout(root, result, log=log)
        dec = pkg.get("decision") if isinstance(pkg, dict) else None
        if (isinstance(dec, dict) and dec.get("title") and dec.get("body")
                and getattr(result, "status", None) == "applied"):
            if dlay.uses_modern(root):
                rel, num = dlay.add_decision(root, str(dec["title"]),
                                             str(dec["body"]))
                _say(log, f"[PP] decision D{num} recorded in {rel}")
            else:
                _say(log, "[PP] 'decision' ignored: this project keeps "
                          "its decisions in docs/DECISIONS.md by hand")
    except Exception as exc:
        _say(log, f"[PP] docs layout step failed: {exc}")
    try:
        import patchpilot_devlog as dl
        bp = dl.ensure_bootstrap(root, pkg, log=log)
        if bp:
            _say(log, f"[PP] bootstrap: {bp}")
        try:
            created = dl.bootstrap_all_docs(root, log=log)
            if created:
                _say(log, f"[PP] docs bootstrap: {len(created)} "
                          f"template file(s) created")
        except Exception as exc:
            _say(log, f"[PP] docs bootstrap skipped: {exc}")
        devlog_path = dl.append_entry(root, pkg, result, log=log)
        if devlog_path:
            _say(log, f"[PP] devlog: {devlog_path}")
        files = list(getattr(result, "changed", None) or [])
        for art in dl.docs_for_artifacts(root):
            if os.path.isfile(os.path.join(root, art)):
                if not any(c[0] == art for c in files):
                    files.append((art, "prev", "new"))
        result.changed = files
    except Exception as exc:
        _say(log, f"[PP] devlog failed: {exc}")
    try:
        import patchpilot_devlog as dl
        deleted = dl.detect_deleted_doc_paths(root)
        if deleted:
            files = list(getattr(result, "changed", None) or [])
            for p in deleted:
                if not any(c[0] == p for c in files):
                    files.append((p, "prev", "deleted"))
            result.changed = files
            _say(log, f"[PP] migration cleanup: staging "
                      f"{len(deleted)} deleted root path(s)")
    except Exception as exc:
        _say(log, f"[PP] migration cleanup skipped: {exc}")
    return devlog_path
