# Updater

Read before working on `updater.py`, the swap helper, the update archive (the traps inherited from TrackImage and Sourcerer's own). Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

## Inherited from TrackImage -- they apply to the updater too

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
  archive of the newest commit instead, which the unpacking already accepts. The
  Windows app's Beta is the rolling `beta` release instead (macOS and Linux apps: none): its version is the
  first `vX.Y` of its notes, so its files go up before the notes change.
- **Everything here is written in English — file and folder names included.**

## Sourcerer's own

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
  for repair only. **Sourcerer.zip is compared with the SHA-256 GitHub states for the release asset**
  (`_stage(..., expected_sha)`, as the installers are; v0.106's audit: it was not) -- Beta and a repair take GitHub's own archive, which has none.
- **Every step goes to `Userdata/Logs/update.log` the moment it happens**
  (v0.5 wrote it only at the end, so a helper that died left nothing), and
  every exit path restarts Sourcerer -- on Windows in a console of its own
  (`cmd /c` with CREATE_NEW_CONSOLE). The next start, also one by hand, puts
  the last run's outcome into the activity log once (`update_seen`). Simulated on
  Linux (swap, rollback, restart); the first real run on Windows and macOS is
  still to be watched.
