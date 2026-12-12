"""Version helper.

PatchPilot's own version is ``pyproject.toml`` ``[project].version``.
A managed project keeps its version in the first of ``VERSION_FILES``
that exists and holds a version (see ``version_file``):

- ``pyproject.toml``: ``[project]`` ``version = "1.2.3"`` (Python)
- ``package.json``: top-level ``"version": "1.2.3"`` (Node)
- ``VERSION``: a plain file with one line, ``1.2.3`` (any language)

A project with none of them gets no version bump and no changelog
entry; callers report that instead of skipping it silently
(``NO_VERSION_FILE_HINT``).

Known limits: ``package-lock.json`` is not rewritten (npm refreshes it
on the next install), and ``Cargo.toml`` is not supported because
``Cargo.lock`` would have to change with it; such projects can add a
``VERSION`` file.
"""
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


VERSION_FILES = ("pyproject.toml", "package.json", "VERSION")
NO_VERSION_FILE_HINT = (
    "no version file found (looked for " + ", ".join(VERSION_FILES)
    + "): the version bump and the changelog entry are skipped. To turn "
    "them on, add a file named VERSION containing one line such as 0.1.0")


def _raw_version(root, name):
    """The version text in ``root/name``, or "" when the file is absent,
    unreadable or holds no version. Never raises."""
    import json as _json
    import re as _re
    path = os.path.join(root, name)
    if not os.path.isfile(path):
        return ""
    try:
        if name == "pyproject.toml":
            if tomllib is not None:
                with open(path, "rb") as fh:
                    data = tomllib.load(fh)
                return str((data.get("project") or {}).get("version")
                           or "").strip()
            # Python < 3.11 has no tomllib: read the line write_full
            # rewrites, so reading and writing agree.
            in_project = False
            with open(path, encoding="utf-8") as fh:
                for ln in fh:
                    s = ln.strip()
                    if s == "[project]":
                        in_project = True
                    elif in_project and s.startswith("["):
                        in_project = False
                    elif in_project and s.startswith("version"):
                        m = _re.match(r'version\s*=\s*"([^"]*)"', s)
                        return m.group(1).strip() if m else ""
            return ""
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if name == "package.json":
            v = _json.loads(text).get("version")
            return v.strip() if isinstance(v, str) else ""
        first = text.strip().splitlines()[0].strip() if text.strip() else ""
        return first if _re.match(r"^\d+(\.\d+){0,2}([-+].*)?$", first) \
            else ""
    except Exception:
        return ""


def version_file(root):
    """Name of the file that holds ``root``'s version (one of
    ``VERSION_FILES``), or None when the project has none."""
    for name in VERSION_FILES:
        if _raw_version(root, name):
            return name
    return None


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
    """Read the parsed version dict from the project's version file
    (``version_file``); 0.0.0 when there is none."""
    here = app_dir or os.path.dirname(os.path.abspath(__file__))
    name = version_file(here)
    return _parse(_raw_version(here, name) if name else "0.0.0")


def write_full(d, app_dir=None):
    """Write version ``d`` to the project's version file, keeping every
    other byte of the file. Returns True when the file was rewritten."""
    import re as _re
    here = app_dir or os.path.dirname(os.path.abspath(__file__))
    name = version_file(here)
    if name is None:
        return False
    path = os.path.join(here, name)
    new_ver = _format(d)
    try:
        if name == "VERSION":
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(new_ver + "\n")
        elif name == "package.json":
            # A text substitution, not json.dump: key order, indentation
            # and line endings of the owner's file stay as they are. The
            # exact old value is matched so a dependency's "version" key
            # is not hit by accident.
            # Bytes in, bytes out: no newline translation either way.
            with open(path, "rb") as fh:
                text = fh.read().decode("utf-8")
            old = _re.escape(_raw_version(here, name))
            new_text, n = _re.subn(r'("version"\s*:\s*")' + old + '(")',
                                   lambda m: m.group(1) + new_ver
                                   + m.group(2), text, count=1)
            if not n:
                return False
            with open(path, "wb") as fh:
                fh.write(new_text.encode("utf-8"))
        else:
            with open(path, "r", encoding="utf-8") as fh:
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
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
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
    """Bump the target project's version file after a successful apply.

    Returns None when the project has no version file (the caller says
    so; see ``NO_VERSION_FILE_HINT``). The returned dict names the file
    under ``file``."""
    if getattr(result, "status", "") != "applied":
        return None
    pp_dir = os.path.dirname(os.path.abspath(__file__))
    target = app_dir or pp_dir
    vfile = version_file(target)
    if vfile is None:
        return None
    is_self = (os.path.normcase(os.path.abspath(target))
               == os.path.normcase(pp_dir))
    old = read_full(target)
    old_str = _format(old)
    kind = _bump_type(pkg, result)
    if kind == "skip":
        return {"kind": "skip", "old": old_str, "new": old_str,
                "written": False, "is_self": is_self, "file": vfile}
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
          "written": ok, "is_self": is_self, "file": vfile}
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
