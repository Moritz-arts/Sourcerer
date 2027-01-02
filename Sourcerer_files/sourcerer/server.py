"""The Flask app the window talks to: a JSON API under /api and the static page.

It listens on 127.0.0.1 only -- nothing here is meant to be reachable from
another machine.
"""
import collections
import datetime
import hmac
import io
import json
import math
import logging
import os
import platform
import random
import re
import subprocess
import sys
import threading
import time
import urllib.parse

import requests
from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from . import accounts, autostart, avatars, config, db, follows, gallery, imaging, net, recommend, security, social, sources, sync, tray, updater
from .sources import booru

log = logging.getLogger(__name__)
app = Flask(__name__, static_folder=None)
WINDOW = None          # set by desktop.py when a pywebview window is open
CUSTOM_FRAME = False   # desktop.py took the window's title bar off: the page draws the buttons for it
URL = ""               # where this server answers, for a second start to open
HEADLESS = False       # a background Sourcerer (--background, or a window closed while "run in the background" is on): no window, and none can be made in this process
LAST_SEEN = [time.monotonic()]   # when a page last asked for anything
LAYOUTS = ("together", "per_source")
DEDUPES = ("keep_all", "best", "master")
# What Settings may change, and the values each may take.
CHOICES = {"name_base": ("original", "number"), "name_prefix": ("none", "artist", "date", "source"), "name_suffix": ("none", "artist", "date", "source"),
           "theme": ("system", "light", "dark"), "refresh_hours": tuple(str(h) for h in config.REFRESH_CHOICES),
           "autostart": ("0", "1"), "import_follows": ("0", "1"), "channel": ("stable", "beta"),
           "tile_logo": ("0", "1"), "scan_on_start": ("0", "1"),
           "speed": tuple(net.PROFILES), "day_limits": ("0", "1"),
           "browse_window": ("0", "7", "14", "30", "90")}


def _background(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def _status(s):
    """What the dot says: ok (green); login or warn (yellow -- it works, with a
    catch: a login, a bot check, a site asking to slow down); error or
    unsupported (red -- nothing comes from it); unknown (grey, not checked yet)."""
    if not s["supported"]:
        return "unsupported"
    if s["last_error"]:
        if s["last_error"].startswith(net.LOGIN_PREFIX):
            return "login"
        return "warn" if s.get("last_level") == "warn" else "error"
    return "ok" if s["last_checked"] else "unknown"


def _has_files(folder):
    """True at the first file under the folder; False when it is gone or holds none. Stops at that first file:
    the list asks this for every card on every poll, and a folder can hold thousands (a card with none is one failed call). What the system or a
    cut-off download leaves is no file: a folder emptied in the Finder keeps its .DS_Store (Explorer: Thumbs.db, desktop.ini; a download: .<hex>.part),
    and the cloud stayed green on a card with no picture at all."""
    dirs = []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.is_file() and not (e.name.startswith(".") or e.name.lower() in ("thumbs.db", "desktop.ini")):
                    return True
                if e.is_dir():
                    dirs.append(e.path)
    except OSError:
        return False
    return any(_has_files(d) for d in dirs)


def _artists():
    lib = sync.library()                                  # once: it is a query, and there can be thousands of cards
    protections = sources.poipiku.protections()           # (once, too: the artist's password and the posts a listing could not open)
    with db.connect() as con:
        artists = [dict(r) for r in con.execute(
            "SELECT a.*, (SELECT COUNT(*) FROM files f WHERE f.artist_id = a.id "
            "AND f.path IS NOT NULL) AS file_count FROM artists a ORDER BY a.name COLLATE NOCASE")]
        # One query for every source, not one per card: the page asks for all of this again and again while a
        # sync runs, and with a thousand follows three queries a card were most of the answer's time.
        mine = {}
        # file_count: what is in the library; files_all: every file the source ever listed, a duplicate that was not kept included
        # (it was posted all the same) -- the page's "images posted" counts from it.
        for r in con.execute("SELECT s.*, (SELECT COUNT(*) FROM files f WHERE f.source_id = s.id "
                             "AND f.path IS NOT NULL) AS file_count, (SELECT COUNT(*) FROM files f WHERE f.source_id = s.id) AS files_all "
                             "FROM sources s ORDER BY s.artist_id, s.id"):
            s = dict(r)
            s.pop("pending_keys", None)                       # up to 400 keys a source, only sync.pending_down reads them
            mine.setdefault(r["artist_id"], []).append(s)
        spent = {p["key"] for p in accounts.problems()}
        for a in artists:
            a["sources"] = []
            for s in mine.get(a["id"], []):
                # Recognised afresh on every read, so better detection reaches
                # sources saved before it (a pixiv link once stored as Mastodon).
                s.update(sources.describe(s["url"]), master=s["id"] == a["master_source_id"])
                if s["kind"] == "poipiku":
                    s.update({k: v for k, v in protections(s["url"]).items() if v})      # {"password", "locked"}: only what there is
                s["status"] = _status(s)
                if s["status"] in ("ok", "unknown") and spent and sources.account_key(s["url"]) in spent:
                    s["status"] = "login"       # (the last look went well, but the login it used ran out since: green would say it still works)
                a["sources"].append(s)
            a["path"] = str(sync.artist_folder(a, lib))
            # Nothing on disk (the folder emptied, deleted, or never filled): an auto-download cloud is amber. Asked of every card, not
            # only of those with auto-download on: the page turns that on without reading the list again, and kept green.
            a["empty"] = not _has_files(a["path"])
            a["folder"] = a["folder"] or ""
            a["avatar"] = 1 if a.pop("avatar_url", None) else 0      # the page only needs to know there is one (/api/avatar)
            a.pop("avatar_headers", None)
    return artists


def _apart():
    """The pairs of cards the user said are not the same artist ([a, b], a < b): the merge dialogs leave them out."""
    with db.connect() as con:
        return [[r["a"], r["b"]] for r in con.execute("SELECT a, b FROM apart")]


def _display_name(name):
    return re.sub(r"\s+", " ", name or "").strip()[:200]


def name_from_url(url):
    """A name when no site says one: the account part of the link."""
    site = sources.site_for(url)
    named = site.account_name(url) if getattr(site, "account_name", None) else ""
    if named:                                             # a forum's member: "index.php?media/users/name.12" is not "index.php"
        return named
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    tags = (query.get("tags") or query.get("q") or [""])[0].split()
    if tags:                                              # a booru's tag search: the first tag (rule34.us calls them q)
        return re.sub(r"_\((?:artist|cosplayer)\)$", "", tags[0]).replace("_", " ")
    parts = [p for p in urllib.parse.urlparse(url).path.split("/") if p]
    parts = [p for p in parts if p.lower() not in ("profile", "users", "user", "members", "media",
                                                  "c", "u", "en", "gallery", "artworks")]
    name = urllib.parse.unquote(parts[0] if parts else urllib.parse.urlparse(url).hostname or "")
    name = name.lstrip("@").split("@", 1)[0]
    name = re.sub(r"\.bsky\.social$", "", name)
    return re.sub(r"\.\d+$", "", name)                    # XenForo: name.123


def _guess_name(urls):
    """(the first source's own display name, the link it belongs to); failing that, the account in a link."""
    for url in urls:
        try:
            info = sources.profile(url)
            if info and info.get("name"):
                return _display_name(info["name"]), url
        except Exception as e:
            log.info("no name from %s: %s", url, net.reason(e))
    return (_display_name(name_from_url(urls[0])), None) if urls else ("", None)


def _clean(body):
    urls = []
    for url in body.get("sources") or []:
        url = sources.normalize(url)
        # Compared after normalising: "site/@a/media" and "https://site/@a" are one.
        if url and url not in urls:
            urls.append(url)
    name, shown = _display_name(body.get("name")), (None, None)
    if not name:                                          # named by the artist's @name where an address has one; the name the site shows stays an alias
        shown = _guess_name(urls)
        name = follows.card_name(urls, shown[0])
    if not name:
        return None, "Give the card a name or at least one link."
    folder = (body.get("folder") or "").strip()
    if folder:
        folder = os.path.abspath(os.path.expanduser(folder))
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            return None, "This folder cannot be used: %s" % e
    return {"name": name, "shown": shown, "urls": urls, "master": sources.normalize(body.get("master") or ""),
            "folder": folder or None,
            "layout": body.get("layout") if body.get("layout") in LAYOUTS else "together",
            "dedupe": body.get("dedupe") if body.get("dedupe") in DEDUPES else "best",
            "auto_download": 1 if body.get("auto_download") else 0}, None


def _keep_passwords(body, urls):
    """The passwords the card dialog sent for its PoiPiku links ({link: password}) are kept per account. One that changed makes the account's next look walk
    everything again (a source that went to its end stops at the first known page, and the posts a password opens were never listed) and drops its snapshots,
    which lack those posts: a gallery opened from a fresh one would not show them."""
    changed = []
    for raw, password in (body.get("passwords") or {}).items():
        url = sources.normalize(raw) if isinstance(raw, str) else ""
        if url in urls and sources.kind_of(url) == "poipiku" and isinstance(password, str) and sources.poipiku.set_password(url, password):
            changed.append(url)
    if changed:
        with db.connect() as con:
            for url in changed:
                con.execute("UPDATE sources SET complete = 0, resume = NULL WHERE url = ?", (url,))
                con.execute("DELETE FROM snapshots WHERE source_id IN (SELECT id FROM sources WHERE url = ?)", (url,))


def _save(con, artist_id, data):
    """Keep the sources still listed (with their history), add new, drop the rest."""
    current = {r["url"]: r["id"] for r in con.execute(
        "SELECT id, url FROM sources WHERE artist_id = ?", (artist_id,))}
    removed = False
    for url, sid in current.items():
        if url not in data["urls"]:
            con.execute("DELETE FROM sources WHERE id = ?", (sid,))
            removed = True
    if removed:                      # the kept profile picture may have been that account's: it goes, the next look takes one from what is left
        con.execute("UPDATE artists SET avatar_url = NULL, avatar_headers = NULL, avatar_checked = NULL, avatar_for = NULL, avatar_file = NULL, avatar_hash = NULL WHERE id = ?", (artist_id,))
        avatars.drop(artist_id)
    for url in data["urls"]:
        if url not in current:
            con.execute("INSERT INTO sources (artist_id, url, kind, alias) VALUES (?, ?, ?, ?)",
                        (artist_id, url, sources.kind_of(url), data["shown"][0] if url == data["shown"][1] and not current else None))
            con.execute("UPDATE followed SET own = 1 WHERE url = ?", (url.lower(),))     # added by hand: a logout of the list's login leaves it
    master = con.execute("SELECT id FROM sources WHERE artist_id = ? AND url = ?",
                         (artist_id, data["master"])).fetchone()
    con.execute("UPDATE artists SET name = ?, layout = ?, dedupe = ?, master_source_id = ?, "
                "folder = ?, auto_download = ?, listed = 0 WHERE id = ?", (data["name"], data["layout"], data["dedupe"],
                                                               master[0] if master else None, data["folder"],
                                                               data["auto_download"], artist_id))


def _open(path):
    os.makedirs(path, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "android":
        import webview
        webview.show_folder(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], env=config.system_env())


def _shutdown():
    """Close Sourcerer so the update helper can take over."""
    def run():
        time.sleep(0.8)                         # the answer reaches the page first
        if WINDOW is not None:
            try:
                WINDOW.destroy()
                time.sleep(3)             # main() returns once the window is gone
            except Exception:
                pass
        tray.stop()                             # (os._exit leaves Windows no time to drop the icon: it would stay as a ghost until the pointer passes over it)
        os._exit(0)
    _background(run)


def tray_follow():
    """The icon in Windows' notification area (tray.py) is there while Sourcerer is in the background: it runs without a window (--background), or "Run in the
    background when Windows starts" is on, so the window's close leaves it running. Asked at the start and whenever that switch changes."""
    if not tray.supported():
        return
    try:
        if HEADLESS or (autostart.supported() and db.get_setting("autostart") == "1"):
            tray.start(come_forward, _shutdown, "Sourcerer v%s" % config.VERSION)
        else:
            tray.stop()
    except Exception:
        log.exception("tray icon")


# ---- page --------------------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory(config.STATIC, "index.html")


# What the page keeps for itself (view, sort order, picture size, hidden sites, ...) lives in Userdata, not in the web view:
# the window picks a free port at every start and the origin -- and with it localStorage -- changes with the port (pywebview
# keeps none of it anyway), so every start and every update began with the page's defaults. The page puts its `sourcerer.*`
# keys back from /api/ui.js before app.js runs and sends every change to /api/ui. Not in config.DEFAULTS: /api/settings never shows it.
UI_KEY, UI_KEYS, UI_VALUE = "ui_prefs", 80, 8000
_ui_lock = threading.Lock()


def _ui_prefs():
    try:
        saved = json.loads(db.get_setting(UI_KEY, "{}"))
    except ValueError:
        return {}
    return saved if isinstance(saved, dict) else {}


@app.get("/api/ui.js")
def ui_script():
    resp = app.response_class("window.UI_PREFS = %s;" % json.dumps(_ui_prefs()).replace("<", "\\u003c"), mimetype="text/javascript")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.post("/api/ui")
def ui_save():
    sent = _body()
    with _ui_lock:
        saved = _ui_prefs()
        for key, value in sent.items():
            if not isinstance(key, str) or not key.startswith("sourcerer.") or len(key) > 80:
                continue
            if value is None:
                saved.pop(key, None)
            elif isinstance(value, str) and len(value) <= UI_VALUE and (key in saved or len(saved) < UI_KEYS):
                saved[key] = value
        db.set_setting(UI_KEY, json.dumps(saved))
    return jsonify(ok=True)


@app.get("/static/<path:name>")
def static_file(name):
    return send_from_directory(config.STATIC, name)


@app.get("/favicon.ico")
def favicon():
    return send_from_directory(config.STATIC, "favicon.ico", mimetype="image/vnd.microsoft.icon")


@app.before_request
def _seen():
    LAST_SEEN[0] = time.monotonic()


_LOCAL = ("127.0.0.1", "localhost")
_APP_KEY = os.environ.pop("SOURCERER_KEY", "")


@app.before_request
def _app_only():
    """Android: every app on the phone can reach 127.0.0.1, and they are strangers to each other. The app that started this Sourcerer gave it a
    key and its own page a cookie with it (Server.java, unlock); a request without it is another app's."""
    if _APP_KEY and not hmac.compare_digest(request.cookies.get("sourcerer_app", "").encode(), _APP_KEY.encode()):
        abort(403)


@app.before_request
def _same_origin():
    """Only Sourcerer's own page may change anything. Any web page in the
    user's browser could otherwise POST to 127.0.0.1 -- a form needs no
    permission -- and log accounts in or out, or start syncs. A page from
    elsewhere names itself in Origin; a renamed host (DNS rebinding) shows in Host --
    for a read too: /api/state holds every account the user follows."""
    host = urllib.parse.urlsplit("//" + (request.host or ""))
    if host.hostname not in _LOCAL:
        abort(403)
    # A read from another site's page: a <script> of /api/ui.js would hand it the page's preferences (a script runs in the page that
    # loads it), an <img> of /api/recommended?fresh=1 makes Sourcerer ask the sites with the user's logins. Only the page itself may
    # be reached from elsewhere (a link to it). "same-site" is another port of this machine: another program's page, not ours.
    if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and request.path != "/":
        abort(403)
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None
    origin = request.headers.get("Origin")
    seen = urllib.parse.urlsplit(origin) if origin else None
    if seen is not None and (seen.hostname not in _LOCAL or seen.port != host.port):
        abort(403)
    return None


# What answers while the master password has not been given: the page itself, the launcher's ping and
# focus, the lock's own calls, the reset (the way out of a forgotten password) and the window's bar.
_OPEN = ("/", "/favicon.ico", "/api/ui.js", "/api/ping", "/api/focus", "/api/lock", "/api/unlock", "/api/reset",
         "/api/window")          # the window's own bar: a locked window must still move, minimize and close


@app.before_request
def _locked():
    if not security.enabled() or request.path in _OPEN or request.path.startswith("/static/"):
        return None
    if security.valid(request.cookies.get(security.COOKIE)):
        return None
    return jsonify(error="Sourcerer is locked.", locked=True), 401


def _unlocked_answer(token, **fields):
    resp = jsonify(ok=True, **fields)
    if token:
        resp.set_cookie(security.COOKIE, token, httponly=True, samesite="Strict")
    else:
        resp.delete_cookie(security.COOKIE)
    return resp


@app.get("/api/lock")
def lock_state():
    on = security.enabled()
    return jsonify(enabled=on, locked=on and not security.valid(request.cookies.get(security.COOKIE)), **window_state())


@app.post("/api/unlock")
def unlock():
    try:
        token = security.unlock(str(_body().get("password") or ""))
    except security.Locked as e:
        return jsonify(error=str(e), wait=e.wait), 429
    if token is None:
        return jsonify(error="That is not the password."), 401
    return _unlocked_answer(token)


@app.post("/api/security/password")
def master_password():
    """Set, change or (new empty) remove the master password; the one who does it stays unlocked."""
    body = _body()
    try:
        token = security.set_password(str(body.get("new") or ""), str(body.get("current") or ""))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return _unlocked_answer(token, enabled=security.enabled())


@app.post("/api/security/lock")
def lock_now():
    security.lock(request.cookies.get(security.COOKIE))
    return _unlocked_answer(None)


@app.post("/api/reset")
def reset_everything():
    """A fresh install: logged out of everything, cards, settings, caches, logs and the master password
    gone; the library stays. Answers while locked too -- a forgotten password must not end the program --
    and asks for the word RESET so no click does it by accident."""
    if str(_body().get("confirm") or "") != "RESET":
        return jsonify(error="Type RESET to confirm."), 400
    if sync.status()["running"]:
        return jsonify(error="Wait for the running sync to finish, or cancel it."), 409
    try:
        done = security.wipe()
    except Exception as e:
        log.exception("reset failed")
        return jsonify(error="The reset stopped: %s" % net.reason(e)), 500
    try:
        updater.restart()
    except Exception:
        log.exception("restart after the reset failed")
        return jsonify(ok=True, done=done, message="Sourcerer was reset. Close it and start it again."), 200
    _shutdown()
    return jsonify(ok=True, done=done, message="Sourcerer was reset and restarts in a moment.")


@app.get("/api/ping")
def ping():
    return jsonify(app="sourcerer", version=config.VERSION, pid=os.getpid())


@app.post("/api/focus")
def focus():
    """A second start of Sourcerer asks this one to come forward instead."""
    return jsonify(come_forward())


def come_forward():
    """Show Sourcerer: what a second start asks for (/api/focus) and what a click on the tray icon does. Returns the answer for the page."""
    if WINDOW is not None:
        try:
            _forward(WINDOW)
        except Exception as e:
            log.info("could not bring the window forward: %s", e)
    elif HEADLESS:
        # Started with Windows, or its window was closed: this process has no window and the window loop of the GUI can be started only once per process, so it
        # hands over -- the Restart button's way: a new Sourcerer waits for this one to go and opens its window. A sync that runs now is picked up by the
        # refresh at its start (a source that was not finished is read again, one that was is left alone).
        try:
            updater.restart()
            _shutdown()
            return {"ok": True, "restarting": True}
        except Exception:
            log.exception("could not hand over to a window")
            import webbrowser
            webbrowser.open(URL)
    else:
        import webbrowser
        webbrowser.open(URL)
    return {"ok": True}


def _forward(window):
    """Bring the window to the front and leave its state alone. pywebview's restore() sets the state to Normal on Windows and on
    Qt -- a maximized window shrank at every second start -- and Qt's on_top flip re-creates the native window (a new window id;
    the window manager may place it anew). Only a minimized window is restored, and to what it was."""
    native = window.native
    if sys.platform == "win32":
        if int(native.WindowState) == 1 and HWND[0]:                     # FormWindowState.Minimized
            _win32()["user32"].ShowWindow(HWND[0], 9)                    # SW_RESTORE: maximized again if it was
        elif int(native.WindowState) == 1:
            window.restore()
        window.show()
        window.on_top = True          # the only way past Windows' focus-stealing guard
        window.on_top = False
    elif hasattr(native, "windowState"):                                 # Qt
        _qt_forwarder(native).forward()
    else:                             # GTK, Cocoa: restore() brings a minimized window back and does nothing else
        window.restore()
        window.show()


_QT = []


def _qt_forwarder(native):
    """Qt's widgets belong to the GUI thread and this is a server thread; only slots can be invoked from outside, and QWidget's
    activateWindow() is none. So a small QObject with a slot of its own lives in the GUI thread and does the bringing forward there."""
    if not _QT:
        from qtpy import QtCore

        class Forwarder(QtCore.QObject):
            def __init__(self, window):
                super().__init__()
                self.window = window
                self.moveToThread(window.thread())

            @QtCore.Slot()
            def _forward(self):
                window, flag = self.window, QtCore.Qt.WindowState
                state = window.windowState()
                if state & flag.WindowMinimized:                         # back to maximized if it was, not to normal
                    window.setWindowState((state & ~flag.WindowMinimized) | flag.WindowActive)
                window.raise_()
                window.activateWindow()

            def forward(self):
                QtCore.QMetaObject.invokeMethod(self, "_forward", QtCore.Qt.ConnectionType.QueuedConnection)
        _QT.append(Forwarder(native))
    return _QT[0]


@app.post("/api/quit")
def quit_app():
    _shutdown()
    return jsonify(ok=True)


@app.get("/api/state")
def state():
    rows = accounts.accounts()
    # The card dialog lists the sites with a saved login (even one that ran out:
    # the link then says so) -- a site is its accounts' key before the colon.
    have = {a["key"].split(":", 1)[0] for a in rows if a["logged_in"] and _shown(a["key"])}
    on = {s.LABEL: s.KIND in have for s in sources.SITES}
    return jsonify(version=config.VERSION, library=sync.library(), sep=os.sep,
                   sites=[s.LABEL for s in sources.SITES], settings=db.settings(), speed=net.speed_state(full=request.args.get("speed") == "full"),
                   fields=[{"label": label, "example": example, "logged_in": on.get(label, False)}
                           for label, example in sources.FIELDS],
                   logins=accounts.problems(rows), pauses=net.pauses(),
                   artists=_artists(), apart=_apart(), sync=sync.status(), window=WINDOW is not None, android=sys.platform == "android", autostart=autostart.supported(), autostart_when=autostart.when(), **window_state())


# ---- artist cards --------------------------------------------------------------

@app.post("/api/detect")
def detect():
    """What a pasted link is, and whether the account behind it answers."""
    url = sources.normalize(_body().get("url"))
    if not url:
        return jsonify(error="That is not a link."), 400
    info = dict(url=url, name=_display_name(name_from_url(url)), **sources.describe(url))
    if not info["supported"]:
        info["status"] = "unsupported"
        return jsonify(info)
    try:
        p = sources.profile(url) or {}
        info.update(status="ok", name=_display_name(p.get("name")) or info["name"],
                    handle=p.get("handle", ""), from_site=bool(p.get("name")) and not p.get("from_link"))
    except Exception as e:
        why = net.reason(e)
        info.update(status="login" if why.startswith(net.LOGIN_PREFIX) else net.level(e), error=why)
    info["account"] = note = _login_note(url, info["status"])
    if note and (note["need"] == "required" or note["expired"]) and info["status"] == "ok":
        # The account is there, but nothing downloads without the login (or the login ran out): yellow, not green.
        info.update(status="login", error=note["why"] if not note["expired"] else "the login ran out: log in again under Manage Accounts")
    return jsonify(info)


def _login_note(url, status):
    """What the card dialog says under a link about its login, or None.
    need: required -- nothing comes without one; recommended -- part of it
    does not; a login that ran out is said either way."""
    key = sources.account_key(url)
    if not key:
        return None
    need, why = sources.login_need(url)
    if status == "login":
        need, why = "required", why or "This site shows it to logged-in accounts only."
    logged_in = accounts.logged_in(key)
    expired = accounts.expired(key)
    if (logged_in and not expired) or (not need and not expired):
        return None
    return {"key": key, "label": accounts.label(key), "need": need or "recommended", "why": why,
            "expired": expired, "kind": accounts.kind(key)}


@app.post("/api/artists")
def create_artist():
    body = _body()
    data, error = _clean(body)
    if error:
        return jsonify(error=error), 400
    with db.connect() as con:
        artist_id = con.execute("INSERT INTO artists (name) VALUES (?)", (data["name"],)).lastrowid
        _save(con, artist_id, data)
    _keep_passwords(body, data["urls"])
    _absorb_listed(artist_id, data["urls"])
    _background(sync.check_card, artist_id)
    if body.get("download_now"):
        sync.enqueue([artist_id], mode="download")
    return jsonify(id=artist_id)


@app.put("/api/artists/<int:artist_id>")
def update_artist(artist_id):
    body = _body()
    data, error = _clean(body)
    if error:
        return jsonify(error=error), 400
    with db.connect() as con:
        row = con.execute("SELECT * FROM artists WHERE id = ?", (artist_id,)).fetchone()
        if not row:
            return jsonify(error="This card no longer exists."), 404
        _move_folder(con, artist_id, sync.artist_folder(row),
                     sync.artist_folder(dict(row, name=data["name"], folder=data["folder"])))
        _save(con, artist_id, data)
    _keep_passwords(body, data["urls"])
    _absorb_listed(artist_id, data["urls"])
    _background(sync.check_card, artist_id)
    if body.get("download_now"):
        sync.enqueue([artist_id], mode="download")
    return jsonify(ok=True)


def _absorb_listed(artist_id, urls):
    """A card made by hand for an account that is in the list already (a followed one, only listed)
    takes that card over -- two cards would sync the same account twice."""
    mine = sorted({u.lower() for u in urls})
    if not mine:
        return
    with db.connect() as con:
        others = [r[0] for r in con.execute(
            "SELECT DISTINCT s.artist_id FROM sources s JOIN artists a ON a.id = s.artist_id WHERE a.listed = 1 "
            "AND a.id != ? AND lower(s.url) IN (%s)" % ",".join("?" * len(mine)), [artist_id] + mine)]
    for other in others:
        try:
            sync.merge(artist_id, other)
        except (sync.Busy, KeyError, ValueError) as e:
            log.info("listed card %s not taken over: %s", other, e)


def _move_folder(con, artist_id, src, dst):
    """The folder follows the card -- renamed or moved elsewhere -- so one artist
    never ends up in two folders. Across drives that would mean copying the
    whole collection inside a click; there the new files simply go to dst."""
    if src == dst or not src.is_dir() or dst.exists():
        return
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.rename(src, dst)
    except OSError as e:
        log.info("folder not moved (%s); new files go to %s", e, dst)
        return
    for row in con.execute("SELECT id, path FROM files WHERE artist_id = ? AND path IS NOT NULL",
                           (artist_id,)).fetchall():
        if row["path"].startswith(str(src) + os.sep):
            con.execute("UPDATE files SET path = ? WHERE id = ?",
                        (str(dst) + row["path"][len(str(src)):], row["id"]))


@app.delete("/api/artists/<int:artist_id>")
def delete_artist(artist_id):
    # The files stay on disk: they are the user's now, in the user's library.
    # What Sourcerer knew about them goes to the archive, so a card made again
    # for this artist takes them over instead of downloading them once more.
    sync.cancel(artist_id)
    avatars.forget(artist_id)                    # (the kept profile picture goes with the card -- first: the card's name is what finds the file)
    with db.connect() as con:
        con.execute("INSERT OR REPLACE INTO archive (remote_key, sha256, path, post_url, posted, "
                    "phash, width, height, size, adopted) SELECT remote_key, sha256, path, post_url, posted, "
                    "phash, width, height, size, adopted FROM files WHERE artist_id = ? AND path IS NOT NULL",
                    (artist_id,))
        con.execute("DELETE FROM artists WHERE id = ?", (artist_id,))
    return jsonify(ok=True)


_avatar_failed = {}                      # (artist id, address) -> when the site did not give it: not asked again for 10 minutes
_avatar_busy = set()                     # (artist id, address) being looked for again in the background
_avatar_gate = threading.Semaphore(3)    # ... at most three at once: a page of old ones must not become a burst
_avatar_lock = threading.Lock()


def _avatar_again(artist_id, url, headers):
    """A kept picture older than avatars.DAYS: shown as it is, looked for again in the background (once at a time per card; a failure
    keeps the old file and waits ten minutes)."""
    key = (artist_id, url)
    with _avatar_lock:
        if key in _avatar_busy or time.monotonic() - _avatar_failed.get(key, -1e9) < 600:
            return
        _avatar_busy.add(key)

    def run():
        try:
            with _avatar_gate:
                avatars.fetch(artist_id, url, headers)
        except Exception:
            _avatar_failed[key] = time.monotonic()
        finally:
            with _avatar_lock:
                _avatar_busy.discard(key)
    _background(run)


@app.get("/api/avatar/<int:artist_id>")
def avatar(artist_id):
    """The artist's profile picture: the kept file when there is one (avatars.py; looked for again after avatars.DAYS days, in the
    background), else fetched from the address the site gave (artists.avatar_url), made small and kept."""
    with db.connect() as con:
        row = con.execute("SELECT avatar_url, avatar_headers, avatar_for FROM artists WHERE id = ?", (artist_id,)).fetchone()
    url = row["avatar_url"] if row else None
    if not url:
        abort(404)
    kept = avatars.read(artist_id, row["avatar_for"], url)
    if kept:
        data, age = kept
        if age >= avatars.DAYS:
            _avatar_again(artist_id, url, row["avatar_headers"])
    else:
        key = (artist_id, url)
        if time.monotonic() - _avatar_failed.get(key, -1e9) < 600:
            abort(404)
        try:
            data = avatars.fetch(artist_id, url, row["avatar_headers"])
        except net.SlowDown:
            abort(503)                          # (the site rests: no line per card, and no ten minutes of "failed" -- the picture comes as soon as the rest ends)
        except Exception as e:
            log.info("profile picture of card %d: %s", artist_id, net.reason(e))
            _avatar_failed[key] = time.monotonic()
            abort(404)
    resp = app.response_class(data, mimetype="image/jpeg")
    resp.cache_control.max_age = 86400          # the page asks with ?v=<when the address was looked for>
    return resp


_icons = collections.OrderedDict()       # host -> the site's icon as PNG: memory only, as the profile pictures are
_icon_failed = {}                        # host -> until when the site's lookup is not repeated: an hour when it answered with no icon, ICON_FLAKY when it failed (down, busy)
_icon_hosts = [0.0, {}]                  # host -> the places its sources sit at (a forum may sit in a folder), looked up at most once a minute
_icon_locks = {}                         # host -> one lock: fifty tiles of one forum ask for its icon at once, and the site is asked once
_icon_standin = {}                       # host -> when the host's root stood in for a forum's own icon (the root may be another site): looked for again after ICON_STANDIN
ICONS_KEPT = 300
ICON_STANDIN = 600
ICON_MISS, ICON_FLAKY = 3600, 300
_LINK_TAG = re.compile(r"<link\b[^>]*>", re.I)


def _attr(tag, name):
    m = re.search(r"(?<![\w-])%s\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))" % name, tag, re.I)
    return next((g for g in m.groups() if g is not None), "") if m else ""


def _icon_links(page, base):
    """The addresses a page names for its icon, best first: what a tab shows (rel "icon" or "shortcut icon", the largest declared size first), then its touch icons. A vector
    (SVG) or a data address is no picture the program can read. The first link only was tried before (a forum that names an SVG first, or a small and a large icon, got none)."""
    found = []
    for tag in _LINK_TAG.findall(page):
        words = _attr(tag, "rel").lower().split()
        href = _attr(tag, "href").strip()
        if not href or ("icon" not in words and not any(w.startswith("apple-touch-icon") for w in words)):
            continue
        if href.lower().startswith("data:") or re.search(r"\.svg($|[?#])", href, re.I) or "svg" in _attr(tag, "type").lower():
            continue
        size = re.match(r"(\d+)x\d+", _attr(tag, "sizes").lower())
        try:
            url = urllib.parse.urljoin(base + "/", href)
            if urllib.parse.urlsplit(url).scheme != "https":
                continue
        except ValueError:             # "//[bad", an unfilled "//[site_url]/...": one broken address ends neither the lookup nor the good ones after it
            continue
        found.append(("icon" not in words, -min(int(size.group(1)) if size else 32, 256), url))
    return [url for _kind, _size, url in sorted(found, key=lambda f: f[:2])]


def _flaky(e):
    """A failure that may pass -- the site is down or busy (5xx, 429, no answer) -- as against an answer that says there is no icon (404, 403, no picture)."""
    code = getattr(getattr(e, "response", None), "status_code", None)
    return code == 429 or (isinstance(code, int) and code >= 500) or isinstance(e, (net.requests.Timeout, net.requests.ConnectionError))


def _site_icon_from(host, bases=()):
    """The icon of a site, as PNG bytes: at each place a source of it sits at -- a forum may sit in a folder, and then its own front page names its icon, where the host's
    root is another site or a bot check -- its /favicon.ico, else the icons that front page names, best first; the host's own root comes last. Only public https addresses.
    Returns (icon, stand_in, flaky): stand_in is True when the host's root gave it although the host has places of its own -- the root may be another site, so the caller looks again later;
    flaky is True when there is none and a place failed (the site is down or busy) instead of answering, so the caller looks again soon.
    (None, False, flaky) when there is none (said once, at the end: a missing favicon.ico is the usual case where the page names its icon). A resting site raises SlowDown."""
    root = "https://" + host
    places = list(bases) + ([root] if root not in bases else [])
    fallback = root not in bases
    why, asked, flaky = "", set(), False

    def get(url):
        nonlocal why, flaky
        if url in asked or not net.public_https(url):
            return None
        asked.add(url)
        try:
            ctype, raw = net.fetch_picture(url, limit=1 << 20, allow_video=False)
            return imaging.site_icon(io.BytesIO(raw))
        except net.SlowDown:
            raise
        except Exception as e:
            why, flaky = net.reason(e), flaky or _flaky(e)
            return None
    for base in places:
        stand_in = fallback and base == root
        icon = get(base + "/favicon.ico")
        if icon:
            return icon, stand_in, False
        try:                           # the page names its icon (a PNG, a sized one) when favicon.ico is not there
            page = net.fetch_bytes(base + "/", limit=300 << 10).decode("utf-8", "replace")
            urls = _icon_links(page, base)
        except net.SlowDown:
            raise
        except Exception as e:         # a page that cannot be read is no reason to end the lookup (the old code's blanket except)
            why, flaky = net.reason(e), flaky or _flaky(e)
            continue
        for url in urls:
            icon = get(url)
            if icon:
                return icon, stand_in, False
    log.info("no icon for %s (%s): its mark stands in", host, why or "none named")
    return None, False, flaky


def _icon_places():
    """host -> the places its sources sit at: a forum's base (scheme, host and the folder it is in), else the host itself."""
    places = {}
    with db.connect() as con:
        urls = [r[0] for r in con.execute("SELECT url FROM sources")]
    for url in urls + recommend.addresses():
        host = sources._host(url)
        base = sources.xenforo._base(url) if sources.xenforo.match(url) else "https://" + host
        if base not in places.setdefault(host, []):
            places[host].append(base)
    return places


@app.get("/api/site-icon/<host>")
def site_icon(host):
    """The icon of a site that has a source or was offered as one (a Mastodon server, a forum, a booru, a site the page has no mark of), for the
    lists and chips that name it. Only those hosts: a page cannot make Sourcerer fetch anywhere else. Memory only; the page falls back to the
    software's own mark (siteLogo)."""
    host = host.lower()
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
        abort(404)
    now = time.monotonic()
    if now - _icon_hosts[0] > 60 or host not in _icon_hosts[1]:        # (a card or an offer of this minute: the page would show no icon for ten)
        _icon_hosts[1] = _icon_places()
        _icon_hosts[0] = now
    if host not in _icon_hosts[1]:
        abort(404)
    with _icon_locks.setdefault(host, threading.Lock()):
        with _avatar_lock:
            data = _icons.get(host)
            stood = _icon_standin.get(host)
            if data is not None and stood is not None and time.monotonic() - stood > ICON_STANDIN:
                _icons.pop(host, None)          # a root's icon that stood in for the forum's own (its places failed then): look again
                _icon_standin.pop(host, None)
                data = None
            if data is not None:
                _icons.move_to_end(host)
        if data is None:
            if time.monotonic() < _icon_failed.get(host, 0):
                abort(404)
            try:
                data, stand_in, flaky = _site_icon_from(host, _icon_hosts[1].get(host, ()))
            except net.SlowDown:
                abort(503)                      # (the site rests: no line, and not "failed" for an hour; the page asks again after ICON_RETRY)
            if data is None:
                _icon_failed[host] = time.monotonic() + (ICON_FLAKY if flaky else ICON_MISS)     # a site that was down for a moment gets its icon when it is back, not an hour later
                abort(404)
            with _avatar_lock:
                _icons[host] = data
                if stand_in:
                    _icon_standin[host] = time.monotonic()
                else:
                    _icon_standin.pop(host, None)
                while len(_icons) > ICONS_KEPT:
                    _icon_standin.pop(_icons.popitem(last=False)[0], None)
    resp = app.response_class(data, mimetype="image/png")
    resp.cache_control.max_age = 86400
    return resp


# ---- syncing -------------------------------------------------------------------

@app.post("/api/sync")
def start_sync():
    body = _body()
    ids = [int(body["artist_id"])] if body.get("artist_id") else None
    # sources: only these of the card (Browse: download what the filter shows). mode: "download" to
    # download, "refresh" to only look, "order" to put the saved files in the listing's order; none: the card's auto-download decides.
    only = [int(i) for i in body.get("sources") or []] if ids else None
    mode = body.get("mode") if body.get("mode") in ("download", "refresh", "order") else None
    # There is no Refresh all (v0.85): an artist is read when it is opened and its last look is older than Automatic refresh, by its own Refresh, and --
    # with auto-download -- by the automatic refresh and the one at every start (sync.scheduler). The accounts the logins follow are asked for new ones
    # from Manage Accounts (/api/follows/refresh). A call with no artist and no mode asks for nothing.
    if ids is None and mode is None:
        return jsonify(error="Name an artist."), 400
    return jsonify(added=sync.enqueue(ids, only=only, mode=mode))


@app.post("/api/follows/refresh")
def refresh_follows():
    """Manage Accounts > Refresh follows: every login's list of followed accounts is read for new ones (the cheap lists at once; X's, pixivFanbox's and
    Fantia's keep their minimum between two looks: a whole list read on every press would be an account's day -- the log says which were left)."""
    if db.get_setting("import_follows") != "1":
        return jsonify(error="Switch on \"Add the accounts I follow\" first."), 400
    follows.look_async(asked=True)
    return jsonify(ok=True)


@app.post("/api/artists/<int:artist_id>/auto-download")
def set_auto_download(artist_id):
    """The card's switch: a sync that finds new posts downloads them too."""
    on = 1 if _body().get("on") else 0
    with db.connect() as con:
        if not con.execute("UPDATE artists SET auto_download = ?, listed = listed AND ? = 0 WHERE id = ?",
                           (on, on, artist_id)).rowcount:
            abort(404)
    return jsonify(ok=True, auto_download=on)


@app.post("/api/artists/<int:artist_id>/favorite")
def set_favorite(artist_id):
    """The star: only a mark in the list -- it changes nothing about syncing."""
    on = 1 if _body().get("on") else 0
    with db.connect() as con:
        if not con.execute("UPDATE artists SET favorite = ? WHERE id = ?", (on, artist_id)).rowcount:
            abort(404)
    return jsonify(ok=True, favorite=on)


# ---- acting as the user's login: follow, react, search (social.py) ----

def _social(fn):
    """A social call's answer, or what kept it from happening, said so the page can show it."""
    try:
        return jsonify(fn())
    except social.Unsupported as e:
        return jsonify(error=str(e)), 400
    except sources.LoginRequired as e:
        return jsonify(error=str(e), login=True), 401
    except LookupError as e:
        return jsonify(error=str(e)), 404
    except net.SlowDown as e:
        return jsonify(error=str(e)), 503
    except Exception as e:
        log.warning("social: %s", net.reason(e))
        return jsonify(error=net.reason(e)), 502


@app.post("/api/artists/<int:artist_id>/follows")
def artist_follows(artist_id):
    """Whether the login follows each of the card's Mastodon, Misskey and Bluesky accounts: one request per account, asked when the artist is opened.
    With "source" and "on": follow or unfollow that one. (The other sites' stay out of the gallery's head: the user, 2027-01-02.)"""
    body = _body()
    with db.connect() as con:
        rows = [dict(r) for r in con.execute("SELECT id, url FROM sources WHERE artist_id = ?", (artist_id,))]
    rows = [r for r in rows if social.supported(r["url"])]
    if "source" in body:
        row = next((r for r in rows if r["id"] == body.get("source")), None)
        if not row:
            abort(404)
        return _social(lambda: dict(social.follow(row["url"], bool(body.get("on"))), source=row["id"], site=sources.site_name(row["url"])))

    def each():
        out = []
        for r in rows:
            entry = {"source": r["id"], "site": sources.site_name(r["url"]), "url": r["url"]}
            try:
                entry.update(social.relation(r["url"]))
            except Exception as e:
                entry["error"] = str(e) if isinstance(e, (social.Unsupported, sources.LoginRequired, LookupError)) else net.reason(e)
            out.append(entry)
        return out
    return _social(each)


@app.post("/api/follow")
def follow_url():
    """Follow (or with on: false unfollow) an account a search found, as the user's login on its site."""
    body = _body()
    url = str(body.get("url") or "")
    if not url.startswith("https://"):
        abort(400)
    return _social(lambda: social.follow(url, body.get("on", True) is not False))


@app.post("/api/gallery/reactions")
def gallery_reactions():
    """The reactions of an item's post as the login sees them; with "what" and "on", one is given or taken back."""
    body = _body()
    try:
        kind, post = gallery.post_of(body.get("gallery") if isinstance(body.get("gallery"), str) else "", int(body.get("n") or 0))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410
    except (TypeError, ValueError, IndexError):
        abort(400)
    if not body.get("what"):
        return _social(lambda: {"reactions": social.reactions(post, kind)})
    return _social(lambda: {"reactions": social.react(post, str(body["what"]), bool(body.get("on")), kind)})


@app.get("/api/recommended")
def recommended():
    """The Recommended view: what the logins' sites suggest (recommend.py). Asked when the view opens -- from memory for half an hour -- and with fresh=1 by its Refresh."""
    return jsonify(recommend.get(fresh=request.args.get("fresh") == "1"))


@app.get("/api/recommended/works")
def recommended_works():
    """A suggestion's newest pictures, for its row: one look at its account the first time. ?u= is a suggestion's address, one the listing gave."""
    _own_page()
    try:
        return jsonify(recommend.works(request.args.get("u", "")))
    except KeyError:
        abort(404)
    except Exception as e:
        return jsonify(error=net.reason(e)), 502


@app.get("/api/recommended/work")
def recommended_work():
    return _small_picture(lambda: recommend.work(request.args.get("u", ""), request.args.get("k", "")))


@app.post("/api/recommended/dismiss")
def recommended_dismiss():
    """Keep a suggestion's accounts ("urls") out for good; on: false with none brings every dismissed one back. "apart": the accounts of Merge sources."""
    body = _body()
    urls, on = [u for u in body.get("urls") or [] if isinstance(u, str)], body.get("on", True) is not False
    if on and not (urls and all(u.startswith("https://") for u in urls)):
        abort(400)
    setting = recommend.APART if body.get("apart") else recommend.SETTING
    return jsonify(dismissed=[recommend.dismiss(u, on, setting) for u in urls or [""]][-1])


@app.get("/api/recommended/more")
def recommended_more():
    """Merge sources: further accounts of the artists who have a card, from what their profiles said when they were read. No site is asked."""
    return jsonify(recommend.more())


@app.get("/api/recommended/face")
def recommended_face():
    """The profile picture of one account Merge sources offers ("u") for a card ("card"): asked for when its row is in sight."""
    _own_page()
    try:
        return jsonify(recommend.face(request.args.get("u") or "", request.args.get("card", type=int)))
    except KeyError:
        abort(404)
    except Exception as e:
        return jsonify(error=e.args[0] if isinstance(e, sources.LoginRequired) and e.args else net.reason(e)), 502


@app.post("/api/artists/<int:artist_id>/accounts")
def add_account(artist_id):
    """An account Merge sources offered for this card ("url") joins it, as one from a follow list does: the card keeps everything else."""
    try:
        url = recommend.listed(str(_body().get("url") or ""), artist_id)
    except KeyError:
        abort(404)
    with db.connect() as con:
        if not con.execute("SELECT 1 FROM artists WHERE id = ?", (artist_id,)).fetchone():
            abort(404)
        other = con.execute("SELECT artist_id FROM sources WHERE lower(url) = ?", (url.lower(),)).fetchone()
        if other and other[0] != artist_id:
            return jsonify(error="Another card has this account: Merge sources puts the two together."), 409
        if not other:
            con.execute("INSERT INTO sources (artist_id, url, kind) VALUES (?, ?, ?)", (artist_id, url, sources.kind_of(url)))
            con.execute("UPDATE followed SET own = 1 WHERE url = ?", (url.lower(),))      # added by hand: a logout of the list's login leaves it
    _background(sync.check_card, artist_id)
    return jsonify(ok=True)


@app.get("/api/recommended/picture/<int:generation>/<int:n>")
def recommended_picture(generation, n):
    """A suggestion's profile picture by its number in the last listing: the page never names an address for the server to fetch."""
    _own_page()
    try:
        data = recommend.picture(generation, n)
    except KeyError:
        abort(404)
    except net.SlowDown:
        abort(503)
    except Exception as e:
        log.info("picture of a suggestion: %s", net.reason(e))
        abort(404)
    resp = app.response_class(data, mimetype="image/jpeg")
    resp.cache_control.max_age = 3600
    return resp


@app.post("/api/search")
def search_artists():
    """Accounts by name on Mastodon, Misskey and Bluesky, through the user's logins: for "Find an artist"."""
    return _social(lambda: {"found": social.search(str(_body().get("q") or ""))})


@app.get("/api/search/tags")
def search_tags():
    """Tags of one booru by name ("Find an artist", ?on=<host>&q=); without a host, the boorus that can be asked."""
    host, query = request.args.get("on") or "", request.args.get("q") or ""
    if not host:
        return jsonify(boorus=[{"host": h, "name": b[1]} for h, b in booru.BOORUS.items()])
    if host not in booru.BOORUS:
        return jsonify(error="Sourcerer does not know this booru."), 400
    # (what stands in the way of a card of it: rule34.xxx and Gelbooru list posts only with an API key)
    need, why = booru.login_need("https://%s/" % host)

    def ask():
        with net.interactive():                # (somebody waits: ahead of a sync that lists the same booru)
            return {"found": booru.find(host, query), "note": why if need == "required" and not accounts.logged_in("booru:" + host) else ""}
    return _social(ask)


@app.post("/api/artists/<int:artist_id>/merge")
def merge_artist(artist_id):
    """The card becomes part of the card named in "into": its sources and files move over."""
    try:
        into = int(_body().get("into") or 0)
    except (TypeError, ValueError):
        return jsonify(error="Pick a card."), 400
    try:
        moved = sync.merge(into, artist_id)
    except KeyError:
        abort(404)
    except (ValueError, sync.Busy) as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, moved=moved)


@app.post("/api/apart")
def set_apart():
    """"These are not the same artist" ({pairs: [[a, b], ...], apart: true}), or taken back (apart: false); {clear: true} forgets all."""
    body = _body()
    with db.connect() as con:
        if body.get("clear"):
            con.execute("DELETE FROM apart")
        else:
            for pair in body.get("pairs") or []:
                try:
                    a, b = sorted(int(x) for x in pair)
                except (TypeError, ValueError):
                    return jsonify(error="Pick two cards."), 400
                if a == b:
                    continue
                if body.get("apart", True):
                    ok = all(con.execute("SELECT 1 FROM artists WHERE id = ?", (x,)).fetchone() for x in (a, b))
                    if ok:
                        con.execute("INSERT OR IGNORE INTO apart (a, b) VALUES (?, ?)", (a, b))
                else:
                    con.execute("DELETE FROM apart WHERE a = ? AND b = ?", (a, b))
    return jsonify(ok=True, apart=_apart())


@app.post("/api/sync/focus")
def focus_sync():
    """Browse opened this artist: if it waits in the queue it is next."""
    return jsonify(ok=sync.focus(int(_body().get("artist_id") or 0)))


@app.post("/api/sync/cancel")
def cancel_sync():
    body = _body()
    if body.get("all"):
        sync.cancel_all()
        return jsonify(ok=True)
    return jsonify(ok=sync.cancel(int(body.get("artist_id") or 0)))


@app.get("/api/sync")
def sync_status():
    # (`frame` / `drag` ride along: the bar can become the title bar after the page loaded -- see desktop._custom_frame)
    return jsonify(dict(sync.status(), pauses=net.pauses(), follows=follows.version, **window_state()))


@app.get("/api/thumb/<int:file_id>")
def thumb(file_id):
    """A downloaded picture, made small in memory -- no thumbnail files on disk."""
    with db.connect() as con:
        row = con.execute("SELECT path FROM files WHERE id = ?", (file_id,)).fetchone()
    if not row or not row["path"] or not os.path.isfile(row["path"]):
        abort(404)
    try:
        data = imaging.preview(row["path"], max(240, min(1600, request.args.get("s", 480, type=int))))
    except Exception:
        abort(404)
    resp = app.response_class(data, mimetype="image/jpeg")
    resp.cache_control.max_age = 7 * 86400       # the page asks with ?v=<the file's hash>
    return resp


# ---- the gallery -----------------------------------------------------------------------

def _own_page():
    """GETs skip _same_origin. These answer with what the user's logins fetched,
    so a page from elsewhere (Sec-Fetch-Site) or a renamed host gets nothing."""
    host = urllib.parse.urlsplit("//" + (request.host or ""))
    if host.hostname not in _LOCAL or request.headers.get("Sec-Fetch-Site") == "cross-site":
        abort(403)


def _body():
    """The JSON body as a dict: anything else is a request no page of ours sends."""
    body = request.get_json(force=True, silent=True)
    if body is None:
        return {}
    if not isinstance(body, dict):
        abort(400)
    return body


@app.post("/api/gallery/open")
def gallery_open():
    try:
        # No artist: every card (All artists). recommended: a suggestion, by its address (recommend.preview).
        artist_id = int(_body().get("artist_id") or 0) or None
        if _body().get("recommended"):
            return jsonify(gallery.open_gallery(preview=recommend.preview(str(_body()["recommended"]))))
        opened = gallery.open_gallery(artist_id)
        if artist_id:                      # the address of its profile picture, when no look has found it yet
            with db.connect() as con:
                lacking = con.execute("SELECT 1 FROM artists WHERE id = ? AND avatar_url IS NULL AND avatar_checked IS NULL",
                                      (artist_id,)).fetchone()
            if lacking:
                _background(sync.refresh_avatar, artist_id)
        return jsonify(opened)
    except (TypeError, ValueError):
        abort(400)
    except KeyError:
        abort(404)


@app.post("/api/gallery/more")
def gallery_more():
    body = _body()
    try:
        return jsonify(gallery.more(body.get("gallery") or "", body.get("n") or gallery.PAGE))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410


@app.post("/api/gallery/new")
def gallery_new():
    """The new posts the look at the sites found above what the gallery opened with."""
    gallery_id = _body().get("gallery")
    try:
        return jsonify(gallery.take_new(gallery_id if isinstance(gallery_id, str) else ""))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410


@app.post("/api/gallery/older")
def gallery_older():
    gallery_id = _body().get("gallery")
    try:
        return jsonify(gallery.older(gallery_id if isinstance(gallery_id, str) else ""))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410


@app.post("/api/gallery/info")
def gallery_info():
    """What the site knows of one picture besides its listing (a forum's title, description, date, author, views)."""
    body = _body()
    try:
        return jsonify(gallery.info(body.get("gallery") if isinstance(body.get("gallery"), str) else "", int(body.get("n") or 0)))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410
    except (TypeError, ValueError):
        abort(400)
    except Exception as e:
        return jsonify(error=net.reason(e)), 502


@app.post("/api/gallery/state")
def gallery_state():
    """Which sources are still loading, which are up to date, how many new posts they found."""
    gallery_id = _body().get("gallery")
    try:
        return jsonify(gallery.status(gallery_id if isinstance(gallery_id, str) else ""))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410


@app.post("/api/gallery/saved")
def gallery_saved():
    """The items whose 'in the library' changed since the page last heard (a sync saved them, or the user deleted the file)."""
    gallery_id = _body().get("gallery")
    try:
        return jsonify(items=gallery.saved_changes(gallery_id if isinstance(gallery_id, str) else ""))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410


@app.post("/api/gallery/progress")
def gallery_progress():
    gallery_id = _body().get("gallery")
    try:
        return jsonify(progress=gallery.progress(gallery_id if isinstance(gallery_id, str) else ""))
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410


@app.get("/api/gallery/<gallery_id>/<int:number>/<size>")
def gallery_picture(gallery_id, number, size):
    _own_page()
    if size not in ("thumb", "mid", "large", "whole"):
        abort(404)
    try:
        ctype, data = gallery.picture(gallery_id, number, size)
    except (KeyError, net.NoPicture):
        abort(404)                                  # (a clip with no poster, a zip: the tile keeps its placeholder, nothing to log)
    except net.SlowDown:
        abort(503)                                  # (a site that rests: said once when it began, not once per picture -- 330 lines in 13 minutes drowned the log)
    except Exception as e:
        log.info("gallery picture: %s", net.reason(e))
        abort(502)
    resp = app.response_class(data, mimetype=ctype)
    resp.headers["Cache-Control"] = "no-store"     # in Sourcerer's memory only, not the web view's cache
    # A <video> asks for its file in ranges (and cannot seek or, in some engines, start without them): answer 206 from the bytes in memory.
    return resp.make_conditional(request, accept_ranges=True, complete_length=len(data))


@app.get("/api/overview")
def overview():
    """The Artists view: the newest posts of the cards asked for (?ids=1,2,3), from the snapshots and the library -- no site is asked."""
    _own_page()
    ids = [int(i) for i in re.findall(r"\d+", request.args.get("ids", ""))][:60]
    return jsonify(gallery.overview(ids))


@app.get("/api/snap/<int:source_id>/thumb")
def snap_thumb(source_id):
    """One post of a snapshot, small: the Artists view's pictures. The page names it by its remote key, never by an address."""
    return _small_picture(lambda: gallery.snapshot_picture(source_id, request.args.get("k", "")))


def _small_picture(get):
    _own_page()
    try:
        ctype, data = get()
    except (KeyError, net.NoPicture):
        abort(404)
    except net.SlowDown:
        abort(503)
    except Exception as e:
        log.info("snapshot picture: %s", net.reason(e))
        abort(502)
    resp = app.response_class(data, mimetype=ctype)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/api/gallery/file/<int:file_id>")
def gallery_file(file_id):
    """A downloaded file, whole, for the gallery's large view."""
    _own_page()
    with db.connect() as con:
        row = con.execute("SELECT path FROM files WHERE id = ?", (file_id,)).fetchone()
    if not row or not row["path"] or not os.path.isfile(row["path"]):
        abort(404)
    return send_file(row["path"], conditional=True, max_age=0)


@app.post("/api/gallery/download")
def gallery_download():
    body = _body()
    try:
        item, kept = gallery.download(body.get("gallery") or "", int(body.get("item") or 0))
        return jsonify(item=item, kept=kept)
    except KeyError:
        return jsonify(error="This gallery was closed; open it again."), 410
    except Exception as e:
        return jsonify(error=net.reason(e)), 502


@app.post("/api/gallery/close")
def gallery_close():
    gallery.close(_body().get("gallery") or "")
    return jsonify(ok=True)


HWND = [None]            # the window's handle, read on the window's own thread (desktop._custom_frame)
SNAP = {"rect": None, "restore": None}      # docking: the rect the window was given, and the normal one it had before
EDGE, CORNER = 2, 80     # pixels at 96 dpi: how near the screen's edge the pointer must be to dock, and to a corner for a quarter
_MONITOR = [None]        # the monitor MaximizedBounds was last worked out for
_USER32 = []
_WIN = {}


def own_user32():
    """user32 for Sourcerer's own calls, as a DLL object of its own. `ctypes.windll.user32` is one object for the whole process:
    the argtypes set on its functions reach pywebview's calls too, and pywebview moves a window with SetWindowPos(..., None, None, ...)
    for the width and height, which a c_int argtype refuses -- every drag of the window ended in an ArgumentError and the window
    could not be moved (v0.37-v0.39)."""
    if not _USER32:
        import ctypes
        _USER32.append(ctypes.WinDLL("user32"))
    return _USER32[0]


def _win32():
    """own_user32() with the prototypes and structures Sourcerer's Windows calls need, set up once. They all live here: one
    function given two argtypes by two callers keeps whichever came last."""
    if not _WIN:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                        ("dwFlags", wintypes.DWORD)]
        user32, win, number, flag, point = own_user32(), wintypes.HWND, ctypes.c_int, wintypes.BOOL, wintypes.POINT
        for name, args, result in (
                ("GetWindowLongW", [win, number], ctypes.c_long), ("SetWindowLongW", [win, number, ctypes.c_long], ctypes.c_long),
                ("SetWindowPos", [win, win, number, number, number, number, wintypes.UINT], flag),
                ("GetWindowRect", [win, ctypes.POINTER(wintypes.RECT)], flag),
                ("IsIconic", [win], flag), ("IsZoomed", [win], flag), ("ShowWindow", [win, number], flag),
                ("MonitorFromWindow", [win, wintypes.DWORD], wintypes.HANDLE), ("MonitorFromPoint", [point, wintypes.DWORD], wintypes.HANDLE),
                ("GetMonitorInfoW", [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)], flag),
                ("GetCursorPos", [ctypes.POINTER(point)], flag), ("GetDpiForWindow", [win], wintypes.UINT)):
            function = getattr(user32, name, None)          # (GetDpiForWindow came with Windows 10 1607)
            if function is not None:
                function.argtypes, function.restype = args, result
        _WIN.update(user32=user32, MONITORINFO=MONITORINFO)
    return _WIN


def window_state():
    """What the page needs to dress the window: whether its bar is the window's title bar (`frame`)."""
    return {"frame": "custom" if CUSTOM_FRAME and WINDOW is not None else "native"}


def _maximized():
    try:
        return int(WINDOW.native.WindowState) == 2          # WinForms' FormWindowState.Maximized
    except Exception:
        return False


def _window_rect():
    import ctypes
    from ctypes import wintypes
    rect = wintypes.RECT()
    _win32()["user32"].GetWindowRect(HWND[0], ctypes.byref(rect))
    return (rect.left, rect.top, rect.right, rect.bottom)


def _scale():
    try:
        return (_win32()["user32"].GetDpiForWindow(HWND[0]) or 96) / 96
    except Exception:
        return 1


def _cursor():
    import ctypes
    from ctypes import wintypes
    point = wintypes.POINT()
    _win32()["user32"].GetCursorPos(ctypes.byref(point))
    return point


def _monitor_at(point):
    """((left, top, right, bottom) of the monitor the point is on, and of its work area), or None."""
    import ctypes
    win = _win32()
    user32, info = win["user32"], win["MONITORINFO"]()
    info.cbSize = ctypes.sizeof(info)
    monitor = user32.MonitorFromPoint(point, 2)             # 2: the nearest
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    m, w = info.rcMonitor, info.rcWork
    return (m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom)


def _snapped():
    """Whether the window still sits where Sourcerer docked it (any resize or move of it ends the dock)."""
    if sys.platform != "win32" or not SNAP["rect"] or not HWND[0] or _maximized():
        return False
    try:
        return all(abs(a - b) <= 3 for a, b in zip(_window_rect(), SNAP["rect"]))
    except Exception:
        return False


def keep_taskbar(window):
    """A window without its title bar maximizes over the whole monitor, taskbar included. WinForms lets the form say
    where it goes when maximized (MaximizedBounds): the work area of the monitor it is on, as a position relative
    to that monitor (what WM_GETMINMAXINFO wants). Set again before every maximize -- the window may have moved to
    another monitor -- and once when the bar is taken off; `follow_monitor` does it for the maximizes the page does not
    make (Win+Up, a drag to the top edge). The monitor is asked through user32 with the handle kept from the window's
    own thread: reading `native.Handle` here, on a server thread, may be refused."""
    try:
        import ctypes
        from System.Drawing import Rectangle
        win = _win32()
        user32, info = win["user32"], win["MONITORINFO"]()
        info.cbSize = ctypes.sizeof(info)
        monitor = user32.MonitorFromWindow(HWND[0], 2) if HWND[0] else None          # 2: the nearest monitor
        if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return
        _MONITOR[0] = monitor
        w, m = info.rcWork, info.rcMonitor
        window.native.MaximizedBounds = Rectangle(w.left - m.left, w.top - m.top, w.right - w.left, w.bottom - w.top)
    except Exception as e:
        log.info("maximized bounds not set (the taskbar may be covered): %s", e)


def follow_monitor(window):
    """MaximizedBounds belongs to one monitor. It is worked out again when the window arrives on another one and when a move or
    resize begins (the taskbar may have grown or hidden): a maximize by Win+Up, by a drag to the top edge or from the system menu
    does not pass through the page's button, which was the only place that refreshed it."""
    def moved(sender, args):
        try:
            if HWND[0] and _win32()["user32"].MonitorFromWindow(HWND[0], 2) != _MONITOR[0]:
                keep_taskbar(window)
        except Exception:
            pass
    window.native.LocationChanged += moved
    window.native.ResizeBegin += lambda sender, args: keep_taskbar(window)


def fit_to_screen():
    """The window is made 1280x860 and centred; on a smaller work area (1366x768, 1080p at 150 %) its top -- the page's own bar --
    starts above the screen, out of reach. Pulled back inside the work area of the monitor it opened on."""
    import ctypes
    from ctypes import wintypes
    win = _win32()
    user32, info, rect, hwnd = win["user32"], win["MONITORINFO"](), wintypes.RECT(), HWND[0]
    info.cbSize = ctypes.sizeof(info)
    if not hwnd or user32.IsZoomed(hwnd) or user32.IsIconic(hwnd) or not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return
    monitor = user32.MonitorFromWindow(hwnd, 2)
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return
    work = info.rcWork
    w, h = min(rect.right - rect.left, work.right - work.left), min(rect.bottom - rect.top, work.bottom - work.top)
    x, y = max(work.left, min(rect.left, work.right - w)), max(work.top, min(rect.top, work.bottom - h))
    if (x, y, w, h) != (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top):
        user32.SetWindowPos(hwnd, None, x, y, w, h, 0x0004 | 0x0010)             # SWP_NOZORDER | SWP_NOACTIVATE


# ---- docking ---------------------------------------------------------------------------------------------------------
# pywebview moves the window while the bar is dragged (a SetWindowPos per mouse move, driven from the page). Windows' own docking
# lives in its move loop, which that never enters -- and the loop could not be relied on: v0.60 handed the press to it and on a
# real desktop the window did not move at all. So the move stays pywebview's, and what Windows does at the screen's edge is done
# here, from the pointer's place when the button is let go: a side takes half of the work area, a corner a quarter, the top
# maximizes; a docked or maximized window that is dragged gets its normal size back under the pointer.

def snap_zone(point):
    """Where on the edge of its screen the pointer is, or None: "l" / "r" (half), "tl" "tr" "bl" "br" (a quarter), "max" (the top)."""
    from ctypes import wintypes
    monitors = _monitor_at(point)
    if not monitors:
        return None
    (ml, mt, mr, mb), _ = monitors
    user32, scale = _win32()["user32"], _scale()
    edge, corner = max(1, round(EDGE * scale)), round(CORNER * scale)

    def beyond(dx, dy):           # another monitor lies past this edge: the pointer is only on its way there, as it is not on a screen's rim
        return bool(user32.MonitorFromPoint(wintypes.POINT(point.x + dx, point.y + dy), 0))
    left = point.x <= ml + edge and not beyond(-(edge + 1), 0)
    right = point.x >= mr - 1 - edge and not beyond(edge + 1, 0)
    top = point.y <= mt + edge and not beyond(0, -(edge + 1))
    bottom = point.y >= mb - 1 - edge and not beyond(0, edge + 1)
    near_left, near_right = point.x <= ml + corner, point.x >= mr - 1 - corner
    near_top, near_bottom = point.y <= mt + corner, point.y >= mb - 1 - corner
    if (left or top) and near_left and near_top:
        return "tl"
    if (right or top) and near_right and near_top:
        return "tr"
    if (left or bottom) and near_left and near_bottom:
        return "bl"
    if (right or bottom) and near_right and near_bottom:
        return "br"
    return "l" if left else "r" if right else "max" if top else None


def snap_to(zone, point):
    """Give the window the place of `zone` on the work area of the monitor the pointer is on."""
    if zone == "max":
        keep_taskbar(WINDOW)
        WINDOW.maximize()
        return
    monitors = _monitor_at(point)
    if not monitors:
        return
    left, top, right, bottom = monitors[1]
    width, height = right - left, bottom - top
    half_w, half_h = width // 2, height // 2
    on_left = zone in ("l", "tl", "bl")
    x, w = (left, half_w) if on_left else (left + half_w, width - half_w)
    y, h = (top, height) if zone in ("l", "r") else (top, half_h) if zone in ("tl", "tr") else (top + half_h, height - half_h)
    if _maximized():
        WINDOW.restore()
    if not _snapped():
        SNAP["restore"] = _window_rect()                    # what a drag out of the dock gives back
    user32 = _win32()["user32"]
    user32.SetWindowPos(HWND[0], None, x, y, w, h, 0x0004 | 0x0010)           # SWP_NOZORDER | SWP_NOACTIVATE
    got = _window_rect()                                    # the window's minimum size can make it wider than half: it grows to the
    nx = right - (got[2] - got[0]) if zone in ("r", "tr", "br") else got[0]       # right and the bottom, off the screen, so a window docked
    ny = bottom - (got[3] - got[1]) if zone in ("bl", "br") else got[1]           # there is moved back by what it overflows
    if (nx, ny) != (got[0], got[1]):
        user32.SetWindowPos(HWND[0], None, nx, ny, 0, 0, 0x0001 | 0x0004 | 0x0010)    # SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
    SNAP["rect"] = _window_rect()


def drop():
    """The bar was let go after a drag: dock the window if the pointer is on the edge of the screen."""
    point = _cursor()
    zone = snap_zone(point)
    if zone:
        snap_to(zone, point)
        log.info("window: docked %s", zone)


def tear_off(cx, cy, width, ratio):
    """A docked or maximized window is dragged: it gets its normal size back under the pointer, like any window, and the pointer keeps
    its place along the bar (`cx` of `width` css pixels). Returns the pointer's offset inside the restored window in css pixels --
    pywebview moves the window from that offset -- or None when there was nothing to give back."""
    if _maximized():
        WINDOW.restore()
        left, top, right, bottom = _window_rect()
        w, h = right - left, bottom - top
    elif _snapped() and SNAP["restore"]:
        left, top, right, bottom = SNAP["restore"]
        w, h = right - left, bottom - top
    else:
        return None
    point = _cursor()
    monitors = _monitor_at(point)
    work = monitors[1] if monitors else (point.x - w, point.y, point.x + w, point.y + h)
    x = max(work[0], min(point.x - round(cx / max(width, 1) * w), work[2] - w))
    y = max(work[1], point.y - round(cy * ratio))
    _win32()["user32"].SetWindowPos(HWND[0], None, x, y, w, h, 0x0004 | 0x0010)
    SNAP["rect"] = SNAP["restore"] = None
    log.info("window: given its normal size back")
    return round((point.x - x) / ratio)


@app.post("/api/window")
def window_action():
    """The page's own title bar (CUSTOM_FRAME): minimize, maximize and back, close; "tearoff" and "drop" are the two ends of a drag of the
    bar (docking, above); "state" only reads."""
    data = _body()
    action = data.get("action")
    if WINDOW is None or action not in ("minimize", "maximize", "close", "state", "tearoff", "drop"):
        abort(400)
    result = None
    try:
        if action == "minimize":
            WINDOW.minimize()
        elif action == "maximize":
            if not _maximized():
                keep_taskbar(WINDOW)
            (WINDOW.restore if _maximized() else WINDOW.maximize)()
        elif action == "close":
            _background(WINDOW.destroy)            # as the window's own close: the program ends with it
        elif action == "tearoff":
            result = tear_off(float(data.get("cx") or 0), float(data.get("cy") or 0), float(data.get("width") or 1),
                              float(data.get("ratio") or 1))
        elif action == "drop":
            drop()
    except Exception as e:
        if action in ("tearoff", "drop"):
            log.warning("window: %s failed: %s", action, e)        # the window keeps moving; only the dock is lost
        else:
            raise
    return jsonify(ok=True, maximized=_maximized(), snapped=_snapped(), result=result, **window_state())


@app.post("/api/open-url")
def open_url():
    """A source's page in the system's browser -- not inside Sourcerer's window."""
    url = _body().get("url") or ""
    if not re.match(r"^https?://", url):
        abort(400)
    import webbrowser
    webbrowser.open(url)
    return jsonify(ok=True)


# ---- settings --------------------------------------------------------------------

@app.get("/api/settings")
def get_settings():
    return jsonify(settings=db.settings(), library=sync.library(),
                   default_library=str(config.DEFAULT_LIBRARY), speed=net.speed_state())    # (the page says what each level does from these numbers)


@app.put("/api/settings")
def save_settings():
    body = _body()
    clean = {}
    for key, value in body.items():
        value = str(value).strip()
        if key == "library":
            if value:
                value = os.path.abspath(os.path.expanduser(value))
                try:
                    os.makedirs(value, exist_ok=True)
                except OSError as e:
                    return jsonify(error="This folder cannot be used: %s" % e), 400
        elif key in CHOICES:
            if value not in CHOICES[key]:
                return jsonify(error="Unknown value for %s." % key), 400
        else:
            return jsonify(error="Unknown setting: %s." % key), 400
        if key == "autostart" and value == "1" and not autostart.supported():
            return jsonify(error="Starting with the computer is only set up for Windows."), 400
        clean[key] = value
    if "autostart" in clean:                       # the entry in Windows' startup list follows the switch; if it cannot be made, the switch stays where it was
        problem = autostart.apply(clean["autostart"] == "1") if autostart.supported() else None
        if problem:
            return jsonify(error=problem), 400
    follows_was = db.get_setting("import_follows")
    for key, value in clean.items():
        if key == "refresh_hours" and db.get_setting(key) != value:
            db.set_setting("next_auto", "")        # drawn from the old interval: draw anew when due
        if key == "speed":                         # a level takes the sliders back to it; the daily limits stay
            keep = {k: v for k, v in net.tuning().items() if k.startswith("limit_")}
            db.set_setting("speed_tune", json.dumps(net.clean_tune(keep, value)))
        db.set_setting(key, value)
    if "autostart" in clean:
        tray_follow()                              # the icon in the notification area comes and goes with the switch
    if clean.get("import_follows") == "1":
        # Switched on just now: every list is read, not held back by the time of an earlier look.
        follows.look_async(follows.keys() if follows_was != "1" else None)
    net.apply_settings()
    return get_settings()


@app.put("/api/speed")
def save_speed():
    """The sliders of Settings > Speed & safety. {"tune": {knob: number, ...}} moves some (null takes one back to its level), {"reset": "sliders" | "limits"}
    takes all of the one kind back; {"guards": {key: true | false}} switches guards (net.GUARDS) on and off, {"guards_all": true | false} all of them. What is sent is checked and clamped
    (net.clean_tune); the answer is the new state, the same the page gets with /api/state."""
    body = _body()
    # Everything is checked before anything is written: a refused slider must not leave the guards of the same call saved but not applied.
    changes = body.get("guards")
    if changes is not None and not isinstance(changes, dict):
        return jsonify(error="guards must be an object."), 400
    if body.get("guards_all") is not None:
        changes = dict.fromkeys(net._GUARD_KEYS, bool(body["guards_all"]))
    for key in changes or {}:
        if key not in net._GUARD_KEYS:
            return jsonify(error="Unknown guard: %s." % key), 400
    level, mine = net._limits["speed"], net.tuning()
    tune = body.get("tune")
    if tune is not None and not isinstance(tune, dict):
        return jsonify(error="tune must be an object."), 400
    for key, value in (tune or {}).items():
        if key not in net._BY_KEY:
            return jsonify(error="Unknown slider: %s." % key), 400
        if value is None:
            mine.pop(key, None)
            continue
        try:
            if isinstance(value, bool) or not math.isfinite(float(value)):
                raise ValueError
        except (TypeError, ValueError):
            return jsonify(error="%s must be a number." % key), 400
        mine[key] = value
    if body.get("reset") in ("sliders", "limits"):
        limits = body["reset"] == "limits"
        mine = {k: v for k, v in mine.items() if k.startswith("limit_") != limits}
    if changes:
        on = set(net.stored_guards())
        for key, value in changes.items():
            if key == "day_limits":
                db.set_setting("day_limits", "1" if value else "0")
            elif value:
                on.add(key)
            else:
                on.discard(key)
        db.set_setting("guards", json.dumps(sorted(on)))
    db.set_setting("speed_tune", json.dumps(net.clean_tune(mine, level)))
    net.apply_settings()
    return jsonify(speed=net.speed_state(), settings=db.settings())


@app.post("/api/pick-folder")
def pick_folder():
    if WINDOW is None:
        return jsonify(error="Type the path in; the browser cannot show a folder dialog."), 501
    import webview
    start = (_body().get("start") or "").strip()
    while start and not os.path.isdir(start):          # a folder not made yet: its parent
        parent = os.path.dirname(start.rstrip("\\/"))
        start = parent if parent != start else ""
    # pywebview 6 turned FOLDER_DIALOG into a deprecated function; passing it
    # as the dialog type opens no folder dialog at all. FileDialog is the 6.x way.
    folder = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
    picked = WINDOW.create_file_dialog(folder, directory=start or sync.library())
    return jsonify(path=picked[0] if picked else None)


@app.post("/api/open")
def open_path():
    body = _body()
    target = body.get("target")
    if target == "artist":
        with db.connect() as con:
            row = con.execute("SELECT * FROM artists WHERE id = ?",
                              (int(body.get("artist_id") or 0),)).fetchone()
        if not row:
            abort(404)
        path = str(sync.artist_folder(row))
    else:
        path = {"library": sync.library(), "logs": str(config.LOG_DIR),
                "program": str(config.INSTALL), "userdata": str(config.USERDATA),
                "accounts": str(accounts.DIR)}.get(target)
        if not path:
            abort(400)
    try:
        _open(path)
    except OSError:                       # no file manager (a bare Linux): say where the folder is
        return jsonify(error="No file manager found. The folder is: %s" % path), 501
    return jsonify(ok=True)


_STAMPED = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d")
_PROBLEM = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:,\d+)? (?:WARNING|ERROR|CRITICAL)\b")
LOG_VIEW_LINES = 600


@app.get("/api/logs")
def logs():
    """The log files that exist, with what each one is for (config.LOG_FILES), for the log viewer."""
    out = []
    for name, title, about in config.LOG_FILES:
        try:
            st = (config.LOG_DIR / name).stat()
        except OSError:
            continue
        out.append({"name": name, "title": title, "about": about, "size": st.st_size, "modified": int(st.st_mtime)})
    return jsonify(files=out, folder=str(config.LOG_DIR))


@app.get("/api/logs/<name>")
def log_file(name):
    """The end of one log file: the last LOG_VIEW_LINES lines, or of those matching ?q= (any case); ?problems=1 keeps the
    warnings and errors, each with the lines after it that belong to it (a traceback)."""
    if name not in [f[0] for f in config.LOG_FILES]:
        abort(404)
    try:
        with open(config.LOG_DIR / name, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - (2 << 20)))                 # the last 2 MB are plenty for 600 lines
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return jsonify(lines=[], total=0)
    problems, q = request.args.get("problems") == "1", (request.args.get("q") or "").strip().lower()
    if problems:
        keep, kept = False, []
        for line in lines:
            if _STAMPED.match(line):
                keep = bool(_PROBLEM.match(line))
            elif name == "console.log" and line.strip() and not line.startswith(" "):
                keep = keep or "Traceback" in line or "Error" in line
            if keep:
                kept.append(line)
        lines = kept
    if q:
        lines = [l for l in lines if q in l.lower()]
    return jsonify(lines=lines[-LOG_VIEW_LINES:], total=len(lines))


@app.get("/api/info")
def info():
    try:
        lines = (config.LOG_DIR / "update.log").read_text(encoding="utf-8").splitlines()[-30:]
    except OSError:
        lines = []
    from .sources import _gdl
    return jsonify(version=config.VERSION, python=platform.python_version(), gallery_dl=_gdl.version(),
                   system="%s %s" % (platform.system(), platform.release()),
                   program=str(config.INSTALL), userdata=str(config.USERDATA),
                   library=sync.library(), repo="https://github.com/%s" % config.REPO,
                   update_log=lines, window=WINDOW is not None, frozen=config.FROZEN, beta=updater.HAS_BETA, updatable=updater.updates_itself(), update_problem=updater.bundle_problem() if updater.bundle() else "")


# ---- accounts -----------------------------------------------------------------------

# Sites where a login shows posts a visitor never sees: R-18 works, a patron's
# posts, a forum's members-only media, followers-only posts, a booru's hidden files.
REVEALS = ("pixiv", "patreon", "pixivfanbox", "fantia", "poipiku", "instagram", "xenforo:", "mastodon:", "misskey:", "booru:")


def _login_changed(key, how="new"):
    """A first login opens older posts the early stop would never reach again:
    the sources it covers walk their whole history on the next sync. Not after
    a renewed login (the same posts as before) or a logout, and not on X or
    Bluesky, where a login shows nothing more -- a walk there is only risk.
    Any new login also ends a rest the old one's refusals or a bot check began."""
    if how in ("new", "renewed"):
        try:
            net.lift(sync._site_url(key))
        except (KeyError, IndexError):
            pass
    try:
        gallery.close_for_login(key)          # (a gallery's chip may still say what the old login got)
    except Exception:
        log.exception("galleries after a login change")
    if how != "new" or not key.startswith(REVEALS):
        return
    with db.connect() as con:
        for row in con.execute("SELECT id, url FROM sources").fetchall():
            if sources.account_key(row["url"]) == key:
                con.execute("UPDATE sources SET complete = 0, resume = NULL WHERE id = ?", (row["id"],))    # (the pages a walk jumped to were read without the login)


accounts.CHANGED.append(_login_changed)


def _forums():
    """{host: base URL} of every XenForo forum a card links to."""
    with db.connect() as con:
        urls = [r[0] for r in con.execute("SELECT url FROM sources ORDER BY id")]
    out = {}
    for u in urls:
        if sources.describe(u)["label"] == "XenForo":
            out.setdefault(accounts.host_of(u), accounts.forum_base(u))
    return out


def _account_key(body):
    """(key, the forum's base URL or None) of the account a request names:
    by key, or a forum, Mastodon server or booru typed in by hand."""
    key, base = (body.get("key") or "").strip().lower(), None
    if body.get("forum"):                      # a forum: its host is the key
        base = accounts.forum_base(body["forum"].strip())
        key = "xenforo:" + accounts.host_of(base)
    elif body.get("server"):
        from .sources import mastodon
        key = "mastodon:" + mastodon.server_of(body["server"])
    elif body.get("misskey"):
        from .sources import mastodon
        key = "misskey:" + mastodon.server_of(body["misskey"])
    elif body.get("booru"):
        from .sources import booru
        try:
            key = booru.account_key_for_host(body["booru"])
        except ValueError:
            abort(400)
    elif key.startswith("xenforo:"):
        # A forum below the root: its base from the card's links, or from the
        # link the card dialog asks about before the card is saved.
        url = body.get("url") or ""
        base = _forums().get(key.split(":", 1)[1]) or \
            (accounts.forum_base(url) if url and accounts.host_of(url) == key.split(":", 1)[1] else None)
    if not _shown(key):
        abort(400)
    return key, base


def _shown(key):
    """A key Manage Accounts may list: one a site of Sourcerer's would use."""
    from .sources import booru
    try:
        how = accounts.kind(key)
    except KeyError:
        return False
    host = key.split(":", 1)[-1]
    return bool(host) and (how != "api_key" or booru.BOORUS.get(host, (0, 0, None))[2] is not None)


@app.get("/api/accounts")
def get_accounts():
    """The logins there are -- saved ones, and one being made or given up on (a window
    open, a window closed too early) -- and what "Add account" offers. A site without a
    login has no row; it is added from the list of types."""
    from .sources import booru
    rows = [a for a in accounts.accounts() if _shown(a["key"]) and (a["logged_in"] or a["pending"] or a["visitor"])]
    for a in rows:
        if a["kind"] == "api_key":
            a.update(booru.login_help(a["key"]))
        host = a["key"].split(":", 1)[1] if ":" in a["key"] else (
            accounts.SITES[a["key"]][2][0] if a["key"] in accounts.SITES else accounts.NAMED[a["key"]][1] if a["key"] in accounts.NAMED else "bsky.social")
        if a["key"].startswith("booru:"):
            host = booru.BOORUS.get(host, (0, 0, 0, 0, None))[4] or host       # paused under its API host
        rest = net.paused(host)
        a["rest"] = {"until": rest[0], "why": rest[1]} if rest else None
        if a["logged_in"] and (a["kind"] == "window" or a["kind"] == "api_key" and booru.counted(a["key"].split(":", 1)[1])):
            a["usage"] = net.usage(net.site_of(host))   # what carries a cookie login (or a Gelbooru key) is counted against the day's limit, where spend() counted it:
                                                        # pixiv, X, ... by their name in net, a forum or a booru by its host
    boorus = [dict(b, **booru.login_help("booru:" + b["host"])) for b in booru.LOGIN_SITES]
    types = [{"type": t, "label": label, "kind": how, "many": t in ("mastodon", "misskey", "xenforo", "booru")}
             for t, label, how in accounts.TYPES]
    return jsonify(accounts=rows, types=types, window=WINDOW is not None, boorus=boorus, servers=_login_choices({a["key"] for a in rows}))


_choices = {"sig": None, "out": None}


def _login_choices(have):
    """What Add account offers to pick for Mastodon, Misskey and XenForo, like the booru list: first the servers and forums the cards
    read, then well-known servers -- never one that has a row already. Any other is typed in ("Other..."). A forum's value is its base,
    folder included (a forum below the root). Kept until the sources change: the dialog asks every 3 s while it is open."""
    from .sources import mastodon, misskey
    with db.connect() as con:
        urls = [r[0] for r in con.execute("SELECT DISTINCT url FROM sources ORDER BY url")]
    sig = (len(urls), hash(tuple(urls)), frozenset(misskey._extra()))
    if _choices["sig"] != sig:
        known = {"mastodon": mastodon.KNOWN, "misskey": {h: h for h in misskey.HOSTS | misskey._extra()}, "xenforo": {}}
        named = lambda kind, host, shown: shown if known[kind].get(host, host) == host else "%s (%s)" % (known[kind][host], shown)
        mine = {"mastodon": {}, "misskey": {}, "xenforo": {}}
        for url in urls:
            try:
                kind, _, host = (sources.account_key(url) or "").partition(":")
            except Exception:                     # a link no module can parse: nothing to offer
                continue
            if kind in mine and host and host not in mine[kind]:
                base = accounts.forum_base(url) if kind == "xenforo" else host
                mine[kind][host] = {"key": "%s:%s" % (kind, host), "value": base, "name": named(kind, host, base.split("://", 1)[-1]), "mine": True}
        for kind, names in known.items():
            for host in names:
                mine[kind].setdefault(host, {"key": "%s:%s" % (kind, host), "value": host, "name": named(kind, host, host), "mine": False})
        _choices.update(sig=sig, out={k: sorted(v.values(), key=lambda x: (not x["mine"], x["name"].lower())) for k, v in mine.items()})
    return {k: [dict(x) for x in v if x["key"] not in have] for k, v in _choices["out"].items()}


def _name_login(key, name):
    """A login that is the account's name (accounts.NAMED): kept once the site shows that account -- a typo would read nobody's follows."""
    site = follows._site(key)
    name = name.strip().lstrip("@")
    if not re.fullmatch(r"[\w.~-]{1,60}", name):
        raise ValueError("Type the account's name as its address on %s writes it." % site.LABEL)
    url = site.normalize(site.PROFILE % name)
    site.profile(url)
    accounts.save_token(key, "name", user=site.account_name(url))


@app.post("/api/accounts/login")
def account_login():
    """Log in: a window for cookie and Mastodon logins; the fields for the others."""
    body = _body()
    key, base = _account_key(body)
    how = accounts.kind(key)
    try:
        if how == "password":
            from .sources import bluesky
            bluesky.login(body.get("handle") or "", body.get("password") or "")
            return jsonify(ok=True, key=key)
        if how == "api_key":
            from .sources import booru
            booru.login(key, body.get("user") or "", body.get("api_key") or "")
            return jsonify(ok=True, key=key)
        if how == "name":
            _name_login(key, body.get("user") or "")
            return jsonify(ok=True, key=key)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error="No answer from the site: %s" % net.reason(e)), 502
    if how == "oauth" and body.get("code"):        # the code a server's page showed in the browser (accounts.login_in_browser)
        try:
            accounts.finish_with_code(key, str(body["code"]))
        except ValueError as e:
            return jsonify(error=str(e)), 400
        except requests.HTTPError as e:
            return jsonify(error="The server did not take this code (%s): press Log in again for a new one." % net.reason(e)), 400
        except Exception as e:
            return jsonify(error="No answer from the server: %s" % net.reason(e)), 502
        return jsonify(ok=True, key=key)
    if WINDOW is None and how == "window":
        return jsonify(error="Logging in needs Sourcerer's own window. In the browser, import a cookies.txt instead.", key=key), 501
    if WINDOW is not None and accounts.waiting(key):      # its window is open already
        return jsonify(ok=True, key=key)
    # Mastodon and Misskey: the server's page in Sourcerer's window, or -- without one -- in the system's browser.
    login = (lambda url, finish, ask=None: accounts.login_in_window(key, url=url, finish=finish, ask=ask)) if WINDOW is not None else \
        (lambda url, finish, ask=None: accounts.login_in_browser(key, url, finish, ask))
    if key.startswith("misskey:"):
        from .sources import misskey
        server = key.split(":", 1)[1]
        if not misskey.probe(server):
            return jsonify(error="%s does not look like a Misskey server." % server), 400
        url, ask, finish = misskey.start_login(server)
        login(url, finish, ask)
    elif how == "oauth":
        from .sources import mastodon
        server = key.split(":", 1)[1]
        try:
            url, finish = mastodon.start_login(server)
        except Exception as e:
            return jsonify(error="%s did not let Sourcerer register as an app (%s). "
                                 "Is it a Mastodon server?" % (server, net.reason(e))), 502
        login(url, finish)
    else:
        accounts.login_in_window(key, base, visitor=bool(body.get("visitor")))     # (visitor: a forum's Cloudflare pass alone, no login)
        return jsonify(ok=True, key=key)
    return jsonify(ok=True, key=key, opened=url if WINDOW is None else "")


@app.post("/api/accounts/check")
def account_check():
    key, _base = _account_key(_body())
    sync.check_accounts([key])
    return get_accounts()


@app.post("/api/accounts/logout")
def account_logout():
    """Forget a login -- after asking its site to end it, where the site has a way."""
    key = _account_key(_body())[0]
    site = next((s for s in sources.SITES if s.KIND == key.split(":", 1)[0]), None)
    if getattr(site, "logout", None):
        site.logout(key)
    accounts.logout(key)
    try:
        removed, kept = follows.drop_login(key)    # its follows go with it (only the cards nobody touched)
    except Exception:
        log.exception("cards of %s after its logout", key)
        removed = kept = 0
    return jsonify(ok=True, removed=removed, kept=kept)


@app.post("/api/accounts/import")
def account_import():
    body = _body()
    key, base = _account_key(body)
    if accounts.kind(key) != "window":
        return jsonify(error="This site logs in another way."), 400
    try:
        n = accounts.import_cookies_txt(key, body.get("text") or "", base)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, key=key, cookies=n)


# ---- updates and repair --------------------------------------------------------------

@app.post("/api/update/gallery-dl")
def update_gallery_dl():
    from .sources import _gdl
    try:
        version = _gdl.upgrade()
    except Exception as e:
        return jsonify(error=str(e)), 500
    db.set_setting("gdl_updated", datetime.datetime.now(datetime.timezone.utc).isoformat())
    return jsonify(version=version)


@app.get("/api/update/check")
def update_check():
    channel = request.args.get("channel") or db.get_setting("channel")
    try:
        return jsonify(updater.check("beta" if channel == "beta" else "stable"))
    except Exception as e:
        return jsonify(error="GitHub could not be asked: %s" % net.reason(e)), 502


@app.post("/api/update/install")
def update_install():
    channel = _body().get("channel") or db.get_setting("channel")
    if sync.status()["running"]:
        return jsonify(error="Wait for the running sync to finish, or cancel it."), 409
    try:
        result = updater.install("beta" if channel == "beta" else "stable")
    except Exception as e:
        log.exception("update failed")
        return jsonify(error=net.reason(e)), 500
    _shutdown()
    return jsonify(result)


@app.post("/api/repair")
def repair():
    action = _body().get("action")
    if action == "avatars":
        with db.connect() as con:
            ids = [r[0] for r in con.execute("SELECT id FROM artists WHERE listed = 0")]
        def run():                     # one card after another, a few seconds apart, like a sync
            for i in ids:
                sync.check_card(i)
                time.sleep(random.uniform(3, 10))
        _background(run)
        return jsonify(message="Profile pictures and link checks are being refreshed.")
    if action not in ("venv", "reinstall", "restart") or (config.FROZEN and action != "restart"):
        abort(400)
    if sync.status()["running"]:
        return jsonify(error="Wait for the running sync to finish, or cancel it."), 409
    try:
        if action == "venv":
            (config.USERDATA / "rebuild-venv").write_text("Settings > Repair\n", encoding="utf-8")
            updater.restart()
        elif action == "reinstall":
            updater.reinstall()
        else:
            updater.restart()
    except Exception as e:
        log.exception("repair failed")
        return jsonify(error=net.reason(e)), 500
    _shutdown()
    return jsonify(message="Sourcerer restarts in a moment.")
