"""Start with Windows, in the background (Settings > Auto-download > Run in the background when Windows starts).

One per-user entry -- HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run, no administrator, nothing for other accounts --
starts Sourcerer with --background when the user logs in: the server and the schedulers run (the automatic refresh, the downloads, the
follow lists) and no window opens, so a master password has nothing to hide and nothing to ask for. Opening Sourcerer again asks the
running one to hand over (server.focus): it restarts into a window, and when that window is closed it goes on in the background again
(desktop.main) for as long as the setting is on.

Windows only: elsewhere supported() is False, the page hides the switch and the server refuses it. This is the one thing Sourcerer writes
outside its own folder, which is why the entry is taken out again when the switch goes off, on a Reset (security.wipe) and by the installer's
uninstall (Sourcerer.iss). It is made again at every start while the setting is on (refresh), so a moved or updated program is found.
"""
import logging
import pathlib
import sys

from . import config

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "Sourcerer"


def supported():
    return sys.platform == "win32"


def command():
    """The command line the entry runs. The standalone Sourcerer.exe is its own program; a start from source runs the venv's pythonw.exe (no console
    window) on app.py, the same thing launch.py starts once its checks are done -- a launcher would show a console at every login."""
    if config.FROZEN:
        return '"%s" --background' % sys.executable
    python = pathlib.Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    return '"%s" "%s" --background' % (windowless if windowless.is_file() else python, config.ROOT / "app.py")


def enabled():
    """Whether the entry is there (whatever it runs)."""
    if not supported():
        return False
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
        return "Starting with the computer is only set up for Windows."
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
        log.exception("start-with-Windows entry")
