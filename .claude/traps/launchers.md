# Launchers

Read before working on the three start scripts and `launch.py`: finding Python, the venv, the console. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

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
  PyInstaller 6.22.3 supports it, `pythonnet` up to 3.15), the actions are `checkout` / `setup-python` / `upload-artifact` v7, `download-artifact` v8 (the pair upload v7 / download v8 is the one its README shows). Before moving to the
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
  **`running.json` is written before the server answers** (`desktop.main`: `_announce`, then `serve_forever`; v0.107): served first, a start that
  pinged the port and then read the file got the last Sourcerer's (the smoke test's `--background` start on macOS: `"background": false`, an old pid).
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
