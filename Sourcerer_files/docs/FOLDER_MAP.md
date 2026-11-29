# Sourcerer — folder map

Keep this file in step with the tree: a file added, moved or dropped is
described here in the same commit. Entries marked *planned* do not exist yet.

```
Sourcerer/                        <- what Sourcerer.zip unpacks to; move it freely
├─ start-windows.bat              the launchers: find a Python 3.10+, hand over
├─ start-linux.sh                   to launch.py -- the only things a user starts
├─ start-macos.command
├─ README.md
└─ Sourcerer_files/               everything Sourcerer owns
    ├─ launch.py                  shared by all three launchers: environment,
    │                               packages, then app.py
    ├─ app.py                     the program's entry point: sourcerer.desktop.main()
    ├─ VERSION                    the version -- the one place it is defined
    ├─ requirements.txt           the packages, one list for all three systems
    ├─ sourcerer/                 the Python package; layers listed in __init__.py
    │   ├─ config.py              paths, version, user agent, setting defaults
    │   ├─ db.py                  SQLite: artists, sources, files, failed files, snapshots, settings
    │   │                           (also a site's pause, the day's requests, the next auto sync)
    │   ├─ net.py                 HTTP (requests, TLS 1.3 first): JSON, downloads, per-site
    │   │                           limits, a login's slow lane, site pauses, daily budgets
    │   ├─ avatars.py             profile pictures kept on disk (Userdata/Avatars), weekly refresh, removed with the card
    │   ├─ imaging.py             fingerprints, sizes, small copies made in memory (Pillow)
    │   ├─ gdl_run.py             gallery-dl's entry point; reports the limits X announces (listings) and, for X's follows, traces X's answers (standalone: imports nothing of ours)
    │   ├─ sources/               one module per site
    │   │   ├─ __init__.py        Media, site_for, normalize, describe, profile
    │   │   ├─ kinds.py           what a file's name says it is: picture, clip, sound or plain file (imports nothing of ours)
    │   │   ├─ mastodon.py        Mastodon / fediverse, its API; login per server (OAuth)
    │   │   ├─ misskey.py         Misskey and its forks (misskey.io...), public notes; login per server (MiAuth)
    │   │   ├─ bluesky.py         Bluesky, its API, original blobs; login with an app password
    │   │   ├─ pixiv.py           Pixiv, its own pages' JSON; originals need a Referer
    │   │   ├─ patreon.py         Patreon, its own pages' JSON; media download_url
    │   │   ├─ x.py               X, listed by gallery-dl, logged in
│   │   ├─ pixivfanbox.py     pixivFanbox, listed by gallery-dl, cookie login (FANBOXSESSID)
│   │   ├─ fantia.py          Fantia fanclubs, listed by gallery-dl, cookie login (the page says who is in)
│   │   ├─ poipiku.py         PoiPiku artists, listed by gallery-dl; 640 px copies for a visitor, originals with the login (POIPIKU_LK)
    │   │   ├─ xenforo.py         XenForo forums (media gallery or attachment browser, albums, threads)
    │   │   ├─ booru.py           boorus: Danbooru / e621, Gelbooru 0.2, Moebooru; API keys
    │   │   └─ _gdl.py            gallery-dl as a separate process: lists, never downloads
    │   ├─ sync.py                sync queue, scan then download, dedupe, folders and file names,
    │   │                           automatic refresh, link checks, profile pictures
    │   ├─ gallery.py             the gallery: all sources of a card in one stream,
    │   │                           straight from the sites, pictures in memory only
    │   ├─ follows.py             the accounts a login follows become listed cards (Bluesky,
    │   │                           Mastodon, Misskey, pixiv, X, pixivFanbox, Fantia); nothing is read or downloaded for them
    │   ├─ snapshots.py           the newest posts of a source as last seen (pickled Media
    │   │                           in the DB): Browse opens from it
    │   ├─ accounts.py            logins: login window, cookies.txt, saved cookies
    │   ├─ security.py            master password (salted hash, unlock tokens in memory) and
    │   │                           the reset to a fresh install
    │   ├─ updater.py             updates and repair: Sourcerer.zip, the helper
    │   ├─ server.py              Flask: /api/* and the page
    │   ├─ autostart.py           Windows: the startup-list entry that starts Sourcerer with --background (no window)
    │   ├─ tray.py                Windows: the icon in the notification area while Sourcerer is in the background (click: open, menu: open / quit)
    │   ├─ desktop.py             main(): server thread, window or browser or --background; the Windows window's frame, WebView2 and Linux checks
    │   └─ window_probe.py        the child that asks whether Qt can open a window (Linux); imports Qt only
    ├─ static/                    the page: index.html, app.css, app.js,
    │                               logo.svg, logo-small.svg (filled, <= 24 px), favicon.ico, icon.png (the brand, see CLAUDE.md),
    │                               icons-LICENSE.txt (inline icons after Tabler, site logos from Simple Icons)
    ├─ docs/
    │   ├─ CHANGELOG.md           written by the workflow, never by hand
    │   ├─ FOLDER_MAP.md          this file
    │   ├─ ROADMAP.md             goal, sources, decisions, done / next
    │   └─ brand/                 README banners, social preview, brand guide v9 (not in the archive)
    │
    ├─ venv/                      NOT shipped -- launch.py builds it on first start
    │   ├─ windows/ linux/ macos/   one environment per system that started it
    │   └─ pip-cache/               pip's downloads, kept out of the user's home
    └─ Userdata/                  NOT shipped -- created on first start
        ├─ sourcerer.db           artists, sources, every file seen, settings
        ├─ running.json           the running Sourcerer's pid and port: launch.py
        │                           waits for it, a second start uses it
        ├─ Accounts/              logins: one file per site, forum, Mastodon server or
        │                           booru -- cookies, a token, a session or an API key,
        │                           readable by this user only, never shipped
        ├─ Logs/                  sourcerer.log; update.log (the update helper's
        │                           steps); setup.log (Inno Setup's own log of an
        │                           in-app update, Windows installed); console.log
        │                           (the program's own output)
        ├─ gallery-dl/            gallery-dl's cache (its login state) and the
        │                           config of a running listing (mode 600, deleted after)
        ├─ _update/               an update: new/ unpacked, old/ the version it
        │                           replaces (put back if the swap fails); gone after
        ├─ rebuild-venv           left by Settings › Repair; launch.py rebuilds
        │                           the environment and removes it
        └─ Library/               downloads, one folder per artist (and one per
                                    site inside it, if the card says so) -- until
                                    another library folder is chosen in Settings
```

The standalone downloads (built by CI, not in the repository: Sourcerer-Windows.exe and
Sourcerer-Windows.zip, the macOS .dmg, the Linux AppImage and tar.gz) are ONE file each on Windows and
in the tar.gz -- `Sourcerer.exe` / `Sourcerer`, with Python, the packages, `static/`, `VERSION` and
gallery-dl inside (no `launch.py`, no `venv/`, no `sourcerer/` sources) -- and `Userdata/` made beside
it on the first start (an install folder holds `Sourcerer.exe`, `Userdata/` and the uninstaller). The
macOS app and the AppImage hold the unpacked program and are read-only places, so there Userdata is in
the user's data folder. See CLAUDE.md, "The standalone downloads".

Only in the repository, never in the ZIP (`export-ignore` in `.gitattributes`):

```
├─ .claude/CLAUDE.md              rules and traps for whoever works on it
├─ .claude/design/                the original design mockups the window follows
├─ .github/
│   ├─ workflows/version-bump.yml raises the version on every push to main, writes the
│   │                               changelog line and tags it (no release, no beta download)
│   ├─ workflows/release-zip.yml  attaches Sourcerer.zip to a published release
│   ├─ workflows/publish.yml      on command (Run workflow): merges a branch's pull request,
│   │                               raises the version, and if asked publishes the Stable release
│   ├─ workflows/release-notes.yml on command: rewrites the notes of existing releases
│   │                               (what's new + download table) with release_notes.py
│   ├─ workflows/build-exe.yml    builds the standalone downloads on a Windows, a Linux and
│   │                               two macOS runners, tests them, attaches them to a release;
│   │                               also on pull requests
│   ├─ workflows/window-test.yml  on pull requests: window_test.py on a Windows runner, from source
│   │                               and as the frozen exe
│   ├─ window_test.py             moves, docks and pulls out the real window with the real mouse
│   ├─ workflows/checks.yml       on pull requests: the static checks and checks.py on Linux
│   ├─ checks.py                  the program's own checks against made-up sites (a forum whose attachment numbers differ,
│   │                               media tiles, the speed choice and its migration, what a refused file does to a site, gallery.picture)
│   ├─ measure_speed.py           what a speed level really reaches (a forum's files, an attachment browser's page reads + files),
│   │                               real lanes and real seconds: run it for the DEFAULT level before claiming a change is faster
│   ├─ exe/build.py               the PyInstaller build and packaging; exe/smoke.py starts each
│   │                               result like a user; exe/Sourcerer.iss is the Windows installer;
│   │                               exe/Sourcerer.ico / .icns / .png are the logo as icons
│   ├─ bump_version.py            rewrites the number everywhere it is written
│   ├─ changelog_entry.py         turns commit subjects into the changelog entry
│   ├─ release_notes.py           a release's notes: that version's changelog bullets + download table
│   └─ redefined.py               a check: names a module defines twice at its top level
├─ .gitattributes
└─ .gitignore
```

## Rules that follow from this layout

- The root holds the three launchers, README.md and `Sourcerer_files/` —
  nothing else ships there. Everything new goes into `Sourcerer_files/`.
- The launchers stay thin: finding Python differs per system, everything after
  that lives in `launch.py`, once.
- `venv/` and `Userdata/` belong to the machine. They sit inside
  `Sourcerer_files/`, which an update will replace whole, so the updater must
  carry both across — never take them from an archive, never overwrite them.
- The launchers find `Sourcerer_files/` from their own location, so the folder
  can live anywhere and be renamed freely.
- The version lives in `Sourcerer_files/VERSION`. The README title is a copy
  the workflow keeps in step; `launch.py` prints it from the file.
