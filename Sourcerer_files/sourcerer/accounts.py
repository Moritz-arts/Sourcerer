"""Logins, one file per account in Userdata/Accounts/, mode 600.

Five ways in, whichever the site offers:

  window    the site's own login page in a window of Sourcerer's (pywebview);
            once the site has set the cookie that proves a login, its cookies
            are kept and the window closes by itself. X, Patreon, Pixiv, pixivFanbox,
            Fantia, PoiPiku and XenForo forums ("xenforo:<host>"). Without a window (browser
            mode) a cookies.txt, exported from the browser, does the same.
  oauth     Mastodon ("mastodon:<server>"): the server's own "Authorize
            Sourcerer" page in that window; it hands out a read-only token.
            Misskey ("misskey:<server>") the same with its MiAuth page, whose
            answer Sourcerer asks for itself while the window is open.
  password  Bluesky: the handle and an app password, which Bluesky makes for
            exactly this -- a password that can only be used by apps and can
            be revoked on its own. Kept is the session it opens, not the password.
  api_key   boorus ("booru:<host>"): the user name and the API key the
            site shows in its account settings.
  name      ArtStation, FurAffinity, Newgrounds, Itaku, Inkbunny (NAMED): the account's
            name alone -- whom it follows is a public list on these sites, so the
            name is all the follow list needs. Nothing secret, nothing logs in.

Sourcerer never sees an account's real password. The files never leave the
machine and are never logged; Log out deletes them. Cookies go with every
request to the site's hosts (net.py); tokens and keys are added by the site's
own module to its API requests only.

A login can run out. Every sync that uses one, a check at every start and one
every few hours (sync.check_accounts) mark it "ok" or "expired"; an expired
one is shown as a warning until the user logs in again.

Forums behind Cloudflare's bot check let only a browser through. The login
window is one: the pass it earns (cf_clearance) is saved with its cookies,
and with it the window's User-Agent, which the pass is bound to -- requests
to that forum then carry both. A forum that shows its pages to visitors needs no
login for that: *Pass the check only* opens its front page in the window and keeps
the pass alone (a "visitor pass": no login, `visitor` in the file, logged_in() is
False); the forum's check met again marks it run out (pass_ran_out).
"""
import datetime
import http.cookiejar
import json
import logging
import os
import re
import threading
import time
import urllib.parse

from . import config

log = logging.getLogger(__name__)
DIR = config.USERDATA / "Accounts"
LOGIN_MINUTES = 10              # a login window left open longer is given up on

# key: (label, login page, cookie domains, test that a cookie jar holds a login)
SITES = {
    "x": ("X", "https://x.com/i/flow/login", ("x.com", "twitter.com"),
          lambda c: bool(c.get("auth_token") and c.get("ct0"))),
    "patreon": ("Patreon", "https://www.patreon.com/login", ("patreon.com",),
                lambda c: bool(c.get("session_id"))),
    # Guests get a PHPSESSID too; a member's starts with the user id.
    "pixiv": ("Pixiv", "https://accounts.pixiv.net/login", ("pixiv.net",),
              lambda c: bool(re.match(r"\d+_", c.get("PHPSESSID", "")))),
    # pixivFanbox: pixiv's account, its own session cookie.
    "pixivfanbox": ("pixivFanbox", "https://www.fanbox.cc/login", ("fanbox.cc",), lambda c: bool(c.get("FANBOXSESSID"))),
    # Fantia hands a visitor a session cookie too: only the page says who is in (_PAGE_SAYS).
    "fantia": ("Fantia", "https://fantia.jp/sessions/signin", ("fantia.jp",), lambda c: False),
    # PoiPiku sets POIPIKU_LK for a visitor too, with no value; a member's has one. The page offers e-mail, Twitter and Facebook.
    # Instagram: the session cookie; a visitor gets a csrftoken and nothing else.
    "instagram": ("Instagram", "https://www.instagram.com/accounts/login/", ("instagram.com",), lambda c: bool(c.get("sessionid"))),
    "poipiku": ("PoiPiku", "https://poipiku.com/LoginFormEmailPcV.jsp", ("poipiku.com",), lambda c: bool(c.get("POIPIKU_LK"))),
    # Kemono: its favourites are the follow list; a visitor gets DDoS-Guard's cookies only. SubscribeStar: the posts for subscribers --
    # a visitor gets _subscribestar_session, a login _personalization_id too (gallery-dl's own test of a login).
    "kemono": ("Kemono", "https://kemono.cr/authentication/login", ("kemono.cr", "kemono.su"), lambda c: bool(c.get("session"))),
    "subscribestar": ("SubscribeStar", "https://www.subscribestar.com/login", ("subscribestar.com", "subscribestar.adult"),
                      lambda c: bool(c.get("_personalization_id"))),
}
# key: (label, the site's host) of a login that is the account's name alone (kind "name").
NAMED = {"artstation": ("ArtStation", "artstation.com"), "furaffinity": ("FurAffinity", "furaffinity.net"), "newgrounds": ("Newgrounds", "newgrounds.com"),
         "itaku": ("Itaku", "itaku.ee"), "inkbunny": ("Inkbunny", "inkbunny.net")}
# What "Add account" offers, in the order the rows are shown: (type, label, how it logs in).
# Bluesky, Pixiv, X and Patreon are one login each; a Mastodon server, a forum or a booru is
# as many as the user has. A site is listed here when Sourcerer can download from it.
TYPES = [("bluesky", "Bluesky", "password"), ("mastodon", "Mastodon", "oauth"), ("misskey", "Misskey", "oauth"),
         ("pixiv", "Pixiv", "window"), ("pixivfanbox", "pixivFanbox", "window"), ("fantia", "Fantia", "window"), ("poipiku", "PoiPiku", "window"), ("instagram", "Instagram", "window"),
         ("x", "X (Twitter)", "window"), ("patreon", "Patreon", "window"),
         ("artstation", "ArtStation", "name"), ("furaffinity", "FurAffinity", "name"), ("inkbunny", "Inkbunny", "name"), ("itaku", "Itaku", "name"),
         ("kemono", "Kemono", "window"), ("newgrounds", "Newgrounds", "name"), ("subscribestar", "SubscribeStar", "window"),
         ("xenforo", "XenForo forum", "window"), ("booru", "Booru", "api_key")]
ORDER = [t[0] for t in TYPES]
GROUPS = {"mastodon": "Mastodon", "misskey": "Misskey", "xenforo": "XenForo", "booru": "Booru"}
# XenForo forums are one account each, keyed "xenforo:<host>". The cookie
# prefix is the forum's choice (xf_ by default); <prefix>user is set by a
# login with "Stay logged in", <prefix>session by every visit, guest or not.
_XF_USER = re.compile(r"^[a-z0-9]*_?user$", re.I)

_lock = threading.Lock()
CHANGED = []                    # callbacks(key, how): "new", "renewed" or "logout"
_pending = {}                   # key -> "waiting" | "done" | "failed: why" | "cancelled"
_bases = {}                     # forum key -> base URL a login window was opened with
_passing = set()                # forum keys whose window passes the check only (login_in_window(visitor=True))


def waiting(key):
    return _pending.get(key) == "waiting"


def host_of(url):
    host = (urllib.parse.urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def kind(key):
    """How an account logs in: window, oauth, password, api_key or name."""
    if key in NAMED:
        return "name"
    if key in SITES or key.startswith("xenforo:"):
        return "window"
    if key.startswith(("mastodon:", "misskey:")):
        return "oauth"
    if key == "bluesky":
        return "password"
    if key.startswith("booru:"):
        from .sources import booru               # here: sources import this module
        return "window" if key.split(":", 1)[1] in booru.WINDOW_HOSTS else "api_key"
    raise KeyError(key)


def careful(key):
    """Whether reading with this login must be done like a person would: a cookie login (pixiv, X, Patreon, a
    forum) is what an account gets banned for. A token or a key (Mastodon, Bluesky, a booru) is an API client with
    published limits: it is paced (net's token lane) but needs no spacing between artists, no reading breaks."""
    try:
        return bool(key) and logged_in(key) and kind(key) == "window"
    except KeyError:
        return False


def label(key):
    if key in SITES:
        return SITES[key][0]
    if key in NAMED:
        return NAMED[key][0]
    if key == "bluesky":
        return "Bluesky"
    host = key.split(":", 1)[1]
    if key.startswith("booru:"):
        from .sources import booru               # here: sources import this module
        return booru.BOORUS.get(host, (None, host))[1]
    return host


XF_LOGIN = "/index.php?login/"


def describe(key, base=None):
    """(label, login url, domains, logged-in test) of a window account.

    A forum may live below the root (example.com/community/): its base URL,
    taken from a card's link or typed in, comes before the login route -- the root's
    /login/ is somebody else's page, often a 403 or a 404. The route is `index.php?login/`,
    which every XenForo answers (the friendly /login/ is a rewrite of it, and a forum with a
    guard lets only "/" and "index.php?*" through): the window used to open /login/, show the
    guard's bare 403 for seconds and only then swap it.
    """
    if key in SITES:
        return SITES[key]
    if key.startswith("xenforo:"):
        host = key.split(":", 1)[1]
        base = (base or _bases.get(key) or (load(key) or {}).get("base") or "https://" + host).rstrip("/")
        return (host, base + XF_LOGIN, (host,),
                lambda c: any(_XF_USER.match(n) and v for n, v in c.items()))
    if key.startswith("booru:") and kind(key) == "window":
        # A guest gets _danbooru2_session too: only the page says who is in (_PAGE_SAYS), as with Fantia.
        from .sources import booru
        return (booru.BOORUS[booru.ATF_HOST][1], booru.ATF_LOGIN, (booru.ATF_HOST, "allthefallen.moe"), lambda c: False)
    raise KeyError(key)


def forum_base(url):
    """https://host[/path] of the forum a XenForo link belongs to."""
    parts = urllib.parse.urlparse(url if "://" in url else "https://" + url)
    path = re.split(r"/(?:media|members|threads|forums|login|index\.php|account|search|attachments)(?:[/?.]|$)",
                    parts.path, 1)[0]
    return "https://%s%s" % (parts.netloc.lower(), path.rstrip("/"))


def key_for(url):
    """The cookie account a URL's host belongs to, or None."""
    host = host_of(url)
    for key, (_label, _login, domains, _ok) in SITES.items():
        if any(host == d or host.endswith("." + d) for d in domains):
            return key
    return None


def _path(key):
    return DIR / (re.sub(r"[^a-z0-9.-]+", "_", key.lower()) + ".json")


_texts = {}                      # file -> (mtime, size, text): hot paths ask for a login several times per request


def load(key):
    """The saved login, read afresh whenever the file changed (Login files put back by hand work without a restart);
    the file itself is only opened then -- a few hundred opens a second were the slow part on Windows."""
    path = _path(key)
    try:
        st = path.stat()
        mark = (st.st_mtime_ns, st.st_size)
        cached = _texts.get(path)
        if cached and cached[0] == mark:
            text = cached[1]
        else:
            text = path.read_text(encoding="utf-8")
            _texts[path] = (mark, text)
        return json.loads(text)
    except (OSError, ValueError):
        _texts.pop(path, None)
        return None


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _theirs(cookies, domains):
    """The cookies of these domains and their subdomains -- not evil-x.com's for x.com."""
    def ok(c):
        dom = c["domain"].lstrip(".").lower()
        return any(dom == d or dom.endswith("." + d) for d in domains)
    return [c for c in cookies if ok(c)]


def save(key, cookies, how, **extra):
    """cookies: [{name, value, domain, path, expires}] -- only those of the site's domains.
    extra: ua (the login window's User-Agent), base (a forum's base URL)."""
    domains = describe(key, extra.get("base"))[2]
    keep = _theirs(cookies, domains)
    data = dict(extra, key=key, saved=_now(), how=how, cookies=keep, state="ok", checked=_now(), why="")
    first = not _path(key).exists()
    with _lock:
        _write(key, data)
    log.info("%s: login saved (%d cookies, %s)", key, len(keep), how)
    _changed(key, "new" if first else "renewed")
    return data


def save_token(key, how, **secrets):
    """An oauth, password or api_key login: what the site handed out, and who it is (user)."""
    data = dict(secrets, key=key, saved=_now(), how=how, state="ok", checked=_now(), why="")
    first = not _path(key).exists()
    with _lock:
        _write(key, data)
    log.info("%s: login saved (%s)", key, how)
    _changed(key, "new" if first else "renewed")
    return data


def update(key, **fields):
    """Fields of a saved login that change while it is used (a renewed session)."""
    with _lock:
        data = load(key)
        if data:
            data.update(fields)
            _write(key, data)


def _changed(key, how):
    for fn in CHANGED:
        try:
            fn(key, how)
        except Exception:
            log.exception("after the login of %s changed", key)


def _write(key, data):
    DIR.mkdir(parents=True, exist_ok=True)
    path = _path(key)
    tmp = path.with_suffix(".tmp")
    # Readable by this user only, from the first byte on.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)
    _texts.pop(path, None)                   # (a coarse file clock could show the same mark for a rewrite)


def saved(key):
    """When the login on disk was made: what a check judges is that one."""
    return (load(key) or {}).get("saved")


def mark(key, ok, why="", stamp=None):
    """What the last use or check of a login found: still valid, or run out.
    stamp: saved() of the login that was used -- a new login made while the
    request was under way is not the one that failed."""
    with _lock:
        data = load(key)
        if not data or (stamp and data.get("saved") != stamp):
            return
        was = data.get("state")
        data.update(state="ok" if ok else "expired", why="" if ok else why, checked=_now())
        _write(key, data)
    if was != data["state"]:
        log.info("%s: login %s%s", key, data["state"], (" (%s)" % why) if why else "")


def problems(rows=None):
    """The logins that ran out: [{key, label, why}], for the warning in the window.
    rows: accounts() when the caller has it already."""
    return [{"key": a["key"], "label": a["label"], "why": a["why"]}
            for a in (accounts() if rows is None else rows) if a["state"] == "expired"]


def logout(key):
    _path(key).unlink(missing_ok=True)
    with _lock:
        _pending.pop(key, None)         # also a login that failed or was given up on: its row goes
        _codes.pop(key, None)
        _tries[key] = _tries.get(key, 0) + 1          # (a login asked for in the browser stops asking)
    log.info("%s: logged out", key)
    _changed(key, "logout")


def jar(key, fresh=False):
    """The saved cookies of an account as {name: value}, empty when not logged in.
    fresh: only those that may still go out (_fresh) -- what gallery-dl is given."""
    data = load(key)
    return {c["name"]: c["value"] for c in data.get("cookies") or [] if not fresh or _fresh(c)} if data else {}


def logged_in(key):
    data = load(key)
    if not data:
        return False
    try:
        how = kind(key)
    except KeyError:
        return False
    if how == "oauth":
        return bool(data.get("token"))
    if how == "password":
        return bool(data.get("refresh"))
    if how == "api_key":
        return bool(data.get("user") and data.get("api_key"))
    if how == "name":
        return bool(data.get("user"))
    # A forum login without "Stay logged in" sets no <prefix>user cookie;
    # the login window saw the page say so instead (page_login).
    return describe(key)[3](jar(key)) or bool(data.get("page_login"))


# What carries no login although its site has one: public files, which with the cookie went through the careful login lane and were counted in the site's
# daily budget (PoiPiku's picture hosts: a gallery and a sync spent its 1000 in minutes). NOT a forum's avatars and gallery thumbnails (v0.79 tried): a forum
# that shows members only answers them with a 403 to a visitor -- every card's picture was "sent no picture" until they carried the login again.
PUBLIC_HOSTS = ("cdn.poipiku.com", "img.poipiku.com", "img-org.poipiku.com")        # renditions and signed links (img-org: a member's originals)


def account_for(url):
    """The key of the saved cookie login a request to url would use, or None."""
    host = host_of(url)
    if not host or host in PUBLIC_HOSTS:
        return None
    key = key_for(url)
    if key:
        return key
    if _path("booru:" + host).exists() and kind("booru:" + host) == "window":
        return "booru:" + host                   # (a key booru's file holds no cookies: its key goes as a header of booru.py's)
    if not _path("xenforo:" + host).exists():
        return None
    return "xenforo:" + host


def headers_for(url):
    """What a request to url carries for a cookie login: its cookies, and for
    a forum (or Patreon) whose Cloudflare pass is bound to the login window, that window's
    User-Agent. The other big sites' APIs get Sourcerer's own."""
    key = account_for(url)
    if not key:
        return {}
    data = load(key) or {}
    cookies = {c["name"]: c["value"] for c in data.get("cookies") or [] if _fresh(c)}
    out = {"Cookie": "; ".join("%s=%s" % kv for kv in cookies.items())} if cookies else {}
    if (key.startswith(("xenforo:", "booru:")) or key == "patreon") and data.get("ua") and "cf_clearance" in cookies:
        out["User-Agent"] = data["ua"]          # (a Cloudflare pass is bound to the User-Agent it was given to: the same one goes back with it -- no other identity is made up)
    return out


# Cookies a bot check sets for minutes (Cloudflare's __cf_bm lives 30): sent
# back days later, they tell the site the session is not a browser's.
_SHORT_LIVED = {"__cf_bm", "_cfuvid", "cf_chl_rc_m", "__cfruid"}


def _expires(cookie):
    """A cookie's end as a Unix time, 0 when it names none (a session cookie, a form not known: the site decides). A cookies.txt writes the
    number, the login window a date in its platform's form (Windows "Thu, 11 Jan 2027 12:00:00 GMT", Qt "Thu, 11-Jan-2027 ...", macOS
    "2027-01-11 12:00:00 +0000"): only the number was read, so no window login ever ran out by its date -- a forum's 30-day login showed as
    working long after the forum had ended it. A date before 2000 is a session cookie's (Edge gives one -1)."""
    text = str(cookie.get("expires") or "").strip()
    try:
        when = float(text)
    except ValueError:
        when = http.cookiejar.http2time(text)
        if when is None:
            try:
                when = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S %z").timestamp()
            except ValueError:
                when = 0
    return when if when > 946684800 else 0


def _fresh(cookie):
    """Whether a saved cookie may still go out: not a bot check's, not expired."""
    if cookie["name"] in _SHORT_LIVED:
        return False
    expires = _expires(cookie)
    return not expires or expires > time.time()


def ends(key):
    """When a cookie login runs out by its cookies' own dates (Unix time; past once it has), 0 when they name none: the earliest end of the
    cookies its proof needs (X: auth_token and ct0, Instagram: sessionid, a forum: <prefix>user), not of every cookie the site set."""
    try:
        test = describe(key)[3]
    except KeyError:
        return 0                        # (a token, password or key login: no cookie dates)
    have = {c["name"]: c for c in (load(key) or {}).get("cookies") or [] if c["name"] not in _SHORT_LIVED}
    values = {name: c["value"] for name, c in have.items()}
    if not test(values):
        return 0                        # (a forum login without "Stay logged in": the page said so, no cookie proves it)
    return min((_expires(c) for name, c in have.items()
                if _expires(c) and not test({n: v for n, v in values.items() if n != name})), default=0)


def absorb(url, cookies):
    """What a site's answer set for a cookie login, kept as a browser keeps it (v0.118, the user: "I don't have to log in to Instagram or
    pixiv on my phone all the time"). The login was the window's copy for good, so a session the site renews as it is used -- a new end
    date, a value it rotates -- still ran out at the first date, and every answer's rotated cookies were thrown away.
    url: the address that answered (net._get, gallery-dl's runs via _gdl); cookies: [{name, value, domain, path, expires}] it set.
    Only the login's own domains, never a bot check's or an empty one, and nothing is deleted (requests drops a cookie a site expires, so
    no "delete" ever arrives). A change that would leave the login unproven is not kept: a guest session one odd answer hands out must
    not end a login the next check would find working. A cookie is rewritten for a new value or an end moved by more than an hour,
    so a site that slides its date on every answer does not have the file written on every request."""
    key = account_for(url)
    if not key or not cookies:
        return
    with _lock:
        data = load(key)
        if not data:
            return
        try:
            _label, _url, domains, test = describe(key, data.get("base"))
        except KeyError:
            return
        have, changed = [dict(c) for c in data.get("cookies") or []], False
        for c in _theirs(cookies, domains):
            if c["name"] in _SHORT_LIVED or not c.get("value"):
                continue
            old = next((o for o in reversed(have) if o["name"] == c["name"]), None)       # (the one jar() sends: the last of a name)
            if old is None:
                have.append(dict(c))
            elif old["value"] != c["value"] or abs(_expires(old) - _expires(c)) > 3600:
                old.update(c)
            else:
                continue
            changed = True
        if not changed or (test({c["name"]: c["value"] for c in data.get("cookies") or []}) and not test({c["name"]: c["value"] for c in have})):
            return
        end = ends(key)
        _write(key, dict(data, cookies=have))
    later = ends(key)
    if later > end + 3600:
        log.info("%s: the site renewed the login: it runs out on %s now", key, time.strftime("%Y-%m-%d", time.localtime(later)))


def _state(key, data):
    """(state, why) of a saved login: what its last use or check found -- or "expired" once its cookies' own date is past, asked of nobody."""
    end = ends(key)
    if end and end < time.time() and data.get("state") != "expired":
        return "expired", "its time ran out on " + time.strftime("%Y-%m-%d", time.localtime(end))
    return data.get("state", ""), data.get("why", "")


def expired(key):
    """Whether a saved login ran out (by its last use or check, or by its cookies' date)."""
    return logged_in(key) and _state(key, load(key) or {})[0] == "expired"


def pass_ran_out(url):
    """A forum read with a visitor pass showed its Cloudflare check again: the pass ran out (its row says to renew it). Once, not per request."""
    key = account_for(url)
    data = load(key) if key and key.startswith("xenforo:") else None
    if data and data.get("visitor") and data.get("state") != "expired" and not logged_in(key):
        mark(key, False, "the forum showed its Cloudflare check again")


def secrets(key):
    """A token or key login's saved data while it is logged in, else None."""
    return load(key) if logged_in(key) else None


def accounts():
    """Every account there can be: the fixed sites, then each server, forum and booru
    with a login saved or being made (a window open, closed too early, failed) -- that one
    has no file yet. The caller keeps those that are logged in or being logged in."""
    have = list(_pending)
    if DIR.is_dir():
        for p in DIR.glob("*.json"):
            data = load(p.stem) or {}
            if data.get("key"):
                have.append(data["key"])
    fixed = ["bluesky"] + list(SITES) + list(NAMED)
    rest = sorted({k for k in have if k not in fixed and _known(k)})
    out = []
    for key in sorted(fixed + rest, key=lambda k: (ORDER.index(k.split(":", 1)[0]), k)):
        data = load(key) or {}
        is_in = logged_in(key)
        visitor = bool(data.get("visitor")) and not is_in
        if visitor and not any(c["name"] == "cf_clearance" and _fresh(c) for c in data.get("cookies") or []):
            data = dict(data, state="expired", why=data.get("why") or "the pass's time is up")     # (by the cookie's own date: nothing is asked)
        elif is_in:
            data = dict(data, **dict(zip(("state", "why"), _state(key, data))))
        group = key.split(":", 1)[0]
        out.append({"key": key, "label": label(key), "kind": kind(key), "group": GROUPS.get(group, ""),
                    "logged_in": is_in, "saved": data.get("saved", ""), "how": data.get("how", ""),
                    "pending": _pending.get(key, ""), "state": data.get("state", "") if is_in or visitor else "",
                    "why": data.get("why", ""), "checked": data.get("checked", ""), "ends": ends(key) if is_in else 0,
                    "base": data.get("base", ""), "user": data.get("user", "") if is_in else "",
                    "visitor": visitor, "passing": key in _passing})
    return out


def _known(key):
    try:
        kind(key)
        return True
    except KeyError:
        return False


# ---- logging in in a window --------------------------------------------------------

def login_in_window(key, base=None, url=None, finish=None, ask=None, visitor=False):
    """Open a login page in a window of its own and wait, in the background,
    for the login to show. Returns at once.

    Cookie logins wait for the cookie that proves one. An oauth login passes
    url (the server's authorize page) and finish(code): the window waits for
    the page that shows the code, and finish turns it into the saved login.
    ask(window) says where the answer is instead (Misskey's MiAuth has none on
    the page: Sourcerer asks the server): it returns what finish takes, or None.
    visitor: a forum's front page instead of its login, kept once Cloudflare's pass is there
    (a login made in that window anyway is kept as a login).
    """
    import webview
    if base and key.startswith("xenforo:"):
        _bases[key] = base.rstrip("/")
    if finish:
        title, ok = label(key), None
    else:
        title, url, _domains, ok = describe(key, base)
    visitor = visitor and key.startswith("xenforo:")
    with _lock:
        if _pending.get(key) == "waiting":
            return
        _pending[key] = "waiting"
        (_passing.add if visitor else _passing.discard)(key)
    extra = {"base": url[:-len(XF_LOGIN)]} if key.startswith("xenforo:") else {}
    if visitor:
        url, extra["visitor"] = extra["base"] + "/", True
    window = webview.create_window(("Pass the check of %s - Sourcerer" if visitor else "Log in to %s - Sourcerer") % title, url, width=520, height=760)
    closed = threading.Event()
    window.events.closed += closed.set
    threading.Thread(target=_watch, args=(key, window, ok, closed, extra, finish, ask),
                     daemon=True, name="login-" + key).start()


# Logins a cookie does not prove (a visitor has a session cookie too): what the open page says.
# XenForo 2 marks every page <html data-logged-in="true"> -- and without "Stay logged in" no
# <prefix>user cookie is set. Fantia marks the body with who looks: data-user-type="visitor".
_PAGE_SAYS = {
    "xenforo:": "document.documentElement.getAttribute('data-logged-in') === 'true'",
    "fantia": "!!document.body && !!document.body.getAttribute('data-user-type') && "
              "document.body.getAttribute('data-user-type') !== 'visitor'",
    # Danbooru's forks mark the body with the user; the exact key: a host-only prefix would not match the "booru:" key.
    "booru:booru.allthefallen.moe": "!!document.body && document.body.getAttribute('data-current-user-is-anonymous') === 'false' && "
                                    "!!document.body.getAttribute('data-current-user-id') && !!document.body.getAttribute('data-current-user-name')",
}


def _page_says_logged_in(key, window):
    script = next((js for prefix, js in _PAGE_SAYS.items() if key.startswith(prefix)), None)
    try:
        return bool(script) and window.evaluate_js(script) is True
    except Exception:
        return False


def _forum_page(window):
    """Whether the window shows one of the forum's own pages (XenForo's <html id="XF">), not a check of Cloudflare's."""
    try:
        return window.evaluate_js("document.documentElement.id === 'XF'") is True
    except Exception:
        return False


def _window_says_403(window):
    """Whether the window shows a bare 403 page (nginx's: a title and one line, no forum). A forum with a
    guard that lets only "/" and "index.php?*" through answers the friendly /login/ so (the login opens at
    index.php?login/ now and falls back to /login/ when that shows a 403)."""
    try:
        text = window.evaluate_js("(document.title || '') + ' ' + (document.body ? document.body.innerText : '')") or ""
    except Exception:
        return False
    return len(text.strip()) < 300 and "403" in text and "forbidden" in text.lower()


def _oauth_code(window, host):
    """The code the server's authorize page hands out once the user said yes:
    Mastodon puts it in the address (/oauth/authorize/native?code=...), as
    GoToSocial does (/oauth/oob), Pleroma and Akkoma on the page ("Token
    code is ..."). Other pages' codes -- a sign-in provider's callback -- are not it."""
    try:
        parts = urllib.parse.urlparse(window.get_current_url() or "")
    except Exception:
        return None
    if (parts.hostname or "").lower() != host or "oauth" not in parts.path:
        return None
    if parts.path.rstrip("/") in ("/oauth/authorize/native", "/oauth/oob"):
        return (urllib.parse.parse_qs(parts.query).get("code") or [None])[0]
    try:
        text = window.evaluate_js("document.body ? document.body.innerText : ''") or ""
    except Exception:
        return None
    m = re.search(r"Token code is\s*([\w-]{8,})", text)
    return m.group(1) if m else None


def _watch(key, window, ok, closed, extra, finish, ask=None):
    deadline = time.monotonic() + LOGIN_MINUTES * 60
    found = code = at = None
    plain = 0                           # looks at a forum page with no pass (visitor): the forum asks no check
    rerouted = extra.get("visitor") or not (key.startswith("xenforo:") and extra.get("base"))      # a forum's login page is tried by its other route once
    while not closed.is_set() and time.monotonic() < deadline:
        time.sleep(1.5 if rerouted else 0.4)         # a bare 403 is swapped quickly: the window shows it meanwhile
        try:        # where the window is, for the log: a forum's 403 page has no address bar to read
            here = urllib.parse.urlparse(window.get_current_url() or "")
            here = here.netloc + here.path          # never the query: an oauth code sits there
        except Exception:
            here = at
        if here != at:
            at = here
            log.info("%s: login window at %s", key, at)
        if not rerouted and _window_says_403(window):
            rerouted = True              # once: a forum that is really down must not be asked in a loop
            log.info("%s: the login page answered 403, trying it as /login/", key)
            try:
                window.load_url(extra["base"] + "/login/")
            except Exception as e:
                log.info("%s: login page not reloaded: %s", key, e)
            continue
        if finish:
            code = ask(window) if ask else _oauth_code(window, key.split(":", 1)[1])
            if code:
                break
            continue
        try:
            cookies = _window_cookies(window)
        except Exception as e:           # the window was closed between two looks
            log.info("%s: cookies not readable (%s)", key, e)
            continue
        if ok({c["name"]: c["value"] for c in cookies}):
            found = cookies
            extra.pop("visitor", None)          # (logged in after all: a login, not a pass)
            break
        if _page_says_logged_in(key, window):
            found, extra["page_login"] = cookies, True
            extra.pop("visitor", None)
            break
        if extra.get("visitor") and _forum_page(window):
            if any(c["name"] == "cf_clearance" for c in cookies):
                found = cookies
                break
            plain += 1
            if plain >= 4:              # (six seconds of the forum's pages and no pass: there is no check to pass)
                break
    if code:
        _finish(key, finish, code)
    elif found:
        try:
            extra["ua"] = window.evaluate_js("navigator.userAgent") or ""
        except Exception:
            pass
        save(key, found, "visitor pass" if extra.get("visitor") else "login window", **extra)
        _pending[key] = "done"
    elif plain >= 4:
        _pending[key] = "failed: the forum showed its pages without a Cloudflare check -- Sourcerer needs no pass for it"
    else:
        _pending[key] = "cancelled" if closed.is_set() else "failed: no login within %d minutes" % LOGIN_MINUTES
    _passing.discard(key)
    if not closed.is_set():
        try:
            window.destroy()
        except Exception:
            pass


def _finish(key, finish, answer):
    try:
        finish(answer)
        _pending[key] = "done"
    except Exception as e:
        log.info("%s: login not finished: %s", key, e)
        _pending[key] = "failed: %s" % e


# ---- logging in in the user's own browser ------------------------------------------
# Without a window of Sourcerer's (Linux without Qt, Windows without WebView2) Mastodon and Misskey had no way in at all: their
# authorize page opens in the system's browser instead. Misskey's MiAuth is asked by Sourcerer until it answers, as with a window;
# Mastodon's page shows a code, which the user pastes into Manage Accounts.

_codes = {}                     # key -> (finish(code), deadline): a login whose code is pasted (finish_with_code)
_tries = {}                     # key -> the attempt a thread asking the server belongs to: a new attempt, or a logout, ends the old one


def login_in_browser(key, url, finish, ask=None):
    """Open url (the server's authorize page) in the system's browser and wait for the login. Returns at once."""
    import webbrowser
    deadline = time.monotonic() + LOGIN_MINUTES * 60
    with _lock:
        attempt = _tries[key] = _tries.get(key, 0) + 1
        _pending[key] = "waiting" if ask else "code"
        if ask:
            _codes.pop(key, None)
        else:
            _codes[key] = (finish, deadline)
    if ask:
        threading.Thread(target=_ask_until, args=(key, attempt, ask, finish, deadline), daemon=True, name="login-" + key).start()
    try:
        webbrowser.open(url)
    except Exception as e:                       # (the page shows the address too: it can be opened by hand)
        log.info("%s: the browser did not open (%s)", key, e)


def _ask_until(key, attempt, ask, finish, deadline):
    while time.monotonic() < deadline and _tries.get(key) == attempt:
        time.sleep(1.5)
        answer = ask(None)
        if answer and _tries.get(key) == attempt:
            _finish(key, finish, answer)
            return
    if _tries.get(key) == attempt and _pending.get(key) == "waiting":
        _pending[key] = "failed: no login within %d minutes" % LOGIN_MINUTES


def finish_with_code(key, code):
    """The code the server's page showed after the user allowed Sourcerer (login_in_browser without ask). ValueError says what is wrong;
    a code the server refuses raises its error."""
    code = (code or "").strip()
    with _lock:
        entry = _codes.get(key)
    if not entry or time.monotonic() > entry[1]:
        raise ValueError("This login is no longer waiting for a code: press Log in again.")
    if not re.fullmatch(r"[\w-]{8,}", code):
        raise ValueError("Paste the code the server's page shows after you allowed Sourcerer.")
    entry[0](code)
    with _lock:
        _codes.pop(key, None)
        _pending[key] = "done"


def _window_cookies(window):
    """pywebview's cookies (SimpleCookie objects, the current page's) as plain dicts."""
    out = []
    for jar_ in window.get_cookies() or []:
        for name, morsel in jar_.items():
            out.append({"name": name, "value": morsel.value, "domain": morsel["domain"] or "",
                        "path": morsel["path"] or "/", "expires": str(morsel["expires"] or "")})
    return out


# ---- importing a cookies.txt ------------------------------------------------------

def _site_greets(key, cookies, base=None):
    """Whether the site, asked with these cookies (not the saved login's), shows a member's page: where a cookie proves nothing
    (Fantia gives a visitor a session cookie too; a forum login without "Stay logged in" sets no <prefix>user cookie), the page decides,
    as it does in the login window (_PAGE_SAYS)."""
    from . import sources                        # here: sources import this module
    site = next((s for s in sources.SITES if s.KIND == key.split(":", 1)[0]), None)
    check = getattr(site, "still_logged_in", None)
    if not check or not key.startswith(tuple(_PAGE_SAYS)):
        return False
    try:
        return check(key, cookies=cookies, base=base) is True
    except Exception as e:
        from . import net
        raise ValueError("%s could not be asked whether this login works (%s)." % (label(key), net.reason(e))) from e


def import_cookies_txt(key, text, base=None):
    """A Netscape cookies.txt, as browser extensions export it. Returns the
    number of cookies kept; raises ValueError when it holds no login.
    base: a forum's base URL (a forum below the root), kept with the login."""
    cookies = []
    for line in text.splitlines():
        if line.startswith("#HttpOnly_"):          # a marker, not a comment
            line = line[len("#HttpOnly_"):]
        parts = line.rstrip("\r").split("\t")
        if line.startswith("#") or len(parts) < 7:
            continue
        domain, _subdomains, path, _secure, expires, name, value = parts[:7]
        cookies.append({"name": name, "value": value, "domain": domain, "path": path, "expires": expires})
    name, _url, domains, ok = describe(key, base)
    mine = _theirs(cookies, domains)
    extra = {"base": base.rstrip("/")} if base and key.startswith("xenforo:") else {}
    if ok({c["name"]: c["value"] for c in mine}):
        return len(save(key, mine, "cookies.txt", **extra)["cookies"])
    if mine and _site_greets(key, {c["name"]: c["value"] for c in mine if _fresh(c)}, extra.get("base")):
        return len(save(key, mine, "cookies.txt", page_login=True, **extra)["cookies"])
    raise ValueError("This file holds no login for %s." % name)
