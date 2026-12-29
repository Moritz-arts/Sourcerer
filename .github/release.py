#!/usr/bin/env python3
"""What the workflows run to make a version: raise the number, write the changelog, write a release's notes.

    release.py bump                          raise the version by one, everywhere it is written
    release.py changelog <version>           write the version's lines into docs/CHANGELOG.md, print them
    release.py changelog --last-subject      the subject of the last real commit
    release.py notes <tag> [changelog-file]  a release's notes: what is new, then what to download

One file where there were three (bump_version.py, changelog_entry.py, release_notes.py): they share the root, the
changelog's path and the format of its sections. `bump` and `changelog` run in version-bump.yml on every push to main;
`notes` in publish.yml when a release is made and in release-notes.yml for releases that are out already (there the
environment variable ASSETS names the files a release holds, so a release from before the files were renamed links its
own names and leaves out what it never had).
"""
import os
import pathlib
import re
import subprocess
import sys
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "Sourcerer_files" / "VERSION"
CHANGELOG = ROOT / "Sourcerer_files" / "docs" / "CHANGELOG.md"
REPO = os.environ.get("GITHUB_REPOSITORY", "Moritz-arts/Sourcerer")


# ---- bump: the version ----------------------------------------------------------------------------------------------
# The updater offers an update by comparing the version in the branch with the installed one, which only works if the
# number moves whenever the code does -- and remembering that by hand is what gets forgotten (TrackImage once shipped a
# release that announced itself as newer while carrying the older number inside). So the workflow raises it here.

#: Every place the version is spelled out. Group `pre` is kept, group `v` is replaced, and whatever follows is matched by a
#: lookahead so the rewrite can never reach past the number itself. Each file is rewritten once: the first match is the
#: definition or the heading, and every later mention is history that keeps the version it describes. The launchers carry
#: no number: launch.py prints it from VERSION.
PLACES = [
    (VERSION_FILE,
     r'\A(?P<pre>\s*)(?P<v>[\d.]+)(?=\s*\Z)'),
    # The repository's front page, in its title.
    (ROOT / "README.md",
     r'^(?P<pre># Sourcerer v)(?P<v>[\d.]+)(?=[ \t]*\r?$)'),
]


def _read(path):
    """Text with its line endings left exactly as they are on disk."""
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def current_version():
    m = re.match(r'\s*([\d.]+)\s*\Z', _read(VERSION_FILE))
    if not m:
        sys.exit("Sourcerer_files/VERSION does not hold a version to raise.")
    return m.group(1)


def raised(v):
    """0.9 -> 0.10. The last part counts up; nothing else is touched. Past .99 it carries on (0.100), which sorts
    correctly as long as the updater compares the parts as numbers rather than as text."""
    parts = v.split(".")
    if not parts[-1].isdigit():
        sys.exit("Version %r does not end in a number, so it cannot be raised automatically." % v)
    parts[-1] = str(int(parts[-1]) + 1)
    return ".".join(parts)


def bump():
    """Raise the version everywhere; prints the new one and, as the workflow's caller, writes `version` and `previous`
    to $GITHUB_OUTPUT."""
    old = current_version()
    new = raised(old)
    for path, pattern in PLACES:
        if not path.is_file():
            print("skipped (missing): %s" % path.name)
            continue
        text = _read(path)
        out, n = re.subn(pattern, lambda m: m.group("pre") + new, text, count=1, flags=re.M)
        if not n:
            # VERSION is the number the program and the tag go by. Moving the copies on without it is the exact trap this exists for.
            if path == VERSION_FILE:
                sys.exit("Sourcerer_files/VERSION could not be rewritten.")
            print("skipped (no version line): %s" % path.name)
            continue
        _write(path, out)
        print("%s: %s -> %s" % (path.relative_to(ROOT), old, new))
    print(new)
    out_file = os.environ.get("GITHUB_OUTPUT")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            f.write("version=%s\n" % new)
            f.write("previous=%s\n" % old)


# ---- changelog: the lines of a version ------------------------------------------------------------------------------
# "What happened between v0.3 and v0.9" is a question the repository can always answer -- the commits are right there --
# but only if somebody writes it down while it is still one version's worth of work. Every commit since the previous tag
# becomes one line: the reasoning stays in the commit, a click away and never stale, and this file is a list you can read
# in ten seconds and paste into a release.
#
# One section per DAY (the user, 2026-11-30: 88 sections for 7 weeks were "so small-stepped"), named by the NEWEST version
# that day made and nothing else (the user, 2026-11-30: not `v0.73 – v0.84`, just `v0.84`): the lines of a version join the
# section of today when the newest section is today's, and its heading takes the new version -- `## v0.91 — 2026-11-30` --
# otherwise a section of its own begins. A section covers every version after the next older section's, so no range is written.

#: Who makes the workflow's own commits. Matched by author, not by subject: the subject is the work's own line with
#: " (v0.4)" added, so a pattern on it either misses those commits or catches somebody's.
_BOT = "github-actions[bot]"

#: What GitHub writes when a button is pressed. `git log --no-merges` drops a real merge commit, but a squash merge is an
#: ordinary commit carrying the same sentence, and that sentence names the button, not the work.
_MERGE = re.compile(r"^Merge (pull request|branch|remote-tracking)\b", re.I)

#: A section's heading: the newest version of a day and the day (`## v0.88 — 2026-11-29`).
HEADING = re.compile(r"^## v(\d+(?:\.\d+)*) — (\d{4}-\d{2}-\d{2})\s*$")


def _git(*args):
    return subprocess.run(("git",) + args, cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def previous_tag():
    """The last version tag before HEAD, or nothing on the very first run."""
    try:
        return _git("describe", "--tags", "--abbrev=0", "--match", "v*", "HEAD")
    except subprocess.CalledProcessError:
        return ""


def commits_since(tag):
    """Subject and body of every real commit since that tag, oldest first."""
    span = ("%s..HEAD" % tag) if tag else "HEAD"
    # NUL between commits, \x01 between author, subject and body: a message can contain any number of blank lines, so
    # nothing printable can separate them.
    raw = _git("log", span, "--no-merges", "--reverse", "--pretty=format:%an%x01%s%x01%b%x00")
    out = []
    for chunk in raw.split("\x00"):
        chunk = chunk.strip()
        if not chunk:
            continue
        author, subject, body = (chunk.split("\x01", 2) + ["", ""])[:3]
        subject = subject.strip()
        if not subject or author == _BOT or _MERGE.match(subject):
            continue
        out.append((subject, body.strip()))
    return out


def entry_body(commits):
    """One line per change: what it was, nothing else."""
    lines, seen = [], set()
    for subject, _body in commits:
        subject = subject.strip().rstrip(".")
        key = subject.lower()
        if not subject or key in seen:
            continue
        seen.add(key)
        lines.append("- %s" % subject)
    if not lines:
        lines = ["- Maintenance."]
    return "\n".join(lines)


def version_key(version):
    """0.9 < 0.10: versions compare as numbers, not as text."""
    return tuple(int(part) for part in version.lstrip("vV").split("."))


def prepend(version, body, today=None):
    """Put the version's lines into the file: into the newest section when that is today's (its heading then takes the new
    version), else as a section of its own directly under the file's heading, newest first. False when the version is already
    written (the newest section covers every version up to its own)."""
    today = today or date.today().isoformat()
    CHANGELOG.parent.mkdir(parents=True, exist_ok=True)
    text = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.is_file() else "# Sourcerer — what changed\n"
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    top = HEADING.match(lines[starts[0]]) if starts else None
    if top and version_key(version) <= version_key(top.group(1)):
        return False                      # already written; nothing to do
    heading = "## v%s — %s" % (version.lstrip("vV"), today)
    if top and top.group(2) == today:
        end = starts[1] if len(starts) > 1 else len(lines)
        have = [line.rstrip() for line in lines[starts[0] + 1:end] if line.strip()]
        seen = {line.lower() for line in have}
        added = [line for line in body.splitlines() if line.strip() and line.lower() not in seen]
        lines[starts[0]:end] = [heading, ""] + have + added + [""]
        new = "\n".join(lines).rstrip("\n") + "\n"
    elif not starts:
        new = text.rstrip() + "\n\n" + heading + "\n\n" + body + "\n"
    else:
        at = text.find("\n## ")
        new = text[:at + 1] + heading + "\n\n" + body + "\n\n" + text[at + 1:]
    CHANGELOG.write_text(new, encoding="utf-8")
    return True


def changelog(arg):
    """`--last-subject` prints the last real commit's subject -- for the bump commit's name, instead of GitHub's "Merge pull
    request #4 from owner/branch", which names the button that was pressed and not the work. A version writes its entry
    and prints its body."""
    commits = commits_since(previous_tag())
    if arg == "--last-subject":
        print(commits[-1][0] if commits else "")
        return
    body = entry_body(commits)
    prepend(arg.lstrip("vV"), body)
    print(body)


# ---- notes: a release's text ---------------------------------------------------------------------------------------------

#: (system, [(label, file, name before v0.57 or "")]) -- the files build-exe.yml and release-zip.yml attach.
DOWNLOADS = [
    ("Windows", [("installer", "Sourcerer-Windows.exe", "Sourcerer-Setup.exe")]),
    ("macOS", [("Apple silicon", "Sourcerer-macOS-arm64.dmg", ""), ("Intel", "Sourcerer-macOS-x86_64.dmg", "")]),
    ("Linux", [("AppImage", "Sourcerer-Linux.AppImage", "Sourcerer-x86_64.AppImage")]),
    ("Android 7+", [("phones and tablets, 64-bit", "Sourcerer-Android.apk", "")]),
    ("With Python 3.11+", [("any system, updates itself", "Sourcerer.zip", "")]),
]


def section(text, tag):
    """The bullet lines of the section that covers the tag, up to the next section. A section is a day, named by the newest
    version of it ('## v0.88 — 2026-11-29') and covering every version after the next older section's, so a release made with
    others on its day lists the day. A tag that is no version (a draft's, a leftover `beta`) or newer than every section has none:
    its notes are the download table alone."""
    try:
        want = version_key(tag)
    except ValueError:
        return []
    lines = text.splitlines()
    heads = [(i, version_key(m.group(1))) for i, line in enumerate(lines) for m in [HEADING.match(line)] if m]
    covering = [h for h in heads if h[1] >= want]
    if not covering:
        return []
    out = []
    for line in lines[min(covering, key=lambda h: h[1])[0] + 1:]:
        if line.startswith("## "):
            break
        if line.strip():
            out.append(line.rstrip())
    return out


def table(tag, assets):
    """The download rows. `assets` is the names a release already holds (an old one has its old names, some none at all; the portable
    copies some earlier releases hold are not listed any more); None while a release is being made: its files come minutes later, under today's names."""
    base = "https://github.com/%s/releases/download/%s/" % (REPO, tag)
    rows = []
    for system, files in DOWNLOADS:
        links = []
        for label, name, old in files:
            name = name if assets is None or name in assets else old if old in assets else ""
            if name:
                links.append("[%s](%s%s) (%s)" % (name, base, name, label))
        if links:
            rows.append("| **%s** | %s |" % (system, " · ".join(links)))
    return ["### Download", "", "| System | Files |", "|---|---|"] + rows + [
        "",
        "The files are not signed: the first start shows a warning once (see the [README](https://github.com/%s#download))." % REPO,
    ] if rows else []


def notes(tag, text, assets=None):
    lines = section(text, tag)
    return "\n".join((["### What's new", ""] + lines + [""] if lines else []) + table(tag, assets)) + "\n"


def main(argv):
    cmd, args = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    if cmd == "bump" and not args:
        bump()
    elif cmd == "changelog" and len(args) == 1:
        changelog(args[0])
    elif cmd == "notes" and len(args) in (1, 2):
        tag = "v" + args[0].lstrip("vV")
        path = pathlib.Path(args[1]) if len(args) > 1 else CHANGELOG
        assets = os.environ.get("ASSETS")      # the release's file names, one per line (release-notes.yml)
        sys.stdout.write(notes(tag, path.read_text(encoding="utf-8") if path.is_file() else "",
                               None if assets is None else assets.split()))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
