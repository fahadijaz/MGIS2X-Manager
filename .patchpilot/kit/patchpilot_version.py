"""PatchPilot version helper. Single source of truth: pyproject.toml [project].version."""
from __future__ import annotations

import os

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None


_CACHE = None


def app_version() -> str:
    """Return PatchPilot's version string (e.g. '1.0.0').

    Reads pyproject.toml [project] version from the same folder as this
    module. Falls back to '0.0.0' when the file is missing, malformed,
    or tomllib is unavailable (Python < 3.11). Result is cached for the
    lifetime of the process.
    """
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    here = os.path.dirname(os.path.abspath(__file__))
    pyproj = os.path.join(here, "pyproject.toml")
    v = "0.0.0"
    if tomllib is not None and os.path.isfile(pyproj):
        try:
            with open(pyproj, "rb") as fh:
                data = tomllib.load(fh)
            cand = ((data.get("project") or {}).get("version") or "").strip()
            if cand:
                v = cand
        except Exception:
            pass
    _CACHE = v
    return v


def _parse(raw):
    """Parse '1.2.3', '1.2.3+bN', or '1.2.3-rc1' into a dict."""
    raw = (raw or "").strip()
    if not raw:
        return {"major": 0, "minor": 0, "patch": 0, "build": 0,
                "pre": "", "raw": "0.0.0"}
    main = raw.split("+")[0]
    build = 0
    if "+" in raw:
        b = raw.split("+", 1)[1]
        if b.startswith("b"):
            try:
                build = int(b[1:])
            except ValueError:
                build = 0
    pre = ""
    if "-" in main:
        main, pre = main.split("-", 1)
    parts = main.split(".")
    nums = [0, 0, 0]
    for i, p in enumerate(parts[:3]):
        try:
            nums[i] = int(p)
        except ValueError:
            pass
    return {"major": nums[0], "minor": nums[1], "patch": nums[2],
            "build": build, "pre": pre, "raw": raw}


def _format(d):
    base = "%d.%d.%d" % (d["major"], d["minor"], d["patch"])
    if d.get("pre"):
        base += "-" + d["pre"]
    if d.get("build"):
        base += "+b%d" % d["build"]
    return base


def read_full(app_dir=None):
    """Read the parsed version dict from <app_dir>/pyproject.toml."""
    here = app_dir or os.path.dirname(os.path.abspath(__file__))
    pyproj = os.path.join(here, "pyproject.toml")
    if tomllib is None or not os.path.isfile(pyproj):
        return _parse("0.0.0")
    try:
        with open(pyproj, "rb") as fh:
            data = tomllib.load(fh)
        raw = ((data.get("project") or {}).get("version") or "").strip()
        return _parse(raw)
    except Exception:
        return _parse("0.0.0")


def write_full(d, app_dir=None):
    """Rewrite [project].version in pyproject.toml. Preserves all other lines."""
    here = app_dir or os.path.dirname(os.path.abspath(__file__))
    pyproj = os.path.join(here, "pyproject.toml")
    if not os.path.isfile(pyproj):
        return False
    new_ver = _format(d)
    try:
        with open(pyproj, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
        changed = False
        in_project = False
        for i, ln in enumerate(lines):
            stripped = ln.strip()
            if stripped == "[project]":
                in_project = True
                continue
            if in_project and stripped.startswith("["):
                in_project = False
                continue
            if in_project and stripped.startswith("version"):
                lines[i] = 'version = "%s"\n' % new_ver
                changed = True
                break
        if not changed:
            return False
        with open(pyproj, "w", encoding="utf-8", newline="\n") as fh:
            fh.writelines(lines)
        global _CACHE
        _CACHE = None
        return True
    except Exception:
        return False


def _bump_type(pkg, result):
    """Return 'major' | 'minor' | 'patch' | 'none' | 'skip'."""
    override = (pkg.get("version_bump") or "").strip().lower()
    if override in ("major", "minor", "patch", "none", "skip"):
        return override
    changed = getattr(result, "changed", None) or []
    ops = pkg.get("ops") or []
    op_types = [o.get("type", "") for o in ops]
    if not changed and not op_types:
        return "skip"
    doc_exts = {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini"}
    code_exts = {".py", ".pyi"}
    has_code = False
    has_non_doc = False
    for rel, _o, _n in changed:
        ext = os.path.splitext(rel.lower())[1]
        if ext in code_exts:
            has_code = True
        elif ext in doc_exts:
            pass
        else:
            has_non_doc = True
    if not has_code and not has_non_doc:
        return "none"
    if any(t in ("delete_file", "rename_file") for t in op_types):
        return "major"
    for rel, old, new in changed:
        if old == "new" or (isinstance(old, str)
                             and old.lower() in ("new", "")):
            return "minor"
    if "create_file" in op_types:
        return "minor"
    return "patch"


def _read_auto_release(app_dir):
    import json as _json
    try:
        path = os.path.join(app_dir, "patchpilot_settings.json")
        with open(path, encoding="utf-8") as fh:
            s = _json.load(fh)
        return bool(s.get("auto_release", True))
    except Exception:
        return True


def _modern(root):
    try:
        import patchpilot_doclayout as _dlay
        return _dlay.uses_modern(root)
    except Exception:
        return False


def append_release_entry(root, vc, pkg=None):
    """Append one entry to RELEASE.md at project root. Idempotent.
    Modern layout: nothing to do, CHANGELOG.md carries it."""
    from datetime import datetime as _dt
    if _modern(root):
        return None
    try:
        os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    except Exception:
        pass
    path = os.path.join(root, "docs", "RELEASE.md")
    new = vc.get("new", "")
    if not new:
        return None
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                existing = fh.read()
            if ("## " + new + " ") in existing:
                return path
        except Exception:
            pass
    ts = _dt.now().strftime("%Y-%m-%d %H:%M")
    pid = (pkg or {}).get("package_id") or "(unknown)"
    old = vc.get("old", "")
    kind = vc.get("kind", "")
    entry = ("## " + new + " \u2014 " + ts + "\n\n"
             "- package: " + pid + "\n"
             "- bump: " + old + " \u2192 " + new + " (" + kind + ")\n\n")
    try:
        existed = os.path.isfile(path)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            if not existed:
                fh.write("# Release Log\n\n")
            fh.write(entry)
        return path
    except Exception:
        return None


def tag_if_needed(root, settings_app_dir=None):
    """Tag HEAD with current version if auto_release on and no tag exists."""
    import subprocess as _sp
    try:
        base = settings_app_dir or os.path.dirname(
            os.path.abspath(__file__))
        if not _read_auto_release(base):
            return {"tagged": False, "reason": "auto_release off"}
        d = read_full(root)
        tag = "v%d.%d.%d" % (d["major"], d["minor"], d["patch"])
        p = _sp.run(["git", "-C", root, "tag", "-l", tag],
                    capture_output=True, text=True, timeout=10)
        if p.returncode != 0:
            return {"tagged": False,
                    "reason": (p.stderr or "").strip()[:200]}
        if p.stdout.strip():
            return {"tagged": False, "tag": tag,
                    "reason": "tag already exists"}
        p2 = _sp.run(["git", "-C", root, "tag", tag],
                     capture_output=True, text=True, timeout=10)
        if p2.returncode == 0:
            return {"tagged": True, "tag": tag}
        return {"tagged": False,
                "reason": (p2.stderr or "").strip()[:200]}
    except Exception as exc:
        return {"tagged": False, "reason": str(exc)[:200]}


def declare_release(root, app_dir=None):
    """Tag vX.Y.Z on HEAD, append RELEASE.md entry, reset build to 0."""
    from datetime import datetime as _dt
    import subprocess as _sp
    target = app_dir or root
    try:
        d = read_full(target)
    except Exception:
        d = _parse("0.0.0")
    tag = "v%d.%d.%d" % (d["major"], d["minor"], d["patch"])
    result = {"tag": tag, "tag_ok": False, "tag_err": "",
              "release_ok": False, "release_err": "",
              "write_ok": False}
    try:
        p = _sp.run(["git", "-C", root, "tag", "-f", tag],
                    capture_output=True, text=True, timeout=10)
        if p.returncode == 0:
            result["tag_ok"] = True
        else:
            result["tag_err"] = ((p.stderr or p.stdout) or "").strip()[:200]
    except Exception as exc:
        result["tag_err"] = str(exc)[:200]
    if _modern(root):
        try:
            import patchpilot_doclayout as _dlay
            _dlay.release_note(root, tag)
            result["release_ok"] = True
        except Exception as exc:
            result["release_err"] = str(exc)[:200]
    else:
        try:
            try:
                os.makedirs(os.path.join(root, "docs"), exist_ok=True)
            except Exception:
                pass
            rel_path = os.path.join(root, "docs", "RELEASE.md")
            existed = os.path.isfile(rel_path)
            ts = _dt.now().strftime("%Y-%m-%d %H:%M")
            with open(rel_path, "a", encoding="utf-8", newline="\n") as fh:
                if not existed:
                    fh.write("# Release Log\n\n")
                fh.write("## %s \u2014 %s\n\n- release tag %s\n\n"
                         % (tag, ts, tag))
            result["release_ok"] = True
        except Exception as exc:
            result["release_err"] = str(exc)[:200]
    try:
        new_d = dict(d)
        new_d["build"] = 0
        if write_full(new_d, target):
            result["write_ok"] = True
    except Exception:
        pass
    return result


def append_version_log(root, vc, pkg=None):
    """Append one row to VERSION_LOG.md at project root. Idempotent.
    Modern layout: one entry in CHANGELOG.md instead."""
    from datetime import datetime as _dt
    if _modern(root):
        import patchpilot_doclayout as _dlay
        return _dlay.changelog_entry(root, vc, pkg)
    try:
        os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    except Exception:
        pass
    path = os.path.join(root, "docs", "VERSION_LOG.md")
    new = vc.get("new", "")
    if not new:
        return None
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as fh:
                existing = fh.read()
            if ("| " + new + " |") in existing:
                return path
        except Exception:
            pass
    ts = _dt.now().strftime("%Y-%m-%d %H:%M")
    pid = (pkg or {}).get("package_id") or "(unknown)"
    old = vc.get("old", "")
    kind = vc.get("kind", "")
    row = "| %s | %s | %s | %s \u2192 %s | %s |\n" % (
        new, ts, pid, old, new, kind)
    try:
        existed = os.path.isfile(path)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            if not existed:
                fh.write(
                    "# Version Log\n\n"
                    "One row per applied package that bumped the version. "
                    "Maintained automatically.\n\n"
                    "| Version | Date | Package | Bump | Kind |\n"
                    "|---------|------|---------|------|------|\n")
            fh.write(row)
        return path
    except Exception:
        return None



def bump_for(pkg, result, app_dir=None, settings_app_dir=None):
    """Bump the target project's pyproject.toml after a successful apply."""
    if getattr(result, "status", "") != "applied":
        return None
    pp_dir = os.path.dirname(os.path.abspath(__file__))
    target = app_dir or pp_dir
    pyproj = os.path.join(target, "pyproject.toml")
    if not os.path.isfile(pyproj):
        return None
    is_self = (os.path.normcase(os.path.abspath(target))
               == os.path.normcase(pp_dir))
    old = read_full(target)
    old_str = _format(old)
    kind = _bump_type(pkg, result)
    if kind == "skip":
        return {"kind": "skip", "old": old_str, "new": old_str,
                "written": False, "is_self": is_self}
    new = dict(old)
    if kind == "none":
        new["build"] = (new.get("build") or 0) + 1
    elif kind == "patch":
        new["patch"] = old["patch"] + 1
        new["build"] = 1
    elif kind == "minor":
        new["minor"] = old["minor"] + 1
        new["patch"] = 0
        new["build"] = 1
    elif kind == "major":
        new["major"] = old["major"] + 1
        new["minor"] = 0
        new["patch"] = 0
        new["build"] = 1
    else:
        return None
    new_str = _format(new)
    ok = write_full(new, target)
    vc = {"kind": kind, "old": old_str, "new": new_str,
          "written": ok, "is_self": is_self}
    if ok:
        try:
            append_version_log(target, vc, pkg)
        except Exception:
            pass
        try:
            _ad = settings_app_dir or os.path.dirname(
                os.path.abspath(__file__))
            if _read_auto_release(_ad):
                append_release_entry(target, vc, pkg)
        except Exception:
            pass
    return vc
