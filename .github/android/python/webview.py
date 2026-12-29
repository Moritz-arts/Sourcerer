"""pywebview's place in the Android app: the calls Sourcerer makes to it, handed to the app (Server.java, MainActivity.java) over this
process's stdin and stdout, one JSON object per line. So the main window, the login windows and the folder dialog work as on a desktop.

to the app:    {"do": "open", "win": 1, "url": ...}; with an "id" it is a question
from the app:  {"id": 7, "value": ...} answers one; {"event": "closed", "win": 1}, "quit", "gone" (swiped away), "back"
"""
import http.cookies
import itertools
import json
import os
import queue
import sys
import threading
import urllib.parse
import webbrowser

settings = {}

# The pipe to the app under a number of its own: a stray print() goes to console.log and not between two messages.
_out = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
os.dup2(2, 1)
_lock, _ids, _answers = threading.Lock(), itertools.count(1), {}
_wins, _windows = itertools.count(), {}
_over, _gone = threading.Event(), threading.Event()


class FileDialog:
    FOLDER = "folder"


def _tell(do, **what):
    with _lock:
        _out.write(json.dumps(dict(what, do=do)) + "\n")


def _ask(do, timeout=15, **what):
    n = next(_ids)
    answer = _answers[n] = queue.SimpleQueue()
    try:
        _tell(do, id=n, **what)
        return answer.get(timeout=timeout)
    finally:
        del _answers[n]


def _listen():
    for line in sys.stdin:
        said = json.loads(line)
        event = said.get("event")
        if "id" in said:
            answer = _answers.get(said["id"])
            if answer:
                answer.put(said.get("value"))
        elif event == "closed":
            window = _windows.pop(said["win"], None)
            for heard in window.events.closed if window else ():
                heard()
        elif event == "quit":
            _over.set()
        elif event in ("gone", "back"):
            (_gone.set if event == "gone" else _gone.clear)()
    os._exit(0)                                   # the pipe ended: the app is gone, and nobody could use this Sourcerer any more


class _Event(list):
    def __iadd__(self, heard):
        self.append(heard)
        return self


class _Events:
    def __init__(self):
        self.closed = _Event()


def cookies_of(url, read):
    """[(name, value, domain)] of the page at url. Android names no cookie's domain, and a login needs it (accounts._theirs, net's jars):
    one that a made-up neighbour of the page would be sent too belongs to the parent domain both share, any other to the page's host.
    read(url) is Android's answer, "a=1; b=2"."""
    def pairs(text):
        return [tuple(p.strip().split("=", 1)) for p in (text or "").split(";") if "=" in p]
    host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    if not host:
        return []
    labels = host.split(".")
    shared = {}
    for i in range(len(labels) - 2, -1, -1):                 # example.com first, then www.example.com
        parent = ".".join(labels[i:])
        for pair in pairs(read("https://sourcerer-look.%s/" % parent)):
            shared.setdefault(pair, "." + parent)
    return [(name, value, shared.get((name, value), host)) for name, value in pairs(read(url))]


class Window:
    def __init__(self, title, url):
        self.n, self.events = next(_wins), _Events()
        _windows[self.n] = self
        _tell("open", win=self.n, title=title, url=url)

    def evaluate_js(self, script):
        return _ask("js", win=self.n, code=script)

    def get_current_url(self):
        return _ask("url", win=self.n)

    def get_cookies(self):
        out = []
        for name, value, domain in cookies_of(self.get_current_url(), lambda url: _ask("cookies", url=url)):
            jar = http.cookies.SimpleCookie()
            try:
                jar[name] = value
            except http.cookies.CookieError:                 # (a name no cookie may have: not one a login needs)
                continue
            jar[name]["domain"] = domain
            out.append(jar)
        return out

    def load_url(self, url):
        _tell("load", win=self.n, url=url)

    def create_file_dialog(self, _kind, directory=""):
        picked = _ask("folder", timeout=900)
        return [picked] if picked else None

    def destroy(self):
        if self.n:
            _tell("close", win=self.n)
        else:
            _over.set()


def create_window(title, url, **_size):
    return Window(title, url)


def show_folder(path):
    """The phone's file manager at this folder (server._open)."""
    _tell("show", path=str(path))


def restart():
    """Once this Sourcerer has ended the app starts a new one (updater.restart)."""
    _tell("restart")


def start(**_options):
    """The main window's life: until the user quits, or has swiped the app away and nothing is being downloaded any more. The app is told
    what a sync does: its notification says so, and the phone is kept awake for it."""
    from sourcerer import sync
    told = None
    while not _over.wait(1.5):
        now = sync.status()
        if _gone.is_set() and not now["running"]:
            break
        at = now["current"]
        state = {"busy": bool(now["running"]), "text": "Running" if not at else
                 "%s %s" % ("Downloading" if at["mode"] == "download" else "Checking", at["name"])}
        if state != told:
            told = state
            _tell("state", **state)


class _Browser(webbrowser.BaseBrowser):
    def open(self, url, new=0, autoraise=True):
        _tell("browse", url=url)
        return True


webbrowser.register("android", None, _Browser(), preferred=True)
threading.Thread(target=_listen, daemon=True, name="app").start()
