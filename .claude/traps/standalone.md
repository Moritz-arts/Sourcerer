# The standalone downloads

Read before working on the installer, the disk images and the AppImage: PyInstaller, `.github/exe/`, `config.FROZEN`, their self-update. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

Beside Sourcerer.zip, for people without Python (Pikura's way: an installer or app per system). **No portable
copies -- a zip or tar.gz of the one-file build: the user, 2026-11-30, "never again portable versions"; do not bring them back.**
PyInstaller, one runner per system, `.github/workflows/build-exe.yml` +
`.github/exe/build.py`. Output (`build-exe/assets/`): **Windows** `Sourcerer-Windows.exe` (Inno Setup,
`Sourcerer.iss`, per user, no admin); **macOS** `Sourcerer-macOS-arm64.dmg` /
`-x86_64.dmg`; **Linux** `Sourcerer-Linux.AppImage`. They are attached on a
release (by hand, or `publish.yml` calls it for the release it made), and built and tested on pull
requests, and for every new version of main the Windows installer alone, as the one rolling `beta` prerelease (the Windows app's Beta, CLAUDE.md; macOS and Linux have none: a Mac runner GitHub had no capacity for kept the first Beta from coming out). `.github/exe/smoke.py` starts every
file like a user *before* it is attached -- a failing check keeps that system's files off the release
(`fail-fast: false`: the other systems still publish). It is **not** a replacement: the repository stays the
program. **The README leads with the four apps; Sourcerer.zip (launchers, system Python, in-app updater) stands below them for other
systems and advanced users** (v0.99, the user, 2026-12-03: "do I need the zip at all?" -- kept, because only it updates itself on every system,
has a Beta of every commit of main and runs where no app does: Linux on ARM, a glibc older than Ubuntu 22.04's). **Never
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
program started with `--gallery-dl` (dispatched first thing in `app.py`) and is brought up to date without pip (below); no Python for the swap helper, so **an installed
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
*venv* and *reinstall* repairs are hidden, and *Restart* starts the program with `--restart`, which waits until the old one stopped answering (an AppImage restarts through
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
- **The apps fetch gallery-dl themselves** (v1.127, `_gdl._fetch_newest`, `_newer`; until then only a new build brought one, and a macOS or Linux app waited for the next Stable release while X stayed
  broken): the wheel PyPI names (plain Python, checked against PyPI's SHA-256) goes to `Userdata/gallery-dl/program/<version>/`, is tried out with the app's own Python (`--gallery-dl --probe`,
  `gdl_run.probe`: every module imported, so one that needs a package or a stdlib module PyInstaller left out fails there) and only then marked `works`. Every run names the folder in
  `SOURCERER_GDL_PROGRAM` and `gdl_run.main` puts it in front of `sys.path` -- which wins over the bundled copy only because PyInstaller 6 finds its modules through `sys.path` (`PyiFrozenFinder`), not
  through an importer of its own ahead of it; `smoke.py` runs a copy under another number and would show it if that changed. The bundled one is used again as soon as a new app carries a newer
  one. The folder of the version before stays until the next upgrade: a listing may still read from it. PyInstaller switches `.pyc` files off, `gdl_run.main` switches them on for the fetched copy. `checks.py`
  (`gdl_fetch_checks`, a made-up PyPI).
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
- **What the build machine lacks, the AppImage lacks.** PyInstaller only warns about a library it cannot find and leaves it out: up to v1.128 the
  AppImage had none of the xcb plugin's libraries. Mint and Zorin have no `libxcb-cursor0`; CachyOS has everything, but its new `libxkbcommon-x11`
  met our old `libxkbcommon` and Qt aborted (`xkb_context_ref: Assertion`). `build-exe.yml` installs them on the runner, and `build.py` stops when one
  of `XCB` is not in the bundle. The other way round, `libstdc++`, `libgcc_s` and `libgbm` are **dropped** (`DROP`): the system's graphics drivers load
  into the program and are built against the system's newer ones.
- **A program of the system's must not inherit `LD_LIBRARY_PATH`** (`config.system_env`). PyInstaller points it at our libraries; with our old
  `libreadline`, `/bin/sh` itself died on CachyOS ("symbol lookup error"), so xdg-open opened no browser when the window failed -- Sourcerer ran and
  nothing was to be seen -- and Restart and the in-app update never came back (AppRun is a `/bin/sh` script). `desktop._SystemBrowser` stands in front of
  every `webbrowser.open`. **Do not take the variable out of the whole process**: `QtWebEngineProcess` finds `libnss3` and `libxkbfile` only through it.
  A runner shows none of this, it has the libraries the build has. How it was found and checked: the released file in Docker
  (`linuxmintd/mint22-amd64`, `cachyos/cachyos`; as a normal user, `/tmp/.X11-unix` of an Xvfb shared in; Wayland through `weston --backend=headless`).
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
