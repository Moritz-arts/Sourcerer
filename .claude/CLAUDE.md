# Working on Sourcerer

An app for Windows, Linux and macOS that keeps per-artist media
collections in sync across sites and drops every new file, de-duplicated across
sources, into a [TrackImage](https://github.com/Moritz-arts/TrackImage) library. Sibling
project of TrackImage, built the same way: the repository *is* the program —
what people download and unpack is these folders, unchanged.

**Status: early development.** What exists: the three launchers with
`launch.py` behind them; the program — a window that is Browse (the artists
on the left, their posts on the right), a card dialog (sources with a live dot each, own folder, master source, folder
layout, what to do with the same picture from two sources), a queued
background sync that downloads from Bluesky, Mastodon, Misskey, Pixiv, pixivFanbox, Fantia, Patreon, X, Instagram,
XenForo forums and boorus, a gallery per card (all its sources, straight from
the sites), a login for every site (Manage Accounts, checked at each start),
settings like TrackImage's, and an
updater with Stable/Beta and repair; an artist has a menu (edit, auto-download,
refresh, download, open the downloaded files, merge into another, delete) and an Auto-download
cloud in the list; the accounts a login follows (Bluesky, Mastodon, pixiv) join the list by
themselves, only listed (`follows.py`); and the workshop —
these notes, the docs and the automation that versions every push. `Sourcerer_files/sourcerer/__init__.py`
lists the program's layers.

**The design is fixed by two mockups in `.claude/design/`** — the main window
and the artist card dialog. The page in `Sourcerer_files/static/` follows them:
their colours, sizes and layout. Change the look there only with the user, and
keep the mockups as the reference. **One decision of the user's supersedes the
main window mockup: there is no card grid any more** -- Browse is the window
(2026-10-16); the toolbar, the card dialog and the activity bar stay as drawn. **Everything is English** — the interface
too (the user's decision; the mockups' German wording is superseded), as are
code, comments and file names. **The corporate identity is the brand guide v9 ("Concept C": a monoline wizard's hat with a `>_` prompt,
v0.55; `Sourcerer_files/docs/brand/brand-guide.png`)**: Midnight `#15122E`, Arcane Violet `#6038F0`, Violet Light `#A48BFF`, Spark Amber `#FF9A2E`,
Spark Light `#FFDC7A`, Mist `#ECE9FF`; the wordmark is Poppins Medium, drawn as paths in the banners (the page itself keeps the system font:
no CDN, no font file). Rules from the guide: clear space of a quarter of the glyph's width, the wordmark always one colour (Mist or Midnight),
**the optical size follows the display size -- line version from 64 px (`static/logo.svg`, the hero marks, README, icons), bold 32-48 px, filled
up to 34 px (`static/logo-small.svg`: the header mark, 34 px since v0.57, and the tab icon; its glyph fills 95 % of the tile, the hero marks are 72 px)**, the compact logo under 200 px wide, the sparkle always amber and mono on colour
fields. Where it lives: `static/logo.svg` / `logo-small.svg` / `favicon.ico` (16-64 px, built from `logo-small.svg` with PNG frames; served at `/favicon.ico`, also the Windows window icon) / `icon.png` (256 px, the Qt/GTK
window), `.github/exe/Sourcerer.ico` / `.icns` / `.png` (the installer, the exe, the .app, the AppImage), `docs/brand/` (banners for the README,
the 1280x640 social preview and the guide: the PNGs are kept out of the archive by `.gitattributes`, the two banner SVGs ship because the README shows them). **The page's accent is Arcane Violet** (`--fill-accent` and
its light/dark companions in `app.css`; the neutral surfaces stay as drawn in the mockups). A new icon size or variant is made from `logo.svg`
(Chromium renders it; Pillow writes the `.icns`); the window's own icon on Windows is set by `desktop._window_icon` (WM_SETICON, best effort).
**`webview.start(icon=...)` is for Qt and GTK only** (`desktop.main` passes it on Linux, after looking at `inspect.signature` -- never a `try/except TypeError` around the whole GUI loop): handed a PNG on Windows, pywebview made a .NET icon of it and the
process died right after logging its port -- the smoke test's Restart (the one start that opens a window on the runner) failed twice in a row, v0.55's first build.
**GitHub's social preview cannot be set from here**: Settings > Social preview takes `docs/brand/social-preview.png`; the repository's description
and topics are set there too.

## Where the knowledge lives

Everything somebody needs to carry on — with or without Claude — is in the
repository, never only in a chat:

| File | What it holds | Who keeps it current |
|---|---|---|
| `.claude/CLAUDE.md` (this file) | rules, traps, house style, checks | whoever learns something |
| `README.md` (*Planned*) | what is planned, in the user's words | whoever finishes or decides something |
| `Sourcerer_files/docs/CHANGELOG.md` | one line per change, one section per day | **the workflow — never by hand** |
| commit bodies | the reasoning behind each change | every commit |

**Keep them honest in the same commit as the change.** A trap that cost time
goes under *Traps* below; a new folder goes into *Layout* below; a decision goes
into the trap it belongs to (there is no roadmap file any more -- the user, 2026-11-30:
its *Done* was the changelog and its *Decisions* are the traps), a plan into the README's
*Planned* list. If it is only in a chat, it is lost.

## The standalone downloads — Sourcerer-Windows.exe, .dmg, .AppImage

Beside Sourcerer.zip, for people without Python (Pikura's way: an installer or app per system). **No portable
copies -- a zip or tar.gz of the one-file build: the user, 2026-11-30, "never again portable versions"; do not bring them back.**
PyInstaller, one runner per system, `.github/workflows/build-exe.yml` +
`.github/exe/build.py`. Output (`build-exe/assets/`): **Windows** `Sourcerer-Windows.exe` (Inno Setup,
`Sourcerer.iss`, per user, no admin); **macOS** `Sourcerer-macOS-arm64.dmg` /
`-x86_64.dmg`; **Linux** `Sourcerer-Linux.AppImage`. They are attached on a
release (by hand, or `publish.yml` calls it for the release it made), and built and tested on pull
requests -- never for the main branch: there is no beta download (below). `.github/exe/smoke.py` starts every
file like a user *before* it is attached -- a failing check keeps that system's files off the release
(`fail-fast: false`: the other systems still publish). It is **not** a replacement: the repository stays the
program. **The README leads with the four apps; Sourcerer.zip (launchers, system Python, in-app updater) stands below them for other
systems and advanced users** (v0.99, the user, 2026-12-03: "do I need the zip at all?" -- kept, because only it updates itself on every system,
has the Beta channel, updates gallery-dl between releases and runs where no app does: Linux on ARM, a glibc older than Ubuntu 22.04's). **Never
drop it from a release**: every zip install asks the latest release for `Sourcerer.zip`, and without it Install stays greyed for ever (the v0.56 trap).
The README links each file directly (`releases/latest/download/<name>`), so a renamed file changes those links too. Nothing exe-only is
added to the root; the build files live in `.github/exe/`, outside every archive.

How the code knows (`config.FROZEN`): **Windows is ONE executable** (PyInstaller
`--onefile`, as few files as Pikura's install folder): it unpacks itself to a temp folder on every start,
so `config.ROOT` (= `sys._MEIPASS`) is that folder -- `static/` and `VERSION`, read only -- and `Userdata/`
is made **beside the executable** (`config.INSTALL / "Userdata"`; an old `INSTALL/Sourcerer_files/Userdata`
from the folder builds up to v0.21 is used where it exists). **A macOS .app and an AppImage are read-only
places** (signed bundle, squashfs mount) holding the unpacked program, so they start without unpacking: `config.USERDATA` is then `~/Library/Application Support/Sourcerer/Userdata` /
`$XDG_DATA_HOME|~/.local/share/Sourcerer/Userdata` (the AppImage sets `APPIMAGE`), and the default library
`~/Pictures/Sourcerer`. Further differences, all behind `config.FROZEN`: no launch.py, so `desktop.main`
finds a running Sourcerer itself and `SOURCERER_DETACHED` is set in `app.py`; no venv, so gallery-dl is the
program started with `--gallery-dl` (dispatched first thing in `app.py`) and is upgraded only by a new build
(`_gdl.upgrade` refuses, the weekly upgrade is skipped); no Python for the swap helper, so **an installed
Windows copy updates through its own installer** (`updater.installed()`: the installer's own uninstall entry in the registry names this folder -- `INNO_KEY`, "Inno Setup: App Path" --, or, for an install of v0.89 or older, `unins000.exe` beside the program;
`_install_setup` downloads the latest `Sourcerer-Windows.exe`, checks GitHub's SHA-256 of the asset and runs
it silently with `/START=1`; the new `Sourcerer.exe` replaces the old one and Userdata stays beside it). **An AppImage and a macOS app update themselves too since v0.106**
(`updater.bundle`, `bundle_problem`, `updates_itself`, `_install_bundle`; README's plan): the release's file of this system is downloaded and checked against GitHub's SHA-256; the AppImage is
copied beside itself, made runnable and renamed over `$APPIMAGE` (one step: the running program keeps the file its runtime mounted; a file that does not start with ELF never goes in) and Sourcerer
restarts from it; an app is copied out of the disk image (`hdiutil attach`, `ditto`) to `.Sourcerer-new.app` beside the old one, and **the swap waits until Sourcerer has closed** (`APP_SWAP`, a
`/bin/sh` script started detached, paths through the environment: the running program still reads its own files from the bundle) -- two renames, the old app put back and started when the second fails,
nothing changed when Sourcerer does not close within a minute. Both write an `update of the app` block in `update.log` (`desktop._after_update`). **A copy that cannot write where it lives is updated by
hand** (`check` returns `manual`, the page shows *Download* for `updater.ASSET` and says why, `/api/info`'s `update_problem`): an app macOS runs from the disk image or from where it moved it
(`/AppTranslocation/` -- an app opened from Downloads), a folder the user cannot write to. `checks.py` (`bundle_update_checks`: the AppImage swap, the checksum, the script against made-up apps);
`smoke.py` expects every built copy to update itself; **neither swap was run on a real desktop**, and macOS's own reaction to a replaced, unsigned app (Gatekeeper, the Background Items list) is unseen. **An old portable copy runs its own, older updater**: a Windows zip already asks for `Sourcerer-Windows.exe` (a manual update: *Download*), but a Linux tar.gz asks for
`Sourcerer-Linux.tar.gz`, finds none in a release made since and shows Install greyed for ever (the v0.56 trap again) -- it is replaced by the AppImage by hand, once; `updater.ASSET` can only name files for builds that contain it. The
*venv* and *reinstall* repairs and gallery-dl's row are hidden, and *Restart* starts the program with `--restart`, which waits until the old one stopped answering (an AppImage restarts through
`$APPIMAGE`, its inner binary dies with the mount).

Traps:
- **Every file is named for its system** (v0.57: the installer was `Sourcerer-Setup.exe`, the AppImage `Sourcerer-x86_64.AppImage`): `Sourcerer-<System>.<ext>`,
  `updater.ASSET`, `build.py`, `Sourcerer.iss`, `smoke.py`, `release.py` and the README table all spell the name, so a new one changes them together.
  **An installed copy of v0.56 or older asks the latest release for the old name**, finds none and shows Install greyed for ever -- it is updated by hand once
  (download `Sourcerer-Windows.exe`); `release.py notes` still links the old names on releases that have them (not the portable copies some of them hold). A release holds five files of ours (Sourcerer.zip, the installer, two disk images, the AppImage);
  the two "Source code" archives are GitHub's own and cannot be turned off.
- **The Install button shows as soon as a release is newer, greyed until its file is attached**
  (`showUpdate`, `u.newer` without `u.available`) and the page asks again every minute, 15 times: the
  installers come minutes after the release, and a hidden button read as a missing one.
- **A publishing gate must not depend on a site we do not control.** The first smoke test failed the whole
  build on GitHub's API rationing a shared runner address (502 from our own endpoint) and no file
  was ever attached. Only a TLS failure ("cannot connect") fails the update check now.
- **gallery-dl loads its extractors by name**, which PyInstaller's scan does not see:
  `--collect-submodules gallery_dl` and `--copy-metadata gallery-dl` (its `version()`) are in
  `build.py`; `smoke.py` runs `--list-extractors` to catch a missing module.
- **A new package with data files or dynamic imports needs a line in `build.py`** (like
  pywebview's .NET bridge on Windows); a source start never shows the gap, only `smoke.py`.
- **`--noconsole` means `sys.stdout is None`**: `app.py` points both at `Userdata/Logs/console.log`
  first. The `--gallery-dl` run has real pipes (`_gdl._start`) and must keep them.
- **Not signed, not notarised.** Windows SmartScreen and macOS Gatekeeper warn once (the README says
  how to get past it), some scanners remove PyInstaller programs. Signing costs a yearly certificate; the user dropped it from the plan (2026-12-06).
- **Linux's window is Qt, from pip** (`QtPy`, `PyQt6`, `PyQt6-WebEngine`, optional lines in
  `requirements.txt`; the venv has no GTK). Without it the log says "GTK cannot be loaded" and the page
  greys every window/OAuth login (`server.WINDOW is None`) -- v0.25 and before, in the launcher and
  the AppImage alike. **Qt aborts the process when it cannot start** (no display, no `libxcb-cursor0`
  or other xcb library -- an `except` never sees it), so `desktop._window_problem` first runs a child
  (`window_probe.main`: Qt and nothing of Sourcerer, 0.2 s -- importing `desktop` there cost another 0.5 s; frozen: `--window-check`, dispatched in
  `app.py`) and falls back to the browser when it dies. **A minimal system lacks more than `libxcb-cursor0`** (checked on Ubuntu 24.04 with PyQt6
  6.12: `libEGL.so.1` fails the import of any Qt module; the xcb plugin wants `libxkbcommon-x11`, `libxcb-cursor`, `-icccm`, `-image`, `-keysyms`,
  `-render-util`, `-xkb` and `-util`): README lists the Debian/Ubuntu packages, and `QT_DEBUG_PLUGINS=1` in the child makes Qt name the library
  it stopped at, which the activity log then says (`_QT_LIBS` maps the known ones to their package; the debug noise is why a failure that is not a Python error is asked once more without it -- a system with no PyQt6 fails the import and one run says so) -- a browser tab that opens without a word looks
  like a program that has no window. `webview.start(gui="qt")` where `gi` is absent: without it pywebview tries GTK first and logs
  "GTK cannot be loaded" with a traceback at every start. Root needs `--no-sandbox` for QtWebEngine (set there).
  **On Windows pywebview does not fail without the WebView2 runtime** -- it opens the page in MSHTML (Internet Explorer's engine), which cannot run
  it, and the browser fallback never gets to replace it: `desktop._webview2_problem` makes pywebview's own registry look first.
  **`pywebview>=6.1`**: 5.3-6.0 bind the drag regions once, at injection, to the elements that carry the class at that moment (the page adds it later,
  never before an unlock), and have no `DRAG_REGION_DIRECT_TARGET_ONLY`. The AppImage bundles Qt (`build.py`:
  ~600 MB unpacked, ~240 MB gzip) -- a one-file Linux build would unpack that on every start, which is
  why there is none. Checked: bundle under Xvfb reports `window: true`.
- **A smoke test that stops an AppImage must kill its process group**: the runtime waits for the program
  as a child, so stopping only the runtime leaves the program and its port behind.
- **The installer never clears the install folder.** A user may point it at any folder, so a wipe of
  `{app}` would delete their things (`smoke.py` plants a neighbour file and checks it survives). It only
  retires the one folder of ours that can be stale: `{app}\Sourcerer_files` of v0.19-v0.21, whose `Userdata`
  it first moves out to `{app}\Userdata` (`RenameFile`; if that fails it stays and the app still finds it)
  -- `smoke.py` installs over such a layout, then over the new one, and checks both. Never
  `[InstallDelete]` a wildcard: it would take Userdata with it. Per user only (`PrivilegesRequired=lowest`,
  no override): Userdata lives beside the program and must stay writable. The setup file the updater
  downloads sits inside Userdata, which is what keeps it alive.
- **One file means one unpacking per start -- and a shared folder for children.** A program the one-file
  build starts from its own file (gallery-dl: `Sourcerer.exe --gallery-dl`) shares the parent's unpacked
  folder, which is why each listing starts in a blink. A *new* Sourcerer must not share it -- the folder
  goes with the old process -- so `updater.restart()` and the installer the updater starts get
  `PYINSTALLER_RESET_ENVIRONMENT=1` (`updater.INDEPENDENT`) and `_gdl._start` strips it again.
  `smoke.py` presses Restart and waits for the new process. Some scanners distrust one-file programs
  more; the README says what to do.
- **The installer must not meet the dying program.** The in-app update first ran Setup at once and
  then quit (`_shutdown`, ~4 s later): Setup's restart manager hit the still-running one-file build
  (two `Sourcerer.exe` processes, window already destroyed), sat on "Closing applications..." and
  rolled the update back -- v0.23 -> v0.25 never happened. So **Setup waits itself**
  (`InitializeSetup` in `Sourcerer.iss`, silent + `/START=1` only): while the installed `Sourcerer.exe`
  refuses to be opened for writing (`SaveStringToFile(Exe, '', True)`; a running program does) it sleeps,
  `/WAIT` seconds at most (60); and it **never forces** the program closed -- still open after that, Setup
  stops with code 1 and nothing is touched. Setup is always the newest code, so this also covers an older
  Sourcerer (v0.25 and before) that still runs it at once and quits seconds later. The in-app update
  (`updater.run_setup_script`) starts a hidden cmd (`SETUP_CMD`; paths only through the environment, the
  script by its bare name from the temp folder -- a `( )` in a user's temp path breaks `cmd /c "<path>"` --
  and the system's tools by full path) that runs Setup with its own log `Userdata/Logs/setup.log`, starts
  the old program again when Setup fails (block in `update.log`, opened by `update by Setup`, reported by
  `desktop._after_update`) and checks that a Sourcerer runs after a successful Setup. It writes a mark first
  thing and `run_setup_script` raises if the mark does not appear, so `update_install` does not shut
  Sourcerer down for a helper that never ran. Success writes nothing in `update.log`: the new Sourcerer starts
  inside Setup and would read it before the script got to it.
  **A cmd cannot ask "is the exe in use"**: the idiom `2>nul (>>file (call ))` (append, write nothing)
  succeeded on a running Sourcerer.exe -- `>>` asks for append access only, which a running image allows
  -- so a script built on it ran Setup at once (CI caught it, the first time the script ran at all).
  `tasklist | find` by image name has the other faults (a copy elsewhere, a blocked tasklist, languages).
  `smoke.py` (`installer_update`) runs all of it against the installed program on Windows: stays open,
  closes, Setup fails, Setup started at once; between steps it kills every `Sourcerer.exe` and waits until
  the file opens for writing, or one step's leftovers (a Setup still waiting, a program it started) spoil the next.
- **Fewer files, on purpose** (`build.py`): Windows 10+ has the C runtime, so the ~40 `api-ms-win-*.dll`
  forwarders and `ucrtbase.dll` are dropped through the spec (the command line cannot drop a binary) and
  `setuptools`/`pkg_resources` are excluded -- a smaller file that unpacks faster. The installer is Windows
  10+ only (`MinVersion=10.0`). The AppImage and the macOS app keep the unpacked program inside (one item
  each, no unpacking at start).
- **English everywhere, installer included** (`[Languages]` lists English only). The German words seen
  in Explorer ("Dateiordner", "Anwendungserweiterung") are Windows' own labels for file types, not names
  of ours; no tracked or built file has a non-English name.
- **Only what CI runs is tested**: Windows, Linux and macOS (both architectures) start the files; nobody
  has looked at them on a real desktop yet. appimagetool is downloaded from its `continuous` release at
  build time -- pin it if that ever bites.

## Layout

```
Sourcerer/                  what Sourcerer.zip unpacks to; move it freely
├─ start-windows.bat · start-linux.sh · start-macos.command    find a Python 3.11+, hand over to launch.py
├─ README.md
└─ Sourcerer_files/         everything Sourcerer owns
   ├─ launch.py, app.py     the environment, then the entry point (sourcerer.desktop.main)
   ├─ VERSION               the one place the version is defined; requirements.txt: one list for all three systems; LICENSE.txt: GPL-3.0
   ├─ sourcerer/            the Python package (its layers: __init__.py); sources/ is one module per site
   ├─ static/               the page: index.html, app.css, app.js, the brand's logos and icons
   ├─ docs/                 CHANGELOG.md (the workflow writes it), brand/ (README banners, social preview, guide)
   ├─ venv/                 NOT shipped: launch.py builds one environment per system (windows/ linux/ macos/, pip-cache/)
   └─ Userdata/             NOT shipped, made at the first start: sourcerer.db, running.json (pid and port), Accounts/ (a file per
                            login, readable by the user only), Logs/ (sourcerer, console, update, setup), gallery-dl/ (its cache),
                            Artists/ (the kept profile pictures, one file per artist), _update/ (a swap's new/ and old/), rebuild-venv (left by Repair), Library/ (the default downloads)
```

Only in the repository, never in the archive (`export-ignore`): `.claude/` (these notes, `design/`: the mockups the window follows),
`.github/` (the workflows; `checks.py`, `release.py`, `window_test.py`, `measure_speed.py`; `exe/`: `build.py`, `smoke.py`, `Sourcerer.iss`
and the icons the builds use), `.gitattributes`, `.gitignore`. The launchers stay thin -- finding Python differs per system, everything after
that lives in `launch.py`, once. A file added, moved or dropped changes this section in the same commit.

The root stays short on purpose, so that starting Sourcerer means picking one
of three obvious files: README.md, the three launchers (`start-windows.bat`,
`start-linux.sh`, `start-macos.command`) and `Sourcerer_files/`. Everything
else lives in `Sourcerer_files/`, `docs/` and all machine state (`venv/`,
`Userdata/`) included; these notes live in `.claude/`, where Claude Code reads
them too. Do not add another file beside the launchers.

**What people download is not what the repository holds.** `.gitattributes`
marks the workshop files `export-ignore`, so `.github/`, `.claude/` and the
ignore lists are absent from the source archive GitHub builds. A new file that
belongs to the workshop rather than to the program goes in that list too. It
changes nothing for a clone, and Actions is unaffected: it checks the
repository out rather than unpacking an archive.

## Versioning — do not do this by hand

**Never edit a version number.** A workflow (`.github/workflows/version-bump.yml`)
raises it on every push to `main` and rewrites it everywhere it is written:

```
Sourcerer_files/VERSION     0.1            ← the one that counts
README.md                   # Sourcerer v0.1
```

The program reads its version from `Sourcerer_files/VERSION` and from nowhere
else — `launch.py` prints the banner from it, the launchers carry no number.
Do not spell the number out in code; a new place that must print it goes into
`PLACES` in `.github/release.py`.

If a change genuinely must not raise the version, put `[skip version]` in the
**pull request's title** (merge commit and squash both carry it into the
message the workflow reads) or, for a direct push, in its last commit. In a
branch commit of a pull request it does nothing.

**Never write `[skip ci]` in a commit message, not even to talk about it.**
GitHub reads that marker anywhere in the message and skips the whole run, so a
commit *describing* the marker silently skips its own version bump (this cost
TrackImage a version once). In a commit message call it "the skip marker".
Inside a file like this one it is harmless; only commit messages are scanned.

**Never write the changelog by hand either.** The same workflow adds the lines of the
commits since the previous tag — one line per commit, taken from the subject. So **the
commit subject is the changelog line**: write it as a statement about what changed, in
English, readable on its own. **The file is one section per day** (the user, 2026-11-30: 88 sections for seven weeks were "so small-stepped"; he had the history condensed once, by
hand, at his request) **named by the newest version of that day and nothing else** (the user, 2026-11-30: not `v0.73 – v0.84`, just `v0.84`): `## v0.88 — 2026-11-29`
covers every version after the next older section's. A version made on the day of the newest section joins it (its heading takes the new
version, `release.prepend`), a new day begins a section. A release's notes are the section that covers its tag (`release.section`: the section with the
smallest version that is not below the tag), so a release made with others on its day lists the day. `checks.py` (`changelog_checks`) keeps the format
and the history from v0.1 to v0.88 whole; do not hand-edit headings.

```
good: Mastodon: new posts of a followed artist are fetched with their media
bad:  fix stuff / wip / address review
```

**Short, plain, no names:** one sentence a user understands, no artist, account or site-specific
example from a real person -- use a template ("Artist A", "@artist") in code comments, docs and
commit text alike. `.github/release.py notes` builds a release's notes from that version's
changelog section (bullets + a download table); `publish.yml` uses it, and Actions > Release notes
(`release-notes.yml`) rewrites the notes of releases that exist.

The body is where the reasoning goes — as much as it deserves. It does not
reach the changelog, and that is the point: the list stays short, the reasoning
stays with the diff.

## How a change reaches people

1. Work on a branch **named after the version it will become** -- `claude/v0.39-<short-topic>`: the number is the
   current `Sourcerer_files/VERSION` plus one (a second branch open at the same time takes the one after), so the newest
   branch is always the highest number (the user's rule, 2026-10-22: two branches with names of no order were confusing).
   It holds whatever name a session hands out, and one branch per change -- never a second branch for the same commit.
   Push it, open a pull request.
2. The user merges it into `main`.
3. The workflow raises the version, writes the changelog line, tags the commit
   (`v0.1`), and pushes commit and tag together. It does **not** publish a
   release. Two merges close together become one version listing both; when
   `main` moves while it runs, it starts over on top of the new state.
4. When the user judges a version ready, they release it -- by hand (draft a
   release from its tag, paste that version's section out of
   `Sourcerer_files/docs/CHANGELOG.md`; publishing it starts `release-zip.yml`,
   which attaches **Sourcerer.zip**, and `build-exe.yml`, which attaches the
   installers) or **on command through `.github/workflows/publish.yml`**.
   **GitHub's releases hold the Stable version and nothing else -- no prerelease, no
   `beta`.** Beta is the main branch: the updater's Beta channel asks the API for the newest
   commit of `main`, reads its `VERSION` and installs GitHub's own archive of that commit
   (`updater._check_main`; `extract` accepts the `Sourcerer-<sha>/` wrapper and
   `export-ignore` keeps the workshop out of it). Nothing is uploaded for it. The standalone
   apps follow releases only (no binary of `main` exists; the page hides the channel choice).
   (The old `beta` release and tag of v0.20 and before are gone; the step of `version-bump.yml` that removed them went in v0.103.)

**On command -- Actions > Publish (`publish.yml`, `workflow_dispatch`).** Inputs: `branch`
(its open pull request is merged, rebased so every commit stays one changelog line; a
pull request with a failing check is refused) and `release` (also publish the result as a
Stable release: Sourcerer.zip + notes from the changelog, then the standalone files built and
tested for that tag). The user can press it in the Actions tab or the GitHub app; Claude starts
the same workflow with `actions_run_trigger` when told "merge it" / "merge and release it".
Why it calls the next step itself: a merge or release made with `GITHUB_TOKEN` starts no
workflow of its own, so it runs `version-bump.yml` (a `workflow_call`) after the merge and
`build-exe.yml` after the release. Merging a pull request through the GitHub tool (not
this workflow) is a normal push to `main` and needs none of that.

Do not create tags yourself, and do not push to `main`. A release only on the user's
word, and then through `publish.yml`.

Trap: **a job without its own `if` is skipped when ANY ancestor in its `needs` chain was skipped**
(the implicit `success()` is not "my direct needs succeeded"). `publish.yml`'s `merge` job is skipped
when no branch is given, which skipped `files` too: v0.23 was released with Sourcerer.zip only, and
the files had to be built by hand (Actions > Build standalone Sourcerer > Run workflow, tag `v0.23`).
Every job after an optional one carries `if: ${{ !cancelled() && needs.<job>.result == 'success' }}`.

## Traps

### Sourcerer's own

- **`Sourcerer_files/Userdata/` holds logins, tokens and cookies.** It is
  git-ignored and must stay that way. Never commit it, never write its
  contents to a log, never put a credential into a commit message, an issue or
  a test fixture. Manage Accounts has a *Login files* button (`/api/open`,
  target `accounts`): users copy the folder to keep their logins and put it
  back to restore them -- `accounts.py` reads the files on every call, so
  that works without a restart.

### Inherited from TrackImage — they apply to the updater (`updater.py`)

- **A tag must sit on a commit that contains the version it names.** The
  workflow tags its own bump commit for this reason; never tag by hand.
- **An update replaces, it does not merge.** `Sourcerer_files/` is swapped
  whole. A file an older version shipped and this one does not survives on
  every machine that updates unless the updater deletes it by name.
- **A cleanup added to the update helper takes effect one version late.** The
  script that performs a swap comes from the version being replaced. Stale
  names must also be removed at start by the version that knows them.
- **User state belongs to the machine, not the program.** `Userdata/` and
  `venv/` sit inside `Sourcerer_files/`, which an update replaces whole, so the
  updater must move both across by hand. Forgetting one costs the user their
  logins or minutes of pip on every update.
- **The helper must not live in the folder it deletes.** A shell reads a
  script as it goes; delete the folder it is read from and execution simply
  stops. Write it to the system temp folder and let it delete itself last.
- **A backup belongs to the user.** Backups go to
  `Sourcerer_files/Userdata/Backup/`, never beside the launchers (TrackImage's
  ended up there after root-level ones proved to be clutter). Move old ones,
  never delete them as a "tidy-up"; keep a fixed number of recent ones.
- **A branch URL is cached, a commit URL cannot be.**
  `raw.githubusercontent.com` serves `…/main/…` with `max-age=300`. Ask the API
  for the head commit first, then read files *at that commit*.
- **The update helper runs unseen.** It logs every step to a file the app reads
  into its own console on the next start. On Windows, `timeout` and `pause` are
  ruled out (no console to read from); `ping -n` is the sleep, and every exit
  path restarts the app — including the failed ones.
- **`exit /b` does not close a console window; `exit` does.** And nothing the
  helper starts may wait for a keypress.
- **The installation folder keeps its name.** Renaming it per version breaks
  every shortcut somebody made to it.
- **GitHub's own archive wraps everything in `Sourcerer-<ref>/`.** "Download
  ZIP" and "Source code (zip)" both do, and it cannot be switched off:
  unpacked into a folder, that gave `Sourcerer/Sourcerer-main/`. So people get
  Sourcerer.zip instead, built by `git archive` with no prefix, which has the
  launchers at its top — from the latest release. The updater uses it for
  Stable; its Beta channel (the main branch) has no such file and takes GitHub's
  archive of the newest commit instead, which the unpacking already accepts.
- **Everything here is written in English — file and folder names included.**

### Launchers

- **The launchers only find Python; `launch.py` does the rest.** Each launcher
  looks for a Python 3.11+ in its system's way and hands over to
  `Sourcerer_files/launch.py`, which builds the environment, installs the
  packages and starts `app.py` — once, in Python, testable on any system.
  Anything more goes into `launch.py`, not into three shell languages that
  drift apart. Packages live in `Sourcerer_files/requirements.txt`. **Whenever that file changes, every install takes the newest of everything at its next start**
  (v0.99, the user: every release brings the newest packages, drivers and background software): the file's hash changed, and `launch.py` runs
  `pip install -U --upgrade-strategy eager` -- the packages under the listed ones too (pywebview's window bridges `pythonnet` / `pyobjc`, `certifi`'s CA
  list), what a fresh install gets -- and falls back to a plain `pip install` (what satisfies the floors) when that fails, offline for instance. So a
  release with a changed `requirements.txt` hands every user whatever PyPI has that day, checked or not: keep the floors at the newest versions
  CI built with. **Python 3.11 is the minimum since v0.99** (the user's decision: 3.10 is end of life since 2026-10, Pillow 13, pyobjc 13 and
  `pythonnet` 3.2 need 3.11; a Python 3.10 install gets the launcher's "needs Python 3.11" after the update and must install a newer Python once).
  CI and the standalone builds run **Python 3.15** (v0.99; every compiled package has cp315 wheels for Windows, macOS arm64 / x86_64 and Linux,
  PyInstaller 6.22.3 supports it, `pythonnet` up to 3.15), the actions are `checkout` / `setup-python` / `upload-artifact` v7. Before moving to the
  next Python, look for its wheels of Pillow, cffi, pyobjc, PyQt6-sip, charset-normalizer, markupsafe and pythonnet's `requires_python`.
- **The console is for the setup, not for the running program** (TrackImage's
  way). `launch.py` starts `app.py` detached -- `pythonw.exe` on Windows, a
  new session elsewhere -- and returns once `Userdata/running.json` names a
  port that answers `/api/ping`; then the console closes. A start that fails
  shows the tail of `Userdata/Logs/console.log` (the program's stdout and
  stderr) and keeps the console open. `--console` keeps the program attached,
  for debugging.
- **One Sourcerer at a time.** A second start finds `running.json`, asks the
  running one to come forward (`/api/focus`) and leaves. Requests to the
  local server go through no proxy: `launch.py` builds its opener with an
  empty `ProxyHandler`, since a system proxy would swallow 127.0.0.1.
- **In the browser there is no console to close Sourcerer with.** The page
  shows a Quit button there, and a detached Sourcerer without an open page
  stops after 15 minutes when no sync runs.
- **A venv is checked by running it, not by its file.** An interrupted first
  start leaves `python` without pip; after a Python upgrade or uninstall the
  venv points at an interpreter that is gone. `launch.py` runs `import pip` in
  it and rebuilds with `--clear` when that fails. The install stamp records the
  requirements' hash *and* the Python version.
- **One venv per system** (`venv/windows`, `venv/linux`, `venv/macos`): the
  folder is portable, and a venv one system built cannot run on another.
- **Every candidate Python must be 3.11+, not merely present.** An old
  `py -3` or `python3` must not hide a current one beside it.
- **In the `.bat`, every python that is not our own `.exe` is started with
  `call`.** A python that is itself a `.bat`/`.cmd` (pyenv-win's shims) would
  otherwise take over the launcher for good and never return. Exit codes are
  compared with `if "%errorlevel%"=="0"` — `if errorlevel 1` counts the
  negative codes of a crash as success. `setlocal` keeps the launcher's
  variables out of a console somebody opened themselves. No `cd`: from a
  `\\server` share cmd stays in `C:\Windows`; all paths are absolute.
- **The shell launchers are plain POSIX sh.** Started as `sh start-linux.sh`,
  dash misread bash's `&>` and reported an installed Python as missing.
- **macOS: `/usr/bin/python3` is a stub** until the Command Line Tools are
  installed — running it opens an install dialog. `start-macos.command` skips
  it then and also looks for Homebrew's and python.org's Python by path.
- **macOS blocks a downloaded `.command` once** (Gatekeeper). The README says
  how to allow it; the launcher cannot, since it never runs.
- **`.bat` stays CRLF, `.sh` / `.command` stay executable.** `.gitattributes`
  handles the line endings; the executable bit is git mode `100755` — check
  with `git ls-files -s start-*` after editing them on Windows.
- **No `( )` blocks around text with brackets in a `.bat`.** cmd expands a
  variable before it parses the block, so one `)` in a message ends the block
  early and the rest of the script never runs (TrackImage lost its whole start
  that way). Use plain `goto` labels, as `start-windows.bat` does.
- **The launchers find `Sourcerer_files/` from their own location** — through
  a symlink, too. Finder starts a `.command` in `$HOME`, Explorer may start a
  `.bat` anywhere; never rely on the current folder.
- **Nothing is written outside the folder.** pip's cache is pointed into
  `venv/pip-cache`; keep it that way when adding anything that caches. **The exceptions are the installer's uninstall files (`%LOCALAPPDATA%\Sourcerer\Uninstall\unins000.exe` and `.dat`, `UninstallFilesDir` in `Sourcerer.iss` -- v0.90, the user: the install folder holds `Sourcerer.exe` and `Userdata` and nothing else; Windows' Apps list still finds them through the uninstall entry; `[InstallDelete]` removes the two names an older version left in the folder, never a wildcard; `smoke.py` checks both on the Windows runner, **not seen on a real desktop**) and the user's own switch** *Run in the background when Windows starts*
  (`autostart.py`, below): one entry in the user's startup list, taken out when the switch goes off, on a Reset and by the installer's uninstall.

### Program

- **The page's own preferences live in Userdata, not in the web view** (v0.54; `server._ui_prefs`, `/api/ui.js`, `/api/ui`, the first lines of `app.js`):
  the window listens on a free port picked at every start, so its origin -- and `localStorage` with it -- was new every time, and pywebview keeps
  no storage at all in its default private mode: the view, the sort orders, the picture size, the hidden sites and the open artist were back to the
  defaults at every start and so after every update. Every `sourcerer.*` key of `localStorage` is mirrored into the setting `ui_prefs` (not in
  `config.DEFAULTS`, so `/api/settings` never shows it; at most 80 keys of 8000 characters): the server's copy is put back by `/api/ui.js` *before*
  app.js runs (a script tag, so the reads at load see it), keys only the browser has are sent once, and `Storage.prototype.setItem` / `removeItem` send
  every later change (400 ms debounce, flushed on `pagehide`). A new page preference needs nothing but a `sourcerer.`-prefixed key; one that must not
  reach Userdata gets another prefix. Reset deletes it with the other settings. Checked with two ports and a fresh browser profile.
- **The master password gates the server, not just the page** (`security.py`, `server._locked`): set in
  Settings > Security it is kept as a salted PBKDF2 hash in the settings table (a key outside
  `config.DEFAULTS`, so `/api/settings` never shows it); until somebody has unlocked, every call but
  `_OPEN` (the page, `/api/ping`, `/api/focus`, the lock's own calls and `/api/reset`) answers 401 with
  `locked: true`, which the page turns into the lock screen (`lockedNow`; it also asks before it loads
  anything at the start). An unlock is a random token in memory, sent as an HttpOnly SameSite=Strict
  cookie -- a restart locks again, another program calling the API has no cookie -- and wrong tries are
  slowed down (`Locked`, 429). It does **not** encrypt Userdata, and background syncs go on while locked
  (both said in Settings). **Reset** (`/api/reset`, typed `RESET`; works while locked, or a forgotten
  password would end the program) logs out of every site through the site's own `logout` too, deletes
  every row (`PRAGMA foreign_keys = OFF` first) and the gallery-dl cache and logs (and the folders v0.32 and older made),
  then restarts like Repair's restart. **Kept on purpose: the library** (it may be a TrackImage library
  or any folder the user chose; by default it sits inside Userdata, so Userdata is never removed
  whole) **and the backups / the updater's `_update`** ("a backup belongs to the user"). A new
  per-user thing Sourcerer stores belongs in `security.wipe`.
- **A login's follows are cards, but only *listed* ones** (`follows.py`, `artists.listed`):
  Bluesky (`getFollows`), Mastodon (`/following`, paged by the Link header: `net.get_json_next`),
  Misskey (`users/following` of the token's own id; a Mastodon list names Misskey accounts and the other way round, so
  `_add` takes either kind from either list), pixiv (`user/<id>/following`, public and private list), pixivFanbox
  (`creator.listFollowing` and `plan.listSupporting`: the second is a bonus, its failure is ignored), Fantia (the plans
  page `mypage/users/plans`, scraped like gallery-dl does; a fanclub the table `followed` knows costs no request for its
  name) and XenForo (v0.54, `xenforo.following`: the forum's own page `index.php?members/<me>/following/`, name and picture of every row come from the page itself so a member costs no request; the login's member id is read from `index.php?account/` at every look and never kept; a page with fewer rows than the one before is the last; a bot check answers 200 with a page of its own, so `_wall` raises `SlowDown` when a page has neither the forum's stylesheet nor `data-xf-init`; **`xenforo.match` accepts `members/<digits>` -- a forum that leaves the name out of the address -- or `follows._add` drops every member of such a forum as "other site"**; written against two real forums, a nameless one not seen in the gallery yet) and X (gallery-dl `-j` on `x.com/id:<twid>/following`: **one go, the whole list**, so `FOLLOWS_HOURS` -- a module's
  minimum between two looks, X 23 h, pixivFanbox/Fantia 11 h -- keeps it to once a day; **written from gallery-dl's source, not run
  against a real X login**) hand out pages of `{url, name, avatar}`
  through `following(key)` -- it yields `(list name, pages)` -- and each account becomes a card once.
  **X** falls back to the Following timeline (`https://x.com/home`, gallery-dl `file-range` 1-300: who posted media lately) when its
  full list does not come (no `twid` in the saved login, an empty or failed answer) and says why in the log; **Patreon** reads its
  memberships (`/api/pledges`) and the feed (`/api/stream`, `https://www.patreon.com/feed`; a 400 to `filter[is_following]` is
  retried without it) -- each alone, the other's failure is a note. `following` may yield `(name, pages, note)`: the note is
  logged as a warning. **Patreon's list works** (the user saw five creators in v0.35); X's fallback was **not yet seen against a real login**.
  An empty list is said once per run, and so is a login whose list waits (expired, site resting): a silent skip left "my follows are missing"
  with no trace. **A look that read no accounts does not hold the next one back** (`follows_seen:<key>`; gap `RETRY_HOURS` instead of
  `FOLLOWS_HOURS`): v0.34's silent empty look for X stamped a day and v0.35's fallback never ran.
  **A listed card is in no automatic sweep, and nothing reads it in the background**: `enqueue(None)` (the automatic refresh, the refresh at start) takes `listed = 0 AND auto_download = 1` and nothing else, because a
  thousand pixiv follows read in the background are a thousand requests nobody asked for. **Until v0.85 one exception was made -- a card never read at all (`last_sync IS NULL`, v0.54) was scanned once, by a sweep and by the look that
  made it (mode `scan`, `sync._peek`, `net.scan_room`) -- and it is gone** (v0.86, the user, 2026-11-29: only the follow lists and the cards with auto-download are read by themselves, the rest is loaded live when it is opened): 150 new follows
  were 150 scans at every start, the activity bar read "Waiting: ... (153 in all)", and pixivFanbox's 400, a forum's 6000 and a good part of X's day were spent before anybody opened an artist. The price is known and accepted: a card made from a
  follow list has no pictures in the Artists view and no date for "Latest activity" until it was opened once. **Never bring a background read of cards nobody opened back** -- not a scan, not a "first look" -- and never a *refresh* (four pages
  of each) for hundreds of cards on a login either: 291 new X cards would have spent X's whole day on the import. **"All artists" (`gallery._Gallery`)
  takes every card, listed ones too** (the user: "All artists" means all, and Patreon's five creators were missing in v0.36); the load is
  kept down by its time window and, since v0.43, by never asking a login site's accounts at all (it shows their snapshots; see *All artists
  never asks a login site*). **Since v0.70 nothing reaches them but the user** (opening the artist, its Refresh, auto-download), and since v0.85 there is no Refresh all at all (the user's rule, 2026-11-23:
  "an artist is updated when I open it"; 2026-11-29: the button is gone and Manage Accounts' *Refresh follows* only asks the follow lists; `enqueue`'s `everyone` and `order` are gone).
  The activity bar's Cancel drops the whole queue (`sync.cancel_all`), or a sweep over every card could only be ended by quitting. Anything the user does with the card clears
  it (`_save` on an edit, auto-download on, `enqueue` of that card by name, a merge); a card made by
  hand for an account that is listed takes the listed card over (`server._absorb_listed`). A new place
  that reads *every* card must say `WHERE listed = 0` (nothing is: the sweeps read the cards with auto-download only). What was added is remembered by lower-cased
  profile URL (`followed`): a deleted or merged card does not return. **A login removed takes its follows with it** (v0.96, `follows.drop_login`, called by `/api/accounts/logout`; the user, 2026-12-03: "else it looks like a bug"):
  the cards whose account came from that login's list go, touched or not (v0.97, the user: v0.96 kept the ones he had refreshed, "the cards still remained") -- **only a card with downloaded files keeps everything**, and a card that joined another list's account keeps that one --, **an account on a card the user made stays** (v0.101, `followed.own`: the list met it on a card of the user's -- `_add`, `int(key in have)` -- or the user typed it onto a card -- `server._save`; v0.96-v0.100 deleted a hand-made card with no download when the login followed that artist too; rows from before are told once by time, `followed_own_v1`: a card older than the list's look by more than a minute), and the list's `followed` rows and stamps
  are forgotten, so logging in again makes the cards afresh. **A login removed before v0.96 left its cards behind: `follows.drop_orphans` takes them once at the start** (`follows_orphans_v1`; a list row's login is gone when it has no file; a fediverse row from before v0.96 names no login and goes only when no Mastodon / Misskey login is saved at all). `followed.login` names the list (empty for rows made before v0.96: told by the address's login, and a fediverse row by being the only Mastodon / Misskey login). `checks.py` (`logout_follows_checks`). A list read to its end once by
  this login (`follows_read:<key>:<list>` holds the login's `saved` stamp, so another account starts
  over) is read again only up to its first page of known accounts -- the newest follows come first. A
  list ends where the site says (Bluesky's cursor, pixiv's total, no Link header), never on an empty
  page, and every walk has a page cap. Needs the setting `import_follows` (**in Manage Accounts since v0.85**, the
  switch *Automatically add artists I follow* -- no description under it, nor under the *Login files* button (v0.86, the user) -- with the **Refresh follows** button beside it: `POST /api/follows/refresh` -> `follows.look_async(asked=True)`, refused with 400 while the switch is off; the cheap lists are read at once and X,
  pixivFanbox and Fantia keep their `FOLLOWS_HOURS` minimum -- a list left alone for it says so in the activity log, `look(asked=True)`; `/api/sync` with no artist and no mode is a 400 now); started after a login
  (`accounts.CHANGED`), 90-150 s after the start when **Refresh at every start** (`scan_on_start`) is on (once the account check marked expired logins; with it off the first look comes with the schedule), every
  **in Automatic refresh's hours since v0.91** (`follows._between`: 0.85-1.2 times them, ten to fourteen hours only with it off -- the user: "all in the interval I set") and by the button. A card's own Refresh never reads a follow list, and the automatic refresh does not either.
- **The same artist on several sites is one card, automatically** (`follows._Twins`, `follows.combine`): an account that
  comes in with a followed list joins the card of the same artist when that card has no source on the same site; after every
  look (a login, the start, every 10-14 h) the *listed* cards that are twins of another card are merged into it
  (`sync.merge(..., auto=True)`: one summary line in the log, the result stays listed when both were). **Since v0.103 only what is
  sure joins by itself** (the user, 2026-12-04: "Artist" on pixiv and "Artisty" (@artist412) on X stayed apart, and now and then a stranger of the
  same name was joined): a profile's own link (below; **X's website field is one now**, `x._website`, not a bio mention), the same account
  name on two sites from `HANDLE_SURE` (6) letters or with the display names agreeing too, the name without its digits (`by_stem`, as below --
  **also where the display names agree**: v0.103's first version tried it only when no name matched, so @artist and @artist_77 who are both
  "Artist" never joined without a picture).
  **A display name in common, a name that is the other's account name or names a letter apart** (`follows.near`: one more, one less, another,
  two swapped; 5 letters, no CJK) **only say "maybe"** -- `_add` gives such an account a card of its own and `combine` joins it when
  something confirms it: **the same profile picture** (`artists.avatar_hash`, the dHash of the kept 128 px file, `imaging.picture_hash`;
  at most `PICTURE_SAME` 6 bits apart; a plain picture has no hash; **one three cards wear is a site's default unless their names link them
  all into one artist**, more than `MAX_ALIKE` never are -- `_Twins._default`, `defaultPictures` in app.js: an artist on pixiv, X and Bluesky
  wearing one picture was "nobody's"; up to `PICTURE_ASKS` pictures a combine for cards that have none kept, `avatars.fingerprint`, which
  says whether it made a request -- only a request counts -- and asks an address that gave nothing once a run, `_no_picture`; **the fetching is
  a run of its own before `_adding`** (`combine(fetch=True)` in `look`, merging nothing): under the lock it held every other look's new cards
  back; a new address drops the old hash, `sync._set_avatar`) **or a bio of one naming the other's
  account** (`sources.mentions`). More than `MAX_ALIKE` cards that "maybe" fit: nothing joins. **A pair marked "Not the same" is never
  joined automatically** (it was: `combine` did not read `apart`). The merge dialogs read the same: *names a letter apart* (`nearNames`, 3),
  *the same picture* (alone 4.8, with any name evidence 5.8), *their pictures differ* (one less, said in the reason). The hashes of pictures
  kept before come at the start (`avatars.fingerprint_all`), and a card's hash goes with its file. `checks.py` (`twin_checks`). **A display name is
  the weakest evidence** (an artist is "Mew" on one site and @artist on all of them, or known by names in two scripts), so,
  strongest first: (1) **what a profile names itself** (`sources.links`, filled by `sources.profile_links` from what the artist
  *declared*: pixiv's `social` and webpage (profile requests ask `full=1`), a Mastodon or Misskey field, pixivFanbox's `profileLinks` --
  never a bio or description, which names friends and collaborators as often as the artist; no request is made to read the
  links, only profile addresses of sites Sourcerer knows count, a pixiv work's link does not; Mastodon's, Misskey's and pixivFanbox's
  lists of follows carry them, `check_card` / `refresh_avatar` / `backfill_avatars` store them from the profile, and the lists were
  read to their end once more -- `follow_links_v1` -- so cards imported before learn theirs): an account that names a card's account, or is named by
  one, is that card's; (2) **the account name in the address** (`follows.handle_text` / `handle_key`: @artist on Mastodon, x.com/artist, Bluesky's
  handle without the domain, mewnet.fanbox.cc; at least 4 letters, never a number, only on sites whose address names the account --
  not a booru's `/posts`; `handlesOf` in app.js is its twin with a minimum of 3, for suggestions only); (3) the display name
  by `follows.name_key` (letters and digits only, NFKC, case-folded -- `nameKey` in `app.js` is its twin for the merge dialog's
  suggestions: keep them alike), at least 3 characters. Names and account names live in one index, so an account name matches a
  display name too. **The digits at the end of an account name are dropped for a second match, the weakest there is** (`follows.stem_of`,
  `_Twins.by_stem`: @artist and @artist_77 are one artist -- the number is whatever was free on the other site; the
  stem has at least 5 letters). It joins **only listed cards** (an automatic join cannot be undone, so never a card the
  user made), **only when one of the two names is the plain stem or the display names say the same too** (@name1 and
  @name2 are two people who each took a free number), **and only when exactly one card fits**. In the merge dialog
  (`stemsOf` in app.js) it is only a suggestion. **Every name a site showed stays with its account** (`sources.alias`, set when a
  card or a joined account comes in; v0.34 filled the first source from the card's name once, `aliases_v1`, for cards of one account only: a card of several does not say which account the name was), because a card is
  named by its @name now and "Artist" must still find the card whose Mastodon account is shown as Artist (`_Twins.url_keys`,
  `namesOf` in app.js, and the list's search). Where the accounts share no name at all (@artist, @other_name, a pixiv name in
  kanji) only a profile that names the other (1) or the merge dialog helps -- there is nothing more to compute.
  And **never on the same site twice**, whatever the evidence (two pixiv accounts are more likely two people, also
  when one names the other) -- a name shared by a listed card and two cards the user made is left alone. The user's own cards are
  never merged away; they only gain a source. The merge dialog's *Possibly the same artist* says why (`WHY`): 6 a profile names the
  other account, 5.5 the bios name each other, 5 a name in common (the names the sites show count), 4.5 one bio names the other,
  4 the same account name, 3 the same but for the numbers at its end, 2 a name that is the other's account name, 1 a similar name.
  **A bio alone never combines** (v0.48; since v0.103 it may confirm names that already say "maybe", never on its own; `sources.bio_links`, column `sources.mentions`, filled with `links` by
  `sync._note_links` and the follow lists: Mastodon `note`, Misskey `description`, Bluesky `description`, pixiv `comment` /
  `userComment`, pixivFanbox `description`, X's description and its expanded links; Patreon and Fantia give none): a bio names friends
  and collaborators as often as the artist, so `follows._Twins` reads `mentions` only to confirm alike names (`confirmed`), and
  `likeness` in `app.js` for the dialogs. A bio names an account by its address, without the scheme (`x.com/name`) or as `@name@server`; a bare `@name` is
  not read (which site?). `follow_mentions_v1` reads the lists to their end once more so cards imported before learn theirs.
- **A card is called by its @name** (`follows.card_name`, `rename_listed`): the account name in the address of its first account
  on a site that has one (order of `HANDLE_KINDS`: X, Bluesky, Mastodon, Misskey, Patreon, pixivFanbox, forum), without the digits at
  its end when two accounts agree on the name but for them; a card whose accounts have no @name (pixiv) keeps the name the site
  shows. A card from a follow list, one made by hand without a name typed, and -- after every look -- every *listed* card
  **with no file** (`rename_listed`; listed is cleared by an edit, a sync, auto-download or a merge, *not* by a picture saved in
  Browse, so a card with files keeps its name or its artist would be split over two folders; one the user touched keeps its
  name too) are named so. `handle_text` is "" where the address names no account: a forum routed through
  `index.php?media/users/name.12` (the member is in the query), Patreon's `/user?u=1`, a Bluesky DID.
  A name two cards would share gets the account in brackets (`_unique`).
- **Lists are read side by side, one thread per login** (`follows.look`, `_look_one`; cards are made one page at a time, `_adding`):
  X's list used to wait behind pixiv's, which takes minutes. A look that fell back to the Following timeline (`note`), a login
  skipped because its site rests, and a `gallery-dl` list cut off by an error all count as *not done*: `_retry`, `RETRY_HOURS`, no
  `follows_seen` stamp, so the full list is tried again within hours, not a day later. Switching `import_follows` on reads every list
  at once (`save_settings`). `_gdl.info(..., partial=True)` keeps the accounts read before gallery-dl's `-1` error message; a
  timeout kills the process (it would go on asking X with the account's cookies); "Rate limit" is `slow` (pause), as in `_failure`.
  Accounts whose host fails `net.public_https` are logged once per look and are **not** counted as known.
  **Every look ends with a line in `sourcerer.log` that says where each account went** (`follows._look`, `_add(..., stats)`:
  "N followed accounts read: X new card, Y joined an artist, Z known; left out: other site: pixelfed.social (3), not public: host (1)") --
  "I follow 158 on Mastodon, Sourcerer shows 106" must be answerable from the log, which is the only place a user looks
  (the Activity bar is not what they open). A Link header refused by `net.get_json_next` and a list cut at `MAX_FOLLOW_PAGES` are
  warnings there too. `follow_count_v1` read the Mastodon and Misskey lists to their end once more so the first line is a whole count.
- **Hot paths must not scan `files`.** `files` has indexes for the page's counts (`source_id, path` / `artist_id, path`) and for
  lookups by `path` and by `sha256` alone; without them /api/state took seconds with a thousand cards. `sync._decide` looks the sha
  up and stats only other sources' phash candidates; `sync._adopt` globs and hashes **outside** the global `_save` lock. `net._store`
  only marks state dirty, `_flush()` writes it outside `net._lock` (every request takes it). `accounts.load` caches the file text by
  mtime. `/api/state` leaves out `pending_keys`.
- **Never set `argtypes` on `ctypes.windll.user32`'s functions: it is one object for the whole process.** `desktop._custom_frame` did, on
  `SetWindowPos`, and pywebview's own window move calls `SetWindowPos(..., None, None, ...)` for the width and height -- a `c_int` argtype
  refuses `None`, so every drag of the window threw `ctypes.ArgumentError: argument 5` (2752 tracebacks in one `console.log`) and **the window
  could not be moved** (v0.37-v0.39, found in the user's console.log: `on_script_notify` -> `window.move` -> `SetWindowPos`). Sourcerer's own
  calls use `server.own_user32()` (a `WinDLL` of its own). A traceback that repeats thousands of times in `console.log` is a bug the user lives with.
- **gallery-dl says an X API error only at debug level, and goes on with what it got** (`twitter._call`: an answer with HTTP 200 and `errors` is
  returned as data, and `_pagination_users` ends quietly on the KeyError of a timeline that is not there). v0.39's log showed `Following 200`,
  `HomeLatestTimeline 200`, no messages and "it said: nothing" -- the `API error` lines are debug, so `_digest` keeps them now. For the reads of X's
  follows `sourcerer/gdl_run.py` is gallery-dl's entry point (`SOURCERER_GDL_TRACE`): it writes the shape of X's answers to stderr
  (`[sourcerer][trace] Following {...}`, keys and kinds only), and reads users wherever X put them, page by page by the bottom cursor, when gallery-dl
  found none. The one-file build dispatches `--gallery-dl` through it (app.py); the plain run stays `python -m gallery_dl`.
- **The wrong X account was the whole mystery** (v0.41, 2026-10-22: the login was an account that follows nobody; after logging in as the account
  that follows, `X: 329 followed accounts read: 291 new card, 38 joined an artist`). An account that follows nobody is final: no timeline fallback and no
  retry within hours (`RuntimeError.final`, `follows._retry_soon`). A list **cut off** by an error (`_gdl.LAST["cut"]`) is kept but is a note, so `_look`
  neither stamps it "read to its end" nor holds the next look back. A Mastodon `Link: rel=next` with `http://` on the host that was just reached over
  https is asked over https; any other next link raises (the list must not look complete when it is not). `follows._prime` resolves a page's hosts
  *before* `_adding`, `combine()` runs under `_adding`, and `_add` drops a twin that was merged away meanwhile.
- **All artists never asks a login site** (v0.43; `gallery._Source.seed`, `offline`): the accounts of a cookie login (X, pixiv, Patreon, pixivFanbox,
  Fantia, forums: `accounts.careful`) are shown from the snapshots the looks saved (a sync, an artist opened on its own or its Refresh) and never
  asked there -- v0.38-v0.41 read every one live on each opening, 291 X follows spent X's whole day (the v0.42 gate that kept it to half was
  only a patch: what a site can bear is unknown and the account is what gets locked). A snapshot of such a source is shown up to 30 days old
  (`OFFLINE_AGE`; Patreon's thumbnail links expire: 7 days), a source without one shows nothing and its chip says "N accounts not looked at yet";
  the chip is hollow with the tooltip "from the last look ... Open the artist (or its Refresh) to read it". **What asks the sites is an artist opened on its own, its Refresh and the
  syncs of auto-download cards** (nothing scans every card since v0.70, and there is no Refresh all since v0.85), and a finished sync opens the gallery again from the fresh snapshots. An artist opened on its own is read live -- unless its snapshot is fresh
  (see *Browse opens from snapshots*: Automatic refresh's hours). The better design would be one feed per login site (dropped from the plan by the user, 2026-12-06; not built): X's Following timeline (`HomeLatestTimeline`, mapped to the cards by author), pixiv's `follow_latest`, Patreon's stream, the Mastodon / Misskey home timeline, a forum's news feed -- filling a metadata-only timeline; **first measure with a real login whether a feed shows every post of every followed account**.
- **A sweep leaves a source alone for Automatic refresh's hours after it was read** (v0.45, flat since v0.70, the hours are the user's choice since v0.85: `sync._cooling`, `db.refresh_hours`, `sources.looked_at`): the user's rule
  (2026-11-23) -- an artist rarely posts every few hours, so a source read less than that long ago is not read again by a *sweep* (the automatic refresh, the refresh at start),
  on every site, whatever the artist's activity and whatever a backlog (v0.45-v0.69 graded the gap by `sources.latest`:
  12 / 24 / 72 h on a login site, 1 / 6 / 24 h on the others, the shortest for a backlog -- dropped: one rule the user can say in a sentence; a stopped download
  is carried on by the next sweep *after* those hours, or at once by Refresh / Download on the card). **Never held back:** a card somebody asked
  for by name (Refresh or Download on a card: `enqueue([ids])` is not a sweep, `_auto` marks the sweep's cards) and a source never read. **`looked_at` is set only by a
  read that worked** (`look()` without an error, and `snapshots.save`, so Browse's first page counts too): a look that failed, or met a resting site, is
  no reason to wait; `db.init` fills it once from `last_checked` for looks without an error (`looked_at_v1`). A sweep says once, when it is done,
  "N sources were left alone, read lately (X 120, Pixiv 40, ...) -- a sweep reads one again after 8 hours" (`_cooled`; 12 until v0.91) -- "nothing happened at the start" must be answerable
  from the log; the per-card Refresh always reads.
  **One time for everything** (v0.85, Settings > Auto-download > **Automatic refresh**: Off, 3, 6, **12** (the default), 24 or 168 hours; `db.refresh_hours`, `config.REFRESH_CHOICES`, anything else is the default): it is the look gap of a sweep
  (`_cooling`), the interval of the automatic refresh (`sync._auto_due`, `next_auto`, drawn 0.85-1.2 times the hours so it is no clock; **a `next_auto` that is missing -- a first start, the hours just changed -- is drawn from now, never
  due at once**, or the refresh at start and the automatic one would both fire) and how long an artist opened on its own is shown from its snapshot (`gallery.fresh_artist`), so "an artist is read when I open it and its last look is older
  than this, or by its own Refresh" is one sentence. **Off (0) means nothing is read by itself**: no sweep at the start, no automatic one, a source that was read is left alone by every sweep, an opened artist keeps its snapshot for as
  long as there is one to show (`fresh_artist` is infinite; `SEED_AGE` still drops one that old) -- a source never read is still read, and a card's own Refresh always reads; the follow lists have their own switch and schedule
  (Manage Accounts). The old pair (`auto_sync`, `auto_hours`) moved over once (`refresh_v1`: a choice made on purpose is kept, the hours as the nearest choice; nothing chosen is the new default of twelve hours).
  Checked by `.github/checks.py` (`cooling_checks`, `settings_move_checks`, `queue_checks`).
- **`BUDGETS` count real HTTP requests, and the tally says what they were** (v0.43, `net.note`, `net.usage`, `net.announce`, `_gdl._Watch`): until
  v0.42 X, pixivFanbox and Fantia counted the *files* of a page (~10 per request), so "today's 1500 requests are done" was about 150 real ones -- Sourcerer's
  own unit, not X's limit (`db.init` drops that day's old counts once, `budget_units_v1`). gallery-dl runs with `-v` for these listings
  (`_gdl.items(site=, only=)`; `gdl_run.py` in mode `limits`) and every request line of its log is counted (X: `/i/api/` only, not the scripts it loads
  for the request signature); if no request line shows up at all (its log format changed) a page counts as one. `net._get` tallies every request of a
  login or token lane. **The log** (`sourcerer.log`) has "requests today on X: 150 of 600 allowed (UserMedia 90, UserByScreenName 55, ...)" every
  50 requests, "<host> says it allows N requests per window" the first time a site announces its limit (Mastodon `X-RateLimit-*`, Bluesky
  `RateLimit-*`, X `x-rate-limit-*`) and a warning when under 5 % is left; Manage Accounts shows "N of M requests today". **Measured, guest
  token, 2026-10-22: X announces UserByScreenName 150 and UserMedia 500 per 15 minutes** -- far above the daily budget, so the budget is
  Sourcerer's caution against *account reputation* (nobody publishes a number for that), not against the rate limit. The values in `net.BUDGETS`
  (X 600, pixivFanbox / Fantia 300, pixiv / Patreon 1500) are guesses; tune them by the tally. pixiv and Patreon count every request of their cookie
  lane, which is their API hosts only: the cookie domains are `pixiv.net` and `patreon.com` (`accounts.SITES`), so downloads from `i.pximg.net` and
  `patreonusercontent.com` carry no login and are not counted (v0.43's first text said they were -- wrong). **X's window, not a random hour** (v0.44):
  gallery-dl stops X's listing by itself when `x-rate-limit-remaining` falls below six (`ratelimit: abort`, "Rate limit exceeded") -- X refused nothing --
  so `x._run` rests X until the window the last answers announced reopens (`net.window_wait`, from `net.announce`; `gdl_run.py` prints the headers
  and `_Watch.limit` / `_info` read them), plus 30-120 s; where no window is known (a challenge), or X stopped the same way less than two hours ago (`x.WINDOW_AGAIN`: the
  pace is too much, and waiting it out and going on is what drains an account), it is the random hour or two. A reset header is believed only
  as seconds or milliseconds of a finite time and a window of at most an hour (`net._as_time`, `MAX_WINDOW`): a skewed clock or another unit
  would otherwise be saved as a pause of thousands of years. `x.profile()` counts one request too -- failed ones as well, and only with an X
  login saved (a guest read is nobody's budget); a profile picture per card every 7 days was X traffic the budget never saw. **X's windows are small and per kind of request** (the log of 2026-11-28: UserPhotoTimeline and UserVideoTimeline 50 per
  quarter of an hour, UserByScreenName 150, UserByRestId 500) and a first look is 3 requests: `net.announce` rests X when a kind with a window of at most 200 is down to `max(6, limit / 8)` (BEFORE it is empty: bursting down to 3 left
  ended in a 429 and a rest of 101 minutes), `x.pages` stops between pages (`_stopped`), and an account is listed **by its id** once X said it (`x._remembered`, setting `x_ids`, `https://x.com/id:<id>/media` -- gallery-dl asks UserByRestId then;
  not run against a real X login).
- **A `None` must never go into `gallery._cache`** (v0.46; found in the user's log of 2026-10-20..22): `picture()` asks a site's `animation(m)` for the
  large view of every item, and pixiv's answers `None` for a work that is no ugoira -- `_once` handed that to `_kept`, which stored it and then
  tripped on `len(data[1])`. Every pixiv still logged "animation of ...: 'NoneType' object is not subscriptable", and the entry stayed in the
  cache: the next time the cache was full `popitem` met it ("gallery picture: 'NoneType'...", pictures missing), `_forget` met it on closing
  (500 on `/api/gallery/close`, "gallery reaper" in the log: the reaped gallery stayed). `_kept` ignores an empty answer, `_forget` and the eviction
  skip one, an animation that failed or does not exist is asked for once per open gallery (`_no_animation`), and a ugoira whose `ugoira_meta`
  has no frame list says so ("pixiv: no frame list for this animation").
- **A Mastodon account's id is asked for once** (v0.46, `mastodon._remembered`, setting `mastodon_ids`): a look used to be `accounts/lookup`
  plus `accounts/<id>/statuses` -- half of the requests to a server were lookups of ids that never change (2026-10-23: 125 lookups, 122
  statuses in six minutes against Mastodon's 300 per five). A remembered id that answers 404 (the account moved) is forgotten and looked up
  once more. **A token or login lane waits for a window the site announced nearly used up** (`_get`: `window_wait`, at most `MAX_WINDOW_WAIT`
  = 10 minutes): Mastodon's `X-RateLimit-*` and Bluesky's `RateLimit-*` come with every answer, and at one request a second Sourcerer ran at the
  limit itself. (Patreon's 403 on `/api/current_user`, `{"errors": [{"code_name": "Forbidden"}]}` from behind Cloudflare, lasted from 2026-10-22
  06:04 to the next morning and was gone on 2026-10-23 02:38 without a new login: a refusal for a while, not an expired login.)
- **A 403 on a login is told by its answer** (`net._bot_page`, `_describe`, `_say_refusal`): an HTML page with a Cloudflare challenge's words
  (or, on the big login sites whose API only ever answers JSON, from behind Cloudflare at all) is a **bot check** -- the site rests `BOT_REST` (12-24 h),
  nothing is counted as a refused login; any other 403 is a refusal (three in 15 minutes rest the site 2-4 h) and its look is logged once per ten
  minutes ("answered 403 on /api/stream: text/html, server cloudflare, cf-ray, title ..."): kind of answer, server, title or JSON error code,
  never a value of the account. A forum's own 403 ("you may not view this") is HTML too, so the Server header alone does not make it a bot check
  there. Patreon's 403 on `/api/pledges` and `/api/stream` (v0.41) said "refused the login three times" and was probably Cloudflare; the new log
  line says which. **A guessed endpoint's 403 is no verdict on the login** (v0.44, `net.guess()`): Patreon's two follow-list reads (`/api/pledges`,
  `/api/stream`) are written from the page's requests and were never run against a real login; their 403s counted as refused logins and the
  third in 15 minutes paused Patreon for 2-4 h although the cookie was fine (the card said "Works") -- and logging in again lifted the pause
  and the next follow read tripped it again. Inside `net.guess()` a 403 is not counted (it is still logged, and a Cloudflare block page is
  still a bot check, but only by its own words -- inside it the Server header alone no longer makes one); a 401 still counts. The read's own
  note says what it could not read. `net.guess()` works through a thread-local flag, not an argument (the reads go through helpers that know
  nothing of it): **keep it around the one call**, as `patreon.following` and pixivFanbox's `plan.listSupporting` do, never around a block that
  calls a helper which makes other requests. **A 403 on a *file* is about that file, not the login** (`_get(file=True)` from `download`,
  `fetch_picture`, `fetch_bytes`; `net._refusal`): a forum numbers its attachments one after the other, so three attachments of one post behind a
  permission came in a row and "it refused the login three times in a row" rested a forum for 3-4 hours while its login worked (the user's log, 2026-11-03,
  twice -- the first time through the wrong-attachment bug, whose guesses hit strangers' files in sections the account may not see). A file now
  counts once however often it is asked for, `FILE_REFUSALS` (8) different ones in a row rest the site ("it refused 8 files in a row"; a new login
  lifts it like the others, `LOGIN_PAUSES`), a refused file is no `_unfriendly` word, and a page, a list or an API call still takes three.
  A success resets both counts. A Cloudflare challenge on a file is still a bot check.
  **A refusal's log line names what went out** (v0.91, `net._say_refusal`: "cookies sent: a, b, c; User-Agent: Sourcerer's own | the login window's" -- names only, never a value): Patreon's Cloudflare answered every API call with a JSON 403
  "Forbidden" for hours (the user's log of 2026-11-29/30, also in October) and nothing said whether the pass (`cf_clearance`, bound to the User-Agent it was given to) went out. `accounts.headers_for` sends the login window's own
  User-Agent with a saved `cf_clearance` for a forum **and Patreon** (the same identity the pass was issued to, nothing made up; `__cf_bm` is never sent: `_SHORT_LIVED`). **Not seen against a real Patreon login**: if the line says no
  `cf_clearance` was sent, the login window did not get one and a browser's TLS fingerprint is what Cloudflare reads -- no setting changes that, and a disguise to get past it is not an option (see *Be gentle with sites*).
- **A site that rests is said once, not once per picture** (v0.79): `server.gallery_picture`, `snap_thumb` and the avatar route answer a `net.SlowDown` with 503 and no log line (hundreds of 'gallery picture: ... rests until' lines in 13 minutes
  drowned the log, the user's only tool), and an avatar is not remembered as failed for ten minutes then. `net._tally_text` ends with the lane a forum is read on (`quiet lane`, `careful lane (5 of 12 quiet requests ...)`,
  `careful lane until HH:MM (the site said a word)`): 'why is it slow' -- a forum at 0.2 files/s against Normal's 3.85 -- must be answerable from the log.
- **A site whose server is down answers 502 / 504, and it rests -- nobody waits out its Retry-After** (v0.86, `net.gateway`, `GATEWAY`, `DOWN_AFTER`, `DOWN_REST`, `_down`; the user's log of 2026-11-29, "artists from one forum do not load, 30-50 pictures or
  nothing"): a forum answered 502 *with `Retry-After: 60`* to nearly every page for hours (46 of 50 requests, its front page too; static files still came: its PHP was down), and `_get` waited the 60-75 s three times per request **with the
  site's lane held** -- 3.5 minutes for every request that queued behind it, so a gallery showed what loaded before the outage and then nothing, a sweep spent four minutes per card on an avatar, a login check and a follow list failed after minutes.
  Now **two 502 / 504 in a row with nothing that went through between** (any answer that is no 5xx ends the count: `_down.pop`) make the site rest, `DOWN_REST` (2 minutes) at first, **the first answer after a rest renews it, twice as long**
  (up to 10 minutes: a forum that is still down is asked once per rest, and one that is back is asked again within ten), `SlowDown` is raised, and every request after it fails at once. One 502 is a blip and is retried as ever. **Such a rest is
  no word against Sourcerer**: `pause` skips `_unfriendly` for it (`DOWN_WORDS`, like the day's budget: no careful lane for six hours afterwards), and only the first rest of a streak goes to the activity log (`say`). gallery-dl's own 502 (a forum
  listed through the Media Gallery) is told to `net.gateway` by `xenforo.pages`. Not the same as a 503, which is the site asking (`it asked Sourcerer to slow down`, an hour or more, after the retries). `checks.py` (`gateway_checks`).
  **The day's tally names what a forum behind `index.php?` was asked** (`net._endpoint`): `/forum/index.php?media/full`, `?members/following`, `?attachments` -- the same log line said `/forum/index.php 5894` for pages, files and everything, and "where
  did the day's 6000 requests go" could not be answered (it was one artist's downloads, one file every ~7 s all night).
  **Downloads leave the last 15 % of the day's budget to Browse** (v0.86, `net.BROWSE_RESERVE`, `_keep_for_browse`, called by `_Polite.__enter__` for the bulk lane): the same log shows the other half of "artists do not load" -- those 5900 requests
  were file downloads, at 16:57 Browse had loaded 28 pictures and the forum's 6000 were gone (`paused for 480 min: today's 6000 requests are done`), so every artist of that forum showed nothing until the user raised the limit. A file download
  past 85 % of `day_limit(site)` is refused with `SlowDown` -- **the site is not paused**, pages and small pictures go on until 100 % (`spend` pauses there as ever) --, the activity log says it once a day (`net.NOTICES`: "downloads stop for today at
  85 % of its 6000 requests -- the rest is kept for Browse (raise the limit ...)"), a download somebody waits for (a picture saved from Browse, `first`) is never refused, a raised limit gives room again, and yesterday's count is nobody's.
  The sweep and the card's Download both stop there (each remaining file counts as not fetched, as under any rest: not towards `GIVE_UP`); the next day carries on. `checks.py` (`reserve_checks`).
- **The activity bar writes what changes at every poll in place** (`data-dyn` text, bar width, speed, file) and rebuilds only when its structure
  changes: comparing the whole markup still rebuilt it at every poll of a running download and swallowed the click on Cancel.
- **An empty X list may be the right answer for the wrong account** (v0.40's trace: `Following` = ClearCache + cursors and no user anywhere, `HomeLatestTimeline`
  = cursors only). `gdl_run.py` asks `UserByRestId` for the login's own account and logs `account {"screen_name", "follows", "followers"}`; `x._who()` puts it
  into the warning ("the login is @name, and X says that account follows nobody: log in ... with the account that follows the artists"). Timeline entries are
  traced by their kinds (`cursor-top`, `tweet`, `user`, `who-to-follow`), instructions all of them. The page's site chips say "N of M accounts answered" while
  they spin: a login site's accounts are asked one after the other (`CARD_GAP` in All artists before v0.43; All artists no longer asks a login site, so a spinning chip there is a Bluesky, Mastodon, Misskey or booru account).
- **A list that comes back empty without an error needs gallery-dl's own words** (X, v0.38: the log said "came back empty; the Following
  timeline showed no account" and nothing about why -- `_info` threw its stderr away on exit 0). `_gdl.info(..., verbose=True)` runs
  gallery-dl with `-v` and logs `gallery-dl twitter: messages {...}; requests: Following 200 1234, ...; it said: ...` (`_digest`: path's
  last part, status, size, and gallery-dl's own warnings -- `-v` prints no cookie; checked), and `x.following` logs the cookie *names* the
  login has and the ones gallery-dl is given (never values; a missing `auth_token` makes gallery-dl read as a guest). From this sandbox
  x.com is reachable, so gallery-dl's behaviour can be tried with fake cookies (`-j -v` against x.com), but not with a real login.
- **X's follows said nothing when they failed** (no `twid` cookie in the saved login, gallery-dl missing): `x.following` returned
  without a word, and "my X follows are missing" had no trace. It raises now, the log says why, and a failed look of a list
  with `FOLLOWS_HOURS` is tried again after `follows.RETRY_HOURS` (4): the stamp is set back and `start()` sleeps that
  long instead of its ten to fourteen hours. Still not run against a real X login.
- **A follow list is the site's word, not ours.** A link is taken only when it is a profile of the
  list's own site (`follows._add`: another site's address -- a pixiv work's -- would cost a request on
  a login inside a write transaction) and on a public https host (`net.public_https`; checked before
  the request, redirects are not); a Mastodon `Link: rel=next` is followed only on the same https host
  (`net.get_json_next`), or the login's token would go wherever the server says. A profile picture is only an address:
  the list's own, kept on the card (`artists.avatar_url`, see *Sourcerer keeps no pictures*) -- never a profile request per
  card. Names that would share a folder get the handle added.
- **Merge** (`sync.merge`, `/api/artists/<id>/merge`): the card's sources and files move to the picked
  card and the card is deleted; a link both have stays once; a file only the other card holds goes to
  the record of the same post that has none; downloaded files keep their paths (the old folder stays
  where it is). Refused while either card is syncing or just popped by the worker (`sync.Busy`,
  `_starting`: looked at and taken off the queue under one lock). **The dialog (`#dlg-merge`) merges
  many at once and asks nothing twice**: the open card is pinned and ticked, ticking others adds them,
  the button at the bottom is the confirmation (no `confirm()`), and the card marked *Stays* (the first
  ticked, or the one asked for with *Keep this one*) receives the rest through one `/merge` call each,
  in turn. At the top *Possibly the same artist* lists likely twins (`suggest` / `evidence` in `app.js`): same name
  once everything but letters and digits is gone (`nameKey`: emoji, spaces, width, case -- "👹 Artist"
  is "Artist"), same but for a trailing "(handle)", a shared account name in the links, one name inside
  the other. It is a suggestion only; nothing merges by itself. **Every suggestion says why, in the artist's own words**
  (`evidence(p, q)` returns `{s, why}`: "both go by «Artist»", "«Artist A»'s own profile links to «artist_b»'s account (x.com/artist_b)",
  "the names are a letter or two apart: «artist» and «artistx»"; `profileOf` keeps the text each name key came from, `shown`, and the
  address each account name came from, `at`) in a wrapping line under the name -- the old reason sat in the name's ellipsis and was cut off.
  **"Not the same" is kept for good** (table `apart`, `/api/apart`, `S.apart`, `markApart`): a button on every suggestion in both dialogs
  (in *Merge sources* it takes that card out of the group against every other card of it); both dialogs offer *Offer them again*
  (`forgetApart`) as the way back (no `confirm()`, no undo toast). A pair is two artist ids with `ON DELETE CASCADE` -- a row id SQLite
  hands out again never inherits an answer -- and `sync.merge` moves the merged card's pairs to the card that stays (it is the same artist now).
  **Merge sources** (the button beside *Add artist*, `#dlg-twins`, `findTwins`) is the same evidence over all cards at once
  (`evidence(profileOf(a), profileOf(b))`): candidate pairs come from an index (names, account names, stems, the addresses a profile
  or a bio names; a name that more than `MAX_SHARERS` cards have is skipped -- no all-pairs walk over a thousand cards) **and from `insidePairs`**
  (a name inside another's name, "artist" in "artistx", "Artist" in "Artist | commissions": all names in one string, searched with the
  native `indexOf`). Names count in all their forms (a card's own, every alias a site shows): until v0.49 only the card's own name was compared
  for "inside", and a pair with a weak sign (evidence 1) was never a candidate -- "I have the same artist three times and Sourcerer found two" was
  `artistx` (evidence 3: names a letter or two apart, a minimum of 6 letters; 2: a name inside another, 5 letters or 3 CJK characters).
  Pairs that share a one-account-per-artist site (`ONE_PER_SITE`: Bluesky, X, pixiv, Patreon, pixivFanbox, Fantia) were never offered; they are now,
  **with the warning** ("Both have a pixiv account, which is usually two people": a main and a second account of one artist look
  exactly so), after everything else. The groups are connected pairs of evidence 2 and up.
  Each card has **Open**: the dialog closes, the artist opens in Gallery (`twinsOpen`, `avOpen`), and a button at the bottom (`#twins-back`)
  or *Merge sources* itself brings the same list back (`C.parked`, `resumeTwins`: keepers stay, merged cards drop out). The card that stays is the user's own, then the one with most downloads
  (`stayOrder`), or the one marked with *Keep this one*. **Every card is merged on its own button, "Merge into «keeper»", one pair at a time**
  (`twinsMerge`: one `/merge` call, then the list goes on without it; the user's rule, 2026-10-23: "so no mistake can happen") -- there are no
  ticks and no button that merges many (v0.48-v0.50 had both), a card that syncs says so and stays. A new button in this dialog must never act on more than the one card it sits on.
  The buttons of a card sit in two columns (`.twin .merge-acts`, a grid): *Open* over *Not the same* (red: `--dot-bad`), *Stays* / *Keep this one* over *Merge into* --
  the keeper has the first row only, so its *Open* and *Stays* line up with the members' *Open* and *Keep this one*.
  **An orange dot in the corner of the *Merge sources* box says the dialog has something** (v0.77, `#br-combine-dot`, `refreshTwinDot`): it runs `findTwins()` itself, so the dot and the dialog never
  disagree, a moment after the page stopped reloading (`scheduleTwinDot`, 1.2 s; `load()`, `markApart` and `forgetApart` call it) and only when what the search reads changed (`twinSignature`: ids, names,
  accounts, links, mentions and the pairs marked apart -- 2 ms for 1500 cards, the search 150 ms), never at every poll of a running sync. It counts every group the dialog lists, the "two accounts of one site"
  ones too (*Not the same* is what clears those); the button's tooltip says how many. The colour is the status orange (`--dot-warn`), ringed in the page's colour so it reads on the dashed border.
- **Logins are made in "Manage your accounts" (`#dlg-accounts`) and nowhere
  else**: one row per login that exists (saved, or being made in a window), one
  under the other (never side by side): dot and name, the fields in the middle,
  the buttons at the right. A site without a login has **no row**: *Add account*
  at the end opens a row with the type to choose (`accounts.TYPES`, only sites
  Sourcerer can download from; Bluesky, Pixiv, X and Patreon are one login each
  and leave the list once added). Nothing is pre-chosen -- not the type, not the
  booru (it is chosen from a list before its fields appear); only a card's link
  that names its site fills it in. **A Mastodon / Misskey server and a forum are chosen from a list too** (v0.102, the user: "like the booru's";
  `server._login_choices`, `servers` in `/api/accounts`, the add row's `pick`): first the servers and forums the cards read (*Your artists*, a forum
  with its folder), then well-known servers (`mastodon.KNOWN`, `misskey.HOSTS` and the learned ones), and *Other...* shows the field to type one in;
  one that has a row already is not offered, and with nothing to offer (a forum, no card on one) the field is all there is. The lists in the add row
  are drawn from `S` (`accType`, `accBooru`, `accPick`) and `redrawAccounts` never puts a select's old value back. The dot: green works, orange works but the
  site rests (`rest` in `/api/accounts`, from `net.paused`), red ran out, hollow
  not logged in. The dialog **opens with the add row already open** (`openAccounts`, type empty),
  Cancel turns it back into the button. A forum may answer the embedded login window with a bare
  nginx 403 (the log says where the window was: `login window at <host><path>`): XenForo rows
  offer *Import…* (cookies.txt of a normal browser) in the app window too. **Every login can be made without Sourcerer's window** (v0.99, the review
  before leaving beta: Linux without Qt and Windows without WebView2 run in the browser, `server.WINDOW is None`): Mastodon's and Misskey's authorize
  page opens in the system's browser (`accounts.login_in_browser`; the answer's `opened` is the address, the page says so) -- MiAuth is asked every
  1.5 s until it answers, Mastodon's out-of-band code is pasted into the row (pending `code`, `accounts.finish_with_code`, POST `/api/accounts/login`
  with `code`) -- and a cookie login answers 501 "import a cookies.txt". **A cookies.txt of Fantia or a forum is judged by the page** (`accounts._site_greets`:
  the site's `still_logged_in(key, cookies=, base=)` asked with the FILE's fresh cookies, not the saved login's) where the cookie proves nothing (Fantia's
  visitor session, a forum login without "Stay logged in"): v0.98 refused every Fantia file. A logout ends a login that waits (`_tries`, `_codes`, the row).
  Checked by `.github/checks.py` (`login_ways_checks`); **not seen against a real server**. **Every Log out button is a pastel red** (`button.logout`, the same in both themes: it must not be mistaken for Check).
  **Below the rows: *Add the accounts I follow* (`import_follows`, `#set-follows`) and *Refresh follows* (`#btn-follows`, disabled while the switch is off)** -- they were Settings > Sync's (v0.85, the user's wish: "that goes into
  Manage Accounts"). Settings has no Accounts pane. The toolbar button shows
  `S.logins` (the ones that ran out) as a red count.
- **The card dialog lists a site only when a login of it is saved**
  (`fields[].logged_in` in `/api/state`, an expired one counts) -- plus
  every link already on the card. Hiding a row must never drop a saved
  source: `renderSources` keeps a row with a link, `filledRows` still saves it.
- **`net.LOGIN` is only a message; code matches `net.LOGIN_PREFIX`.** Errors
  stored by older versions end differently, and the dot must still read them.
- **A new site is one module in `sourcerer/sources/`** with `KIND`, `LABEL`,
  `match(url)` and `pages(url)` yielding lists of `Media`, newest first, then
  added to `SITES`. Always fetch the original file, never a preview: Bluesky's
  CDN recompresses, so its files come from the account's PDS (`getBlob`).
- **`remote_key` is forever.** It decides whether a file is new; changing how
  a site builds it makes every file of that site download again.
- **A source's kind is recognised from its URL on every read**, not taken from
  the column: better detection then fixes sources saved before it.
- **Profile URLs lie about their site.** pixiv's `/users/123` matched the
  fediverse pattern; `mastodon.py` keeps a list of hosts that are not.
- **A XenForo forum may route only through `index.php?`** (a custom anti-DDOS guard answers the friendly
  `/forum/media/users/...` and `/login/` with a bare nginx 403, and `/forum/` with a 301): a link keeps
  the route it was pasted with (`xenforo._PATH` captures `index.php?`, `normalize` preserves it), and the
  login window **opens at `base + "/index.php?login/"`** (`accounts.XF_LOGIN`; every XenForo answers that route) and one that shows a bare
  403 anyway is sent once to `base + "/login/"` (`accounts._watch`, `_window_says_403`, polled every 0.4 s until then; once, so a
  forum that is really down is not asked in a loop) -- it used to open `/login/`, show the guard's 403 for seconds and only then swap. **The forum is made
  known to gallery-dl by its base**: `"xenforo:<url>"` takes only scheme and host as the forum, so a forum
  in a folder lost the folder and was listed at the wrong place (a 403 read as "members only"). The URL
  goes plain and `xenforo._options` registers `extractor.xenforo.sourcerer-<host> = {"root": base}`
  (gallery-dl's own instance config; the key must differ from every name it knows). **gallery-dl reads
  options along `extractor.<category>.<subcategory>`, and the category is that instance key -- or
  `atfforum` for a forum it knows -- so the login, user agent and pacing go at the `extractor` level**
  (`_gdl.items(..., None, options)`; a section named `xenforo` or the host leaves every one ignored: a guest
  read, checked against gallery-dl 1.32). The "one read per site" lock is per forum host (`lock=`), not per
  section. `remote_key` (`xenforo:<host>:<id>`) does not depend on the link's form.
  **The member of a link is in the query on a forum that routes through `index.php?`** (`index.php?media/users/name.12`): the last part of the
  path says "index.php", which was the name of every such card, its alias and (in `handlesOf`) a handle all of them shared -- use
  `xenforo.account_name` (name_from_url does) and mind `follows._NOT_NAMES` / `NOT_NAMES` in app.js. **A member's name and picture come from the
  member's own page** (`members/<slug>.<id>/`: schema.org `mainEntity.name` / `image`, og:image as the fallback), not from the media page,
  whose header shows the viewer's. **A picture's title** (the listing's alt text, `FIELDS["title"]` + `"ext"`, no request: gallery-dl cuts the alt text at its last dot
  into filename and extension, `xenforo._title` puts "IMG_1234.jpg" back together) is `Media.name` -- the file name's
  last resort and what a tile says; `Media.filename` stays empty (it drives `_local_names` adoption and `_from_memory`, and a title is not a
  file name). **A tile of a picture that has no `filename` says `Media.name`, not the last part of its address** (`gallery._fname`; `NOT_FILES`:
  "index.php", the route of every picture on a forum that routes through `index.php?`, was what every tile said). **The date comes from the
  list page, not from one request per picture** (v0.51): gallery-dl's `metadata` asks every picture's page (a minute for a page of twenty,
  at the forum's login lane) and throws the tile's time away otherwise; `gdl_run.py`'s mode `xenforo` (`_gdl.items(trace="xenforo")`)
  reads the `<time datetime>` of each tile on the pages gallery-dl fetches (`tile_dates`, our own regex; no gallery-dl code is copied) and hands
  it to its record of the picture as `date`, so `Media.posted` is set and the gallery sorts the forum's pictures among the other sources'
  (before, a forum had no dates at all and its posts alternated with whatever else was waiting). **The hook is installed in `config.load`**:
  gallery-dl builds the pattern of the forums it answers for from `extractor.xenforo` when its extractor module is *imported*, so a module imported
  before the config is read knows none of ours ("Unsupported URL" for every forum -- found with a fake forum, `forum.test` in /etc/hosts and a
  local server). **v0.51's first version read the time of the page's footer for every page's last tile**
  (the tile ran on into the footer: `tile_of` now cuts a tile at the `</div>` that closes it, `tile_dates` takes a time only from inside) -- "pictures of
  the 12th were mixed with the 23rd" was a footer's "today". **A tile with no time at all is dated from the picture's own page, but only for the ends**
  (v0.52, `xenforo._fill_dates`, only where somebody waits -- `net.waiting()`, an artist's own gallery, never a sync): a forum numbers its media as it
  goes, so the id is a clock that only runs forward; the lowest and highest id of a batch of twenty are read from their pages, then the middle of the
  widest gap until it is under two days or `ASKS` (7) pages were read, and the pictures between are placed by id -- wrong by no more than the gap they sit
  in. `_dated` remembers every date by (host, id), so the next listing asks nothing it knows. **A date the page knows later replaces nothing that was
  exact** (`gallery.info` sets `Media.posted` from the picture's page always: exact wins over an estimate). **Dates must survive the places they pass:**
  `snapshots.save` keeps a date the old snapshot had for a post when the new look has none (a sync does not date); a seeded source re-keys the posts waiting in
  its buffer when the live page brings dates (`_Source._redate`: the sort key was fixed at the seed, from a snapshot without them); and a forum snapshot
  with an undated post is never `fresh` (`seed`), or the live page that brings the dates would not be asked for an hour. A forum whose pages say nothing keeps
  `posted=""` as before. **The small picture comes from the list page too** (`gdl_run.tile_thumb`, the field `thumb`, `xenforo._tile_thumb`): without it the grid
  downloaded and shrank the original of every tile -- megabytes, where the forum's own thumbnail is ~30 KB, the largest part of a forum gallery's wait. It must be the
  picture's own (`<media id>-<hash>` in its name: an avatar first in the tile is not), on the forum's host or a public one, `data-src` before `src` for a lazy-loading
  theme. Made-up markup only; a tile whose markup does not fit gives none and the grid is made from the original as before. **Checked against made-up pages, not a real forum** -- the tile markup (`itemList-item js-inlineModContainer`, a `<time datetime>` inside)
  is gallery-dl's marker plus a guess; the viewer's `info()` still gives the date of a picture that has none. **Speed of a forum's gallery** (v0.55): while somebody waits (`net.waiting()`) gallery-dl's gap between the pages is `OPEN_SLEEP` 1.5-3.0 s instead of 2.0-5.0 (not X's 1-2 s: a forum has no daily budget and answers a bot check with a rest of hours); **when the forum is the gallery's only source (`net.sole()`, `interactive(alone=True)`, set in `_Gallery` for a card with one readable source -- every card a follow list makes) no date is asked for at all** -- the first page used to wait for up to seven page requests, and the forum's own order is the order (`_Source.last`); the viewer asks the exact time when a picture opens. With other sources the asks stay, but **every exact time read is an anchor for the whole forum** (`_clock`, setting `xenforo_clock:<host>`, thinned at `MAX_CLOCK`, never an estimate): the media ids run on for the whole forum, so another member's batch is placed between anchors already known and asks only where no two anchors within `CLOSE` bracket an end. **A picture is placed only between two known times, never beyond the newest or the oldest** (a failed ask must not give every picture posted since the date of the last anchor); thinning keeps the lowest and the newest anchor, and the shared dict is only touched under `_clock_lock` (copies go out, the setting is written outside it). **`_Source.seed` treats a forum snapshot with undated posts as fresh when the forum is the gallery's only source** (`alone`), or every opening of such a card asked the forum again. Not measured against a real forum (made-up clock: asks fall as anchors accumulate; a linear fake clock needs hundreds before the two-day rule is met). **Everything else the forum knows of a picture** (description, who, when, size, views) is asked when the viewer opens it
  (`xenforo.info`, `/api/gallery/info`, one request through the forum's lane, kept per gallery; a site gets this by having an `info(media)`;
  the date it finds is put on the item): gallery-dl's `metadata` would ask for every picture of a listing page.
- **A forum behind Cloudflare that shows its pages to visitors needs no login: a visitor pass** (v0.106, `accounts.login_in_window(visitor=True)`, `_forum_page`, `pass_ran_out`; README's plan): Manage Accounts > XenForo > *Pass the check only* (the add row and every forum row that is not logged in; *Renew pass* on a pass) opens the forum's front page in the login window; once the page is one of the forum's own (`<html id="XF">`) **and** Cloudflare's `cf_clearance` is there, the cookies and the window's User-Agent are saved as `xenforo:<host>` with `visitor: true`, `how` "visitor pass". `logged_in()` stays False (no follow list, no account check, no careful gap between artists, no usage bar), but `account_for` / `headers_for` / gallery-dl's `_options` read the file, so every request to the forum carries the pass with the User-Agent it is bound to -- the browser earned it, nothing is disguised. A login made in that window anyway is saved as a login. A forum page with no `cf_clearance` for four looks ends with "needs no pass". The forum's check met again (a 403 bot page or `cf-mitigated: challenge`, `net._get`) marks the pass expired (`pass_ran_out`, once); a `cf_clearance` past its own date reads as expired in `accounts()` without asking. Saving the pass lifts the bot-check rest (`_login_changed` -> `net.lift`). `checks.py` (`forum_pass_checks`: a made-up window); **not seen against a real Cloudflare forum**.
- **`match()` must accept what `normalize()` writes** (v0.59): `normalize` turns `members/12` into `media/users/12`, and `match` knew only slug.id and
  `members/<digits>`, so a forum that leaves the name out of its addresses stored a source that was "unsupported" on the next read (`kind_of` looks at the
  address every time). `xenforo.NUMBERED` (members, media/users, media/albums) takes a bare number; `threads/<digits>` stays refused (nothing XenForo-only
  in it). **A login's `base` can be wrong** -- the window stores the base of the page it was opened from, and one from an add-on's page (`example.com/watched`)
  is no folder of the forum, so every route below it 404s: `_member_of_login` tries the host's root once after a 404 and `following` writes the base that
  answered back (`accounts.update`); `_attachment_pages` does the same for a link with such a folder in front (both routes again from the root, after the
  link's own two). **The follow list is the members the login follows, not its followers** (a follower is nobody the user chose; the first draft of this
  change imported both lists and made 102 cards of strangers).
- **A forum's avatars and gallery thumbnails DO carry its login** (v0.79 tried the opposite, `accounts.PUBLIC_FORUM_PATHS`, to spare the forum's daily count -- 130 avatars of 3000 requests, the pages were the 2600 -- and v0.81 took it back): a forum for members only answers a visitor's request for `/data/avatars/` with a 403, so every card's picture was "sent no picture" (the user's log of 2026-11-28, 40 cards at once after the update). Only PoiPiku's picture hosts (`accounts.PUBLIC_HOSTS`) are asked for without the login: they serve public renditions and signed links.
- **A forum that stayed quiet is read faster** (v0.59, `net._friendly` / `_unfriendly`, `FORUM_PACE` 1.0 s, reading breaks 40-80 requests / 6-20 s): after
  `FRIENDLY_AFTER` (12) requests with a forum's login that went through without a word the forum's lane drops from `LOGIN_PACE` (2.0 s) to 1.0 s (the gap is
  still drawn at random, 1.0-1.6 s) -- the careful lane made a list of followed members take twice as long as clicking through it (41.7 s -> 22.1 s for 119 rows).
  **Any word from the forum ends it for `FRIENDLY_REST` (6 h; 24 h until v0.85)** (setting `unfriendly`, survives a restart): a counted refusal (401, a 403 that is no guess), and every
  `pause()` (a bot check, a 429, a 409, three refusals) -- **but not the day's budget** (it is Sourcerer's own limit: a site that spent its 3000 was read carefully the next day) **and not a
  forum's own "you may not view this"** (`net._forum_page`: a 403 whose HTML carries XenForo's `id="XF"` -- the application speaking, about THAT page, counted like a refused file: once per page, eight
  different ones rest the site, never the careful lane). **Why it mattered** (the user's log of 2026-11-28, "the download speed dropped again insanely low"): a member's profile page, read for a picture,
  answered "Oops! We ran into some problems" and put the whole forum on the careful lane for a day, where files go one at a time, 8 s apart (`_rhythm`: a site that said a word is read at the careful lane
  for FILES too) -- 6439 files would have taken 14 hours; and v0.81's wrong rest and a spent day's budget had stamped it the same way. `db.init` lifts every stored stamp once (`unfriendly_v2`).
  A new login (`lift`) starts the count afresh. Only `xenforo:` logins can earn it -- pixiv, X, Patreon,
  pixivFanbox and Fantia keep the careful lane for lists and pages (their *files* follow the speed chosen, *One speed choice* below). Gallery-dl's own reads of a forum (`sleep-request`) are not part of it. Measured on one real forum only.
- **A forum without the Media Gallery addon is listed from its attachment browser** (`xenforo._attachment_pages`; its member pages 404, so gallery-dl has
  nothing to list). `pages()` first asks **the forum's front page `index.php?media/`**, once per forum (`_uses_media_gallery`): XenForo answers an unknown route
  with a 404, so a 404 means "no gallery" and anything else -- an answer, a refusal, an error page -- means the gallery route exists and the card goes to gallery-dl as
  before. **Never ask the member's own gallery address instead**: a member the gallery does not know 404s there on a forum that has one, and one such member would
  switch the whole forum away. A rest or a network error raises (nothing is kept, nothing goes to gallery-dl behind a pause). The browser is
  `members/<id>/attachment-browser/` (`page-N`; `index.php?members/<id>/attachment-browser/&page=N` -- the route the link was pasted with, the other tried once on
  page 1 after a 403 or 404), whole posts newest first, one tile per file: `<a href=".../posts/<post id>/"><img src=".../attachments/<bucket>/<attachment id>-<hash>.jpg"
  alt="<the uploader's file name>">`, read attribute by attribute (`_tiles`). **Nothing a page says is an address Sourcerer goes to**: the post (`posts/<id>/`) and the
  file (`attachments/<id>/`) are built from their ids on the forum's own host, and only the small copy is taken from the page, kept only on the forum or on a public host
  (`_thumb`, `net.public_https`, cached per host) -- a forum must not point Sourcerer, and its login, into this machine or network. The file answers with the raw original and
  **no Content-Disposition**, so the tile's alt text is the name (`_name`: a text with no real extension -- "v2.5" -- names no file, the content type gives the
  extension; no text at all, the id names it); `remote_key` is `xenforo:<host>:a<id>` (the `a` keeps it apart from a gallery's); `preview_headers={}` makes the gallery fetch
  even the small copies with the login; a video is known by the extension. **Every request of this path is a guess lane** (`_get`: `net.guess()`) -- a 403 on an address worked
  out here says nothing about the login. **An attachment id is not a clock** (a later post can carry files uploaded earlier), but **a post id is**, so files are dated by
  their posts through the media gallery's own placer (`_fill_dates(_post_clock(host), posts, ordered, _post_times)`: a clock of its own, kept as the setting
  `xenforo_clock:<host>/posts`; only the batch's own posts go into `_dated`, the neighbours a page carries are anchors): the tile shows no time, a post's page shows it above its files (`_read_times`: XenForo prints each post twice, the first anchor is the one,
  the page's opening datetime dates the thread), and one read of a post's address -- it answers with the thread page -- dates every post on that page, each an anchor.
  Only where somebody waits (`net.waiting()`), never in a sync, nor when the forum is the gallery's only source and the posts run newest first. **A member the Media Gallery does not know** (the forum's front page answered, so it has the addon, but `media/users/<member>/` is a 404 -- a member with no gallery, or a deleted one) has nothing to list: `pages()` ends quietly (an info line) instead of "could not be reached" at every sweep (a failed look is never stamped read, so it came back at every start). **Never the attachment browser as a stand-in** (v0.81 did): its page for such a member is the forum's error page with no forum markup, `_wall` read it as a bot check and the whole forum rested six hours (the user's log, 2026-11-28; `forum_pause_v1` lifts that rest once). **v0.94: only where the member's own profile page -- a forum page (`_FORUM`), not an error page -- links to their attachment browser** (`_has_attachment_browser`; a forum whose gallery holds nobody's pictures, the members post them in threads): then the walk is the attachment browser's. A profile that cannot be read, or that is no forum page, is a no and never a rest. **The walk never ends on
  a short page** (a tile that is no picture has other markup, so pages hold fewer readable tiles without being the last): it ends on a 404 or a page that brings nothing
  new (a page past the end answers with the last one); a page with no tiles goes through `_wall` **on every page, not only the first** -- a bot check in the middle is a
  `SlowDown` and the forum rests, never "the end" (sync would mark the source complete and the rest would never come). No page cap of its own: sync's `MAX_PAGES` counts the
  batches. **How a forum pages its browser is not known beforehand** (v0.86; the user, 2026-11-29: "it fetched about 20 files, the attachment browser of one forum has over 200"): page 2 was asked for as `page-2`
  (`&page=2` behind `index.php?`), a forum that pages the other way answered with the first page again, "a page that brings nothing new" read as the end, the source became *complete* with one page and its early stop never
  looked further. `_att_url(style=)` writes both forms (`"path"` = `page-N`, `"query"` = `?page=N` / `&page=N`); **the form the forum's own links use is taken** (`_pager`: the links on a page to this member's browser, numbers and form
  only, never followed -- the walk builds its own addresses), **what an earlier walk of the forum found to work is asked first** (`_page_style`, per host, in memory), and **when page 2 brings nothing new (or a 404) before any form was
  proved, the other form is asked once** (one request more for a member with a single page on a forum nobody has proved yet). **A walk that never got past page 1 although the forum's links name more pages is an error**
  ("names N pages ... ended after 1"), never the end and never complete; once it got past page 2 a pager that counts more than the browser serves is only a warning in the log (the forum's own count). **The end is in
  the log** ("attachment browser of <member>: N files on K pages (nothing new on page K+1)"; with one page of 10+ files also the *shapes* of the browser's links, `_shapes`: host and numbers taken out, so a forum that pages a third way shows
  how); a reader that stops early (a look, a complete source's early stop) logs nothing. `db.init` walks the sources with files from a browser (`xenforo:<host>:a<id>`) to the end once more (`forum_pages_v1`: `complete = 0`).
  **The made-up forum of `forum_checks` had one page**, so no check could see this: `forum_paging_checks` has three pages, both forms, a 404, a pager, `index.php?` and a forum that pages no way (the old walk gets 4 of 12 there).
  **Not seen on the user's forum** -- if it still lists one page, the log line with the link shapes says what the forum does. The viewer's `info()` gives such a file (told by its key, `xenforo:<host>:a<id>`: `_is_attachment`) its post's own time and -- v0.94, only when the post's own part of the page (`_own_files`: anchor to the next post's anchor; the whole page names the neighbours' files too) shows this one file AND the page's schema block is that post's (its `datePublished` is the post's time: the block describes the thread's opening post) -- the block's title, author, views, likes and replies; the time comes from one read of the post's page, which teaches the clock
  one read that teaches the clock (the thread's title, author and counts are not the file's) -- and a media item is never given a guessed time (`_fill_dates` keeps what it reads there as an anchor). A follow list's picture may hang on a class (`avatar-u<id>-s`) instead of a `data-user-id` (`_rows`).
  Written from a handoff of a live test on one real forum and checked here only against a made-up one: markup of another addon version or theme may not match `_tiles`.
  **A 403 there is told by its page** (v0.95, `xenforo._members_only`; the user's card said only "refused access (403)"): the forum's login page (`data-logged-in="false"`, `data-template="login"`) with a login saved is a
  login that did not take (`LoginRequired`, a warning in the log), a XenForo page of a logged-in member is the forum refusing that account, said in its own words (its `blockMessage`), a guard's bare 403 stays a refusal.
  A forum card whose name another card has gets the forum in brackets, not the member number (`follows._who`: "Artist (forum.example)").
  **The number in a tile's small copy is the DATA's id, not the attachment's** (`data/attachments/<bucket>/<data id>-<md5 of the file>.jpg`; the route
  `attachments/<id>/` wants the attachment id, and XenForo numbers the two apart -- an upload nobody attached, a file two posts share): on a forum where they differ
  `attachments/<data id>/` is **another member's file**. That was "the viewer shows the right picture and, once the original has loaded, a completely wrong one"
  (the user, 2026-11-03; "open original post" was right: it comes from the tile's link), and a sync saved such files under the artist, keyed `xenforo:<host>:a<data id>`
  -- the keys stay (remote_key is forever), so **files saved before are not repaired and a key already saved is never fetched again**. `xenforo.resolve(media)` is the site hook
  that fixes the address (asked by `gallery.picture` -- large, mid, and the grid when there is no small copy --, `gallery.download`, `snapshot_picture` and `sync._fetch` for an
  item whose site has one; `None` for a gallery's files): it reads the page of the file's post (`_attachment_address`: the thread page, every attachment on it remembered by
  (host, data id); the link around each small copy, and the pictures a post shows inline at full size by the name in `alt`, in the post's own part of the page only) and gives
  that address. With none it tries the data id **only against the md5 in the small copy's name** (`_md5_check`: a file of another hash is never shown, never kept in the
  gallery's cache -- checked before `_once` stores it --, never left as a part file; a refusal and a page that said nothing are remembered for `RETRY_AFTER`, so a viewer opened
  again fetches neither the page nor the wrong original again) and otherwise raises: the viewer keeps the small copy and a sync fails the file. Checked by `.github/checks.py`
  against a made-up forum whose numbers differ; **not seen on a real forum** (the data-id naming is from XenForo's source, not from the user's forum).
  A thread's attachments still go through gallery-dl.
  **A sync's page reads for resolving attachments take turns** (v0.71, `_attachment_address`, `_page_locks`, `_read_posts`): twenty files of a post or of a thread's page each read that
  page for themselves (24 workers, and the forum's lane lets one page through every 1.0-3.2 s), so a post with six pictures was six page reads and a forum's whole speed was a page
  every two to three seconds -- 83 KB/s on a made-up forum with five pictures a post and a thread each (`measure_speed.py forum normal 8 5`), 40 page reads for 40 files, **the same 85 KB/s with Normal's new numbers**: the
  page lane, not the file lane, was the limit there; a forum with ONE picture per thread stays page-bound (143 KB/s: a page read is 0.4 s and the lane's 1.0-1.6 s after it). Now one read at a
  time per forum, each looking again at what the reads before it taught (`_known`) before it asks: 8 page reads, 811 KB/s. **A post's page is kept whole for `RETRY_AFTER`** (`_read_posts`: what it
  named by data id AND by file name): the first version kept only "read lately" and answered "does not say" for the second picture a post shows inline (found by its name, never by a tile) -- the
  guessed data id then fetched another member's file, which the md5 refused and the sync counted as a failure (the review of v0.71 found it; `forum_checks` has a post with two inline pictures).
  Somebody waiting (`net.waiting()`: the viewer's large picture -- `gallery.picture` reads inside `net.interactive()` when `viewing` -- and a
  download in the gallery) does not take the turn: the lane lets him go first. Checked by `.github/checks.py` (`forum_checks`, threads at a barrier).
- **Clips, sounds, animated WebPs, plain attachments and cropped thumbnails** (v0.69; `sources/kinds.py`, `xenforo._media`, `Media.crop`, `net.fetch_picture` /
  `net.sniff` / `net.NoPicture`, `gallery.picture` "whole", `gallery._no_still`, `server.gallery_picture`, `galWhole` / `galShape` / `galMarkVideo` in app.js):
  "some WebP/video from the forums work, some do not; thumbnails are zoomed in" was several causes, and the review of "all formats shown right" found the same
  gaps on other sites. (1) **A file's type is told by its name** (`kinds.type_of`, one table for pictures, clips, sounds and plain files -- `kinds.FILE` -- used by
  XenForo, pixivFanbox, Fantia, Mastodon; `kinds.typed(name)` is the `{"mime", "video"}` a `Media` gets). A media-gallery item's address ends in `/full`, and
  **its `ext` is cut from the uploader's TITLE, not from the file** (a clip titled "Sunset" says nothing): that guess is only a head start, the bytes decide
  (3, 5). pixivFanbox and Fantia gave no type at all, so their mp4 files were pictures (tile with a photo icon, the whole clip fetched as its "thumbnail").
  A sound or a clip is `item.video` (the viewer's player plays both); **a clip, a sound or a plain file with no small picture has no tile picture** (`_no_still`:
  `thumb` is "", the tile shows the play icon or a name) and `gallery.picture` answers `NoPicture` for every size but the viewer's -- also the Artists view
  (`overview`, `snapshot_picture`), which downloaded whole clips to find no still. (2) **A server's type table may not know WebP or WebM and answers
  `application/octet-stream`**: `fetch_picture` reads the first 32 bytes of such an answer and judges them with `net.sniff` (a HEIC is an image no engine shows,
  not a clip), and **only then** reads on -- a zip is never downloaded to find out it is no picture. **`allow_video=False` refuses a clip or a sound from its
  headers** (every caller that wants a still: grid and mid pictures, "whole", snapshots, profile pictures, site icons -- before it, any octet-stream or video
  answer made `limit` meaningless and cost up to 300 MB). (3) A clip is held to `video_limit` (300 MB), not a picture's 40 MB, and kept in memory apart
  (`VIDEO_MEMORY`, `_cached_video`) so one clip does not push every thumbnail out; a clip the viewer cached is never handed to the grid as a picture.
  (4) **No HTTP Range**: a `<video>` asks for ranges and some engines do not start without them -- the proxy answers 206 from the bytes (`make_conditional`); the
  library's file route already did. (5) **The viewer's last resort for a picture that will not load is a `<video>`** (also where the grid's picture is there: a
  forum's clip always has its small copy), tried *before* the grid's picture stands in; it marks the item and its tile as a clip when it plays (`galMarkVideo`) and
  says so when nothing shows (`galUnplayable`). (6) **The forum's thumbnail is a fixed-size CROP** (square): Full mode learned a square from it and stretched the
  crop into the real shape -- "zoomed in". A crop says nothing of the shape: the tile ignores its load (`own.crop`), and in Full the **whole** picture is laid
  over it (`item.whole`, size `whole`: a copy of `WHOLE` (960) px made in memory -- or the file itself when it moves -- from the original, which is **not** kept; the
  viewer's cached one is used when there is one) and that tells the tile's shape (`galShape`; the viewer's load corrects it too). It is an ordinary grid request
  (`first=False`, the `browse` lane, no priority). **This is the one case where the grid downloads an original** (the forum's only other size is the crop);
  Squares keeps the crop, an item in the library has the library's thumbnail and no `crop` (`item()` drops it), a clip or an attachment never has one. A WebP / APNG
  with no small copy is shown as the file when it moves (`imaging.animated`), else a small picture is made as before. Checked by `.github/checks.py`
  (`media_checks`) and in Chromium against the real server with made-up files (an untyped clip with a crop poster, a zip, a clip that cannot play, an animated WebP,
  a wide crop in Full mode: its tile is 3:1 and wears the whole picture); **not seen on a real forum**.
- **A Misskey looks like a Mastodon in the address** (`https://misskey.io/@user`) **and answers nothing a
  Mastodon client asks** (404 on `/api/v1/...`): Baraag's follow list names such accounts, and they were
  cards that never worked. `sources/misskey.py` has the whole API (POST + JSON, also what only reads:
  `net.post_read`, retried like a GET) and sits before `mastodon` in `SITES`. A server is Misskey when it
  is in `misskey.HOSTS`, starts with `misskey.`, or was **learned**: a Mastodon source whose
  `accounts/lookup` gets a 404 asks `/api/meta` once (`misskey.probe`), keeps the host in the setting
  `misskey_hosts` and carries on through misskey.py -- no list to keep current, but one request per
  unknown server. `match` must stay free of requests (it runs on every read of every source). A Mastodon
  list's Misskey accounts become cards too (`follows._add`). A file's `url` is what the server serves
  (the original, or an image's public copy); its uploader's name is shared by thousands, so the stored
  name is used. A server that shows notes to members only asks for the login (`LoginRequired`, the card says so): Manage
  Accounts > Misskey (`misskey:<server>`, kind `oauth`) opens the server's **MiAuth** page in the login window
  (`misskey.start_login`); that page shows no code and has no address to read, so `accounts._watch` is given `ask(window)`
  and **asks the server** (`/api/miauth/<session>/check`, every 3 s) until it answers with the token. The token goes in the
  body as `i` (every version reads it there) *and* as a Bearer header, which is how `net` paces it (token lane). A token the
  server refuses (`AUTHENTICATION_FAILED`, even on public reads) is dropped for the run (`_dead`), as Mastodon's. The mark is
  drawn (a Tabler "notes" icon in Misskey's green): Simple Icons' Misskey mark is CC BY-NC-SA, not CC0.
- **The site is pixivFanbox, never plain "Fanbox"** (v0.80, the user: other sites carry that name, and a second one must not collide): `KIND` / account key / `net.BUDGETS` / limit knob are `pixivfanbox`, `LABEL` `pixivFanbox`, the symbol `l-pixivfanbox`, the module `sources/pixivfanbox.py`. **What stays `fanbox`:** `files.remote_key` (`fanbox:<post>:<file>` -- a key is forever), gallery-dl's category (`_gdl.items(..., "fanbox", ...)`) and the hosts (`fanbox.cc`). Everything that stored the old key moves once, `db._rename_fanbox` (setting `pixivfanbox_v1`: sources' kind, the follow list's stamps, the day's `spent` / `paused` / `tally` / `unfriendly`, the limit slider in `speed_tune`, the page's hidden / folded sites in `ui_prefs`) and, at every start, `db._move_fanbox_login` (`Accounts/fanbox.json` -> `pixivfanbox.json`, its `key` inside too; a login made since is never overwritten, so a backup of Login files from before works). A new site named like another one's software gets a kind of its own the same way. `checks.py` (`fanbox_checks`).
- **pixivFanbox's follow list is read from an API nobody documents** (v0.81, `pixivfanbox.following` / `_entries` / `_shape`): v0.80's user had a green login (`creator.listFollowing` answered 200) and no pixivFanbox card -- the code took `body` only when it was a list of entries with a `user`, and read anything else as an empty list, silently. The unofficial SDKs type it as a flat entry (`creatorId`, `name`, `iconUrl`, `userId`) and name the list `creators` / `plans`, so a list, an object holding a list, flat and nested entries are all read now, and an answer nothing can be read from says so in `sourcerer.log` ("pixivFanbox: creator.listFollowing answered with an object with ..., and no creator could be read from it": kinds and field names, never a value). **Not seen against a real login** (no way to here): that log line is how the next mismatch shows. `db` asks the look again once (`pixivfanbox_follows_v1`: the stamps `follows_at` / `follows_read` are dropped), because an empty look had held the next one back for hours. `checks.py` (`fanbox_checks`).
- **A pixivFanbox post for supporters comes with its cover and nothing else, and that used to be silent** (v0.83, `pixivfanbox.pages` / `_say`; the user's "it pulls only what pixiv has, not the posts of the creator's FANBOX"): gallery-dl asks `post.info` of every post (a request each: a creator's first look is dozens), and one the account may not read has `body: null` -- only the cover is yielded, which `pages` leaves out (a cut of one of the post's pictures), and gallery-dl says why at debug level only. `FIELDS` carries `isRestricted` and `feeRequired` now: the walk counts the posts that came with a cover only, `sourcerer.log` says "pixivFanbox <creator>: N files of M posts; K posts need a plan this account does not have" at the end of every walk, and the activity log tells it once per run under the card ("K posts of <creator> are for supporters (from N yen) -- skipped"). The restriction is the account's, not Sourcerer's: those posts open when the login supports the creator. **Not seen against a real login**: if a post the account can read is still missing, that log line (files / posts / locked) is where to look. `checks.py` (`fanbox_checks`).
- **gallery-dl swallows a pixivFanbox post it cannot read, and a creator then looked empty** (v0.84, `pixivfanbox.pages` / `_unread` / `SKIP_LIMIT`; the user, a supporter of the creator, saw the profile's chip with activity and no content): `_request_post` catches every exception of the `post.info` request (a 429, a 403, `ratelimit: abort`), logs `Skipping post <id> (<why>)` at warning level and goes on with the list item -- no body, only the cover, which `pages` leaves out. Nothing failed, so the source was read "to its end" and counted complete. `pages` hears those warnings (`_gdl.items(warn=)`, the line is still logged): a walk that lost `SKIP_LIMIT` (3) posts -- or every post -- stops asking and fails with the site's words (a 429 rests the site 1-2 h as `_run` does, a 401 / 403 asks for a new login, anything else is a plain error), so the card shows it and the posts are tried again at the next look; one lost post among others is only logged ("N posts could not be read" in the walk's summary line). Reproduced without a network: gallery-dl's own extractor run in-process with `request_json` replaced by made-up answers (an article with `imageMap`, `post.info` failing or not) and Sourcerer's format string -- the pipeline is right when `post.info` answers; `checks.py` (`fanbox_checks`). **Not seen against a real login**: the reason the real `post.info` failed is in `sourcerer.log` ("gallery-dl: [fanbox][warning] Skipping post ..."). **`SKIP_LIMIT` never fired for a creator whose posts ALL are refused** (v0.91, the user's log of 2026-11-30: 131 `post.info` requests of one creator, 165 refused of the day's 200, then "gallery-dl stopped (exit 4)"): a refused post is skipped and
  yields no message, so `_gdl.items` (it hands out pages of `PAGE` messages) never gave the walk a page to count at, gallery-dl asked every post of the creator, and its exit code was raised before `_unread` / `_probe` / the own lister were reached -- the fallback below never engaged for exactly the case it was written for.
  A `warn` function may now return **`_gdl.STOP`** (`_items`: `terminate()` the process, remember it in `stopped`, and **a code of a process we stopped is no failure**); `_walk.warn` says it at the `SKIP_LIMIT`th skipped post, so the walk asks three posts, not hundreds, and goes on to the verdict.
  `checks.py` (`fanbox_stop_checks`: a fake process for `_items`, a fake `_gdl.items` for `_walk`).
- **The creator's pinned post stands first in the list, out of order, and ended a complete source's walk after page one** (v0.85, `pixivfanbox._in_order`; seen on the site's own list, a public creator, no login needed for the list pages:
  the first `pageUrls` entry carries `withPinned=true`, its page begins with the pinned post -- `isPinned`, 2026-09-29 -- and then the posts of 2026-11-27 and older; the pinned post is NOT repeated on its own date's page).
  `sync._scan` stops a complete source at the first *page* with something known: a known pinned post on top made every page-one stop, so new files beyond the first twenty were never fetched while the source stayed complete.
  gallery-dl's `post.info` replaces the list item and (probably) drops `isPinned`, so the flag is not relied on: the first post of a list that is OLDER than the one after it is held and its files are put where its date belongs (at the
  end of the walk when nothing is older; a walk that stops earlier leaves it, as it leaves everything older than a known post). `checks.py` (`fanbox_checks`) runs `_scan` over it. Other sites with a pin: Bluesky's `reasonPin`
  items are skipped with the reposts (`item.get("reason")`) -- not checked whether the pinned post's own place in the feed is still there.
- **A post the account's plan does not open is left out without a request** (v0.85, `pixivfanbox._plan_fees`, `_fee_limit`, `_options(fee)`; fanbox-dl, hareku, MIT, reads `isRestricted` off the list item for the same reason): gallery-dl asks `post.info`
  for EVERY post -- the closed ones too, a request each, 2-4 s apart, from the day's budget -- to find `body: null`. `fee-max` (gallery-dl's own option: it compares `feeRequired` of the list item and skips the post with the warning
  `Skipping post <id> (feeRequired of N > M)`) is set to the dearest plan the account has with that creator, from `plan.listSupporting` (one request, kept `PLANS_KEPT` 10 minutes, per login; the entry is `creatorId` + `fee`, a shape written
  from other tools and NOT seen with a login). **Anything unreadable means "not known" and nothing is left out** (an empty list, an entry with no creator or no fee, a failed read): the other way round -- a creator missing from a list that
  is read wrongly -- would drop posts the account can read. The warning is taken over (`warn` returns True), counted per post and told once ("N posts of X are for supporters (from N yen); the account's plan with X is N yen" / "has no plan
  with X"); it must never match `_SKIP`, or three of them would fail the walk as posts "the site refused". **A dearer plan opens posts that were closed, and a complete source would never look at them** (they are older than what it has):
  `_plan_changed` keeps the plan per creator (setting `fanbox_plans`) and sets `sources.complete = 0` when it grows -- the NEXT look then walks to the end (this look has read the row already). A cheaper plan changes nothing.
- **gallery-dl's requests for posts are refused with a block page, Sourcerer's own are not -- so Sourcerer lists a creator itself then** (v0.85, `pixivfanbox._walk`, `_own_items`, `_probe`, `_verdict`; the user's log of 2026-11-28:
  EVERY `post.info` of two creators answered 403 to gallery-dl with a real login -- 35 of 35, the budget -- while `creator.listFollowing`, `plan.listSupporting` and `post.listCreator` answered 200, so the Toxyz mystery was this,
  not a login). The 403 is a **page of the site's own** (HTML, "FANBOX / ブロックされました / あなたの環境からはFANBOXにアクセスできません" = blocked, FANBOX cannot be accessed from your environment), not the API's JSON. Measured from the
  sandbox against a public post as a VISITOR: Sourcerer's own session (crawler User-Agent, TLS 1.3, header `Origin: https://www.fanbox.cc` only) -> **200**; the same with `Referer: https://www.fanbox.cc/` added -> **403 page**;
  gallery-dl (Firefox User-Agent, Referer, Origin, Sec-Fetch-*) with no cookie -> 200, with any cookie, even a made-up one -> 403 page; curl with Origin + Referer -> 403 page. So the block depends on how the request looks, not on the account.
  v0.85 walked with gallery-dl first and turned to `_own_items` when it was refused; **since v0.104 the own lister is the main path** (below). When gallery-dl, the fallback, sees refused posts (403), `_unread` asks ONE post
  itself (`_probe`: `net.get_json` with `Origin` only, in `net.guess()`) -- **"works"**: the fallback ends (`_verdict["gdl"] = False`) and the next look is the own listing again; **"blocked"** (the same page for Sourcerer's own request): `RuntimeError` with the page's words, remembered for `VERDICT_KEPT`
  (30 min: the next creators raise it at once instead of three refused requests each); **"login"** (a JSON 401/403): `LoginRequired`. `_own_items` = `post.paginateCreator` -> its `pageUrls` (followed only on `api.fanbox.cc`: a page that
  names another host ends the walk with an error, never as if it were whole) -> `post.info` for the posts the library lacks (`_saved`: a row in `files` with its file on disk and no `failures` row; **the biggest saving of an own lister -- a full
  walk asked every post**), `_post_files` makes gallery-dl's dicts (`FIELDS`) from `images` / `files` / `imageMap` + `fileMap` in the order of `blocks`, so `pages` and everything after it are the same code. A source that was
  complete stops at the first saved post that is not pinned (the early stop of `sync._scan`, which cannot see posts skipped here; `complete` is read once at the start: `hand_over` sets it to 0 at the first file). Closed posts (`isRestricted`,
  or dearer than the plan) are left out without a request, told once. **Sourcerer's own client stays honest: its own headers only -- a browser's disguise (TLS fingerprint, copied headers) to get past a block is not an option here.**
  **Not seen with the user's login** (the sandbox has none): the shapes are gallery-dl's reading of `post.info` (`imageMap`, `fileMap`, `blocks`, `images`, `files`, `originalUrl`, `url`, `extension`, `name`, `width`, `height`, `coverImageUrl`);
  if the next log still says "blocks the requests for posts ... for Sourcerer's request too", the site refuses this environment altogether and nothing here helps.
- **pixivFanbox is listed by Sourcerer itself; gallery-dl is the fallback** (v0.104, `pixivfanbox.pages`, `_Unfit`, `_gdl_now`, `FALLBACK_KEPT`; the user: "build the own lister as the main path"). `pages` walks `_own_items` first, on the login's lane
  (`net`: pace, reading breaks, the day's budget -- every request is one `net.spend`, nothing is read from gallery-dl's log). **An answer whose shape it does not read** (no `pageUrls`, a page with no `posts` / `items`, a `post.info` with no post or no `body`
  key) raises `_Unfit`, named by its kinds and field names: before anything was listed, gallery-dl lists the creator and the next ones for `FALLBACK_KEPT` (6 h, per login; the log says "... gallery-dl lists the creators for now"); after files
  were listed, the walk fails (gallery-dl would list them again) and the next look starts afresh. **Refusals are told by `_api` for every request** (the list's too): the site's block page is said and held `VERDICT_KEPT`, a JSON 401 / 403 is
  `LoginRequired`; a `post.info` 404 (deleted since the list) is passed over; a post whose `body` is null is told with the closed ones. **The files are numbered as gallery-dl numbers them** (cover, the pictures an old `entry` post's
  `html` links -- `href` on `downloads.fanbox.cc` / `fanbox.pixiv.net/images/entry`, then `data-src-original` --, images, files; a map is cut to its blocks only when the body HAS `blocks`): a file with no id is keyed `n<num>`, and remote_key
  is forever. `fanbox_checks` asks gallery-dl's own `_extract_post` / `_get_urls_from_post` in-process for its numbers and compares (a check, nothing of it ships). **Not run against a real login.** Drop the fallback once a release has
  run without "gallery-dl lists the creators for now" in a user's log. **Edited posts and the feed** (v0.106, `_edited`, `_read_edit`, `FULL_WALK_DAYS`, `unchanged`, `_supporting`, `sync._unchanged`): a saved post whose list item's `updatedDatetime` is later than its
  files' `created` (or than the edit read last, setting `fanbox_edits`) gets its `post.info` again -- an edit's new pictures have new keys and come; a complete creator is walked to its first post once a
  week (`FULL_WALK_DAYS` 7: `_is_complete` says no then, so the own walk does not stop at a saved post; list pages only, no `post.info` for a saved post that was not edited), since an edit can be at any depth.
  A sweep asks `post.listSupporting` once (`FEED_KEPT` 10 min, per login, in `net.guess()`) and leaves a complete creator the account SUPPORTS alone when the feed reaches back past its `looked_at` and holds
  no post of it published or changed since (one log line each) -- never with files of the card still to come, nor when its weekly walk is due; an unreadable feed or entry reads every creator. **Not seen with
  a login**: the feed's shape (`body` a list, or `posts` / `items`; `creatorId`, `publishedDatetime`, `updatedDatetime`) is a guess; if creators stop coming, look for "the supported creators' feed" in the log.
  `checks.py` (`fanbox_checks`, `fanbox_feed_checks`). What is known of the API, so it need not be found out again: **What the API looks like from outside** (all GET on `https://api.fanbox.cc/`, header `Origin: https://www.fanbox.cc`
  or HTTP 400, `Referer` as well, the cookie `FANBOXSESSID`; a visitor gets the LIST pages -- `post.paginateCreator`, `post.listCreator` -- but a 403 on `post.info`): `post.paginateCreator?creatorId=<id>` -> `body.pageUrls` (ten posts a page; the
  URLs are the site's to build -- `post.listCreator?creatorId=&firstPublishedDatetime=&firstId=&sort=newest&limit=10`, the first with `&withPinned=true` -- and are followed verbatim, never made up); `post.listCreator` -> `body.posts`: list items
  WITHOUT a body (id, title, feeRequired, publishedDatetime, updatedDatetime, tags, likeCount, commentCount, `isRestricted`, `isPinned`, creatorId, user, hasAdultContent, `cover`, excerpt); `post.info?postId=` -> `body` or `body.post`: `body` null when the
  account may not read it, else `images` / `files` (a plain post), `blocks` + `imageMap` / `fileMap` (an article; the order of the files is the order of the blocks), `html`, `embedMap`, `coverImageUrl` (not the same field as the list's `cover`); an image's
  `originalUrl` and a file's `url` are on `downloads.fanbox.cc` and want the Referer and the cookie; `plan.listSupporting` / `creator.listFollowing` -> `body` (a list in older answers) or `body.plans` / `body.creators`, flat entries (see *follow list*).
  **What it would bring**: (1) **no `post.info` for a post whose files are already saved** -- the list gives the id, `files.remote_key` is `fanbox:<post>:<file>`, so `post.info` is needed only for a post with no row; a full walk (a source that is not
  complete) asks it for every post of the creator today, hundreds -- the biggest saving; (2) none for a closed post (v0.85 gets that through `fee-max` already); (3) the real answer of every request (a 429 rests the site, a 403 asks for a login) instead of
  warnings read from gallery-dl's log, and `_gdl._Watch`'s counting of its request lines becomes one `net.spend` per call; (4) the pinned post by its flag, a post's plan and fee as metadata, text-only posts, embeds, `updatedDatetime` (an edited post gets
  new files -- detected by a changed date, never today); (5) no gallery-dl process per listing (~40 MB, 0.5 s) and a resumable walk (the cursor of a page url); (6) **a cheap "anything new?"**: a feed that lists the newest posts of every creator the account
  supports in one request (PixivFanboxDownloader, GPL -- ideas only -- uses `post.listSupporting`, and the site's home page a `post.listHome`; NOT verified, needs a login) would let a sweep skip every creator with nothing new, like X's Following timeline
  (the per-login feed is off the plan, 2026-12-06). **What it must keep**: `remote_key` `fanbox:<post>:<fileId or n<num>>` (forever), the names (`<filename>.<ext>` from the file, else `<post>_<num>`), the date of the post, `ratelimit` (a 429 stops, never retried), the lane
  (`net`: pace, reading breaks, the day's `BUDGETS`, `net.guess()` around anything written from other tools), supporters' posts told once, the early stop of a complete source (pinned post first, see above), a walk that fails when posts could not be read.
  **Risks**: nothing here can be tried with a login, so every shape must be read tolerantly and logged by kind and field names when it does not fit (as `following` does); gallery-dl stays the fallback (above). fanbox-dl (hareku) sends a Chrome TLS
  profile (`bogdanfinn/tls-client`, Chrome 146) and says a 403 can come from a non-Japanese IP; whether either matters to a Python client is unknown -- Sourcerer's own TLS 1.3 context (`net._Tls13`) is not a browser's. fanbox-dl's other ideas are small: a 500 with the text
  "failed to thumbnailing" on an original -> take `thumbnailUrl`; dedupe by file name (ours is better).
- **pixivFanbox (only as its fallback since v0.104) and Fantia are gallery-dl listings with a cookie login** (`sources/pixivfanbox.py`, `fantia.py`; one login each in
  `accounts.SITES`). pixivFanbox answers a visitor's `post.info` with a 403, so its login is `required`; its files
  (`downloads.fanbox.cc`) want the Referer and the cookie, and a post's cover (`isCoverImage`) is left out -- it is a cut of
  a picture of the post. Fantia gives a visitor a `_session_id` too, so **a cookie proves nothing there**: the login window
  and `still_logged_in` read the page's `data-user-type` (`accounts._PAGE_SAYS`; "visitor" is nobody). Fantia's own post
  thumbnail is kept (`fid` "thumb": artists upload it as a picture), its text and the `album_image` redirects' names are not
  used. Both are paced like X (gallery-dl `sleep-request`, `ratelimit: abort`, a daily `BUDGETS` count) and read one source at
  a time (`gallery.SERIAL`). Their marks are drawn (Tabler "package" / "heart" on a coloured square: no logo is copied).
- **PoiPiku is a gallery-dl listing, a visitor sees 640 px copies** (v0.72, `sources/poipiku.py`; **Pawoo needs nothing of its own**: it is a Mastodon server, checked live,
  and `mastodon.py` reads any server): a visitor's post page shows `<name>.<ext>_640.jpg` (the original `<name>.<ext>` answers 403 from the CDN), so a card read
  without a login downloads those -- named `<name>_640.jpg`, key `poipiku:<post>:<n>` as the original's (remote_key is forever: **log in BEFORE the first
  download**, a copy saved as a visitor is never replaced) -- and the login (`POIPIKU_LK`: a visitor gets the cookie with an EMPTY value, so the test is its value;
  the window opens `LoginFormEmailPcV.jsp`, which offers e-mail, Twitter and Facebook) makes gallery-dl ask `ShowIllustDetailF.jsp` for the originals.
  **A member's originals are signed CloudFront links** (`<name>.png?Expires=...&Signature=...&Key-Pair-Id=...`, v0.73, from gallery-dl's own test results): `_FILE` allowed no `?`, so a
  logged-in card listed NO picture at all while name and avatar (read from the page) were fine -- the user's report; a visitor's 640 px copies have no query and always worked.
  `_media` names the file and makes the small rendition from the address without the query (that rendition is public and unsigned). **The login is not tried against a real account** (no way to here): nothing says how an expired one looks, so `still_logged_in` (v0.99) only tells the Following feed from the login page a visitor gets there.
  **A member's signed link runs out while its file waits** (v0.79, `poipiku.resolve` / `renew` / `_link`, `net.RENEWERS`): a sync lists the whole artist (5-7 s a post) BEFORE it downloads the first file, and the gallery
  opens from snapshots that are hours old (`gallery.fresh_artist`), so the `Expires` of a link had passed and `cdn.poipiku.com` answered with 403 ("refused access") -- a sync that failed every file, a viewer that stayed on the blurry
  grid picture, a manual download that "did not go through". Two hooks ask the site for the post's links again (`ShowIllustDetailF.jsp`, as gallery-dl's listing, `net.post_read(data=)` inside `net.guess()`): **`resolve`** (the hook
  `sync._fetch` and the gallery already ask) before the request, for a link with under `RENEW` (30 s) left, and **`renew`**, which `net._get` asks when a FILE request of a signed link was refused (403) -- the file is
  asked for once more with the new link (a clock that is off, or a lifetime nobody saw, make the first hook wrong). **The listed link is always the fallback**: when the site cannot give a new one (login ran out, post changed) the
  request goes out with what the listing gave and the refusal says what it says -- v0.79's first version raised there, and the viewer and the download failed whenever the renewal did. One read per post at a time (a lock per post:
  one global lock held across the lane's wait queued a click behind a whole sync), the answer kept per post (`_fresh`), a post that gave nothing is not asked again for 5 minutes (`_failed`). A file is found by its name
  (the link without its signature), and `_IDS` takes user and post from the link itself. **PoiPiku's picture hosts carry no login** (`accounts.PUBLIC_HOSTS`: `cdn.` / `img.poipiku.com`; `account_for` answers None for them and for `PUBLIC_FORUM_PATHS`): they serve public renditions and signed links,
  and with the cookie every thumbnail and file went through the careful login lane and was counted in the daily budget (1000), which a gallery plus a sync spent in minutes -- then the whole site rested. `net._refusal` counts a signed
  link without its signature (`net._unsigned`: only Expires / Signature / Key-Pair-Id are cut -- **never the whole query**: a forum that routes through `index.php?attachments/12/` names its file there, and every refused file of it was one
  entry, so "8 different files in a row rest the site" could never fire). The small rendition is `cdn.poipiku.com/<nine digits>/<name>_360.jpg` (`_thumb`), wherever the original is served from -- a file listed on `img.poipiku.com`
  keeps that host. **A login that ran out fails every post alike**: after `SITE_AFTER` (3) posts without a new link within `FAILED_FOR` the whole site is left alone for `SITE_FAILED_FOR` (10 min; `_site_off`), not asked once per post
  (300 posts were 300 futile requests, 25 minutes and a third of the day's budget). `cdn.` / `img.poipiku.com` are **not in `net.HOSTS`** any more: a public CDN at 2 at once and 0.6 s apart made a page of 60 thumbnails take 18 s.
  **Checked against made-up answers and a made-up CDN (`checks.py`, `poipiku_checks`); a visitor's listing and download were run against the real site** (640 px copies, 200) -- the signed originals' real lifetime and
  answer were not seen (no login here), so if a member still gets 403s, the log's "PoiPiku: no new link for post ..." or the file's own status decides.
  **A member's originals may come from `img-org.poipiku.com`** (v0.85: poipiku-dl, a 2020 downloader, takes every link of ShowIllustDetailF.jsp's answer that names it; `_FILE`, `_thumb`, `accounts.PUBLIC_HOSTS` and `net.RENEWERS`
  know it now -- until then a logged-in listing could find no file at all). **Not seen with a real login**: the path under it is taken to be `<nine digits>/<name>` as on `cdn.`; if a member's card is still empty, the post's answer
  (`_FILE` does not match it) is what to look at. poipiku-dl itself (Apache-2.0, archived) has nothing else of use: no pauses, no retries, the signature ends up in the file name, no follows, no dates.
  **PoiPiku has no list of the accounts one follows -- the follows are the authors of the Following feed** (v0.74, `poipiku.following`; research 2026-11-28: no page or API lists them;
  `MyHomePcV.jsp` is the *feed* of the followed accounts' posts, newest first, tabs "quiet follow" / "following tags" = `MyHomeTagPcV.jsp` / "favo" = `MyBookmarkListPcV.jsp`; the follow button is
  `/f/UpdateFollowUserF.jsp`): the public pages show posts as a GRID of cards (`<a class="IllustUser" href="/<id>/">`, `IllustThumb`) but **the Following feed is a LIST** (v0.76: the user's log said `253755 bytes; IllustThumb x0, IllustUser x0, PageBar x23` -- a post header
  `<div class="IllustItemUser"><a class="IllustItemUserThumb" href="/<id>/" style="background-image:url('<avatar>')">` + `<h2 class="IllustItemUserName"><a href="/<id>/">name</a>` per post with the emoji keyboard below it, the markup of a post page;
  the page bar is the public one: 23 = 11 items x 2 + 1), so `_authors` reads both layouts; it is paged by `PG` (0-based; the
  `PageBar` links the next one -- the walk ends where it does not, never on a guess, cap `MAX_FEED_PAGES`). So an account that follows but has not posted within the feed's reach is missing until it posts;
  a feed showing the login page raises "log in again", a feed with no post is an empty list (and a warning that counts the markup's classes, so a different markup shows in the log).
  **The feed is ordered by when the authors posted, not by when one followed them** (v0.75, the user's test: a new follow's last post was on page 2 and no card came): `follows._look`'s "stop at the first page of known accounts"
  is for lists with the newest follows first, so a module with `WHOLE_FEED = True` is walked whole (cap `MAX_FEED_PAGES`), and PoiPiku has **no `FOLLOWS_HOURS`** -- v0.74's 11 h made Refresh follows right after the
  first look skip it. A look costs up to 40 pages 5 s apart in the background; `checks.py` (`poipiku_checks`) fails with the old early stop. **The first version (v0.74) was written against the grid and found nothing in the real feed: the warning that counts the markup's classes is what showed it.** The list layout is parsed in `checks.py` and by hand against a real post page
  (`/<user>/<post>.html`: 10 authors); the user's own feed page itself has not been seen -- if it differs again, `_ITEM` / `_BAR` are what to adjust. The grid's small
  picture is the site's `_360.jpg` rendition of the file (seen on its list pages, no Referer needed), never the original. `robots.txt` asks `Crawl-delay: 5`: a
  sync spaces gallery-dl's pages 5-7 s (`OPTIONS`), a gallery somebody waits for 2.5-4 s (`OPEN_SLEEP`; one post is one page, 5-7 s made a first screen two
  minutes), `HOSTS` keeps Sourcerer's own page requests at 5 s. A post has no date on its page: `posted` stays empty. Only files under `<host>/<nine digits>/` are
  taken (`_FILE`): the lock, warning and password icons of a post are on `/img/` and `/assets/`.
  **A post can be closed with a password its artist hands out** (a key on the site; v0.77): gallery-dl lists nothing of it and says `13705027: 'Password is incorrect.'` for each such post --
  also when none was given, which read like a wrong login (the user's log). The password is kept **per PoiPiku account** (setting `poipiku_passwords` {id: password}, outside `config.DEFAULTS`;
  `poipiku.set_password`), sent with the card (`passwords` {link: password} in the body of POST / PUT `/api/artists`, `server._keep_passwords`) and handed to gallery-dl as its option `passwords`
  (one string for the run, through the run's config file, never the command line) by every `pages()`, a sync's and a gallery's alike; `checks.py` fails when gallery-dl stops reading that
  option's name. A changed password sets the account's sources `complete = 0` (a complete source stops at the first known page, and the posts a password opens were never listed) and
  deletes their snapshots (a fresh one would keep those posts out of the gallery for twelve hours). `_gdl.items(warn=)` lets a source take over gallery-dl's warning lines: `_Skips` counts
  the closed posts of a listing, keeps the number (`poipiku_locked`: exact after a listing that went to its end, only ever more after an early stop, cleared by a new password) for the card
  dialog -- under the PoiPiku link "3 posts protected by a password are skipped. The artist's password: [ ]" (`passNote` in app.js; the password lives in `F.pass`, keyed by link) -- and says it
  once in the activity log (`sync.event`, under the card's name) for as long as it does not change.
- **Following, reactions and "Find artist" act as the user's login on Mastodon, Misskey and Bluesky only** (v0.94, `social.py`; each site module has `relation`,
  `follow`, `reactions`, `react`, `search`): their APIs are made for clients with a token and publish their limits. **Never on a cookie login** (X, pixiv, Patreon,
  Instagram, forums): a write through a browser's session is what gets an account flagged -- `social.Unsupported`, and `checks.py` (`social_checks`) says so. Every call
  is one click of the user's, nothing runs by itself; a write goes through `net.post_json` (sent once, never retried like a read). **The artist may live on another
  server than the login**: the login's server is asked for its own copy (Mastodon `accounts/lookup` with `user@host`, else `/api/v2/search?resolve=true`; Misskey
  `users/show` with `host`, else `ap/show`), and a post likewise (Mastodon search by the post's address, Misskey `ap/show`). **Logins made before v0.94 can only read**
  (Mastodon `SCOPES` was `read`, Misskey `PERMISSION` `read:account`): a 401/403 on a write is `LoginRequired("log in ... again")`, nothing else breaks. Mastodon's
  scope now includes `write:statuses` -- Boost needs it, and it would also allow posting: nothing here posts. Bluesky writes records into the login's own repository
  (`createRecord` / `deleteRecord`), and its app view counts a new like a moment late, so `react` says the result itself. The reactions endpoint takes a gallery item
  (`gallery.post_of`: kind and post address), never an address from the page -- a Misskey note's address (`/notes/<id>`) names no account, so the kind comes from the source.
  The viewer asks the reactions of every picture opened on these sites (one request, `it.reactions`), the gallery head asks the follow state when an artist opens (one per such
  account, kept two minutes: `FOLLOWS`). **Not tried against a real login** (none here): the made-up servers of `social_checks` follow the APIs' documentation.
- **Instagram is a gallery-dl listing with a required cookie login** (v0.94, `sources/instagram.py`): a visitor sees nothing. gallery-dl's own pace (6-12 s, `ratelimit: abort`),
  `net.HOSTS` keeps `www.instagram.com` at one request per 6 s, a day's budget of 200 (`BUDGETS`), a challenge or 429 rests the site 3-6 h -- Instagram locks accounts more readily than any
  other site here. Files come from its CDN (signed public addresses, no login). **Pinned posts (up to three) stand first whatever their date**: one older than the first unpinned post is held
  to the end of the walk (the pixivFanbox trap). A clip that plays only from a stream manifest (`ytdl:`) is left out -- **so gallery-dl is asked with `videos: "merged"`** (v0.102): with its default `True` nearly every clip (they all carry a DASH manifest) came as `ytdl:` and Instagram showed and downloaded no clip at all; `merged` hands out the clip's own mp4 (picture and sound in one file; perhaps below the DASH stream's best quality, which needs ffmpeg). Instagram has no GIFs: an animation is a clip. `remote_key` is `instagram:<media id>`. **Every picture goes through Sourcerer** (v0.101, `preview_headers={}`; the user: logged in, follows and the viewer fine, the grid empty): the items had no `thumb` and the page was handed the CDN's address, which refuses another site's page -- the grid's picture is now made in memory from the original (as a forum's), a clip's is its still (gallery-dl's `display_url`); old snapshots were dropped once (`instagram_thumbs_v1`). **Not seen against the real CDN** (no login here). **Not run against a real login.** **Its follow list** (v0.98, `instagram.following`; the user: logged in, "no card and no follower read" -- there was no `following`): gallery-dl's `/id:<ds_user_id>/following/` (the login's own id from its cookie, else the front page's `viewerId`), twelve accounts a request at gallery-dl's 6-12 s, once a day (`FOLLOWS_HOURS` 23), counted against the day's 200 from gallery-dl's own `-v` request lines (`_gdl.info(site=)`: a read Instagram stopped half way counts too -- v0.98 counted from what came back); an Instagram name keeps its dots as a handle (`follows.handle_text`, `handlesOf`) -- `artist.name` is not `artist`. **Not run against a real login either.**
  **Aethy (aethy.com) and Pawoo need nothing of their own**: both answer the Mastodon API (Aethy runs "Ruffy", a Mastodon fork; checked: a public account lists its media).
- **DeviantArt is a gallery-dl listing as a visitor** (v0.106, `sources/deviantart.py`): gallery-dl asks DeviantArt's API with its own public client, no login of the user's. **`original: False`**: the public client's "download" originals answer "Free download limit reached" after a few files, so every deviation comes as the largest picture the site shows. Journals and literature (an HTML page, no file) are left out, mature deviations need a login and are not listed. `remote_key` is `deviantart:<index>` (`:<num>` for a second file of one deviation). A link is `www.deviantart.com/<user>` or `<user>.deviantart.com` (`_NOT_USERS`: the site's own pages), stored as the first. It has no row in the card dialog until a login exists (none is offered), so a card gets it by pasting the link. Run against the real site once (a gallery listed, a profile, a file downloaded); `checks.py` (`deviantart_checks`).
- **Recommended is what the logins' sites suggest, asked only when somebody looks** (v0.106, `recommend.py`, `/api/recommended`, `/api/recommended/dismiss`, `/api/recommended/picture/<generation>/<n>`, `renderRecommended` / `drawRecommended` in app.js; README's plan): each login's site module has `suggestions()` -- Bluesky `app.bsky.actor.getSuggestions`, Mastodon `/api/v2/suggestions`, Misskey `users/recommendation` (their APIs, documented), pixiv `ajax/discovery/users` and pixivFanbox `creator.listRecommended` (**written from the sites' pages, never run with a login**: inside `net.guess()`, an answer of another shape is logged by kinds and field names and raises -- never an empty list). The logins are asked side by side when the view opens and kept `KEPT` (30 min); Refresh asks again. Nothing reads them by itself, in a sweep or at the start. X and Patreon say they have none Sourcerer can read (X's comes from the web app's signed requests). An account already on a card says so and opens it (*Open card*), *Make a card* is the new-card call with that one link, **Follow only on a token login** (`social.py`'s rule), *Dismiss* keeps it out for good (setting `rec_dismissed`, lower-cased addresses, the newest `MAX_DISMISSED`; *Bring back* clears them). A bio is plain text (`_plain`). **The pictures go by number** (`_pictures`: the generation of the last listing and its public https addresses; an older number is a 404) and are made 128 px in memory, never kept. `checks.py` (`recommend_checks`).
- **pywebview 6 turned `FOLDER_DIALOG` into a deprecated function.** Passing it
  as the dialog type opens nothing; use `FileDialog.FOLDER` (with a fallback
  for 5.x), as `server.pick_folder` does.
- **Sync and download are two jobs** (`sync.enqueue(mode=...)`, `_sync_artist`).
  *Sync* (`refresh`) only looks: `_glance` reads at most `REFRESH_ITEMS` posts /
  `REFRESH_PAGES` pages of each source, keeps them as the source's snapshot, and
  `_looked` stores how many are not in the library -- **per source**
  (`sources.pending`; `artists.pending` is their sum, the card's "N to download", via
  `_set_pending`), so a source that failed, rests or was left alone keeps its count and one
  that was not asked about (Browse's filter) is not forgotten; no walk through the history,
  nothing marked complete. A download sets each source it read to what is left of it (failed,
  cut off, rested).
  *Download* walks and downloads as before. With no mode asked for, the card
  decides: `artists.auto_download` on = a sync (the button, the automatic refresh, the refresh at
  start) downloads too, off = it only looks. Queue rules (`enqueue`): a full
  download covers whatever waits; a restricted one (Browse's Download all) joins a
  restricted wait and is dropped from a full one -- and **nothing widens a restricted
  download** (a plain sync asked meanwhile changes nothing: it would download the sources the
  filter left out). A download the wait or the running job cannot take -- a look is waiting or
  running, a restricted download of other sources runs -- is kept in `_followup` and
  enqueued when that job ends (`_work`), so it is asked for, never lost; `enqueue` counts it
  as added, `cancel` drops it. A download asked while the card's look is running is queued behind it.
  Download buttons (Download all, Browse's Download selected source(s), the menu's Download, Create & download)
  always send `mode: "download"`. **Existing cards keep downloading**: `db.init`
  switches `auto_download` on once for every card that exists (setting
  `auto_download_migrated`); a card made later starts with it off. A single
  picture saved in Browse takes one off `pending` only when the last look counted it
  (`sources.pending_keys`, the first `PENDING_KEYS` of them; `sync.pending_down`).
- **Snapshots are the shared "newest posts"** (`snapshots.py`, table
  `snapshots`, one row per source, at most `KEEP` posts, merged so a short look
  does not throw away a longer one). Sync (`_scan` of a site that does not skip
  known posts, `_glance`) and Browse write them;
  Browse reads them. They are **pickled `Media`** (pixiv's
  `fetch` is a `functools.partial`; a closure or lambda would not pickle -- the
  snapshot is then simply not kept), read back through an unpickler that builds
  only what `snapshots.ALLOWED` names (`Media`, pixiv's two fetch functions,
  `functools.partial`) -- **a new site whose `Media` carries a `fetch` must add it there**; any
  other callable of Sourcerer's own (`_gdl._start` is a bare `Popen`) would run a command out
  of a Userdata that somebody else made. Dropped when `Media`'s fields changed (`SHAPE`).
  `save` merges so that the newest page leads, older posts beyond its reach follow (while
  they were last seen less than `TAIL_AGE` ago: `snapshots.tail`, kept apart from `fetched`
  because a merge carries posts over without seeing them again and their links expire), one it
  skips over (deleted on the site) goes, and a page that shares nothing replaces the
  snapshot (no gap is kept); it never raises into the look that made it. Their URLs can be stale: Browse always checks the
  site again, hands out the live copy of a post whose link may have changed, and does
  not show a snapshot older than `gallery.SEED_AGE` (Patreon's thumbnail links expire).
- **The same picture from two sources** is found by a 64-bit difference hash
  (`imaging.py`, Pillow): ≤ 5 differing bits is one picture. Only *across*
  sources — two similar posts on one site are usually two versions the artist
  meant. Per artist: `keep_all`, `best` (highest resolution, then the larger
  file; a better copy replaces a worse one already saved) or `master` (the
  master source's copy wins, synced first so nothing is replaced back and
  forth). Byte-identical files are kept once except under `keep_all`.
  Replacing deletes only a file Sourcerer itself saved.
- **Folder layout per artist:** `together` → `<library>/<artist>/`,
  `per_source` → `<library>/<artist>/<site>/`. A change applies to new files.
- **A sync scans first, then downloads -- except a download asked for on the card, which streams** (v0.86, `sync._sync_artist`: `stream`, `hand_over`, `_scan(emit=)`, `_stamp_run`; the user: "Checking sources" of an artist with
  thousands of files took minutes before the first file came). The classic path reads the whole listing, then `_hold_rest`, `_timeline`, downloads: the card can show "downloading 87 / 240" and a sweep is capped.
  A streamed run gives each page's new files to the download pool the moment `_scan` has read the page (`emit`, after the site's cap), so the window says *Downloading 12 / 340+* (`cur["scanning"]` while a source is still
  being read; the total grows) from the first page on. **What the end of the classic path does with the whole list is done per page** (`hand_over`): the source is set `complete = 0` at its first files
  (stopped half way, its early stop would skip what was never saved), `net.clean_parts` once per folder, the per-source counts of what is left (`remaining`, `unsettled`, which `_set_pending` and `_held` read). **Not streamed:**
  a sweep (the automatic refresh, the refresh at start: capped at `SWEEP_FILES` and held by `_hold_rest`, which needs the whole list) and several sources under `master` (the master's copies must be there first).
  **Times:** `_timeline` needs the whole listing (the images of one post a few milliseconds apart, an undated post between its dated neighbours, a file saved again at the time it had), so a streamed file is saved with what it carries
  (its post's date, else the time it was saved) and `_stamp_run` puts the run's times on the files when the downloads are done. A run that never gets there (the program closed) leaves those first times; *Put files in upload
  order* sets them right. The listing and the downloads of one site now run at the same time (lanes of their own: pages on the login lane, files on the bulk lane / another host), but they count against one daily budget.
  Artists wait in a queue; cancelling stops after the current file. A source is
  marked complete only after a sync went all the way without a failure. `checks.py` (`stream_checks`: a listing that waits before its third page; Cancel; a failing listing; a sweep; `master`).
- **CSS class names are global.** `.empty` is the empty-state block (10vh
  margins): a status dot with that class grew 188 px tall; `.error:empty`
  (hide an empty form message) hid every `.dot.error`, which is always
  empty. Name modifiers for what they mean where they are (`.dot.blank`) and
  give page-wide rules an element (`p.error`).
- **No CDN, ever.** The icons are inline SVG drawn after Tabler Icons (MIT,
  `static/icons-LICENSE.txt`); fonts are the system's. The site logos on Browse's chips and tiles
  are Simple Icons (CC0, symbols `l-<site>` in the sprite; `SITE_LOGOS` in `app.js` maps a
  source's `LABEL` to one, a site without one shows its name). The forum and the booru draw a
  Tabler icon in their own colour. A new site adds its symbol there.
- **A new function must not take a module's existing name** (`patreon._campaigns` was a cache dict; a new `def _campaigns` replaced it and
  every Patreon source failed with "'function' object has no attribute 'get'" in v0.35 -- the new code alone worked, only opening an
  artist showed it). `checks.py` (`redefined_checks`) finds such names; after touching a source module, also *use* its older paths (a guest
  `pages(url)` call of Patreon needs no login).
- **No warning boxes** (the user's rule, 2026-10-20): never `confirm()`, `alert()` or `prompt()` -- Log out, Delete card, Quit and the
  repairs act at once. A destructive thing is undone by a way back (backups, Login files), not by a question. Reset's typed word is
  the one exception, and it is a dialog of the page's own.
- **A class named `logo` is the 34 px brand mark** (`.logo`): a chip given it (`.chip.logo`) was 24 px wide, its mark spilled over
  the next chip and the grey backgrounds overlapped -- `.chip.logo` sets `width: auto`. Look at the head with several sites after
  touching those rules (a test page and Playwright's `chromium-1194` are enough).
- **"All artists" reaches back a time window first** (Settings > Appearance, `browse_window`: 1 week by default, 2 weeks, month, 3 months,
  everything; `gallery.WINDOWS`, only All artists -- one artist is read as far as the page scrolls). Sources give their posts newest first,
  so once the last post a source has waiting is older than the window (`_Source.enough`) it is not paged any deeper, and one whose next post
  is older (`beyond`) hands out nothing; `more()` then says `older`, and the page ends the grid with *Load older posts* (`galEnd`,
  `/api/gallery/older`: the window moves back by its own length). The first page of every source that is not on a login site is still asked once, so the number of
  accounts is the cost that remains; the window spares the deep paging (a login site is never asked there: see *All artists never asks a login site*). An undated post never ends a window.
- **A site is told by its own name and icon** (`sources.site_name`, `sources.MANY`): Mastodon, Misskey, XenForo and the boorus are software many
  sites run, so "Mastodon" said nothing -- the gallery's chips and tiles, Browse's Source groups and the viewer name the server, the forum's
  host or the booru (`describe()` gives `site` and `host` beside `label`, which stays the software for logins and the card dialog; the
  gallery's `label` and `source` are the site name, `kind` and `host` say which). `/api/site-icon/<host>` fetches the site's own icon
  (favicon.ico, else the one the front page links), only for a host a source has, through `net.fetch_picture`, as a 64 px PNG **in memory** (the
  no-pictures rule), a miss not asked again for an hour -- **five minutes when the site failed instead of answering** (`_flaky`: 5xx, 429, no answer; `ICON_FLAKY`): the user's forum that answered 502 for a day showed no logo in the log of v0.86-v0.88 ("no icon for ... answered HTTP 502"), and an hour's memory of a moment's outage kept it away; the page (`siteLogo(label, kind, host)`) falls back to the software's mark when it does
  not load (`ICON_FAILED`: the time of the failure, asked again after `ICON_RETRY`, ten minutes -- a forum that rested when its tiles were first drawn gets its icon later; the server keeps a miss for an hour, so a retry costs nothing). `G.hidden` is keyed by the site name now, so each server hides on its own.
  **A forum's icon is looked for where the forum sits, not at the host's root** (v0.89, `server._icon_places`, `_site_icon_from`, `_icon_links`; the user, 2026-11-30: "one of the two XenForos still has no logo"): the route took the host alone, so it
  asked `https://host/favicon.ico` and `https://host/` -- and a forum in a folder (`host/forum/`) keeps its icon links on its own front page, where the root is another site or, for a guest, a bot check ("Verification" page for every path). Each source's
  *base* is known (`xenforo._base`: scheme, host, folder), so the places are tried in order: the base's `favicon.ico`, **every icon its front page names, best first** (`rel` icon / shortcut icon, the largest declared size first, then the touch icons; an SVG, a `data:` address and a
  mask icon are no picture Pillow reads -- the first link only was tried before, so a page that names an SVG first gave none), then the host's own root (a **stand-in**: the root may be another site, so an icon taken from it for a forum that has a folder of its own is looked for again after `ICON_STANDIN`, ten minutes -- `_icon_standin` -- or one transient failure of the forum's places would pin it until the next start). **One fetch per host** (`_icon_locks`: fifty tiles of one forum ask at once, and every ask went through the forum's login lane), and a forum that rests
  is a 503, not a failure kept for an hour. **One broken address in a page** (`//[bad`, an unfilled `//[site_url]/favicon.png`: `urljoin` raises ValueError) is skipped in `_icon_links` and the lookup goes on -- it once ended in a 500 that was never cached and asked the forum again at every tile. Seen against one real forum as a guest (root forum: a 64 px icon from its `<link rel="icon">`); the one behind the guard cannot be seen without its login -- **not seen with the login**. `checks.py` (`site_icon_checks`).
- **Logs** (`config.LOG_FILES`, `desktop._logging`, `/api/logs`): `sourcerer.log` is the program's story (a line: time, level, module, text;
  every start opens with a `=== Sourcerer vX started ===` line), `console.log` is only what the process prints itself -- warnings and
  crashes; INFO is no longer copied into it, it made the two files read alike -- `update.log` the update helper's steps, `setup.log` the
  Windows installer's. `Logs/README.txt` says which is which, and Activity > Log files opens a viewer (the end of each file, a filter,
  *Problems only* = WARNING and ERROR with their traceback lines, Copy). A new log file goes into `LOG_FILES`.
- **Three views, one window** (`S.view`: `artists | gallery | recommended`, localStorage `sourcerer.view`; `setView` / `showView`, the
  switch sits beside the logo): **Gallery is the Browse that was**, so every Browse key and poll is guarded by `S.view === "gallery"`
  (`load()` opens the artist only there, or the page asked a gallery to open under a hidden view). **Artists** (`renderArtists`) is a
  list of big cards with the newest **eight** pictures of each artist (`gallery.OVERVIEW`, `AV_PICS`; the artist's picture, name and site marks are large: 96 px / 20 px / 28 px), **made only from what is already known**: `/api/overview?ids=` (up to 60
  cards, asked 24 at a time as they come near the screen) -> `gallery.overview`: the newest posts of the card's source snapshots, a post
  already in the library showing its own file (`/api/thumb/<file>`), else `/api/snap/<source>/thumb?k=<remote_key>` (`gallery.snapshot_picture`:
  takes a post by its key out of the snapshot, never a URL, fetched from the CDN through `net.fetch_picture`, shrunk to 480 px **in memory**:
  no picture on disk). **No site's API is asked and no login lane is used**; the snapshot's age limits are Browse's (`SEED_AGE`,
  `OFFLINE_AGE`), a card with none shows its newest downloaded files, else nothing. Unpickling a snapshot is the cost, so `gallery._snap` keeps
  the last 40 MB of them. A click opens the artist in Gallery (`avOpen`), the right-click is Browse's menu. A new place that lists many
  cards with pictures must go through `overview`, never one `open_gallery` per card. **The entries have a slider of their own, and it changes their HEIGHT only** (v0.90 made it scale the whole card and put smaller ones side by side; the user, 2026-11-30: "it should only affect the height, not the width" -- a card is always the list's width now):
  `#av-size` (setting `sourcerer.artists.size`, 30-100) sets `--av-s` and the pictures' `aspect-ratio: calc(1 / var(--av-s))` (100 = the square it always was, 50 = twice as wide as high, cropped, at any window width) and `--av-t`
  (`avFit`: 0.55 at 30 up to 1 at 100), a `zoom` of the left part (avatar, name, marks), so a shorter entry is shorter all through and more artists are in sight. **Avatar 124 px, name 26 px, marks 34 px at 100** (v0.91, the user: "a bit bigger"; the gallery's head
  has a 56 px avatar and a 22 px name for the same reason). Ctrl +/-/0 and Ctrl + wheel act on it in this view, on the gallery's pictures in the gallery.
- **Browse's list** (`renderBrowseList`): the order (*Alphabetic | Latest activity | Favorites | Source*; the logo
  is part of Source's group heads) and the number beside a name (*Logo | Images | Downloads | Downloads (%)*; **the default is Source + Logo**, v0.97, the user -- *Sources*, a count of accounts, is gone; the
  second choice) are kept in localStorage; the numbers are never an order (the user's wish: two clean lists). **A group head folds its artists** (Source's sites, **Alphabetic's letters**, **Latest activity's times**, Favorites / Others; chevron,
  `data-grp`, kept in localStorage `sourcerer.browse.folded` under `s:` / `n:` / `t:` / `f:` keys; a search shows everything it finds, folded or not).
  **Alphabetic groups by the first letter or digit** (v0.90, the user: "an a-z sorting that folds, like Source"; `nameLead`: a leading `_` or emoji does not count -- `_name` stands under N --,
  accents and width are taken off, groups `0-9`, `A`-`Z`, `Other` for another script or nothing but symbols; **the order follows the group**: rank, then the name without its leading symbols, then the whole name --
  the same tie-break in every order). **Latest activity groups by the time of `activityKey` with the gallery's own labels** (`dayLabel`: Today, Yesterday, 2 days ago, 3+ days ago, 1-3 weeks, months, years; "No activity yet" last);
  `keyTime` turns the key into a number (the stores write "YYYY-MM-DD HH:MM:SS" in UTC, a site's post date is ISO, a bare date is that day here) and the order compares numbers -- strings of mixed forms
  would put two groups of one label apart, and a head is written wherever the key changes. **The Artists view has the same four orders, groups and folds** (v0.90, the user: "the same filters in the Artists view, with the same
  settings"): `brArrange(found)` is the one place that orders and groups (Browse's list and `renderArtists` both call it), `brGroupHead` writes a head, `brFold` folds (`S.brFolded` is shared, so a letter folded in
  one is folded in the other), and `brSortTo` is the one choice -- the two selects (`#br-sort`, `#av-sort`) always say the same (`sourcerer.artists.sort` is gone; the Artists view's own order, once *Latest activity*, is not read any more).
  Source order puts an artist in every site's group, so the Artists view can hold several cards of one artist: update them with `querySelectorAll`, never `querySelector`. **Favorites with no favorite set shows nothing**
  but "No favorites set yet" (`arr.none`; the user: an empty list, not everybody); with some set it is still Favorites first, then Others.
  **Latest activity** is `activityKey`: the newest post a look saw (`sources.latest`, set by
  `snapshots.save` from the posts' dates), else the last download or look; a card with nothing known goes
  last -- its `created` is the day it was imported, and as a sort key it put every imported follow first.
  *Source* groups under the site's mark, name, a line and a count; **an artist stands in every group whose site it has an account on**
  (v0.55, `siteSources`: Artist A on X, pixiv and Mastodon is in three groups, one entry per site name -- two accounts on one server stand once; a
  card with no readable source stands once, where its main account is; no source last). A group's count is its entries; **"All artists" is still
  the number of artists**, and the open artist is marked in one group only (`S.brAt`, the
  group clicked last, `data-site` on the items; Up/Down step through the entries as shown). **Images is the number *posted*, not what
  is downloaded** (`totalOf`, per source `srcTotal`): the most of what the library has of the source (`files_all`: every file it listed, a
  duplicate that was not kept too), what the last look found waiting (`pending`), what the newest posts ever showed (`sources.seen`, set by
  `snapshots.save`: any card that was opened or scanned has a number) and what **the site itself says** (`sources.posted`: pixiv's list of
  works and X's `media_count`, both in an answer a look makes anyway -- `sources.note_total`; **no request is made for a number**; Bluesky's and
  Mastodon's counts include text posts and replies, so they are not used). A "+" stays while a source was never walked to its end
  (`complete`) and no site count covers it (`srcExact`). Downloads is `file_count`, the percentage their share (the same picture on two sites is
  posted twice, so the share can stay below 100 %). "All artists" carries the same number for the whole list (Sources: the number of
  artists). The choice **Logo** (*Source (Logo)* until v0.97) shows the marks of the sites the card's accounts are on instead of a number (`siteMarks`, `.br-n.marks`). The
  **green auto-download cloud marks a card that downloads by itself, and only that** (no grey one
  for the others, and never a choice of the number); the switch *Auto-download* beside the head's
  Download button (`#br-auto`) and the artist's right-click menu (edit, auto-download, refresh,
  download, open folder, **Copy link** (v0.91: one entry per account of the artist, "Copy link: X" when there are several -- `menuLinks`, `copyText`), put files in upload order, merge, delete -- the keys `Enter A U D O M Del`, the order has none) turn it on and off.
  **There is no "Download all", and since v0.85 no "Refresh all" either** (the user's rule, 2026-11-29: the toolbar button is gone; its half that asked the follow lists is *Refresh follows* in Manage Accounts, its other half --
  reading the cards with auto-download -- is the automatic refresh and the one at every start). An artist is refreshed by its own Refresh (the head's button, the menu, `U`, and **F5 / Ctrl+R** for the open artist; in the Artists
  view and All artists those two keys only keep the page from reloading), by opening it when its last look is older than Automatic refresh's hours, and -- with auto-download -- by the sweeps. A sweep (`sync.enqueue(None)`) is the
  cards with auto-download, looked at *and* downloaded, each held for those hours after its last read (`_cooling`) -- no other card, a listed one never read included (v0.86: the scan of those is gone, see *A listed card is in no automatic
  sweep*). Comparing a card's
  posts with its library is what costs the time (a card never downloaded reads `REFRESH_PAGES` pages every time, its first page
  never being in the library): so **the automatic refresh and the refresh at every start look at the cards with auto-download only**
  (`sync.enqueue(None)`: `WHERE listed = 0 AND auto_download = 1`) -- nothing downloads every artist on one click. **Favorites** (`artists.favorite`, `/api/artists/<id>/favorite`, menu entry and key `F`, a gold star in the list):
  only a mark, it changes nothing about syncing; the order *Favorites* puts them first under a group head, and a merge keeps
  the star. A card that syncs shows a spinning ring in place of its number, a card that WAITS in the queue a still, dashed one (v0.85: every queued card spun, so "why does it spin when one artist downloads?" -- 25
  cards waited behind one forum download). The list is
  replaced only when its markup changed (it is redrawn on every poll while a sync runs, and
  replacing it swallowed a click that began before). The *Add artist* button at the bottom
  opens the new-card dialog.
- **Downloading from the gallery has three ways, all through `galFetch`** (`/api/gallery/download`, one item): the
  arrow on a tile (hover) for one picture, the *Select* mode (Ctrl-click or the tick on a tile work anywhere,
  Shift-click a range, **Select all / Ctrl+A: every loaded picture the site filter shows, saved ones too** -- v0.85: it left those out, and with the new ones already ticked the button seemed to do nothing; Download skips a saved one --, Esc leaves; `G.sel`, the bar at the foot, `galDownloadMany`: three at a time,
  one toast at the end) for several, and *Download whole artist* (the card's sync, only the sources that are switched on).
  A picture already in the library is never fetched again, whichever way. **A GIF plays** (`gallery._gif`, item `gif`): its
  grid picture and viewer picture are the file itself, not the site's still, and no `mid` / small JPEG is made of it;
  Mastodon's "gifv" is a looping video and plays in the viewer.
- **Refresh at every start** (setting `scan_on_start`, default **on** again since v0.70 -- off from v0.49 to v0.69; "Look for new posts at every start" until v0.85; `sync.scheduler`, 20-60 s after the start, after the login check): the
  same as Refresh -- cards with auto-download download what they find, listed cards are left out; a source read within Automatic refresh's hours is left alone (`_cooling`), so a restart within the day asks no site; **and every login's
  follow list is looked at** (`follows.start`'s first look, 90-150 s after the start; with the setting off the first look comes one interval later -- Automatic refresh's hours since v0.91, 10-14 h before -- the user's wish, 2026-11-29). With Automatic refresh **off** the start reads no artist but still looks at the follows. Sourcerer's own updates
  are checked at every start too (the orange dot on the settings button and beside *Updates* -- v0.86: the same `.br-dot` as *Merge sources*, the page's one "something waits for you" mark; it was violet; in the icons-only rail of a narrow window it sits on the icon's corner, beside it it pushed the icon off centre).
  **A sweep takes what is new, and a bounded amount of it** (v0.79, `sync._scan(shallow=)`, `SWEEP_FILES`, `_sync_artist(auto=True)`; the user's choice, 2026-11-28, after a start sat 10+ minutes on one forum artist).
  (1) A source that is not `complete` -- a few files that never came keep it so -- was read page by page to its very first post at EVERY start (the early stop belongs to a complete source). In a sweep (the refresh at start,
  the automatic refresh) such a source stops at its first known post too: `_scan` answers `walked = None` (no word about completeness; its pending count is left alone), the old backlog is fetched by the card's
  own *Download* / Refresh (`auto=False`: the whole history, no limit). **Not while the card has unfinished files** (`pending`: a backlog held below, or files that failed fewer than `GIVE_UP` times): then the sweep walks
  on. **A source with nothing saved has no known post to stop at**, so a sweep still walks a new card to its end. (2) **That was not the stall in the log** (the user's log of 2026-11-28: the attachment browser's page count
  stayed at 24 while attachments went 219 -> 634 and post pages 77 -> 198 in 35 minutes): it was a DOWNLOAD of a backlog of hundreds of files, which holds its site's exclusive lane while the cards behind it wait. So a
  sweep downloads at most `SWEEP_FILES` (200) files of one card, the newest first; the rest is held (`_held`: `failures` rows with count 0, so `pending` is not empty and the next sweep walks on), its sources are not
  complete, the card says "N of M new files this time", and the sources are NOT stamped as read lately (`looked_at = NULL`: the next sweep -- the next start, the automatic refresh -- goes on at once, not after the hours).
  `checks.py` (`sweep_checks`). The automatic refresh that falls due within `SWEEP_GAP` (30 minutes) of a sweep (`sync._swept`, set by `enqueue`) is skipped (its next time is set ahead).
- **Settings > Auto-download** (v0.85; the pane was *Sync*, with the sync icon -- it has the cloud of the card's auto-download mark now, and *Updates* got the download arrow so the rail shows no icon twice): *Automatic refresh*
  (a select: Off, 3 hours, 6 hours, **8 hours** -- the default since v0.91, the user's wish; twelve before, an install on twelve moved once: `refresh_8_v1` --, 12 hours, Day, Week; `refresh_hours`), *Refresh at every start* (`scan_on_start`) and, on Windows only, *Run in the background when Windows starts* (`autostart`). The activity
  bar has no pill for it (the user, 2026-11-30: "I don't want / need it"). The follow switch is not here any more (Manage Accounts). The "Sync" of the user's words is "Auto-download" and "Automatic sync" is "Automatic refresh" everywhere the page
  says it: a new text must not bring the old names back.
- **Run in the background when Windows starts** (v0.85, `autostart.py`, setting `autostart`; the user's wish: Sourcerer scans and updates also behind a master password, with nothing shown): Windows only (`supported()`; `/api/state` says
  `autostart`, the page hides the row otherwise, `PUT /api/settings` answers 400). One per-user entry `HKCU\...\Run\Sourcerer` -- no administrator -- runs the standalone exe, or the venv's `pythonw.exe app.py` (what `launch.py` starts after
  its checks; a launcher would flash a console at every login), with **`--background`**: `desktop.main` starts the server and the schedulers and no window or browser (`server.HEADLESS`, `running.json` says `"background": true`), leaves
  at once when a Sourcerer already runs (`_running()` without `/api/focus`: a login must not pop a window up), and never stops by itself while the setting is on (`_idle_over`, `_staying`; `SOURCERER_DETACHED` is set, so the 15 minutes
  without a page apply when it is off). **A window that is closed while the setting is on leaves Sourcerer running** (`desktop.main` after `webview.start`: `HEADLESS`, `running.json` rewritten) -- and with the switch off it ends it, as in every program that starts with Windows (the user, 2026-11-29; **the power button
  (`#btn-quit`) is for a browser tab only, never in a window**: v0.85 showed it there while the switch was on, v0.86 has the icon beside the clock for that, *Quit Sourcerer*; without the icon the way out is the switch off and the window's X).
  An update by the installer run by hand has to wait for the program to quit (Setup waits 60 s and never forces: quit first). **Opening Sourcerer again hands over** (`server.focus` of a process with no
  window: `updater.restart()` + `_shutdown()`, the Restart button's way; the new one waits until this one stops answering and opens a window; a sync that ran is picked up by the refresh at that start -- a source that was not finished is
  read again): pywebview's GUI loop can be started once per process, so a window cannot be made later; where the restart fails the page opens in the browser. The entry follows the setting: made / removed by the switch (`autostart.apply`;
  if Windows refuses, the switch stays where it was and the page is told), written again at every start while it is on (`autostart.refresh`: the program may have moved), taken out when the setting is off, on a **Reset**
  (`security.wipe`) and by the installer's uninstall (`Sourcerer.iss`, `CurUninstallStepChanged`). Checked by `.github/checks.py` (`autostart_checks`, a fake `winreg`) and `.github/exe/smoke.py` (the standalone programs: `--background`
  serves and says so, a second one leaves, a normal start hands over) -- **never run on a real Windows login**. **macOS and Linux since v0.106** (README's plan): the entry is a file -- a launch agent `~/Library/LaunchAgents/app.sourcerer.background.plist` (`RunAtLoad`, `LimitLoadToSessionType` Aqua, no
  `KeepAlive`: Quit means quit) or `$XDG_CONFIG_HOME/autostart/sourcerer.desktop` (its `Exec` quoted and escaped twice, as the Desktop Entry spec says: `autostart._exec_line`) -- running the app's binary or the AppImage
  file itself (`$APPIMAGE`: the inner binary vanishes with its mount) with `--background`; the switch reads *when you log in* there (`autostart.when`, `/api/state`'s `autostart_when`). An app or AppImage that is deleted
  leaves its file behind (no uninstaller), which then starts nothing. **A Sourcerer without a window shows its icon in the menu bar (macOS) or the tray (Linux)**, and that icon wants the event loop of the
  process's first thread: `desktop._wait` hands the rest of the process's life to `tray.run` (AppKit's `NSStatusItem` through pyobjc, which pywebview brings, with no Dock icon -- `NSApplicationActivationPolicyAccessory`;
  Qt's `QSystemTrayIcon` from PyQt6, the Linux window's toolkit), which asks `desktop._over` (the idle check that never raises) every 30 s and returns when it says stop; where no icon can be shown (no display -- the
  `_window_problem` probe first, Qt would abort the process --, no tray, GNOME without its AppIndicator extension, GTK instead of Qt, an error) it returns False at once and the idle loop takes over. Only while
  `HEADLESS` (the window open shows the Dock / taskbar entry anyway); Windows keeps its thread-run icon (`tray.supported`). `checks.py` (`autostart_unix_checks`); `smoke.py` reads the tray line of the background start on
  every system now. **Not seen on a real desktop** -- neither the menu bar item, nor the tray, nor a login starting it.
  **The icon beside the clock** (v0.86, `tray.py`; the user: "Sourcerer should have a miniature icon in the taskbar like every other autostart program"): while Sourcerer runs without a window (`--background`) or the switch is on, so the window's
  close leaves it running (`server.tray_follow`, asked at the start in `desktop.main` and whenever the switch changes in `save_settings`), the notification area has Sourcerer's mark (`static/favicon.ico`, loaded at 32 px at least: the area scales it
  down). A click -- or *Open Sourcerer* in the right-click menu -- is `server.come_forward` (the code of `/api/focus`: a window comes forward, a process with no window hands over to a new one with a window); *Quit Sourcerer* is `_shutdown`, the power
  button's. Plain ctypes on libraries of their own (`WinDLL`, never `windll.user32`: see *Never set `argtypes`*), the message loop in a thread of its own with a hidden top-level window (a message-only window would not get the broadcast
  `TaskbarCreated`, which puts the icon back when Explorer restarts or was not ready at the login). **The icon must be deleted before the process ends** (`tray.stop()` in `_shutdown` and in `desktop.main`'s `finally`: `os._exit` leaves
  Windows a ghost in the area until the pointer passes over it). Best effort: no icon is a log line ("tray icon: ..."), never a failed start. Checked by `.github/checks.py` (`tray_checks`: made-up libraries that record the calls, the window
  procedure fed by hand) and `.github/exe/smoke.py` (the Windows runner's `--background` start must log its result without an error; it logs `tray icon: in the notification area`, so the Win32 prototypes and `NIM_ADD` work on a real
  Windows -- a taskbar that refuses the icon would be a line, not a failure). **Nobody has looked at the notification area itself** (the click, the menu, `TaskbarCreated`, the icon's removal when the process ends): if one of them does
  nothing, `sourcerer.log` and the window procedure (`_Tray._wndproc`) are where to look.
- **A Sourcerer in the background must not end for an error** (v0.88; the user's screenshot, 2026-11-29: Windows' own "Failed to execute script 'app' due to unhandled exception: unable to open database file", traceback `desktop.main` ->
  `_serve_until_idle` -> `_idle_over` -> `_staying` -> `db.get_setting` -> `db.connect`): a background Sourcerer lives in `desktop._serve_until_idle`, which asks the database every 30 s whether the switch is on, so **one
  blip of the database -- a virus scanner or OneDrive holding the file, a drive that wakes up -- ended the whole process and showed a dialog**. Now `_staying()` keeps its last answer (`_STAYING`, primed at the start while the database works;
  one warning in the log per streak), the loop catches whatever the check trips on and asks again (`log.exception` once per streak), `db.connect()` asks again up to `CONNECT_TRIES` times where the *folder is there* (`CANTOPEN` is not covered by the busy timeout;
  a folder that is gone is an answer, no wait), and the two threads that read a setting before their loop (`sync.scheduler`, `follows.start`) have it inside their `try` -- an exception there ended the thread for good and nothing was refreshed any more.
  A new loop that lives as long as the program must catch everything its body can raise. `checks.py` (`background_blip_checks`). What exactly made the user's database unreachable is not known (an install folder under OneDrive, an update over a running instance and a Userdata that was moved are the guesses).
- **A failed file in the activity log is a link**: `sync._fetch` and the give-up line pass `post` and `key` (the remote key)
  with the event; the page (`#log` click) opens the artist's gallery, asks for more pages until an item with that `key`
  is among them (`item.key`, the newest come first; at most 120 tries) and scrolls to it, where it flashes (`galReveal`); the arrow
  at the row's end opens the post on the site (`/api/open-url`); a picture the site no longer lists opens its post instead.
- **The window's title bar is the page's own bar on Windows** (`desktop._custom_frame`, `server.CUSTOM_FRAME`,
  `/api/window`, `applyFrame`): `WS_CAPTION` is taken off the form (`WS_THICKFRAME` stays, so the edges still resize) and
  the style is read back -- only then does the server say `frame: "custom"` (`server.window_state`: in `/api/state`, `/api/lock` and the
  polled `/api/sync`, so the page learns it even when `_custom_frame` finishes after the first load), and the page draws minimize / maximize /
  close at its right edge. If anything fails the native bar stays and nothing is doubled; what follows the style change (fit to the screen,
  maximized bounds) fails on its own and never flips `CUSTOM_FRAME` back. macOS and Linux keep their native bars, and none of this runs there.
  **The bar is pywebview's drag region; the docking is ours**: pywebview moves the window while the bar is dragged (a `SetWindowPos` per mouse
  move, driven from the page: `.pywebview-drag-region` on `DRAG_ZONE`, `DRAG_REGION_DIRECT_TARGET_ONLY`, `pywebview>=6.1`). That never enters Windows'
  move loop, so Windows does not dock -- and a maximized window was displaced instead of restored. What Windows does at the screen's edge is done from the
  pointer's place when the button is let go (`POST /api/window {action: "drop"}` 120 ms after `mouseup`; `server.drop` -> `snap_zone`, `snap_to`): the
  side (2 px) takes half of the work area of that monitor, a corner (80 px) a quarter, the top maximizes (an edge with another monitor beyond it is no
  edge); a window its minimum size makes wider than half is moved back by what it overflows. `SNAP` holds the rect it was given and the one it had before;
  `_snapped()` is "still exactly there" (any resize or move ends the dock). **A press on a docked or maximized window is held back** (the capture handler
  stops it) until the pointer has moved 4 px; then `tearoff` gives the window its normal size under the pointer (`server.tear_off`) and the page hands
  pywebview a synthetic `mousedown` at the pointer's place in the restored window (`arm`): pywebview binds its drag at `mousedown`, so it may see the press
  only once the right window exists. **v0.60 gave the press to the system's own move loop instead** (`PostMessage(WM_NCLBUTTONDOWN, HTCAPTION)`): it
  moved the window on the CI runner and not at all on the user's desktop (the cause was not found), so nothing here depends on it any more.
  **`.github/window_test.py` is the check** (a Windows runner, the real mouse through `mouse_event`, the page read through `SOURCERER_DEBUG_PORT` -- pywebview's
  `REMOTE_DEBUGGING_PORT`; `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` opened no port there): moves, docks left / right / top / corner, pulls out of a dock and
  of a maximized window, double-click, a drag under a modal dialog. **A test presses the brand mark or a spot the page names as empty**: at x=200 and
  x=400 the bar is the view switch, and a press on a button is no drag (the first version "failed" its pull-outs there).
  **A modal `<dialog>` makes the whole page inert**: a press on the bar reaches the dialog's backdrop (`event.target` is the dialog) and its window
  buttons cannot be clicked -- the page's `mousedown` handler (capture, `barHit`) therefore hit-tests the bar by geometry and passes a press on a
  *backdrop* (not on the dialog's box, which may reach into the bar's rows) to the bar. **The lock screen and the update overlay start below the bar**
  (`html.frameless .overlay { top: var(--bar-h) }`, `html.locked` hides the page's own buttons) and `/api/window` is in `server._OPEN`: a locked
  window could neither be moved nor closed. **A window without WS_CAPTION maximizes over the whole monitor, taskbar included** (the user saw
  it): `server.keep_taskbar` gives the form `MaximizedBounds` -- the monitor's work area as an offset from the monitor, found through user32 with
  the handle kept from the window's own thread (`server.HWND`; `native.Handle` on a server thread may be refused). It belongs to *one* monitor, so
  `server.follow_monitor` works it out again when the window arrives on another monitor (`LocationChanged`, one `MonitorFromWindow` per event) and
  when a move or resize begins (`ResizeBegin`): Win+Up, a drag to the top edge and the system menu do not pass through the page's button.
  **`server.fit_to_screen`**: the window is made 1280x860 and centred, and on a 1366x768 screen (or 1080p at 150 %) its top -- the bar -- started
  above the screen, out of reach; it is pulled back into the work area of its monitor. Every window Win32 prototype lives in `server._win32()` (one
  function with two argtypes keeps whoever set it last; the file times in `sync._kernel32` have a `WinDLL` of their own). The page keeps the maximize icon right by asking `/api/window {action: "state"}` after a
  `resize`. A viewer (`#gal-view`) is inside the gallery area, below the bar: it never covers it.
- **Bringing the window forward must not touch its state** (`server._forward`, `/api/focus`, a second start): pywebview's `restore()` sets
  the state to Normal on Windows (WinForms) and Qt -- a maximized window shrank at every second start -- and Qt's `on_top` flip
  (`setWindowFlags` + `show`) re-creates the native window (a new X11 window id, the manager may place it anew; reproduced under openbox).
  Windows restores only a minimized window (`ShowWindow(SW_RESTORE)`: maximized again if it was) and keeps the `on_top` flip, the only way past
  its focus-stealing guard; Qt does it through a `QObject` with a slot that lives in the GUI thread (`_qt_forwarder`: only slots can be invoked from
  a server thread, and `activateWindow` is none), GTK and Cocoa through `restore()` + `show()`.
- **Keys act on the open artist** (`S.brArtist`, `artistAct`): there is no card selection any
  more -- the cards' keys once did nothing in Browse, which was the "shortcuts don't work".
  Up/Down/Home/End pick the previous or next artist (the gallery opens 250 ms after the last key),
  Ctrl+wheel and Ctrl +/-/0 size the *pictures*. A picture open has its own keys, in a capture
  listener ahead of the page's: arrows, `D` download, `O` open post, `Esc`. A key that a
  browser reserves (Ctrl+N opens a window in a plain browser) has a plain twin (`N`).
- **The site's mark is the only label on a tile** -- in "All artists" the artist's name sits beside it
  (`.gal-name`, cut with an ellipsis): `siteLogo(label)`, no pill, nothing else; a site without a mark
  shows its name. The artist's picture stands beside the title in Browse's head (`#gal-avatar`,
  `renderBrowseHead`, replaced only when its markup changed). **A picture in the library wears the download button itself, green**
  (`.gal-dl.saved`, `--fill-ok`: the same circle in the same corner, always there, white arrow -- not a tick; the grey button that
  turns blue under the pointer is what an unsaved one shows), and the viewer's Download turns into a green *Downloaded* with the
  same arrow. **Saved means the file is still there** (`_Gallery._there`: its path exists, or -- a byte-identical duplicate that
  was not kept -- the file it duplicates does), so a file the user deletes loses its green button; the library changes behind
  the page's back (a sync saves pictures, the file manager deletes them), so `galSavedRefresh` asks `/api/gallery/saved`
  (`_Gallery.refresh_saved`: asks the library again, answers only the items whose state changed, asks no site) when the window
  gets the focus, when a sync ended, every 20 s while the page is shown and when a gallery comes back from aside --
  which is why a finished sync no longer throws the galleries aside away. `sync._record` keeps a files row's place but points
  it at the new file when the old one is gone (deleted and downloaded again, maybe under another name). A chip
  has no hover circle (`.chip.logo:hover` keeps its background transparent).
  Manage Accounts rows wear the same mark with the status dot on its corner (`accMark`).
- **`.spin` is the ring that circles; only `.logo-hero.spin` bobs.** A global `.spin` rule meant
  for the update overlay's logo made every site spinner hop. On a chip the state sits on the
  logo (a dot in its corner, a ring round it), so it never changes size.
- **The server listens on 127.0.0.1 only.** Nothing here is for other machines.
  And only Sourcerer's own page may change anything (`server._same_origin`):
  any web page in the user's browser can POST a form to 127.0.0.1, so a
  POST with a foreign Origin or Host is refused. A *foreign Host* is refused for a GET too
  (DNS rebinding): `/api/state` holds every account the user follows. Requests without an Origin
  (launch.py's `/api/focus`) pass.
- **Every protection is a guard, a switch in Settings > Speed & safety, and every guard is OFF by default** (v0.91, the user, 2026-11-30: "remove every hidden safety guard and put them only in the settings, so I decide how far I can push Sourcerer and
  set the safety up anew from there"; this replaces the earlier "the default stays on" for the daily limits). `net.GUARDS` is the list (key, label, hint; the page draws it from `/api/state`'s `speed.guards`, the text is not written twice) and `net.guard(key)` the question
  -- `day_limits` (its own setting, as before), the rest in the setting `guards` (a JSON list of the keys that are ON, outside `config.DEFAULTS`; `PUT /api/speed` with `{"guards": {key: bool}}` or `{"guards_all": bool}`):
  **`rests`** (a 429, a bot check, a 409, X's lock, a Retry-After over `CAP`; pixiv never retried after a 429), **`refusals`** (three refused pages / eight refused files), **`windows`** (a site's announced rate-limit window: `announce`'s rest, `window_wait`, gallery-dl's
  `ratelimit: abort`, which becomes gallery-dl's own `wait`), **`down`** (`gateway`, the 502 / 504 breaker), **`careful`** (`_unfriendly` / `_calm`: the careful lane after a word), **`lane`** (a login's own lane in `_Polite`: one at a time, `LOGIN_PACE`, `JITTER`, the reading
  breaks, `TOKEN_PACE`; off, a login's pages go at the `pace` slider, its files at `files`, as many at once as the level says, with no jitter), **`hosts`** (`net.HOSTS`, `_own`), **`gdl_sleep`** (gallery-dl's `sleep-request`, zero in `_gdl._config`), **`chunks`** (`sync._cap`: `MAX_NEW`),
  **`sweep`** (`SWEEP_FILES`), **`follow_gap`** (`FOLLOWS_HOURS`), **`reuse`** (a snapshot that is young enough stands in for the live look of an artist you open: `gallery.fresh_for`, the one place it is asked), **`offline_all`** (All artists reads a login site live: `gallery._Source.seed`). **A rest is classified by what it says** (`net._pause_guard(why)`): `pause()` stores nothing and returns False when its guard is off (one log line
  per site and ten minutes: "no rest, the guard ... is off"), `stop()` is `pause` then `SlowDown` for the request that met it (every source module's rest goes through it, so a card never says "it rests" when nothing does), and **`_rest()` forgets a stored rest whose guard is off** (a switch turned off while it ran, or a rest begun before the guards were switches). What stays whatever
  the guards say: what is not a protection -- the honest User-Agent, the plain TLS handshake, the failure handling (`GIVE_UP`, `SKIP_LIMIT`, `OFFLINE_AFTER`), the one-gallery-dl-per-site lock, `WORKERS` -- and a request a site refuses still fails. **A new protection is a new guard**
  (an entry in `GUARDS`, its code asking `net.guard`, a line in `guard_checks`), never a hidden constant. The pace slider goes down to 0 now (a guard off and the slider at 0 is no gap at all). **Not seen against a real site**: nothing was measured with the guards off -- that is what the user tests now.
  `checks.py` runs with every guard ON (the harness switches them on after `db.init()`, as the program behaved before) and `guard_checks` looks at each on and off. The migration `guards_v1` turns the daily limits off once for an install that had them on by default.
- **Be gentle with sites; it is what keeps users unblocked.** Every request
  goes through `net.py`: an honest User-Agent, at most the speed row's `per_host`
  requests per site at once and its `pause` between them (*One speed choice*,
  below), Retry-After honoured; `HOSTS` makes a site stricter than the speed
  chosen, `STOP_HOSTS` stops a source at the first 429
  instead of retrying (pixiv's terms). Never pretend to be a browser on a
  public API (what somebody *looks at* is asked for a browser's way, below), never
  bypass `_Polite`, and give a login site gentler defaults
  than a public API -- there an account can be locked. The exceptions are
  deliberate: gallery-dl keeps its own browser emulation for X (a logged-in
  web session), and a forum's Cloudflare pass is sent with the login
  window's own User-Agent, which it is bound to.
- **Refresh works on up to `WORKERS` (3) cards at once -- on different sites** (`sync._pick`, `_spawn`, `_running`,
  `_cancels`; the page's `S.sync.active`): a card never starts while another running one shares an *exclusive* site
  (`sync._exclusive`: a cookie login's, or one gallery-dl reads -- `GDL_KINDS` -- whose lock would turn a second listing
  away -- **but only for the sources a sweep would read**: a sweep's card whose source it would leave alone, read less than 12 h ago (`_cooling`), asks nothing there and does not wait for the site (`_pick`, v0.85; 25 cards
  sat behind one forum download to learn in a millisecond that there was nothing to do; a card asked for by name always waits) -- so an X artist's long download no longer holds pixiv up and nobody reads one account's site twice at once; the
  other sites' lanes (`net`) pace whoever comes. A card just picked counts as running (`_starting`) before its sync begins,
  or two workers would both take pixiv. Cancel is per card (`_cancels[artist_id]`, `_cancelled(cur)`); "Cancel" in the
  activity bar cancels every running card and drops the queue (`sync.cancel_all`). The queue is taken in order, except that the card Browse just opened goes first
  (`/api/sync/focus` from `browseOpen`; its sites' pauses are the short `FOCUS_GAP`) and a card whose *careful*-login site
  is still cooling from the last card yields to the first of the next `PICK_FROM` whose sites are not (so 100 pixiv cards
  no longer hold the Bluesky ones up).
  A card's sources on different sites are read side by side (`_sync_artist.look_site`; the ones on one site one after the
  other); a look stops at the first page whose oldest post is in the library (`_glance`: an up-to-date card is one request per
  source -- 2 s for three sources, it was a minute). **Only a cookie login is spaced out between artists**
  (`accounts.careful`: pixiv, X, Patreon, pixivFanbox, Fantia, forums; the speed row's `gap`, `sync.next_card()`; `net.HOSTS` keeps the touchy hosts
  lower): a token or key (Bluesky, Mastodon, Misskey, boorus) is an API
  client with published limits and only gets `net.TOKEN_PACE` between requests, no reading breaks, no gap between cards
  (`net._carries_login` says `True` / `"token"` / `False`; the token lane has its own key in `_hosts`). Galleries use
  the same test.
- **A logged-in account is what gets banned, so a login has its own lane**
  (`net._Polite`, `login=True`, cookie logins only): one request at a time, `LOGIN_PACE` after
  the previous one *ended* (a slow download must not let the next request
  follow at once), every gap times a random `JITTER`, a `READ_BREAK` every
  `READ_EVERY` requests, a daily `BUDGETS` count per site. Regular timing
  is what bot detection looks for -- never make a gap fixed again.
- **One speed choice, not five** (`net.PROFILES`, `net.profile()`; Settings > **Speed & safety**: Careful / **Normal, the default** / Fast; the setting `speed`):
  Settings had parallel downloads, connections per site, the pause between requests, the gap between artists on a cookie login and (v0.61) the pace of its
  files -- five rows in two panes, and nobody could say what they added up to (the user, 2026-11-03: make them "more uniform and easier to understand").
  Each level is one row of the table -- `parallel`, `per_host`, `pause`, `gap` (`sync.next_card`), `files` / `every` / `rest`, `look`, `preview`, `browse` --
  and **nothing else reads a speed out of Settings**; the page says what the chosen level does in words from the numbers the server runs by (`/api/state`'s
  `speeds`, `speedSays`), so the text cannot drift from the table. **'normal' is what the settings were** (the user's own, 2026-10-23: 24 at once, 32 per site, 0.1 s,
  a gap of 3-15 s; files 1.0-1.6 s) **plus the pictures as a browser takes them**; 'careful' is v0.33's (8, 4, 0.25 s, 15-60 s, a file every 2-3 s with a rest);
  'fast' goes further (48, no pause, 1-6 s, 0.5-0.8 s with no rest). `db.init` maps what was chosen on purpose (`speed_v1`: the gap's word, else the files' word, else
  numbers as low as 'careful') and drops the five keys. **What no level changes**: lists, pages and API requests of a login keep `LOGIN_PACE` and the reading rests
  -- those are what an account is flagged for, a file is a file --, the daily `BUDGETS`, the pauses, and `net.HOSTS` (a touchy host keeps its own lower limit).
  **A site that said a word** (a counted refusal, any `pause()`: `_unfriendly` keeps its stamp for every site) **is read carefully for `FRIENDLY_REST` whatever is
  chosen** (`_calm`); the quiet *forum* lane of v0.59 (`_fast`) stays the forums' and 'careful' keeps what it earned. **A file download** (`net.download` ->
  `_Polite(bulk=True)`) goes at the row's `files` (`net._rhythm`); **a request somebody waits for** (`first`, `net.interactive()`: a gallery opened, a click) on a
  login lane goes `look` seconds apart at most and half of it at least (v0.61: 1.0 s on pixiv whatever was chosen: 'normal' halves it). **The pictures somebody
  looks at** -- the grid, the Artists overview, avatars: `fetch_picture` without `first`; the large view keeps its lane -- use the row's `preview` from a host that
  carries no login (the preview lane) and `browse` from a site that wants the login (`_Polite(browse=True)`: a lane of its own, a fifth element of the `_hosts` key,
  counted in the day's budget and stopped by a pause like any request): 'normal' and 'fast' take **six at once and no pause, the way a browser asks for a page of them**
  (it opens six connections to a site and asks for everything at once; at 4 at once and 0.08 s apart -- v0.60 -- a page of sixty took 7 s, from a login at 3 and 0.3 s
  24 s, and on the careful lane one picture per 2-3 s, minutes); the host's own limits still hold (`HOSTS`: pixivFanbox's file host is two at 0.6 s). The user's report that
  started it: a sync's bar read "Downloading 123 / 424 ... 15 KB/s" -- a file every 2-3 s and a rest of 15-60 s every 20-40 files on a forum's, pixivFanbox's or Fantia's lane.
  Checked by `.github/checks.py` against made-up hosts with the seconds shrunk, **not measured against a real site**; what 'fast' risks is an account, not a page.
  **Sliders under the levels** (v0.63; `net.KNOBS`, `net.speed_state`, `PUT /api/speed`, setting `speed_tune`): the user wanted every important value adjustable, a notice
  that it runs at their own risk, and the daily limits too. A level stays one row of `PROFILES`; what a slider moved is kept apart (`speed_tune`, knob -> number) and laid
  over the row (`_row`; `profile()` is the level's own dict while nothing was moved, so `net.profile() is net.PROFILES["normal"]` still holds then), and a click on a level
  takes the sliders back -- **not the daily limits** (`limit_<site>` / `limit_other`, `net.day_limit`; the defaults are `BUDGETS` / `BUDGET`: they are not part of a level).
  The page draws every slider from `KNOBS` (label, range, step, where it turns risky: `safe` = no riskier than Normal, `danger` = riskier than any level offers, `zero`)
  and colours it 0/1/2 (`knobRisk`; the pill reads Low / Raised / High, so Fast reads "raised"): the page holds no number of its own. The notice "At your own risk" is a plain
  banner at the top of the pane, no dialog (the no-warning-boxes rule). `pace` (seconds between two pages, lists and API calls with a login) is a row key now
  (`LOGIN_PACE` in every level); **a site that said a word is still read at the careful lane whatever the sliders say** (`_rhythm`: never faster than `LOGIN_PACE`), and a touchy
  host (`HOSTS`) keeps its own limit. The server checks, clamps and puts every value on its step (`clean_tune`); one equal to its level's own is no change. **`PUT /api/speed` checks the whole call before it writes anything** (v0.100: a slider that is no number answers 400 -- it used to reset the slider silently -- and the guards of a refused call are not saved half-way), a gap's "at most" below its "at least" is raised to it where the page sees it (`clean_tune`; `_row` used to raise it unseen), the page drops an older save's answer that comes after a newer one (`tuneSeq`), a files slider the user moved rules a quiet forum too (`_rhythm`), and `/api/state` carries the fixed tables (`knobs`, `groups`, `levels`) only when asked with `?speed=full` -- the page asks once (`load`), `/api/settings` and `/api/speed` always carry them. `every` is `(n, 2n)`
  and `rest` `(r, 4r)`: Normal's rest of 6-20 s is 6-24 s only once the rest slider was touched (an untouched knob keeps the level's exact pair). The page's reading breaks for
  pages (`READ_EVERY`, `READ_BREAK`) are no slider -- they are what accounts are flagged for. Checked by `.github/checks.py` (`tune_checks`) and in Chromium against the real server.
- **Files with a login go several at once** (v0.69; `PROFILES["login_files"]`, `net._Polite` bulk lane; supersedes the `files` numbers above): "I download at ~500 KB/s,
  Firefox would be faster" was measured, not guessed -- a made-up CDN on loopback, the real `sync._fetch` and lanes: **a host with no login 28 files/s (54 MB/s), a host
  with a login 1.5 files/s (3 MB/s)** -- the login lane let one file at a time through, a gap (`files`) after the END of each, so the gap was the whole speed: 0.65 s
  per file = ~500 KB/s for 330 KB pictures (forums, pixivFanbox, Fantia; pixiv / X / Patreon files come from hosts with no login and were never held by it). A file is a file,
  not a page or a list (what an account is flagged for), so the bulk lane (its own `_hosts` key element) now takes `login_files` at once -- careful 1, **normal 4**
  (2 until v0.70), **fast 6** (a browser opens six) -- a new one *started* `files` seconds after the last START (careful 2.0, **normal 0.2** (0.6 until v0.70), fast 0.1; the end-based gap stays where the lane is one at
  a time: pages, lists, careful). Unchanged: `HOSTS` (a touchy host keeps its own lower limit), a site that said a word (`_calm`: one file at a time, `LOGIN_PACE`), the
  daily `BUDGETS` (they count these requests too, so a fast level reaches a forum's 3000 sooner), pages / lists / API calls. Two sliders under Speed & safety ("Files at once",
  "A new file starts every"); on Fast the loopback run went from 1.5 to 7.6 files/s. Checked by `.github/checks.py` (`speed_checks`); the real sites' answer is not known.
  **v0.69 fixed Fast and left Normal where it was** (the user, 2026-11-24: "XenForo downloads are still slow, 200-500 KB/s"): it was measured on Fast only, and on Normal
  the start gap of 0.6 s (times `JITTER`, mean 0.78 s) allows 1.3 files a second whatever is at once -- the second slot never had a file to take. **Measured again** (loopback forum,
  330 KB files, the real lanes, `.github/measure_speed.py files normal`: `net.download` in 24 workers, real seconds): Normal **1.0 files/s = 334 KB/s whether the forum answers after
  0.15 s or 0.6 s** (the gap is the speed, not the forum), Fast 7.5 files/s. The rule for any number in this table: **measure the level that is the default** (`python3 .github/measure_speed.py files normal`, and `forum normal` for an attachment browser), with the real lanes, before
  saying it is faster. v0.71: Normal 4 at once and a start every 0.2 s = 3.85 files/s = 1270 KB/s (2 MB files: 7.5 MB/s), reading breaks every 150-300 files (a 6-20 s rest every 40-80 files
  at 4 files a second was a rest every 15 s and a quarter of the speed), and a lane's first rest is drawn from the level's own `every` (it came after 20-40 files whatever the level said).
  The sliders' `safe` / `danger` marks follow the table (`KNOBS`). pixivFanbox's and Fantia's file hosts keep their own two at once and 0.6 s (`HOSTS`) **and rest after as many files as take
  the same time** (`_Polite.__enter__` scales `every` by the level's pace over the host's: 50-100 files, as 40-80 were at 1.3 files a second), a site that said a word is still
  read one file at a time (`_calm`). The daily `BUDGETS` count files too, so a forum's 3000 are reached in minutes at this speed instead of an hour: the day's *number* of files is the same, the cap is not new.
- **A stopped sync is carried on by the next one** (v0.69; `sync._sync_artist`, `_fetch`, `net.clean_parts`, `_auto_due`): the user asked whether closing the window or losing the
  connection mid-download is picked up again. Files are saved one by one (a `.part` file renamed when whole, its row written after), so what was saved stays; what
  was not is found by the next sync -- **unless the source was `complete`**, whose early stop at the first page with a known post skips older posts that were never
  saved (a backlog stopped half way: the newest are known, the oldest are not). So a source that has something to download is set `complete = 0` when the download
  begins and set back only when the sync went all the way without a failure or a Cancel (the rule the code always said, `Complete only after a sync went all the way`, but
  never enforced for a source that was complete already). **A connection that drops is not the file's fault** (`ConnectionError`, `Timeout`, a body cut off --
  `ChunkedEncodingError`): not counted towards `GIVE_UP`, logged once, and `OFFLINE_AFTER` (4) in a row with none coming through in between leave the rest of the sync untried
  ("The connection is down ... waits for the next sync") instead of 48 workers asking for hours. `_stream` compares the bytes with `Content-Length` (no compression): a
  cut-off picture is an error, never a kept file. A `.part` older than an hour in a card's folder is removed when it downloads (`net.clean_parts`). The automatic refresh is
  `_auto_due` (Settings > Auto-download not off and its time come, kept in `next_auto`, so also after Sourcerer was closed for days): it queues the cards with auto-download that are
  not only listed (`enqueue(auto=True)`), turning auto-download on takes a listed card in, and a sweep still leaves a source alone that was read within the hours (`_cooling`): "every 6 hours" is the sweep,
  not a promise to read every source that often. Checked by `.github/checks.py` (`resume_checks`: a made-up site whose connection drops, then comes back).
- **A long walk goes on where it stopped, by the site's own cursor** (v0.106, `sources.Page`, `sync._Frontier`, `_resume_at`, column `sources.resume`; the README's plan): a source that is
  not complete has no early stop, so a first sync of thousands of posts that stopped half way (the window closed, Cancel, the connection, `MAX_PAGES`, a site's cap) read every page
  from the top again at the next sync -- and one past `MAX_PAGES` never got further. A site that pages by a cursor yields `Page`s (`after`: what `pages(url, after=...)` takes;
  Mastodon `max_id`, Misskey `untilId`, Bluesky `cursor`, a booru's lowest id); `_Frontier` keeps `<kind>:<cursor>` behind the last page **whose new files all settled** (saved, a duplicate,
  adopted, given up on) with every page before it -- written as the downloads settle, so a process that dies leaves it; a file that failed, was held (`_hold_rest`, a cap) or never came
  stops it at its page, so **nothing listed but not saved is ever jumped over**. The next download reads from the top to the first page with a known post (what came since), then from the
  cursor; the pages above the jump write no cursor (it would go back). Cleared when the source becomes complete, and wherever a full walk is wanted (`complete = 0` for a new login,
  a PoiPiku password, a dearer pixivFanbox plan: `resume = NULL` with it). A cursor of another kind is not used (a server learned to be a Misskey). Not for a refresh (`_glance`) or *Put
  files in upload order* (it needs every page), and gallery-dl's listings (X, forums, Patreon, PoiPiku, Fantia, Instagram, pixivFanbox's fallback) and pixiv have none. With numbered names
  the files go oldest first, so the cursor only moves once the top has settled: little is kept of a run cut short there. `checks.py` (`walk_resume_checks`).
- **A site that objects rests, all of it** (`net.pause`, saved in the
  setting `paused`): a 429 on a login, a bot check, three refused logins,
  X's ratelimit or lock (gallery-dl `ratelimit: abort`, `_run`). A site is
  every host one company runs (`_SITES`): a stop from pixiv's API stops
  i.pximg.net too. Never retry into a 429 on a login -- that is how
  accounts get flagged; pause and let the next sync carry on. **A rest the day's budget began ends when the limit has room again** (v0.77, `net._rest`, `BUDGET_REST`): the rest was stored
  with the limit of that moment ("today's 3000 requests are done", until tomorrow), so a user who raised the limit (Settings > Speed & safety > Daily limits; the one for forums is
  *Forums and other sites with a login*, 3000) still read "Works, but the site rests until 02:26 tomorrow" in Manage Accounts and no thumbnail loaded in the gallery. `paused()` and
  `pauses()` compare today's count with the limit as it is now -- only for a rest that says the budget's words, and only for today's count (one begun yesterday runs out by itself, as
  drawn); `checks.py` (`budget_checks`). Downloads spend the same budget as Browse's pictures (3000 forum requests are minutes at Normal), so a site whose day went to downloads shows no
  thumbnail until the limit is raised or tomorrow -- **until v0.86**: downloads now stop at 85 % and keep the rest for Browse (see *A site whose server is down*).
- **Manage Accounts draws the day's count as a bar per login** (v0.78, `accUsageBar` / `paintUsage` in app.js, `server.get_accounts`, `net.usage`): a bar under the state text with
  "N of M requests today" -- the accent while there is room, orange from 80 %, red with "N of M · limit reached" once the limit is spent -- and the tooltip says where the limit
  is set (Settings > Speed & safety > Daily limits) and the three kinds of request asked most. **M is `net.day_limit(site)` as it is set NOW** (not the default, not what a rest was stored with),
  so the bar follows the sliders. **Only a login whose requests `net.spend` counts gets a bar** (`usage` in the row, from `get_accounts`): every cookie login (pixiv, X, Patreon, pixivFanbox, Fantia,
  PoiPiku, a forum -- its own count against the "Forums and other sites" limit) and a booru whose key goes in the parameters (`booru.counted`: Gelbooru's engine; Danbooru and e621 send a Basic header, a token
  lane that is paced but not counted), never Bluesky, Mastodon, Misskey -- a bar at 0 for ever would say "no requests", which is false. **The row's markup carries no numbers**: `paintUsage` writes
  width, text, tone and tooltip in place after every `drawAccounts`, and the dialog asks `/api/accounts` every 3 s while it is open (`accPoll`, quiet on an error, ends with the dialog), so the syncs
  behind it show without redrawing a row (a redraw swallows a click on Check / Log out -- the activity bar's lesson). The state text must not carry the count again. **The count is what the account itself asks, not the pictures** (the user's "I changed from one X artist to another and it went from 215 to 218, but all pictures loaded": an artist opened on X is UserByScreenName + UserPhotoTimeline + UserVideoTimeline = 3 requests; the pictures come from `pbs.twimg.com`, which carries no login and is not counted): the bar's tooltip says so. Checked by `.github/checks.py`
  (`meter_checks`) and in Chromium (light, dark, a narrow window; a raised limit seen by the open dialog without a redraw).
- **The daily limits have a switch, and off means off** (v0.86, setting `day_limits`, the first of the safety guards since v0.91 (Settings > Speed & safety); the user, 2026-11-29: a forum's 3000 raised to 6k and then 8k, "if there is no need for a request
  limit I do not want one in Sourcerer either" -- no site tells a person browsing by hand that a day's limit is reached): the limits were never a figure of the sites', only Sourcerer's own caution against a lock on the account, so
  the user may drop them. `net.day_limit(site)` is **0 when the switch is off, and every caller reads 0 as "never"**, not as "nothing allowed" (`spend` never rests a site for the budget, `_keep_for_browse` keeps no share for Browse,
  `_room_again` ends a rest the budget began at once, `usage` says `budget: 0`, the tally line says no limit); **counting goes on** (the bar in Manage Accounts becomes "N requests today" with no bar, `.acc-usage.open`, the tooltip says
  why). The sliders keep their values while it is off (dimmed and disabled; `speed_tune` is untouched) and the risk pill reads *high*; switching on again lets the count that went on decide at the next request, so a site that
  counted 5000 rests at once. **What stays whatever the switch says** (they are the sites' own words, not ours): a 429 or a bot check or three refused logins (`pause`), X's announced windows (`announce`, `window_wait`), the 502
  circuit breaker (`gateway`), the pacing and the reading breaks of a login's lane, and `HOSTS`. **Since v0.91 the default is off like every guard's** (see *Every protection is a guard*). `checks.py` (`no_limit_checks`),
  in Chromium (both themes: the switch, the dimmed sliders, the bar's two shapes, back on).
- **One gallery-dl reads per site at a time** (`_gdl._busy`): a gallery and
  a sync listing X at once looked like two clients on one session. The lock
  is held while a page is read, never while a caller keeps a listing
  suspended -- a gallery does, between pages, and two X accounts on one
  card (or a sync during an open gallery) deadlocked on it. It waits
  `WAIT_INFO` seconds, then raises `SlowDown` ("busy"), which is a yellow
  dot and no pause.
- **pixiv skips what is saved, but not unfinished works** (`SKIPS_KNOWN`,
  `sync._sync_artist`): a chunk of works whose first pages are all saved is
  not even listed. A work with a page that failed, was not tried (cancel,
  pause, MAX_NEW cut) or is still being retried (`failures`, count below
  `GIVE_UP`) is taken out of that set, or its missing page would be lost for
  good; one given up on is put in, or it would be listed on every sync.
- **X reads at half the scan gap while somebody waits** (`x.OPEN_SLEEP`, chosen by `net.waiting()`
  when the listing starts): an artist's gallery needs two or three requests before the first page
  and ten seconds of 2-4 s gaps was the slowest thing in Browse. "All artists" and every sync keep
  `2.0-4.0`; the gap stays random.
- **X's "locked" is gallery-dl's exact "Account temporarily locked".** A
  plain `"locked" in text` also matched "<artist> blocked your account" and
  paused X for a day for every card.
- **A refused Mastodon token is sent once** (`mastodon._dead`): net counts a
  login's 401s, three rest the whole server, and the visitor fallback made
  every request send the dead token first. A new login is another token.
- **An artist on a Mastodon server one has no account on is read through one's own** (v0.106, `mastodon.pages` -> `_pages_via`, `_through`, `_read`; README's plan): a server that shows its
  accounts to its own users only answers a visitor 401, and the card said "log in to that server". With a Mastodon login elsewhere (`_mine`, not when the artist's own server has a login), its
  server is asked for its copy of the account (`_their_id`: `accounts/lookup` with `user@host`, else a resolving search) and of its statuses -- **what that server knows**, which is what reached
  it, not always the whole history (said once a run in the log). The artist's own original (`remote_url`) is fetched first, and **a file keeps the key the artist's own server gives it** (Mastodon
  writes the media id into the address in groups of three digits, `_PARTITION`), so the files are not fetched again the day that server answers; an address with no id (another software) is
  keyed `via:<the login server's id>`. The walk's cursor is `via:<id>` and is only used by such a walk. `profile` goes the same way. `checks.py` (`mastodon_via_checks`); **not seen against a real
  server that refuses visitors**.
- **Browse is the gallery, and the window** (`#browse`; there is no Cards view): the
  artists left, one artist's posts -- or "All artists", one timeline over every card
  (`gallery.open_gallery(None)`) -- right. The filter is **by site** (`G.hidden`, a label
  like "Pixiv"; kept across artists in localStorage) and **only hides** (kept across artists, so an artist whose only site is switched off is empty: the page says "X is switched off -- click its mark above to show it" -- the user, 2026-11-30, took the bare "Every site is switched off" for "the site is not reachable"): the server asks every
  source whatever the filter says (it once skipped switched-off ones, and showing one again
  meant opening the gallery again -- a request storm on every click). *Download selected
  source(s)* is `/api/sync` with `sources` (only when some are off) and `mode: "download"`:
  `sync.enqueue(only=...)` asks just those sources of that card. Every item says its artist
  (`artist_id`): a download goes to *its* card's folder with *its* dedupe rules, in "All
  artists" too.
- **A gallery that is left stays aside** (`GS`, `galStash`, `galResume`; the server's `IDLE`
  and `MAX_GALLERIES` are sized for it): switching artist does not close the gallery -- it keeps
  loading on the server and its posts stay in the page, so picking the artist again shows them
  where they were (scroll too), with one `/api/gallery/state` and no request to any site. Up to
  `GS_KEEP` (6) for `GS_AGE` (15 min); after that, or after a sync ended (`stale`), or after
  the card was edited or deleted, it is dropped and opens again from its snapshots. **A `more`
  or download that answers after its gallery was left must still be stored in it** (the server
  never hands the items out twice) -- only the drawing is skipped (`g !== G`). The picture
  cache is per gallery id, which is why reopening a gallery refetched every proxied thumbnail. **A login made, renewed or removed closes the galleries that read a source of its site** (v0.91, `gallery.close_for_login`,
  called by `server._login_changed`; the user: Patreon logged in again, the artist opened, and the chip still said "refused access (403)" -- a gallery kept aside holds the old login's error for its fifteen minutes): the page opens it again from
  the snapshots at the next look (the 410 of `galPoll`), and the *open* gallery -- nobody polls it -- is opened afresh when Manage Accounts closes while one of its chips shows an error. `checks.py` (`login_gallery_checks`).
- **A gallery-dl listing of a source past the window is parked** (`_Source.fill`: `SERIAL` kinds in All artists once `enough()`):
  a suspended process stays alive (about 40 MB, still asking the site), a few hundred follows left that many. *Load older posts* reopens
  it and passes over `skip` pages. The pool's queue is a priority queue: an artist's own gallery goes before All artists' sources.
- **The gallery asks its sources at the same time** (`gallery._Source`, on
  `POOL` daemon threads shared by all galleries, each source in its own polite
  lane; a site gallery-dl reads -- `SERIAL`: X, forums -- and every login's
  site is asked one source at a time, the one asked longest ago first, or the
  first cards would starve the rest and sit in pool threads; "All artists" used to
  space a login site's next *card* (`CARD_GAP`, much shorter than sync's
  `sync.next_card()`: somebody is looking) -- since v0.43 its login sources are `offline`
  (snapshots only) and never reach that code, which only an artist opened on its own could use (it has no `spaced`); a fill that
  was queued when its gallery closed or its site went off does not run): the first page leaves once
  something can be shown and `SLOW` seconds have gone for the rest, later pages
  wait `SLOW_LATER` -- a slow source (X through gallery-dl, a forum) comes with
  a later page instead of holding the fast ones up. A source whose waiting
  items run below `AHEAD` gets its next page in the background, one page ahead
  and no further, only while the gallery is open. A download asked for in the
  gallery runs inside `net.interactive()`: ahead of what waits in the site's
  lane and without the login lane's reading break (the gaps between requests
  stay). Small pictures from a host with no login use the speed row's `preview`
  lane and those from a site that wants the login its `browse` lane (*One speed
  choice*); originals and anything else with a login keep `HOSTS` and the login lane.
  A login lane's first request of such a download or page goes at the row's `look`
  pace instead of the 2-3 s of a sync; an artist's gallery (not "All artists") runs its listings in
  `net.interactive()` too -- somebody is waiting for them.
- **Browse opens from snapshots and checks the site meanwhile**
  (`gallery._Source.seed`, `_Gallery.start_checks`). A source with a snapshot
  puts its posts in the buffer at once (`FAST` grace instead of `SLOW`: the first
  screen is there in milliseconds), and `open_gallery` already starts its live
  first page -- and `more()` and `status()` start those that could not begin
  (their site's lane was busy: X, forums, login sites are asked one source at a time; seeded
  or not), or the spinner would run for ever. `loading` means "the first page is still to
  come" -- a later page in flight is not loading. The page shows **a spinner per site chip while `loading`**, a green
  dot once `checked`, orange on an error, and polls `/api/gallery/state` (no site is
  asked) while any source loads. What the live page has that the snapshot did not
  is counted (`new`: the posts before the first one the snapshot has -- by that post, not by
  position, so a deleted post or 70 new ones count right; a snapshot more than a page behind
  counts `SEED_PAGES` pages and then gives up) and **never slipped into the open
  gallery while somebody looks at it** -- the pictures would jump; the page offers "N new posts - show", which
  opens the gallery again from the refreshed snapshot, **and does it itself when nobody has started to look** (v0.91, the user: "why are the new pictures not shown at once?":
  `galAutoShow`, called by `galHead`: the grid is at its top (scroll under 120 px), no picture is open (`G.view`), nothing is ticked, once a minute per artist at most -- `GAL_AUTO` -- so a site that keeps finding new posts cannot open the gallery again and again). The live page is saved as the
  source's snapshot as soon as it arrives. **A fresh snapshot stands in for the live check** (v0.50, `gallery.FRESH` 5 minutes in All artists, `FRESH_LOGIN` an
  hour on a cookie login's site there; **an artist opened on its own: `gallery.fresh_artist()`, Automatic refresh's hours (eight by default) on every site -- but only while the guard `reuse` is on; off (the default since v0.91, the user: "when I click an artist it scans live anyway: show the newest state, no time limit") it is 0 and every opening reads the site, All artists' FRESH / FRESH_LOGIN included, even with Automatic refresh off** since v0.70 -- the click reads it, then it is left
  alone, the twin of `sync._cooling`; `_Source.seed` sets `fresh` and `checked`, a look of any kind -- a sync, Refresh, an earlier opening -- stamps
  `snapshots.Snap.fetched`): opening the same artist again, or a card a sweep just read, asks no site. The live listing starts only when the posts
  of the snapshot are all shown (`_kick`; the prefetch of `more()` skips a fresh source while it has posts left, `not (s.fresh and s.buffer)`), from
  its first page as ever -- what the artist posted meanwhile is counted as new then, a few minutes later than before, and *Refresh* on the artist reads
  the site at once. The chip's tooltip says so (`fresh` in `state()`). Without this every opening cost one request per source, a logged-in one on
  X, pixiv and Patreon.
- **The gallery lists every post from the site, never from the library** (v0.97, the user, 2026-12-03: "remove that feature completely"): v0.78-v0.96 listed the posts past a complete
  download's newest page from `files` (`_Local`, `reads_library`, setting `browse_library`, Settings > Appearance > *Older posts from your library*) -- gone with its setting and its check.
  A downloaded post still shows the library's own picture (`item()`: `mine`), and All artists still never asks a login site (its snapshots only).
- Browse's state poll (`galPoll`) runs only while a source of the open gallery is loading
  (and once when a gallery comes back from aside), slows down, and reopens a gallery the server
  closed; every path that ends a gallery's loading (no cards, a failed open) must clear `G.loading`.
- **Squares or Full** (`S.brFit`, localStorage `sourcerer.browse.fit`): *Squares*
  is the CSS grid of square tiles; *Full* is TrackImage's "ratio" layout done in
  `galLayout` / `galRows`: rows of whole pictures, each row scaled to fill the width, the last
  row not stretched beyond `GAL_LAST` x the target height, shapes clamped to
  0.3-4 (`galRatio`), a picture whose shape is unknown counts as square until it
  loads (the grid listens for `load`, then re-lays out 150 ms later); a resize
  re-lays out after 60 ms. Leaving Full clears the inline sizes. **JS only decides which pictures share a row; the browser sizes them** (v0.90, the user's
  "big gaps, uneven spacing, rows that do not fill the width"): each tile gets `flex: <shape> 1 calc((100% - gaps) * share)` and `aspect-ratio: <shape>` (`.gal-grid.justified`
  is a wrapping flex box, `align-items: flex-start`), the shares of a row sum to all of the grid minus 0.5 px, so a row fills the width and its pictures are equally high
  for the width the grid has NOW. v0.89 wrote a width in pixels per tile for the width of the moment: when the grid was a pixel narrower (a fractional width on a scaled
  screen, a layout older than a resize), the last tile of every row wrapped into the next line, the lines mixed two rows' heights and ended short. Never size tiles in pixels
  from `clientWidth` again. **The last rows are laid out again together** (`galRows`: the last `GAL_TAIL` rows plus the short one, cheapest division by how far each row's
  height is from the target), so the last row is as full as it goes instead of whatever the greedy rows left; a short row keeps `GAL_LAST` x the target height and is as wide as
  that makes it (`share`). A shape is never written
  back as a default (it would stop the `load` handler learning the real one), and
  `.gal-body` always shows its scrollbar (`overflow-y: scroll`): one that comes and goes
  changes the width the rows are laid out for, and the layout flickered for ever. **Only a tile's own picture tells its shape**
  (`img.parentNode === tile` in the grid's `load` listener): the tile of a Mastodon, Misskey, forum or booru item holds the site's icon too
  (`siteLogo`, a 64 px square `<img>`), and it loads long before a proxied thumbnail -- it was heard first, `data-ar` became 1 for every tile and
  **Full looked exactly like Squares** on those sites (the user, 2026-11-03: "I change the view and nothing happens"). A test of the layout needs
  thumbnails that arrive later than the icon (proxied: `/api/gallery/<g>/<n>/thumb`, delayed) -- with data URLs the thumbnail wins the race and the bug hides.
- **Show days** (v0.79; **since v0.97 no setting -- *By date* always draws the days**: v0.94 made `show_days` default on, but an install that had stored "0" kept it, and *By date* sorted without a single head -- the user took it for "not sorted by date"; the old key is ignored, `db.settings` reads only `config.DEFAULTS`' keys; the tiles are put in date order either way: testers read the server's order as "the gallery is random"; **v0.94's *By date | By source* switch is gone too** (v0.97, the user: "remove completely"; the tiles are always by date); every day's head
  **folds** (`S.galFolded`, `sourcerer.gallery.folded`, keys `d:<label>`; a folded tile has the class `folded` -- `galLayout`, `galNeighbour` skip it like `hidden`); `galDays` / `galOrder` / `galNeighbour` / `dayLabel` in app.js): a line with a label between the groups of the gallery -- Today, Yesterday,
  2 days ago, 3+ days ago (3-6), 1 / 2 / 3 weeks ago (to 29 days), 1 month ago ... 11 months ago, 1 year ago ... -- in one artist's gallery and in "All artists". **It only draws, but it puts the tiles in order first**:
  the server hands posts out newest first, not strictly (All artists lets a slow source come with a later page, whose newest posts would stand below older ones and bring "Today" back after "1 week ago"),
  so `galOrder` sorts the TILES (**v0.97 left its call at the end of a comment line and nothing sorted** -- "two users saw the gallery mixed"; `gallery_order_checks` looks for the call) (DOM only, stable, from the first one out of place; the items keep their numbers; an undated post takes its predecessor's time, one at the very start the first dated one's) and the viewer's previous / next **and a Shift-click's range** (v0.98: it took the item numbers, scattered over a sorted grid) follow
  the shown order (`galNeighbour`); switched off, the tiles go back to the server's order. Groups are calendar days in the local time (a bare date is that day here, not in UTC); a post with no date (PoiPiku,
  some forums) has no group of its own, a gallery with no dates has no lines, tiles of a site switched off do not count. The lines are `.gal-day` elements **inside `#gal-grid`** (`grid-column: 1 / -1`,
  `flex: 0 0 100%`): code that walks `grid.children` must skip them (`galLayout` ends the row at one; `galSharpen` finds no item for them) -- rebuilt by `galDays` after tiles are added, a gallery comes back from aside,
  a site chip is switched and the setting changes (`applySettings`). Checked in Chromium against made-up items (both layouts, a late batch, the viewer's order); `checks.py` has the setting.
- **The date filter only hides** (v0.105, `#gal-when`, `WHEN`, `whenOut`, `tileOut`, `galFilter`, `whenSet` in app.js; the README's plan): a span (From / To, or Last 7 / 30 days / year) hides the tiles
  outside it, as a site chip does -- **`tileOut` is the one test of "shown"** (site chips, the filter, Select all; a new filter goes into it). Nothing is asked for it: the grid pages on while the end
  stays in sight, and stops at a page that is all older than the span's start (`G.pastWhen`, *Look further* in `galEnd`). An undated post has no place in a span and is hidden while a filter is set. Kept
  across artists for the session, never stored (a filter nobody remembers setting reads as missing posts). `.menu.gal-when-pop`: `.menu` alone is `position: fixed`, and the panel opened off screen.
  Checked in Chromium against the real server and a made-up site (spans, a span far back that pages on, swapped dates, Select all).
- **Profile pictures are kept on disk, nothing else is** (the user's wish, 2026-11-28, v0.83; it lifts v0.33's rule "no pictures of our own" for profile pictures only): `avatars.py`, `Userdata/Artists/<artist name>.jpg` (v0.90, the user: the folder was `Avatars`, the files `<artist id>.jpg`), 128 px JPEG (~6 KB), so the list shows its pictures from the first moment, with no site asked. **Thumbnails, previews and a post's pictures are still made in memory and never kept.** `/api/avatar/<id>` serves the file when `artists.avatar_for` (the address it was made from) is the card's `avatar_url` -- a changed address, or a row id SQLite hands out again, is no hit -- and fetches, shrinks (`imaging.avatar`) and keeps it otherwise (`server._avatar_make`; the preview lane, only a public https host: `net.public_https`; a failure not retried for 10 minutes; a resting site answers 503 and no log line). **A file older than `avatars.DAYS` (7) is shown at once and looked for again in the background** (`_avatar_again`: once at a time per card, three at once at most, a failure keeps the old file); **an artist refreshed or downloaded by name** (`sync._sync_artist`, not a sweep) looks its profile up again at once (`refresh_avatar(force=True)`) and marks the file old (`avatars.stale`: its mtime is 0, the old picture shows until the new one is there). **A file is named for its artist** (`sync.safe_name`; two cards of one name -- case aside -- or names that differ only in what a file name cannot hold each get their id behind it, "Mew (7).jpg", so no file is shared and no card is ever shown another's picture; **the name is what finds the file, so a card's row must still be there when its picture is dropped**: `delete_artist` and `merge` ask for the path BEFORE the `DELETE`). A renamed card keeps its picture without a hook at any place that renames: `artists.avatar_file` is the name it was saved under, and the next view (`read` -> `_settle`) or the start (`prune`) moves the file to the card's name now; the table of names (`_stems`) is rebuilt when the signature of all names changes. The old `Avatars/<id>.jpg` files are moved over at the first start (`_legacy`) and the folder goes. **A picture goes with its card**: `avatars.forget` (`drop` inside a transaction of its own: a second connection writing would wait for it) when the card is deleted (`server.delete_artist`) or merged away (`sync.merge`), when one of its accounts is removed in the card dialog (`server._save`: the picture may have been that account's -- `avatar_url` is cleared too and the next look takes one from what is left), `avatars.prune` at every start for files no card owns (`desktop.main`), `security.wipe` on Reset. The profile address itself is still only looked for by `sync.refresh_avatar` (`AVATAR_DAYS`), a follow list or `check_card`. A card's name is in the database. `checks.py` (`avatar_checks`). A new thing that wants a file for a *post's* picture is still a mistake.
- **The page reloads `/api/state` at most every `LOAD_GAP` while a sync runs** (`loadSoon`): a sync
  changes the poll's key at nearly every card, and each reload was the whole state (a thousand cards,
  1.5 MB) parsed and redrawn -- the window stopped answering during "Refresh" of everything. The answer
  itself is one query for all sources, not one per card. A new per-card query in `server._artists` is a
  freeze waiting for a long list.
- **Right-click on a picture**: the grid offers *Download this picture* and **Copy link** (v0.91: the post's own address, `item.post`; not for a picture that has none), the viewer also *Copy picture*
  (`#picmenu`, `galCopy`: fetched through `/api/gallery/<g>/<n>/large` -- a CDN's own picture would taint the
  canvas -- converted to PNG, the one format every program takes from the clipboard). **The viewer's bar is at
  the top** and starts with the site's mark, then the artist's picture and name, the date, Open post,
  Download and the X (red, as every X that closes a dialog). **A click on the dark around the picture closes
  it** -- but the picture is the stage's whole box with `object-fit: contain`, so "outside" is computed from
  its natural shape (`outsidePicture`), never while zoomed. **Double-click zooms** (2.5x about the cursor, again
  to reset), **the wheel zooms** (1x-8x about the cursor), a drag moves a zoomed picture (`Z`, a transform on
  the stage's images; a drag's own click must not close the view: `Z.moved`); a new picture starts unzoomed.
  *Settings > Appearance > Site mark on the pictures* (`tile_logo`) hides the mark in the corner of the
  grid's tiles (`.no-tile-logo` on `<html>`); in "All artists" the artist's name stays.
- **A tile's download shows its progress, and a tile says its file's name.** `net.watching(fn)` (a thread-local) hears
  every chunk `net._stream` writes with the Content-Length; `gallery.download` keeps `(done, total)` per item
  (`_Gallery.progress`) and `/api/gallery/progress` hands it out; the page asks every 350 ms while a download of the open
  gallery runs (`galProgress`) and draws a green ring round the tile's button (`--p`, 0-100; a turning arc when the site
  does not say how big the file is, `.indet`); the picture is not greyed. `item.fname` is the site's name for the file
  (`gallery._fname`: `Media.filename`, else the address's last part if it looks like a file, else the post's short id), shown
  along the top of a tile on hover and in the viewer's info line. **Pixiv's ugoira** plays in the viewer: the large view
  asks `site.animation(media)` (`pixiv.animation`: pixiv's viewing ZIP -- one request, `originalSrc` -- into an animated WebP
  in memory, at most 400 frames and 1280 px) while the grid keeps the still; a download still builds the lossless WebP from
  the original frames (`_fetch_ugoira`). **Double-click** on the viewer's picture zooms or, when zoomed (also by the wheel),
  fits it again; it is read from the mouse-downs too (`zoomToggle`) and a click within 700 ms of it never closes the view.
- **The gallery fetches only what a listing handed out.** The proxy
  (`/api/gallery/<gallery>/<n>/thumb|large`) takes an item number, never a
  URL: any page could otherwise make Sourcerer fetch with the user's
  logins. Its GETs check Host and `Sec-Fetch-Site` (`server._own_page`);
  pictures stay in memory (`gallery.MEMORY`), `no-store` to the web view.
  CDNs the page loads itself get `referrerpolicy="no-referrer"`.
- **Gallery pictures go through one pooled session** (`net._picture_session`, `fetch_picture`):
  every request of the page runs on a thread of its own, so the per-thread `_session()` built a
  fresh TLS context and handshake for each of sixty thumbnails -- most of the wait (8 pictures:
  5.1 s -> 1.7 s). It takes no cookies; a login's go per request as ever. `gallery.picture`
  keeps the bytes **by address**, not by size (`_once`): a site whose grid picture is also the
  viewer's (a booru's sample) is asked once, and the viewer opens at once. The viewer fetches the
  next two pictures once the open one has arrived (`galPrefetch`).
- **The grid shows the largest rendition below the original** (Settings > Appearance > *Picture quality in the grid*,
  `grid_quality`, *Sharp*, not the default; read when a gallery opens, `_Gallery.sharp`): in `item()` the `mid` rendition (pixiv's
  1200 px master, X `name=large`, Bluesky's fullsize, Patreon's `default_large`, a booru's sample) becomes the tile's
  picture, so there is no blocky small stage and nothing laid over it; a downloaded picture's thumbnail is made at 960 px
  (`/api/thumb/<id>?s=`). A site that only has the original (Mastodon, Misskey, forums) keeps its small preview -- the
  original is never fetched for a grid (the one exception: Full mode over a forum's cropped thumbnails, *Clips, sounds...* below). `fast` -- **the standard since v0.34, the user saw no difference** -- is the old behaviour: small pictures, `galSharpen` for wide tiles.
- **Grid pictures must be sharp enough for their tile** (in `fast`). Sources hand out their own small sizes
  and the tile decides how far it is stretched: pixiv 540 px (360 was blocky), danbooru 720,
  Gelbooru/Moebooru/e621 the sample instead of the 150 px preview. Full mode spreads a wide
  picture over a whole row, so a tile that the thumb cannot fill (width x devicePixelRatio >
  1.2 x its natural width) gets the item's `mid` -- a screen-sized rendition that is neither
  the original nor the thumb (`/api/gallery/<g>/<n>/mid`, the preview lane, no priority) --
  laid over it (`galSharpen`). An original (Mastodon's, a forum's) is never `mid`.
- **The browser opens six connections to Sourcerer, no more.** Proxied
  pictures wait in a site's polite lane; fifty asked for at once held back
  the large view, the next page and the state poll for a minute. `app.js`
  loads them four at a time (`GAL_AT_ONCE`), near the screen only -- the viewer's
  request and the state poll are the other two of the browser's six; the lanes take six
  at once under 'normal', so it is the page that sets the pace -- the large
  view shows the grid's picture until its own arrives.
- **Pikura is GPL-3.0.** Its gallery was studied for ideas (pixiv's small
  previews with a Referer); none of its code may be copied here.
- **The User-Agent is the crawler form** `Mozilla/5.0 (compatible;
  Sourcerer/<v>; +repo)`. pixiv's Cloudflare challenged any UA not starting
  with Mozilla/5.0 on logged-in requests.
- **Login cookies go as a Cookie header of their own**, never `cookies=`:
  requests sends those in addition to what the session caught, and pixiv
  read the guest PHPSESSID first -- a logged-in sync silently ran as a guest. **But requests drops that
  header on every redirect**, the same host's too: a forum answering `/forum/` with a 301 to
  `/forum/index.php` saw a visitor on the second hop, challenged it, and the login was marked "ran
  out" seconds after it was made (any site that redirects without challenging ran as a guest in silence).
  `net._Session.rebuild_auth` puts the header back -- for the same scheme, host and port only, with what
  the answers set meanwhile kept after it -- so nothing reaches another host and `cookies=` stays out.
- **An expired login often fails silently.** Patreon's /api/posts answers an
  expired session_id as a guest; pixiv answers 401. Check the login itself
  (`patreon.whoami`, `sync._still_logged_in`, which asks every site module's `still_logged_in(key)`: True / False, None for no verdict) and mark it (`accounts.mark`);
  **X** reads the first page of a card's X account or, with no X card (a login made for its follows), of the login's own (`x._me`, the twid cookie);
  **PoiPiku** reads its Following feed, which shows a visitor the login page at the same address (`poipiku._LOGIN_PAGE`, seen as a visitor 2026-12-03);
  a login that ran out shows as a warning until renewed. Every start checks
  each saved login once (`sync.check_accounts_at_start`) and says the
  outcome in the activity log.
- **Originals, again:** Patreon's `image_urls.original` is a re-encode -- use
  the media's `download_url`. pixiv's original names often carry a hash
  that cannot be guessed (`<id>-<hash>_p0.jpg`): resolve them at download
  time (`Media.fetch`), never from thumbnails.
- **gallery-dl runs as a separate process** (`sources/_gdl.py`): it is
  GPL-2.0-only, and Sourcerer is GPL-3.0 (v0.105, the user's choice; `Sourcerer_files/LICENSE.txt` -- not at the root, which stays short) -- the two do not mix in one program, so it stays a process of its own. It only lists (`-N prepare:`);
  cookies reach it through a mode-600 config file per run, never the command
  line; its cache (login state) lives in `Userdata/gallery-dl/`. An expired X
  session shows up as a login-page redirect and a bare "403 Forbidden".
- **Bot checks read the TLS handshake, not the headers.** baraag.net
  answered 403 and VerticalScope's forums 409 (`xf_is_suspected_bot`) or
  nothing to requests/urllib3 -- with any headers -- while curl passed:
  urllib3's handshake is the one every Python scraper makes. Python's own
  default context limited to TLS 1.3 passes (`net._Tls13`, and
  gallery-dl's `tls12: false` for forums). A host without TLS 1.3 is
  remembered in `net._OLD_TLS` (by host:port of the hop that failed, a
  redirect's too) and gets the usual handshake: at once when it refuses 1.3
  with an alert (gelbooru.com), only the second time when it hangs up (old
  Amazon balancers) -- one dropped handshake must not hand a bot-checked
  host the handshake it refuses for the rest of the run. It changes nothing
  about who Sourcerer says it is. A Cloudflare challenge (e926, some forums) is
  another matter: only a browser passes it -- the login window's
  `cf_clearance` for a forum.
- **Four ways to log in** (`accounts.kind`): `window` (cookies: X, Patreon,
  Pixiv, pixivFanbox, Fantia, `xenforo:<host>`), `oauth` (Mastodon, `mastodon:<server>`: the
  server's own Authorize page in the login window, out-of-band redirect,
  read-only token; Misskey, `misskey:<server>`: MiAuth, see its trap), `password` (Bluesky: an app password opens a session;
  the account's real password is refused -- its JWT says
  `com.atproto.access` instead of `appPass`), `api_key` (`booru:<host>`).
  Cookies go to a site's hosts through `net.py`; tokens and keys are added
  by the site's module to its API requests only. A source names its login
  with `account_key(url)` and says how much it needs one with `LOGIN` /
  `login_need(url)`, which the card dialog shows under the link.
- **Boorus** (`sources/booru.py`): never fetch rule34.xxx itself (an image
  captcha) -- its API is api.rule34.xxx, its images wimg.rule34.xxx (api-cdn
  sometimes answers with a hotlink page; `net` refuses an HTML answer
  where a file should be). gelbooru.com answers its API only with a key
  (401, empty body); rule34 says "Missing authentication" with a 200.
  Danbooru allows two tags per search; page with `page=b<id>` and `id:<N`,
  never page numbers (capped at 1000). e926 is asked through e621.net
  with `rating:s`. Mirrors that share post ids and files (konachan.net,
  e926, safebooru.donmai.us) key their files as the main site
  (`SAME_POSTS`), so one post is one file. Moebooru gets no login: its
  API shows guests everything. realbooru's API is switched off. An old post
  can get the artist's tag years later, deep in the id order where the
  early stop never looks: booru sources are walked all the way once a week
  (`FULL_WALK_DAYS`, `sources.walked`).
- **A login is judged by the one that was used.** A check or sync stamps
  the login it read (`accounts.saved`) and `mark` ignores the result when a
  new login was saved meanwhile. A scan that went well proves nothing about
  a login: Mastodon and Bluesky read as a visitor when a token died, Patreon
  answers an expired session as a guest.
- **Bluesky allows only a few new sessions a day** (10 per identifier at
  the entryway). Never call createSession on your own: keep and rotate the
  refresh token; a dead one is an expired login, not a reason to log in
  again. Renew by the token's own lifetime (exp - iat from when it came),
  not the computer's clock, and once more on `ExpiredToken`.
- **`Media.posted` is the day the SOURCE published it, never when the work was made** (the user's rule, 2026-11-19: a picture drawn three years ago and uploaded
  tomorrow is dated tomorrow). Every site gives its own post / upload time (pixiv `createDate`, Mastodon / Misskey `created_at`, Patreon `published_at`,
  a booru's `created_at`, gallery-dl's `date` for X, pixivFanbox, Fantia and forums, Bluesky `indexedAt` -- not the record's `createdAt`, which is the client's word and
  keeps the old date of an imported post). Nothing reads an image's EXIF or the file's own dates; a new site must hand out the site's time, and one that gives none
  leaves `posted` empty (the run's listing order dates it, below).
- **A saved file's time is its post's date -- or its place in the listing** (v0.64 `sync._stamp`, v0.66 `sync._timeline`, v0.67 neighbours + `_ordered`): downloads
  run side by side and finish in any order, so the save time said nothing about which picture was newer and "newest first" in a file manager (or TrackImage)
  mixed an artist's latest pictures in. **TrackImage's date is the OLDER of modified and created time** (`media.get_file_date`: mtime, birthtime, and on Windows
  ctime), so `_stamp` sets both (`os.utime`; on Windows the created time through `sync._kernel32`, a `WinDLL` of its own, read back, and said once in the log when
  it did not take; long paths get the `\\?\` prefix). v0.64 only used `Media.posted`, and a forum's files have none in a sync (the attachment browser dates only
  where somebody waits): the user's log had no "saved files were dated" line, nothing changed. **`_timeline` gives every file of a run its time before the
  downloads start**: the post's date where there is one, else a place between the nearest posts around it **in the listing** (`_scan` returns the whole listing
  it walked, known posts too) that have a time -- dated posts and files saved earlier (`files.stamp`, the time each was given, else the file's own) -- STEP (2 s)
  apart. Nothing around it (a first download, or the newest posts): from now, newest on top. v0.66 put every run above a per-card cursor and so turned a cut-off, cancelled
  or retried run upside down (the older tail got newer times than the first part): never order a run against *time*, only against its neighbours. A file fetched
  again after its folder was deleted gets the time it had (`files.stamp`). **The images of one post share its date**, so `_apart` puts them milliseconds apart in the
  listing's order (the file manager would break the tie by name). **Files saved before** have the time they were downloaded at: the artist's menu *Put files in
  upload order* (`mode: "order"`, `_ordered`) walks the whole listing -- one request a page, nothing downloaded -- and hands the files' own set of times out
  again in the listing's order (a dated post's files get its date); sites whose posts all carry a date (`MAX_NEW`: booru, Patreon, pixiv, X) are skipped.
  `restamp` (setting `file_times_v1`) dated the older files with a post date once, only files Sourcerer saved and nobody touched (their time within ten minutes of
  their row's `created`): an adopted or edited file keeps its time. A post with a date in the future is undated. Checked by `.github/checks.py` (`library_checks`).
- **A deleted artist folder is fetched again, a deleted file is not** (v0.65, `sync._saved_keys`): every post in `files` was "known" whether its
  file was still on disk or not, so after the user deleted a card's folder Download said "Checking 1 source ... Finished" with nothing new and made no
  folder (the user's log, 2026-11-19: `Checking` -> `Finished` in 1-6 s, three times). A card **asked for by name** (`not auto`: Refresh, Download, the
  menu) now counts a file as not saved when its *folder* is gone -- the activity log says "N saved files gone with their folder: fetched again" -- while a
  file missing from a folder that is still there was culled on purpose and stays known (the schema's old promise), a **sweep** (the automatic refresh, the
  refresh at start) never fetches again (a folder somebody moved away would cost thousands of requests), and nothing is restored while the library's own
  folder is missing (an unplugged drive is no deleted artist). `_record` points the old row at the new file, or clears its path when the copy was not kept.
  Checked by `.github/checks.py` (`library_checks`).
- **A file already there is never downloaded again** (`sync._adopt`): the
  `archive` table keeps what deleted cards had, and a file under its own name
  in the card's folder (`_local_names`, `Media.local`) is taken over.
- **Never key a cached picture by row id alone.** SQLite hands out a deleted
  row's id again. Card pictures of downloads are made in memory from them
  (`imaging.preview`, `?v=<sha>`).
- **A pasted link is normalised before it is stored.** `sources.normalize`
  turns any page of a profile (`/media`, a post) into the profile; dedupe
  happens after that. `remote_key` is untouched by it.
- **File names are the site's own, or a number, with the artist or the date around them** (v0.85; `sync.naming`, `_final_path`, `_decorate`; Settings > Library: *Original name | Numbering*,
  then **Prefix** and **Suffix**, each *Nothing | Artist | Date*; pieces joined with underscores; **the default is `Artist_<original name>`** -- the user, 2026-11-29). The original is `Media.filename`, else the server's
  Content-Disposition; the date is the day the post was made (`Media.posted`; a post with none leaves it out, no stray underscore); the artist is the card's name, made safe and cut at `ARTIST_CHARS` (40) so the file's own name is what
  tells two files apart, and the whole stem at `MAX_STEM`. **Numbers count from the oldest file up** (the user, 2026-11-29: "from the back to the front -- the first, oldest picture starts with 1, the newest get the newest numbers"; `0001`, grows past
  four digits; `artists.name_counter` is the highest number given, raised with `MAX` because files finish in any order). A source lists newest first, so **a download with numbered names reads the whole list of what is new
  before the first file is fetched -- it is not streamed** (`_sync_artist`: `numbered`) --, puts it oldest first (`_by_age`: the posts by the times `_timeline` gave, the images of a post in the order its source lists them, the
  first image first; with a master source among several the sources stay one after the other, the master's first), gives the numbers out before any download starts (`_numbers`, on from the counter; `_fetch(assigned=)`) and
  dispatches the files in that order. New posts later get the next numbers. **A sweep's cap (`SWEEP_FILES`) keeps the oldest and holds the newest** when the names are numbered (`_hold_rest` is handed a list that is already
  oldest first), so a new card with a long history is numbered in the order the posts were made over several sweeps. A number is passed over where it is taken on disk; a duplicate that is not kept, a file that was adopted and one
  that fails leave their number unused -- a gap, never two files with one number; a deleted file's number is not used again; a picture saved from the gallery takes the next number. **Limit: a site that hands over its history
  in parts (`MAX_NEW`: pixiv, X, Patreon, boorus) numbers each part from its oldest file** -- a first sync takes the newest chunk, the next an older one with higher numbers; lifting the cap for the walk would break what it
  protects (pixiv's and X's request limits), and the settings page says so. Checked by `.github/checks.py` (`numbering_checks`). Collisions of original names get `_2`, `_3`. **Only new files are named so**
  (as the folder layout). **Adoption** (`_local_names`, `_adopt`): a file already in the folder is taken over under the plain name, with the date in front (v0.84's names) and with today's prefix / suffix (the date as `????-??-??`) --
  never a numbered one: a number says nothing of the file. The old choice moved over once (`names_v1`: `filenames = dated` is the date as the prefix, an `original` that was chosen on purpose is no prefix, nothing chosen is the new default). **`names_v1`'s "no prefix" was wrong for the user**
  (v0.86, 2026-11-29: Settings > Library showed *Nothing* where the default is *Artist*: an `original` stored by an older version was only the default of its day, not a choice): `names_v2` puts a prefix of `none` with no suffix back to the
  default once, anything else chosen (a date, a suffix) stays, and after it a *Nothing* the user picks stays. A migration that reads "what somebody chose" from a stored default can never tell the two apart -- do not build the next one on that.
  Checked by `.github/checks.py` (`naming_checks`, `settings_move_checks`).
- **A card's folder is `artists.folder`, or `<library>/<name>` when empty.**
  Always go through `sync.artist_folder(row)`, never build the path by hand.

### Updater

- **Never rename `Sourcerer_files/` as a whole.** v0.5's helper did, and on
  Windows a rename fails while anything holds a folder inside -- an Explorer
  window on the library (which lives in `Userdata/Library`), a virus
  scanner. The update silently never happened. The helper now moves the
  program's own items one by one (old ones to `Userdata/_update/old`, new
  ones in), never `Userdata/` or `venv/`, retries each move for 60 s and
  puts everything back when one fails.
- **On Windows two processes hold the program:** the app and the venv's
  `pythonw.exe`, a stub that runs the real interpreter as its child and waits
  for it. The helper waits for both (`getpid`, `getppid`). `launch.py` has
  left once Sourcerer answered.
- **A fix to the helper reaches users one version late:** the helper that
  runs is the installed version's. Somebody whose v0.5 helper failed has to
  put the new version in by hand once (README).
- **The helper runs on the system's Python, never the venv's**, and from the
  temp folder: both the venv and the program are in the folder it replaces.
- **The archive is checked before anything moves:** no absolute or `..`
  paths, the files in `REQUIRED` present, `VERSION` the one announced.
  GitHub's own archives (with their `Sourcerer-<ref>/` folder) are accepted
  for repair only.
- **Every step goes to `Userdata/Logs/update.log` the moment it happens**
  (v0.5 wrote it only at the end, so a helper that died left nothing), and
  every exit path restarts Sourcerer -- on Windows in a console of its own
  (`cmd /c` with CREATE_NEW_CONSOLE). The next start, also one by hand, puts
  the last run's outcome into the activity log once (`update_seen`). Simulated on
  Linux (swap, rollback, restart); the first real run on Windows and macOS is
  still to be watched.

## House style

Compact code, and comments that explain *why* — usually the thing that was
wrong before, so the next reader does not undo the fix. Match the surrounding
file; do not add a comment that only restates the line under it. JavaScript is
plain DOM code in `static/app.js`, no framework and no build step.

## Checks before pushing

There is no test suite yet. Run at least:

```bash
python3 -m py_compile .github/*.py .github/exe/*.py Sourcerer_files/*.py Sourcerer_files/sourcerer/*.py Sourcerer_files/sourcerer/sources/*.py
node --check Sourcerer_files/static/app.js
python3 -c "import yaml; [yaml.safe_load(open(f)) for f in ('.github/workflows/version-bump.yml', '.github/workflows/release-zip.yml', '.github/workflows/build-exe.yml')]"
sh -n start-linux.sh && sh -n start-macos.command
python3 .github/checks.py      # the program's own checks against made-up sites, a name a module defines twice, the release script (pip install flask requests pillow gallery-dl); CI runs it too (checks.yml)
sh ./start-linux.sh --no-open --port 8765   # the whole start; then use the page
```

`--browser` opens the browser instead of the window, `--no-open` only serves,
`--port` fixes the port; `SOURCERER_MAX_PAGES=1` keeps a test sync short.

`start-windows.bat` cannot be checked on Linux; after changing it, start it on
Windows once before pushing.

Never commit `__pycache__`, `Userdata/`, or anything the `.gitignore` names.
