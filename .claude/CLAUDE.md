# Working on Sourcerer

An app for Windows, Linux, macOS and Android that keeps per-artist media
collections in sync across sites and drops every new file, de-duplicated across
sources, into a [TrackImage](https://github.com/Moritz-arts/TrackImage) library. Sibling
project of TrackImage, built the same way: the repository *is* the program —
what people download and unpack is these folders, unchanged.

**Status: early development.** What exists: the three launchers with
`launch.py` behind them; the program — a window that is Browse (the artists
on the left, their posts on the right), a card dialog (sources with a live dot each, own folder, master source, folder
layout, what to do with the same picture from two sources), a queued
background sync that downloads from Bluesky, Mastodon, Misskey, Pixiv, pixivFanbox, Fantia, Patreon, X, Instagram,
DeviantArt, ArtStation, Tumblr, Newgrounds, FurAffinity, Itaku, SubscribeStar, Kemono, Pawchive, Inkbunny, XenForo forums and boorus, a gallery per card (all its sources, straight from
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
| `.claude/CLAUDE.md` (this file) | rules, layout, versioning, house style, checks, the traps that apply everywhere | whoever learns something |
| `.claude/traps/<area>.md` | the traps of one area (forums, pixivFanbox, the updater, ...): read before working there | whoever learns something |
| `README.md` (*Planned*) | what is planned, in the user's words | whoever finishes or decides something |
| `Sourcerer_files/docs/CHANGELOG.md` | one line per change, one section per day | **the workflow — never by hand** |
| commit bodies | the reasoning behind each change | every commit |

**Keep them honest in the same commit as the change.** A trap that cost time
goes into its area's file in `.claude/traps/` (the index is below); a new folder goes into *Layout* below; a decision goes
into the trap it belongs to (there is no roadmap file any more -- the user, 2026-11-30:
its *Done* was the changelog and its *Decisions* are the traps), a plan into the README's
*Planned* list. If it is only in a chat, it is lost.

## The standalone downloads — Sourcerer-Windows.exe, .dmg, .AppImage, .apk

Beside Sourcerer.zip, for people without Python: an installer or app per system, built by PyInstaller (`.github/workflows/build-exe.yml`,
`.github/exe/`). **No portable copies** (the user, 2026-11-30). How they differ from the repository and every trap: `traps/standalone.md`.
The Android app is built without PyInstaller (`.github/android/`, the same workflow's job `android`): `traps/android.md`.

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
                            login, readable by the user only), Logs/ (sourcerer, console, update, setup), gallery-dl/ (its cache; program/: the apps' newer copies),
                            Artists/ (the kept profile pictures, one file per artist), _update/ (a swap's new/ and old/), rebuild-venv (left by Repair), Library/ (the default downloads)
```

Only in the repository, never in the archive (`export-ignore`): `.claude/` (these notes, `traps/`: the traps by area, `design/`: the mockups the window follows),
`.github/` (the workflows; `checks.py`, `release.py`, `window_test.py`, `measure_speed.py`; `screenshots/`: the README's pictures; `exe/`: `build.py`, `smoke.py`, `Sourcerer.iss`
and the icons the builds use; `android/`: `build.py`, `smoke.py`, the app's `java/`, `res/`, `main.c` and `python/`), `.gitattributes`, `.gitignore`. The launchers stay thin -- finding Python differs per system, everything after
that lives in `launch.py`, once. A file added, moved or dropped changes this section in the same commit.

**The README's screenshots (`.github/screenshots/`, WebP) are the real page against real public accounts**, taken with Playwright (1440x900 and a 393x800 phone, at scale 2; `demo.webp` is
animated: 0.5 MB where a GIF took 8). Only art that may be shown: public domain, or CC BY / BY-SA credited under them -- never another artist's work, a private person's account or anything not
safe for work; look at every tile before committing. The README links them by their full address on `main`: the archive leaves `.github/` out, and a relative link would be broken there.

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

**The one exception is a new first number, and only on the user's word.** The
workflow raises the last part only. v1.120, the first full version (the user,
2026-12-17: v0.120 released as Stable, "the number is now v1.120"), was made by
setting VERSION and README.md to `1.119` in a pull request: the bump on its
merge made `1.120`, and Publish with *release* ticked released it. The numbers
compare part by part (`updater.version_tuple`, `release.version_key`), so 1.120
is newer than every 0.x.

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
   **GitHub's releases hold the Stable versions plus ONE rolling prerelease, `beta`** (the user, 2026-12-08:
   52 releases for every small version were too many; Stable only on his word, Beta for every version).
   Sourcerer.zip's Beta channel is the main branch: the updater asks the API for the newest
   commit of `main`, reads its `VERSION` and installs GitHub's own archive of that commit
   (`updater._check_main`; `extract` accepts the `Sourcerer-<sha>/` wrapper and
   `export-ignore` keeps the workshop out of it). The Windows app's Beta is the `beta` release -- **Windows only**
   (the user, 2026-12-08: macOS and Linux are built and tested at a Stable release; their apps show no channel choice,
   `updater.HAS_BETA`): every new version (`version-bump.yml` on a push, `publish.yml` after its merge) calls `build-exe.yml`
   with release `beta`, which builds Windows alone, replaces the release's file, moves its
   tag and writes `vX.Y` into its notes -- the one place the app reads Beta's version (`updater._check_release(BETA)`).
   Its title stays "Beta"; never a release per version. A Stable release of the newest version is
   Publish with `release` ticked and no branch. `release-notes.yml` leaves `beta` alone; tag fetches take
   `--force`, because the tag moves.
   Of the Stable releases before v1.0 only v0.109 is kept (the user, 2026-12-27): `delete-old-releases.yml`, started by hand,
   deletes the others and leaves every tag. A cloud session may not delete a release itself (403).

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

## Traps by area -- read the file before working there

Every trap that cost time is in `.claude/traps/`, one file per area. **Read the area's file before touching its code**, and add a
new trap to it (a new area gets a new file and a row here). A trap that applies everywhere stays in this file.

| File | Read before working on |
|---|---|
| `traps/standalone.md` | the installer, the disk images and the AppImage: PyInstaller, `.github/exe/`, `config.FROZEN`, their self-update |
| `traps/android.md` | the Android app: `.github/android/`, its stand-in for pywebview, the phone layout |
| `traps/launchers.md` | the three start scripts and `launch.py`: finding Python, the venv, the console |
| `traps/updater.md` | `updater.py`, the swap helper, the update archive (the traps inherited from TrackImage and Sourcerer's own) |
| `traps/page.md` | `static/app.js` / `app.css` in general: preferences, views, the list, keys, logs, the activity bar, CSS traps |
| `traps/window.md` | pywebview, the Windows title bar and docking, bringing the window forward, the background start and its icon |
| `traps/security.md` | the master password, the server's origin guards, the gallery proxy |
| `traps/follows.md` | `follows.py`: listed cards, one card per artist across sites, card names, merging |
| `traps/x.md` | `sources/x.py` and gallery-dl's reads of X |
| `traps/net.md` | `net.py`: lanes, the speed levels and sliders, the guards, rests, refusals, daily budgets, TLS, cookies |
| `traps/gallery.md` | `gallery.py` and the gallery in `app.js`: All artists, snapshots, the grid, the viewer, downloads from it |
| `traps/sync.md` | `sync.py`: refresh vs download, sweeps, the queue, streaming, resuming, snapshots |
| `traps/library.md` | dedupe, folders, file names and times, adopted files, profile pictures |
| `traps/accounts.md` | `accounts.py`, Manage Accounts, the five ways to log in, expired logins, following and reacting as a login |
| `traps/forums.md` | `sources/xenforo.py`: routes, the visitor pass, the attachment browser, dates, attachments, clips |
| `traps/pixivfanbox.md` | `sources/pixivfanbox.py`, `fantia.py`: the own lister, gallery-dl's fallback, plans, edits |
| `traps/poipiku.md` | `sources/poipiku.py`: 640 px copies, signed links, the Following feed, passwords |
| `traps/sites.md` | a new site module, `remote_key`, Mastodon, Misskey, Instagram, DeviantArt, boorus, Recommended, gallery-dl's process |

## Traps that apply everywhere

- **`Sourcerer_files/Userdata/` holds logins, tokens and cookies.** It is
  git-ignored and must stay that way. Never commit it, never write its
  contents to a log, never put a credential into a commit message, an issue or
  a test fixture. Manage Accounts has a *Login files* button (`/api/open`,
  target `accounts`): users copy the folder to keep their logins and put it
  back to restore them -- `accounts.py` reads the files on every call, so
  that works without a restart.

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

## House style

Compact code, and comments that explain *why* — usually the thing that was
wrong before, so the next reader does not undo the fix. Match the surrounding
file; do not add a comment that only restates the line under it. JavaScript is
plain DOM code in `static/app.js`, no framework and no build step.

## Checks before pushing

There is no test suite yet. Run at least:

```bash
python3 -m py_compile .github/*.py .github/exe/*.py .github/android/*.py .github/android/python/*.py Sourcerer_files/*.py Sourcerer_files/sourcerer/*.py Sourcerer_files/sourcerer/sources/*.py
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
