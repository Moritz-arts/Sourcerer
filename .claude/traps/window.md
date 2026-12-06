# The window

Read before working on pywebview, the Windows title bar and docking, bringing the window forward, the background start and its icon. Part of the project notes (`.claude/CLAUDE.md`); keep it honest in the same commit as the change.

- **Never set `argtypes` on `ctypes.windll.user32`'s functions: it is one object for the whole process.** `desktop._custom_frame` did, on
  `SetWindowPos`, and pywebview's own window move calls `SetWindowPos(..., None, None, ...)` for the width and height -- a `c_int` argtype
  refuses `None`, so every drag of the window threw `ctypes.ArgumentError: argument 5` (2752 tracebacks in one `console.log`) and **the window
  could not be moved** (v0.37-v0.39, found in the user's console.log: `on_script_notify` -> `window.move` -> `SetWindowPos`). Sourcerer's own
  calls use `server.own_user32()` (a `WinDLL` of its own). A traceback that repeats thousands of times in `console.log` is a bug the user lives with.
- **pywebview 6 turned `FOLDER_DIALOG` into a deprecated function.** Passing it
  as the dialog type opens nothing; use `FileDialog.FOLDER` (with a fallback
  for 5.x), as `server.pick_folder` does.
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
