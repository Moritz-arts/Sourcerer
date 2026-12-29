"""Paths, the version and the settings' defaults. Everything imports this; it imports nothing of ours."""
import os
import pathlib
import sys

# True in the standalone builds (PyInstaller: Sourcerer.exe, the macOS app, the AppImage; the Android app, .github/android): Python
# is inside, there is no venv, no launch.py and no pip. Windows is ONE executable that unpacks itself
# to a temp folder (ROOT is that folder: static files and VERSION, read only); the AppImage and the
# macOS app hold the unpacked program (ROOT is inside them).
FROZEN = bool(getattr(sys, "frozen", False))
ROOT = pathlib.Path(getattr(sys, "_MEIPASS", "") or pathlib.Path(__file__).resolve().parent.parent)  # Sourcerer_files/
# The folder with the launchers -- or the one Sourcerer.exe is in.
INSTALL = pathlib.Path(sys.executable).resolve().parent if FROZEN else ROOT.parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
STATIC = ROOT / "static"
REPO = "Moritz-arts/Sourcerer"


def system_env():
    """The environment for a program of the system's (xdg-open, /bin/sh). PyInstaller points LD_LIBRARY_PATH at Sourcerer's own libraries,
    older than the system's: with them /bin/sh itself died on CachyOS ("symbol lookup error") and no browser ever opened. Our own children
    (gallery-dl, QtWebEngineProcess) need the variable, so it is taken out here and not for the whole process."""
    env = dict(os.environ)
    if FROZEN and sys.platform.startswith("linux"):
        env.pop("LD_LIBRARY_PATH", None)
        if env.get("LD_LIBRARY_PATH_ORIG"):          # what the user had set, kept by PyInstaller
            env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
    return env


# Machine state: never shipped, never replaced by an update.
# Beside the program wherever that is ours and writable: the repository (Sourcerer_files/Userdata) and
# the Windows build (Userdata/ next to the executable). Not inside a macOS .app (signed, and read-only
# when opened from the disk image) nor an AppImage (a read-only mount): there it lives in the user's own
# data folder.
APPIMAGE = os.environ.get("APPIMAGE") if sys.platform.startswith("linux") else None
_HOME_DATA = None
if FROZEN and sys.platform == "darwin":
    _HOME_DATA = pathlib.Path.home() / "Library" / "Application Support" / "Sourcerer"
elif FROZEN and APPIMAGE:
    _HOME_DATA = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share") / "Sourcerer"
elif sys.platform == "android":
    _HOME_DATA = pathlib.Path.home()        # the app's own folder: no other app can read the logins in it
if _HOME_DATA:
    USERDATA = _HOME_DATA / "Userdata"
elif FROZEN:
    USERDATA = INSTALL / "Userdata"
    # Up to v0.21 the Windows build was a folder with Userdata inside Sourcerer_files/. Somebody who
    # puts the one-file build over it keeps their data where it is.
    _OLD = INSTALL / "Sourcerer_files" / "Userdata"
    if _OLD.is_dir() and not USERDATA.exists():
        USERDATA = _OLD
else:
    USERDATA = ROOT / "Userdata"
DB_PATH = USERDATA / "sourcerer.db"
LOG_DIR = USERDATA / "Logs"
# The log files, in the order to look in: (file, title, what is in it and when to look there). Shown by the log viewer and
# written into Logs/README.txt, so the one who looks knows which file holds what.
LOG_FILES = (
    ("sourcerer.log", "Program log", "What Sourcerer did, with the time: syncs, followed accounts, logins, sites that rest, errors. "
     "Look here first; Problems shows only the warnings and errors."),
    ("console.log", "Console", "What the program printed by itself, and its crashes (tracebacks): a start that fails, a window that "
     "closes alone. Little else; the story is in the program log."),
    ("update.log", "Updates", "Every step of the last updates, written by the update helper. Look here when an update did not happen."),
    ("setup.log", "Installer", "The Windows installer's own log of the last update by Sourcerer-Windows.exe (technical). Only when "
     "that update failed."),
)
# Sourcerer keeps no pictures of its own. These two folders were made by v0.32 and older (profile pictures, small copies
# of the newest posts); db.init removes them, and security.wipe still names them.
AVATARS = USERDATA / "Avatars"        # (the profile pictures were here until v0.89: avatars.py moves them)
PREVIEWS = USERDATA / "Previews"
ARTISTS = USERDATA / "Artists"          # the kept profile pictures, one file per artist, named for the artist (avatars.py)
# An update is unpacked here: inside Userdata, which the update carries
# across, so the install folder never shows a stray staging folder.
UPDATE_DIR = USERDATA / "_update"
# Where new files go until a folder is chosen in Settings -- inside the
# installation, so nothing is written elsewhere without being asked. Where Userdata is out
# of sight (macOS' Library, a hidden .local) the pictures go to a folder the user can find.
DEFAULT_LIBRARY = (pathlib.Path.home() / "Pictures" / "Sourcerer") if _HOME_DATA else USERDATA / "Library"
if sys.platform == "android":
    DEFAULT_LIBRARY = pathlib.Path(os.environ["SOURCERER_DOWNLOADS"]) / "Sourcerer"      # (the one place an app may fill without asking)

# The crawler convention (as Googlebot's): "Mozilla/5.0 (compatible; ...)" names
# Sourcerer and where it comes from, and passes the CDNs that challenge any
# User-Agent not starting with Mozilla/5.0 -- pixiv's Cloudflare did, for logged-in requests.
USER_AGENT = "Mozilla/5.0 (compatible; Sourcerer/%s; +https://github.com/%s)" % (VERSION, REPO)

# The hours Automatic refresh can be set to (Settings > Auto-download); 0 is off.
REFRESH_CHOICES = (0, 3, 6, 8, 12, 24, 168)

# Every setting and what it is until somebody changes it. Stored as text.
DEFAULTS = {
    "library": "",              # empty: DEFAULT_LIBRARY
    # File names (sync._final_path): <prefix>_<name>_<suffix>, only the pieces that are there. The name is the site's own ('original') or the artist's next number ('number').
    "name_base": "original",    # 'original' or 'number'
    "name_prefix": "artist",    # 'none', 'artist', 'date' (the day the post was made) or 'source' (the site: X, Pixiv, ...)
    "name_suffix": "none",      # the same four
    "theme": "system",          # 'system', 'light', 'dark'
    "tile_logo": "1",           # '0': no site mark on the pictures of the gallery
    "browse_window": "7",       # All artists reaches back this many days first ('0': everything); "Load older" goes on (gallery.py)
    # Settings > Auto-download. refresh_hours is Automatic refresh: the cards with auto-download are read and download what they find this often while Sourcerer runs
    # ('0': never by itself) -- and an artist without it, opened by hand, is read again when its last look is older than this (sync._cooling, gallery.fresh_for).
    "refresh_hours": "8",       # one of REFRESH_CHOICES (twelve until v0.91)
    "scan_on_start": "1",       # '1': every start refreshes the cards with auto-download that are due, and looks for new accounts the logins follow
    "autostart": "0",           # '1': Sourcerer starts with Windows, without a window, and keeps running when its window is closed (autostart.py)
    "import_follows": "1",      # '1': the accounts a login follows become artists in the list (follows.py; Manage Accounts)
    # The one speed choice (net.PROFILES says what each level is): how many files at once, how many requests to one site, the pauses, the
    # gap between artists on a site where a login can get banned, the pace of its files, how pictures are asked for. A site that is
    # touchier -- pixiv, Patreon, X, the boorus, every login -- keeps its own lower limit (net.HOSTS) whatever is chosen.
    "speed": "normal",          # 'careful', 'normal' or 'fast'
    "day_limits": "0",          # '0': the daily limits (Settings > Speed & safety) stop nothing -- requests are only counted; '1': a site that spends its day's budget rests (net.spend). Every guard is off by default (net.GUARDS; the others are the setting `guards`, outside this list)
    "channel": "stable",        # updates: 'stable' (the latest release) or 'beta' (the main branch)
    "gdl_updated": "",          # when gallery-dl was last brought up to date (weekly)
    "update_seen": "",          # the update helper's last run that was already reported
}
