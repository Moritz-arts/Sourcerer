"""Start with the computer, in the background (Settings > Auto-download > Run in the background when Windows starts / when you log in).

One entry of the user's own -- no administrator, nothing for other accounts -- starts Sourcerer with --background when the user logs in: the
server and the schedulers run (the automatic refresh, the downloads, the follow lists) and no window opens, so a master password has nothing
to hide and nothing to ask for. Opening Sourcerer again asks the running one to hand over (server.focus): it restarts into a window, and when
that window is closed it goes on in the background again (desktop.main) for as long as the setting is on.

    Windows  HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run, value "Sourcerer"
    macOS    ~/Library/LaunchAgents/app.sourcerer.background.plist: a launch agent, run at the login of a desktop session (v0.106)
    Linux    $XDG_CONFIG_HOME/autostart/sourcerer.desktop: the desktop's own autostart list, freedesktop.org's (v0.106)

This is the one thing Sourcerer writes outside its own folder, which is why the entry is taken out again when the switch goes off, on a Reset
(security.wipe) and by the Windows installer's uninstall (Sourcerer.iss; an app or AppImage that is deleted leaves its file behind, which then
starts nothing). It is made again at every start while the setting is on (refresh), so a moved or updated program is found.
"""
import logging
import os
import pathlib
import plistlib
import re
import sys

from . import config

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "Sourcerer"
LABEL = "app.sourcerer.background"          # the launch agent's name (macOS)


def supported():
    return sys.platform in ("win32", "darwin") or sys.platform.startswith("linux")


def when():
    """The switch's words for this system."""
    return "Windows starts" if sys.platform == "win32" else "you log in"


def argv():
    """What the entry runs. The standalone program is its own (an AppImage the file itself: its inner binary vanishes with its mount); a start from
    source runs the venv's Python on app.py -- on Windows its pythonw.exe (no console window), the same thing launch.py starts once its checks are
    done: a launcher would show a console at every login."""
    if config.FROZEN:
        return [config.APPIMAGE or sys.executable, "--background"]
    python = pathlib.Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    return [str(windowless if sys.platform == "win32" and windowless.is_file() else python), str(config.ROOT / "app.py"), "--background"]


def command():
    """Windows' command line for argv()."""
    return " ".join(a if a.startswith("--") else '"%s"' % a for a in argv())


def _exec_line():
    """argv() as a desktop entry's Exec: each argument quoted, `"` `` ` `` `$` `\\` escaped by the quoting rule and every backslash once more by the
    string rule on top (freedesktop.org's Desktop Entry spec), `%` doubled (it starts a field code)."""
    def one(a):
        a = re.sub(r'([\\"`$])', r"\\\1", a.replace("%", "%%"))
        return '"%s"' % a.replace("\\", "\\\\")
    return " ".join(one(a) for a in argv())


def path():
    """The entry's file (macOS, Linux)."""
    if sys.platform == "darwin":
        return pathlib.Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "autostart" / "sourcerer.desktop"


def _content():
    if sys.platform == "darwin":
        # LimitLoadToSessionType Aqua: only a desktop login starts it, never an SSH session. No KeepAlive: Quit means quit.
        return plistlib.dumps({"Label": LABEL, "ProgramArguments": argv(), "RunAtLoad": True, "LimitLoadToSessionType": "Aqua"})
    return ("[Desktop Entry]\nType=Application\nName=Sourcerer\nComment=Sourcerer in the background\nExec=%s\n"
            "Terminal=false\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n" % _exec_line()).encode("utf-8")


def enabled():
    """Whether the entry is there (whatever it runs)."""
    if not supported():
        return False
    if sys.platform != "win32":
        return path().is_file()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, VALUE)
        return True
    except OSError:
        return False


def apply(on):
    """Make the entry, or take it out. Returns None when it worked, else what went wrong in words."""
    if not supported():
        return "Starting with the computer is not set up for this system."
    if sys.platform != "win32":
        where = path()
        try:
            if on:
                where.parent.mkdir(parents=True, exist_ok=True)
                tmp = where.with_name(where.name + ".tmp")
                tmp.write_bytes(_content())
                os.replace(tmp, where)
            else:
                where.unlink(missing_ok=True)
        except OSError as e:
            log.warning("the start-at-login file could not be %s: %s", "made" if on else "removed", e)
            return "Sourcerer could not %s its start-at-login file %s (%s)." % ("write" if on else "remove", where, e)
        return None
    import winreg
    try:
        if on:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, command())
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, VALUE)
            except FileNotFoundError:
                pass                                       # (it was not there)
    except OSError as e:
        log.warning("the start-with-Windows entry could not be %s: %s", "made" if on else "removed", e)
        return "Windows would not let Sourcerer %s its entry in the startup list (%s)." % ("make" if on else "remove", e)
    return None


def refresh(on):
    """At every start: with the setting on the entry is written again (the program may have moved, a venv been rebuilt); with it off, a leftover entry
    -- the setting was reset, a backup came back -- is taken out. Never raises."""
    if not supported():
        return
    try:
        if on or enabled():
            apply(on)
    except Exception:
        log.exception("start-at-login entry")
