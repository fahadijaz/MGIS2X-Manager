"""The modern documentation layout for managed projects.

    README.md                      what the project is, how to run it
    AGENTS.md                      how assistants work in this repository
    CHANGELOG.md                   one entry per version, newest first
    docs/status.md                 where things stand: state, open items
    docs/development.md            set up, run, test, release
    docs/architecture.md           parts, data formats, terms
    docs/TROUBLESHOOTING.md        known failures and fixes
    docs/decisions/decisions-001.md   why things are the way they are
    docs/history/history-001.md       what changed, change by change

``decisions`` and ``history`` are rolling: when the current file reaches
its size limit a new numbered file is started, so no file grows without
end and nothing is ever dropped. A reader goes through them in number
order to learn what happened and why.

This replaces the older layout (HANDOFF, BOOTSTRAP, DEVLOG, VERSION_LOG,
RELEASE, DECISIONS, MODULE_MAP, SCHEMA_REFERENCE, GLOSSARY).
``migrate`` converts a project in one step and keeps every line of the
old files. PatchPilot's own repository still uses the older names.

Part of the record kit: standard library only, no other PatchPilot
module imported at the top level.
"""
from __future__ import annotations

import os
import re
from datetime import datetime

STATUS = "docs/status.md"
DEVELOPMENT = "docs/development.md"
ARCHITECTURE = "docs/architecture.md"
TROUBLESHOOTING = "docs/TROUBLESHOOTING.md"
CHANGELOG = "CHANGELOG.md"
DECISIONS_DIR = "docs/decisions"
HISTORY_DIR = "docs/history"
DECISIONS_LIMIT = 40_000     # bytes; then decisions-002.md is started
HISTORY_LIMIT = 150_000      # bytes; then history-002.md is started

# (path, who writes it, what it holds) -- for docs and for DOCS_MAP.
FILES = (
    ("README.md", "author", "What the project is and how to run it."),
    ("AGENTS.md", "setup", "How assistants work in this repository."),
    (CHANGELOG, "pipeline", "One entry per version, newest first."),
    (STATUS, "author", "Current state, open items, known issues. "
     "Rewritten section by section."),
    (DEVELOPMENT, "author", "Set up, run, test and release; where to "
     "start reading."),
    (ARCHITECTURE, "author", "Parts and how they depend on each other, "
     "data formats, terms."),
    (TROUBLESHOOTING, "author", "Known failures: symptom, cause, fix."),
    (DECISIONS_DIR + "/decisions-NNN.md", "author", "Numbered decisions "
     "with the reason and the rejected alternative. Rolling."),
    (HISTORY_DIR + "/history-NNN.md", "pipeline", "One entry per change. "
     "Rolling."),
)

# Docs only PatchPilot's own repository keeps, next to the files above.
PP_EXTRA = ("docs/PP_INTERNALS.md", "docs/operator_prompt.md",
            "docs/AGENT_GIT_WORKFLOW.md", "docs/AGENT_QUICK_CARD.md",
            "docs/patchpilot_agent_guide.md",
            "docs/DOCS_MAP.md")

_LEGACY = ("BOOTSTRAP.md", "PP_BOOTSTRAP.md", "HANDOFF.md", "DEVLOG.md",
           "VERSION_LOG.md", "RELEASE.md", "DECISIONS.md", "MODULE_MAP.md",
           "SCHEMA_REFERENCE.md", "GLOSSARY.md")
_NUM_RE = re.compile(r"-(\d{3,})\.md$")


def _p(root, rel):
    return os.path.join(root, *rel.split("/"))


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().replace("\r\n", "\n")
    except OSError:
        return None


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _is_pp(root):
    return os.path.isfile(os.path.join(root, "patchpilot_app.py"))


def is_modern(root):
    return os.path.isfile(_p(root, STATUS))


def legacy_files(root):
    """Old-layout doc files present, as paths relative to ``root``."""
    out = []
    for name in _LEGACY:
        for rel in ("docs/" + name, name):
            if os.path.isfile(_p(root, rel)):
                out.append(rel)
    return out


def uses_modern(root):
    """True when this project's docs are, or should be created, in the
    modern layout: already converted, or nothing old to convert."""
    return is_modern(root) or not legacy_files(root)


def should_migrate(root):
    return not is_modern(root) and bool(legacy_files(root))


# ----------------------------------------------------------- rolling
def _numbered(root, folder, stem):
    d = _p(root, folder)
    try:
        names = sorted(n for n in os.listdir(d)
                       if n.startswith(stem + "-") and _NUM_RE.search(n))
    except OSError:
        names = []
    return [f"{folder}/{n}" for n in names]


def rolling_files(root, folder, stem):
    """Every file of a rolling series, oldest first."""
    return _numbered(root, folder, stem)


def rolling_path(root, folder, stem, limit, title):
    """Relative path of the file to append to. Starts ``stem-001.md``,
    and the next number once the current file has reached ``limit``."""
    files = _numbered(root, folder, stem)
    if files:
        last = files[-1]
        try:
            if os.path.getsize(_p(root, last)) < limit:
                return last
        except OSError:
            return last
        n = int(_NUM_RE.search(last).group(1)) + 1
    else:
        n = 1
    rel = f"{folder}/{stem}-{n:03d}.md"
    prev = (f"Continues from `{stem}-{n - 1:03d}.md`.\n\n" if n > 1 else "")
    _write(_p(root, rel), f"# {title} (part {n})\n\n{prev}")
    return rel


def history_path(root):
    return rolling_path(root, HISTORY_DIR, "history", HISTORY_LIMIT,
                        "Change history")


def decisions_path(root):
    return rolling_path(root, DECISIONS_DIR, "decisions", DECISIONS_LIMIT,
                        "Decisions")


_DEC_RE = re.compile(r"^## D(\d+)\b", re.M)


def next_decision_number(root):
    top = 0
    for rel in rolling_files(root, DECISIONS_DIR, "decisions"):
        for m in _DEC_RE.finditer(_read(_p(root, rel)) or ""):
            top = max(top, int(m.group(1)))
    return top + 1


def add_decision(root, title, body):
    """Append a numbered decision to the current decisions file (a new
    file is started when the current one is full). Returns
    (relative path, number)."""
    n = next_decision_number(root)
    rel = decisions_path(root)
    day = datetime.now().strftime("%Y-%m-%d")
    with open(_p(root, rel), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"## D{n} — {title.strip()}\n\n*{day}*\n\n"
                 f"{body.strip()}\n\n---\n\n")
    return rel, n


# --------------------------------------------------------- changelog
_CHANGELOG_HEAD = (
    "# Changelog\n\n"
    "One entry per version, newest first. Written automatically with "
    "every recorded change; the detail of each change is in "
    "`docs/history/`.\n\n")


def changelog_entry(root, vc, pkg=None):
    """Add the entry for version ``vc['new']`` to CHANGELOG.md.
    Idempotent. Returns the file path, or None when there is no bump."""
    new = (vc or {}).get("new") or ""
    if not new:
        return None
    path = _p(root, CHANGELOG)
    text = _read(path)
    if text is None:
        text = _CHANGELOG_HEAD
    marker = f"## [{new}]"
    if marker in text:
        return path
    pkg = pkg or {}
    day = datetime.now().strftime("%Y-%m-%d")
    what = (pkg.get("description") or "").strip() or "(no description)"
    cid = pkg.get("package_id") or pkg.get("change_id") or "unknown"
    entry = (f"{marker} - {day}\n\n- {what}\n"
             f"  (`{cid}`, {vc.get('kind', '')}, from "
             f"{vc.get('old', '')})\n\n")
    m = re.search(r"^## ", text, re.M)
    text = (text[:m.start()] + entry + text[m.start():]) if m \
        else (text.rstrip("\n") + "\n\n" + entry)
    _write(path, text)
    return path


def release_note(root, tag):
    """Record a declared release (``vX.Y.Z``) in CHANGELOG.md, above the
    newest entry. Idempotent per tag."""
    path = _p(root, CHANGELOG)
    text = _read(path)
    if text is None:
        text = _CHANGELOG_HEAD
    marker = f"## Release {tag}"
    if marker in text:
        return path
    entry = (f"{marker} - {datetime.now().strftime('%Y-%m-%d')}\n\n"
             f"- Release tag `{tag}`\n\n")
    m = re.search(r"^## ", text, re.M)
    text = (text[:m.start()] + entry + text[m.start():]) if m \
        else (text.rstrip("\n") + "\n\n" + entry)
    _write(path, text)
    return path


# ---------------------------------------------------------- templates
_TEMPLATES = {
    STATUS: (
        "# Status\n\nWhere the project stands. Rewritten section by "
        "section as things change; the past is in `docs/history/`.\n\n"
        "## Project state\n\n(Version, what works, what does not.)\n\n"
        "## Open items\n\n(What is planned or unfinished, and why.)\n\n"
        "## Known issues\n\n(Problems not yet fixed, and workarounds.)\n"),
    DEVELOPMENT: (
        "# Development\n\n**Start here.**\n\n"
        "## What this is\n\n(One paragraph.)\n\n"
        "## Set up and run\n\n(Install, start.)\n\n"
        "## Test\n\n(The command, and what must pass.)\n\n"
        "## Read next\n\n1. `docs/status.md`: where things stand\n"
        "2. `docs/architecture.md`: how it is built\n"
        "3. `docs/decisions/`: why, in number order\n"
        "4. `docs/history/`: what changed, in number order\n"),
    ARCHITECTURE: (
        "# Architecture\n\n## Parts\n\n| Part | Purpose | Depends on |\n"
        "|---|---|---|\n\n## Data formats\n\n(Every file and structure "
        "the project reads or writes.)\n\n## Terms\n\n| Term | Meaning |\n"
        "|---|---|\n"),
    TROUBLESHOOTING: (
        "# Troubleshooting\n\n(One section per failure: symptom, cause, "
        "fix, how to avoid.)\n"),
}
_README = ("# {name}\n\n(One-line description.)\n\n## What this is\n\n"
           "(Purpose, who uses it.)\n\n## Quick start\n\n(Install and "
           "first run.)\n\n## Development\n\nSee `docs/development.md`.\n")


def create_templates(root, log=print):
    """Create any missing modern doc with a short template. Returns the
    relative paths created."""
    made = []
    for rel, text in _TEMPLATES.items():
        if not os.path.isfile(_p(root, rel)):
            _write(_p(root, rel), text)
            made.append(rel)
    if not rolling_files(root, DECISIONS_DIR, "decisions"):
        made.append(decisions_path(root))
    if not os.path.isfile(_p(root, "README.md")):
        _write(_p(root, "README.md"),
               _README.format(name=os.path.basename(os.path.abspath(root))))
        made.append("README.md")
    return made


def artifacts(root):
    """Docs staged with every recorded change when they exist."""
    out = [STATUS, DEVELOPMENT, ARCHITECTURE, TROUBLESHOOTING, CHANGELOG,
           "README.md"]
    out += rolling_files(root, DECISIONS_DIR, "decisions")
    out += rolling_files(root, HISTORY_DIR, "history")
    if _is_pp(root):
        out += list(PP_EXTRA)
    return out


def check(root):
    """{relative path: 'present' | 'missing'} for the fixed files."""
    return {rel: ("present" if os.path.isfile(_p(root, rel)) else "missing")
            for rel in (STATUS, DEVELOPMENT, ARCHITECTURE, TROUBLESHOOTING)}


# ---------------------------------------------------------- migration
def _demote(text):
    """Drop the first top-level title and push every other heading one
    level down, leaving code blocks alone."""
    out, fence, dropped = [], False, False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and line.startswith("#"):
            if not dropped and line.startswith("# "):
                dropped = True
                continue
            line = "#" + line
        out.append(line)
    return "\n".join(out).strip("\n")


def _split_at_headings(text, limit):
    """Cut ``text`` into chunks of at most ``limit`` bytes, only ever at
    a '## ' heading. A single section larger than the limit stays whole."""
    parts = re.split(r"(?m)^(?=## )", text)
    chunks, cur = [], ""
    for part in parts:
        if cur and len((cur + part).encode("utf-8")) > limit:
            chunks.append(cur)
            cur = ""
        cur += part
    if cur.strip():
        chunks.append(cur)
    return chunks


def _find(root, name):
    for rel in ("docs/" + name, name):
        if os.path.isfile(_p(root, rel)):
            return rel
    return None


def _strip_title(text):
    lines = text.split("\n")
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip("\n")


def migrate(root, log=print):
    """Convert an old-layout project to the modern layout, keeping every
    line. Returns {"created": [...], "removed": [...]} (relative paths);
    both empty when there is nothing to do."""
    if not should_migrate(root):
        return {"created": [], "removed": []}
    created, removed = [], []
    day = datetime.now().strftime("%Y-%m-%d")

    def take(name):
        # an old file can sit in docs/, in the project folder, or both
        texts = []
        for rel in ("docs/" + name, name):
            if os.path.isfile(_p(root, rel)):
                texts.append(_read(_p(root, rel)) or "")
                removed.append(rel)
        if not texts:
            return None
        if len(texts) == 2 and texts[0].strip() != texts[1].strip():
            return (texts[0].rstrip("\n") + "\n\n## From a second copy "
                    "of this file\n\n" + _strip_title(texts[1]))
        return texts[0]

    def put(rel, text):
        _write(_p(root, rel), text.rstrip("\n") + "\n")
        created.append(rel)

    # status <- BOOTSTRAP (either name), kept verbatim
    text = take("BOOTSTRAP.md")
    other = take("PP_BOOTSTRAP.md")
    if text is None:
        text, other = other, None
    put(STATUS, (text or _TEMPLATES[STATUS]) + (
        "\n\n## Imported from a second bootstrap file\n\n" + _demote(other)
        if other else ""))

    # development <- HANDOFF, kept verbatim
    text = take("HANDOFF.md")
    put(DEVELOPMENT, text or _TEMPLATES[DEVELOPMENT])

    # architecture <- MODULE_MAP + SCHEMA_REFERENCE + GLOSSARY
    parts = [("Parts", take("MODULE_MAP.md")),
             ("Data formats", take("SCHEMA_REFERENCE.md")),
             ("Terms", take("GLOSSARY.md"))]
    if any(t for _h, t in parts):
        body = ["# Architecture", "",
                "How the project is built: its parts, its data formats "
                "and its terms.", ""]
        for head, t in parts:
            body += [f"## {head}", "", _demote(t) if t else "(none yet)", ""]
        put(ARCHITECTURE, "\n".join(body))
    elif not os.path.isfile(_p(root, ARCHITECTURE)):
        put(ARCHITECTURE, _TEMPLATES[ARCHITECTURE])

    if not os.path.isfile(_p(root, TROUBLESHOOTING)):
        put(TROUBLESHOOTING, _TEMPLATES[TROUBLESHOOTING])

    # decisions <- DECISIONS, split into numbered files at '## '
    text = take("DECISIONS.md")
    if text and _strip_title(text).strip():
        for i, chunk in enumerate(_split_at_headings(
                _strip_title(text), DECISIONS_LIMIT), 1):
            prev = (f"Continues from `decisions-{i - 1:03d}.md`.\n\n"
                    if i > 1 else "")
            put(f"{DECISIONS_DIR}/decisions-{i:03d}.md",
                f"# Decisions (part {i})\n\n{prev}{chunk.strip()}")
    elif not rolling_files(root, DECISIONS_DIR, "decisions"):
        created.append(decisions_path(root))

    # history <- DEVLOG, split into numbered files at entry headings
    text = take("DEVLOG.md")
    if text and _strip_title(text).strip():
        for i, chunk in enumerate(_split_at_headings(
                _strip_title(text), HISTORY_LIMIT), 1):
            prev = (f"Continues from `history-{i - 1:03d}.md`.\n\n"
                    if i > 1 else "")
            put(f"{HISTORY_DIR}/history-{i:03d}.md",
                f"# Change history (part {i})\n\n{prev}{chunk.strip()}")

    # changelog <- VERSION_LOG + RELEASE, both kept verbatim below the
    # line where the new entries go
    vlog, rel_notes = take("VERSION_LOG.md"), take("RELEASE.md")
    if vlog or rel_notes:
        path = _p(root, CHANGELOG)
        text = _read(path) or _CHANGELOG_HEAD
        text = text.rstrip("\n") + "\n"
        if vlog:
            text += (f"\n## Versions before {day} (imported version log)"
                     f"\n\n{_strip_title(vlog)}\n")
        if rel_notes:
            text += (f"\n## Release notes before {day} (imported)\n\n"
                     f"{_demote(rel_notes)}\n")
        _write(path, text)
        created.append(CHANGELOG)

    for rel in removed:
        try:
            os.remove(_p(root, rel))
        except OSError:
            pass
    try:
        log(f"[PP] docs: converted to the modern layout "
            f"({len(removed)} old file(s) folded into "
            f"{len(created)} new)")
    except Exception:
        pass
    return {"created": created, "removed": removed}
